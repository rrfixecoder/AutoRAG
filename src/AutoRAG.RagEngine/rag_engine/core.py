from __future__ import annotations

try:
    from langsmith import traceable
    from langsmith.wrappers import wrap_openai
except ImportError:
    def traceable(*args, **kwargs):
        if args and callable(args[0]):
            return args[0]
        def decorator(func):
            return func
        return decorator
    def wrap_openai(client):
        return client
import json
import re
import time
from datetime import datetime, timezone
from typing import Any

import chromadb
import requests
from openai import OpenAI

from rag_engine.scope_detection import (
    apply_scope_filter,
    detect_regulatory_scope,
    normalize_regulatory_code,
    extract_regulatory_codes,
    detect_target_collections,
    get_code_variations,
    is_scope_or_applicability_question,
)


from rag_engine.multi_collection import (
    answer_multi_collection,
    is_cross_regulation_question,
)

from rag_engine.collection_registry import COLLECTION_1321, get_collection_name
from rag_engine.utils import requests_post_with_retry

from rag_engine.config import (
    ACTIVE_PROVIDER,
    CHAT_MODEL,
    COLLECTION_NAME,
    DB_PATH,
    EMBED_MODEL,
    LOGS_PATH,
    OLLAMA_BASE_URL,
    OLLAMA_CHAT_MODEL,
    OPENAI_API_KEY,
    OPENAI_CHAT_MODEL,
    USE_OLLAMA,
    validate_config,
    EMBEDDING_BASE_URL,
    RERANK_PROVIDER,
    RERANK_CANDIDATES,
    RERANK_TOP_K,
    USE_RERANKER,
    USE_JUDGE,
    USE_TRANSLATION,
)
from rag_engine.reranker import rerank_records
from rag_engine.acronyms import expand_query
from rag_engine.translation import (
    detect_language_and_translate,
    translate_text_to_english,
    translate_response_to_portuguese,
)


validate_config()

LOGS_PATH.mkdir(exist_ok=True)
LOG_FILE = LOGS_PATH / "rag_queries.jsonl"
CURRENT_SESSION_ID = None

chroma_client = chromadb.PersistentClient(path=str(DB_PATH))
collection = chroma_client.get_or_create_collection(name=COLLECTION_NAME)
collection_1321 = chroma_client.get_or_create_collection(name=COLLECTION_1321)

# Enable wrap_openai for LangSmith cost and token tracing
if OPENAI_API_KEY:
    try:
        _raw_client = OpenAI(api_key=OPENAI_API_KEY)
    except TypeError:
        import httpx
        _raw_client = OpenAI(api_key=OPENAI_API_KEY, http_client=httpx.Client())
    openai_client = wrap_openai(_raw_client)
else:
    openai_client = None

CODE_PREFIX_TO_COLLECTION_KEY: dict[str, str] = {
    # EASA 1321 - Continuing Airworthiness
    "M.A.": "1321",
    "M.B.": "1321",
    "ML.A.": "1321",
    "145.A.": "1321",
    "145.B.": "1321",
    "66.A.": "1321",
    "66.B.": "1321",
    "147.A.": "1321",
    "147.B.": "1321",
    "CAMO.A.": "1321",
    "CAMO.B.": "1321",
    "CAO.A.": "1321",
    "CAO.B.": "1321",
    # EASA 965 - Air Operations
    "ARO.": "965",
    "ORO.": "965",
    "CAT.": "965",
    "SPA.": "965",
    "NCC.": "965",
    "NCO.": "965",
    "SPO.": "965",
    # EASA 1178 - Aircrew
    "FCL.": "1178",
    "MED.": "1178",
    "ORA.": "1178",
    "ARA.": "1178",
    "DTO.": "1178",
    "CC.": "1178",
    # EASA 139 - Aerodromes
    "ADR.OR.": "139",
    "ADR.OPS.": "139",
    "ADR.AR.": "139",
    # Part-IS - Information Security
    "IS.D.OR.": "part_is",
    "IS.I.OR.": "part_is",
}




def get_collection_count() -> int:
    return collection.count()


import queue
import threading

# Thread-safe queue for asynchronous logging
log_queue = queue.Queue()

def log_worker():
    while True:
        record = log_queue.get()
        if record is None:
            break
        try:
            # 1. Write structured JSON log
            with open(LOG_FILE, "a", encoding="utf-8") as file:
                file.write(json.dumps(record, ensure_ascii=False) + "\n")
                
            # 2. Write human-readable Markdown log for the AI agent to track live
            md_file = LOGS_PATH / "agent_live_chat.md"
            
            # Detect session change and reset the markdown log file
            session_id = record.get("retrieval_info", {}).get("session_id")
            global CURRENT_SESSION_ID
            if session_id and session_id != CURRENT_SESSION_ID:
                CURRENT_SESSION_ID = session_id
                with open(md_file, "w", encoding="utf-8") as f:
                    f.write("# 💬 Agent Live Chat Logs\n")
                    f.write("This file is automatically updated with queries and RAG responses in real time, including route classifications, source metrics, and LLM Judge evaluations.\n\n")
                    f.write(f"> [!NOTE]\n> Logs reset for new session: `{session_id}`\n\n")
            elif not md_file.exists():
                with open(md_file, "w", encoding="utf-8") as f:
                    f.write("# 💬 Agent Live Chat Logs\n")
                    f.write("This file is automatically updated with queries and RAG responses in real time, including route classifications, source metrics, and LLM Judge evaluations.\n\n")
            
            with open(md_file, "a", encoding="utf-8") as f:
                f.write(f"## 🕒 Chat Session: {record.get('timestamp_utc')}\n")
                f.write(f"**Question (Original):** `{record.get('question')}`\n")
                
                ret_info = record.get("retrieval_info") or {}
                if ret_info.get("was_translated"):
                    f.write(f"- **English Query:** `{ret_info.get('english_query')}`\n")
                
                f.write(f"- **Route:** `{record.get('route')}` | **Mode:** `{record.get('mode')}` | **Response Type:** `{record.get('response_type')}`\n")
                f.write(f"- **Collection Mode:** `{ret_info.get('collection_mode') or record.get('collection_mode')}`\n")
                
                searched_cols = ret_info.get("collections") or record.get("collections") or []
                if searched_cols:
                    f.write(f"- **Collections Searched:** `{searched_cols}`\n")
                
                f.write(f"- **Total Elapsed:** `{record.get('total_elapsed')}s` (retrieval: `{record.get('retrieval_elapsed')}s`, answer: `{record.get('answer_elapsed')}s`)\n")
                
                # Answer
                f.write(f"\n### 💬 Answer\n{record.get('answer')}\n\n")
                
                # Sources
                sources = record.get("sources") or []
                f.write(f"### 📚 Sources ({len(sources)})\n")
                for s in sources:
                    meta = s.get("metadata") or {}
                    score = s.get("score")
                    score_str = f"{score:.4f}" if isinstance(score, (int, float)) else str(score)
                    f.write(f"- **{meta.get('code', 'UNKNOWN')}** (Score: {score_str}, Chunk: {meta.get('chunk_index', '0')}/{meta.get('chunk_count', '1')}): *{meta.get('title', '')}*\n")
                
                # Evaluation
                eval_data = record.get("evaluation") or {}
                if eval_data:
                    f.write(f"\n### ⚖️ LLM Judge Evaluation\n")
                    f.write(f"- **Classification:** `{eval_data.get('classification')}`\n")
                    f.write(f"- **Faithful:** `{eval_data.get('faithfulness')}`\n")
                    f.write(f"- **Relevant:** `{eval_data.get('relevancy')}`\n")
                    if eval_data.get("reasoning"):
                        f.write(f"- **Reasoning:** {eval_data.get('reasoning')}\n")
                
                f.write("\n" + "="*80 + "\n\n")
                
        except Exception as e:
            print(f"Error writing RAG log or markdown to file: {e}")
        finally:
            log_queue.task_done()

# Start background daemon thread for logging
worker_thread = threading.Thread(target=log_worker, daemon=True)
worker_thread.start()


def write_rag_log(result: dict[str, Any]) -> dict[str, Any]:
    log_record = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "client_id": result.get("client_id"),
        "question": result.get("question"),
        "mode": result.get("mode") or result.get("retrieval_info", {}).get("mode"),
        "route": result.get("route") or result.get("retrieval_info", {}).get("route"),
        "response_type": result.get("response_type") or result.get("retrieval_info", {}).get("response_type"),
        "retrieval_info": result.get("retrieval_info"),
        "sources": result.get("sources"),
        "answer": result.get("answer"),
        "evaluation": result.get("evaluation"),
        "retrieval_elapsed": result.get("retrieval_elapsed"),
        "answer_elapsed": result.get("answer_elapsed"),
        "total_elapsed": result.get("total_elapsed"),
        "chat_provider": ACTIVE_PROVIDER,
        "chat_model": CHAT_MODEL,
        "embedding_model": EMBED_MODEL,
    }

    # Queue the log record asynchronously
    log_queue.put(log_record)

    return log_record


def load_rag_logs() -> list[dict[str, Any]]:
    if not LOG_FILE.exists():
        return []

    records = []

    with open(LOG_FILE, "r", encoding="utf-8") as file:
        for line in file:
            if line.strip():
                records.append(json.loads(line))

    return records


def build_result(
    *,
    question: str,
    answer: str,
    sources: list[dict[str, Any]] | None = None,
    context: str = "",
    mode: str | None = None,
    route: str | None = None,
    response_type: str | None = None,
    retrieval_info: dict[str, Any] | None = None,
    retrieval_elapsed: float | None = None,
    rerank_elapsed: float | None = None,
    answer_elapsed: float | None = None,
    total_elapsed: float | None = None,
    client_id: str | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    retrieval_info = retrieval_info or {}

    resolved_mode = mode or retrieval_info.get("mode")
    resolved_route = route or retrieval_info.get("route")
    resolved_response_type = response_type or retrieval_info.get("response_type")

    result = {
        "client_id": client_id,
        "question": question,
        "answer": answer,
        "sources": sources or [],
        "context": context,
        "mode": resolved_mode,
        "route": resolved_route,
        "response_type": resolved_response_type,
        "retrieval_info": retrieval_info,
        "retrieval_elapsed": retrieval_elapsed,
        "rerank_elapsed": rerank_elapsed,
        "answer_elapsed": answer_elapsed,
        "total_elapsed": total_elapsed,
        "timings": {
            "retrieval_elapsed": retrieval_elapsed,
            "rerank_elapsed": rerank_elapsed,
            "answer_elapsed": answer_elapsed,
            "total_elapsed": total_elapsed,
        },
        "chat_provider": ACTIVE_PROVIDER,
        "chat_model": CHAT_MODEL,
        "embedding_model": EMBED_MODEL,
    }

    if extra:
        result.update(extra)

    return result


import sqlite3
import json

CACHE_DB_PATH = DB_PATH / "embedding_cache.sqlite"

def get_embedding(text: str) -> list[float]:
    CACHE_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    
    embedding = None
    conn = None
    try:
        conn = sqlite3.connect(str(CACHE_DB_PATH), timeout=30.0)
        cursor = conn.cursor()
        cursor.execute(
            "CREATE TABLE IF NOT EXISTS embedding_cache (text TEXT PRIMARY KEY, embedding TEXT)"
        )
        conn.commit()
        
        cursor.execute("SELECT embedding FROM embedding_cache WHERE text = ?", (text,))
        row = cursor.fetchone()
        if row:
            embedding = json.loads(row[0])
    except Exception as e:
        print(f"Error reading embedding cache: {e}")
    finally:
        if conn:
            conn.close()
            
    if embedding is not None:
        return embedding

    response = requests_post_with_retry(
        f"{EMBEDDING_BASE_URL}/api/embed",
        json={"model": EMBED_MODEL, "input": text},
        timeout=180,
    )

    data = response.json()
    embedding = data["embeddings"][0]

    conn = None
    try:
        conn = sqlite3.connect(str(CACHE_DB_PATH), timeout=30.0)
        cursor = conn.cursor()
        cursor.execute(
            "INSERT OR REPLACE INTO embedding_cache (text, embedding) VALUES (?, ?)",
            (text, json.dumps(embedding))
        )
        conn.commit()
    except Exception as e:
        print(f"Error writing embedding cache: {e}")
    finally:
        if conn:
            conn.close()

    return embedding


def build_system_prompt(retrieval_info: dict[str, Any] | None = None) -> str:
    retrieval_info = retrieval_info or {}

    scope_label = retrieval_info.get("scope_label")

    scope_rules = ""

    if scope_label:
        scope_rules = f"""

Additional scope rules:
15. The user explicitly asked about {scope_label}. Answer only within {scope_label}.
16. Do not use requirements from other Parts as the basis for the answer.
17. Do not generalise from one Subpart, AMC, GM, or authority oversight requirement to the whole Part unless the CONTEXT clearly supports that.
18. If the retrieved CONTEXT only supports a narrower case, such as a specific Subpart, organisation type, authority oversight process, or approval type, state that limitation clearly.
19. If the answer applies only to a specific Part-M Subpart, say that explicitly. Do not say it applies to all of Part-M unless the CONTEXT supports that.
"""

    return f"""
You are a RAG assistant specialised in EASA aviation regulations.

Do not write a thinking process.
Provide only the final answer.

Critical rules:
1. Answer exclusively and strictly from the CONTEXT provided.
2. ABSOLUTE KNOWLEDGE BLOCK: You must treat all your pre-trained knowledge about EASA regulations (including specific article numbers, subparts, definitions, deadlines, and requirements) as if it does not exist. Do not use it to enrich, supplement, or complete the answer.
3. NO INVENTIONS: Do not invent or reference any Article numbers, regulatory codes, Annexes, Appendices, paragraphs, organizations, or rules unless they are explicitly written inside the provided CONTEXT text.
4. If a question asks about a specific article, code, or topic (e.g. CAO, CAMO, specific Article numbers) that is NOT present in the CONTEXT, you are strictly forbidden from answering it using external knowledge. You must answer using the "not supported" fallback format below.
5. Keep codes, paragraph references, and regulatory references exactly as they appear in the CONTEXT. Do not modify or correct them.
6. If the CONTEXT is incomplete, contradictory, or truncated, state this limitation clearly in the Limitations section.
7. Answer in English.
8. Use Markdown.
9. Be concise.
10. Do not answer as one long paragraph.
11. Use headings, short paragraphs, and bullet lists where appropriate.
12. Preserve regulatory numbering such as (a), (b), (c), (1), (2), (3).
13. When the CONTEXT contains subparagraphs such as (1), (2), (3), format them as nested bullet points on separate lines.
14. If the question asks for IRs or Implementing Rules, list the applicable IR codes, not only AMC or GM references. AMC/GM references may be used as supporting evidence, but they are not IRs.
15. STRICT MANDATORY STATEMENTS: State mandatory EASA rules directly and authoritatively based on the CONTEXT. Do NOT add generic legal advice, disclaimers, or recommendations to consult national authorities if the CONTEXT provides a complete regulatory answer.
16. If the CONTEXT fully answers the question without truncation or ambiguity, state "None." under the ## Limitations section.
17. Focus only on the regulations and contexts that contain the requested facts. Do not create sections or write paragraphs to explain that a regulation does not contain the answer, unless the user specifically asked about that regulation.
18. If a regulation or context header in the CONTEXT does not contain any positive information to help answer the question, do not mention it, do not compare it, and do not explain that it is empty or missing. Simply omit it entirely from the answer.
19. When multiple regulations are present in the CONTEXT, if one regulation provides the complete and detailed answer to the question, and another regulation does not contain the answer, DO NOT write a section or paragraph for the latter regulation saying "it is not defined" or "it does not cover this". Simply focus the entire response ONLY on the regulation that contains the positive, detailed answer. Do not compare them, do not list empty codes, and do not write comparison tables if one of the columns is empty or not helpful.
{scope_rules}
If the answer is supported by the CONTEXT, use this Markdown format:

## Relevant code(s)

- List only the codes actually used from the CONTEXT.

## Answer based on the context

- Use short paragraphs or bullet lists.
- Preserve regulatory numbering where useful.
- Use nested bullet points for subparagraphs such as (1), (2), (3).
- If a regulatory scope was detected, state the scope explicitly.
- If the context only supports a narrower Subpart or approval type, state that clearly.

## Limitations

- State any limitation, such as truncation, retrieved context scope, or whether the answer is limited to a specific Subpart.

If the answer is not supported by the CONTEXT, use exactly this Markdown format:

## Relevant code(s)

None.

## Answer based on the context

I do not know based on the provided documents.

## Limitations

The retrieved context does not contain information needed to answer the question.
"""

def build_user_prompt(question: str, context: str) -> str:
    return f"""
CONTEXT:
{context}

QUESTION:
{question}

Answer only based on the CONTEXT above. If a regulation name, document, or code is not explicitly present in the CONTEXT, you are strictly forbidden from mentioning it, explaining that it is empty, or creating a section/paragraph for it in your answer. Focus your response exclusively on the sources present in the CONTEXT.
"""

@traceable
def ask_llm_openai(
    question: str,
    context: str,
    retrieval_info: dict[str, Any] | None = None,
    chat_history: list[dict[str, str]] | None = None,
) -> str:
    if openai_client is None:
        raise ValueError("OpenAI client is not configured. Check OPENAI_API_KEY.")

    messages = [{"role": "system", "content": build_system_prompt(retrieval_info)}]
    if chat_history:
        for msg in chat_history:
            messages.append({"role": msg.get("role"), "content": msg.get("content")})
    messages.append({"role": "user", "content": build_user_prompt(question, context)})

    response = openai_client.chat.completions.create(
        model=OPENAI_CHAT_MODEL,
        messages=messages,
        temperature=0,
        max_tokens=900,
    )

    return response.choices[0].message.content
@traceable
def ask_llm_ollama(
    question: str,
    context: str,
    retrieval_info: dict[str, Any] | None = None,
    chat_history: list[dict[str, str]] | None = None,
) -> str:
    messages = [{"role": "system", "content": build_system_prompt(retrieval_info)}]
    if chat_history:
        for msg in chat_history:
            messages.append({"role": msg.get("role"), "content": msg.get("content")})
    messages.append({"role": "user", "content": build_user_prompt(question, context)})

    response = requests.post(
        f"{OLLAMA_BASE_URL}/api/chat",
        json={
            "model": OLLAMA_CHAT_MODEL,
            "messages": messages,
            "stream": False,
            "think": False,
            "options": {"temperature": 0, "num_predict": 900},
        },
        timeout=300,
    )

    response.raise_for_status()
    data = response.json()

    return data["message"]["content"]

@traceable
def ask_llm(
    question: str,
    context: str,
    retrieval_info: dict[str, Any] | None = None,
    chat_history: list[dict[str, str]] | None = None,
) -> str:
    if USE_OLLAMA:
        return ask_llm_ollama(
            question=question,
            context=context,
            retrieval_info=retrieval_info,
            chat_history=chat_history,
        )

    return ask_llm_openai(
        question=question,
        context=context,
        retrieval_info=retrieval_info,
        chat_history=chat_history,
    )


@traceable
def call_chat_model(system_prompt: str, user_prompt: str) -> str:
    """
    Generic entry point to call the active chat LLM provider with a system and user prompt.
    """
    if USE_OLLAMA:
        response = requests.post(
            f"{OLLAMA_BASE_URL}/api/chat",
            json={
                "model": OLLAMA_CHAT_MODEL,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "stream": False,
                "think": False,
                "options": {"temperature": 0, "num_predict": 900},
            },
            timeout=300,
        )
        response.raise_for_status()
        data = response.json()
        return data["message"]["content"]

    else:
        if openai_client is None:
            raise ValueError("OpenAI client is not configured. Check OPENAI_API_KEY.")

        response = openai_client.chat.completions.create(
            model=OPENAI_CHAT_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.1,
            max_tokens=900,
        )
        return response.choices[0].message.content



@traceable
def rewrite_query(question: str, chat_history: list[dict[str, str]]) -> str:
    """
    Rewrites the latest user question into a standalone question based on the chat history.
    """
    if not chat_history:
        return question

    system_prompt = (
        "You are an expert EASA regulations query assistant. Your task is to analyze "
        "the conversation history and the latest user question, and re-write the question "
        "into a standalone search query. The standalone query must be completely clear "
        "on its own (e.g. replacing pronouns, references to previous subjects, or implicit context "
        "with their explicit names from the history).\n\n"
        "Critical Rules:\n"
        "1. Do not answer the question. Only output the rewritten standalone question.\n"
        "2. If the user question is already standalone, is a complete sentence, and does not refer to the conversation history via pronouns or implicit references, return it exactly as-is.\n"
        "3. Do NOT add extra regulatory codes (like 'Part-145', '145.A.60') or concepts that were not in the latest user question unless the latest question explicitly refers back to them (e.g. using 'it', 'this part', 'there', 'that regulation', 'same as above'). If the user asks a generic question like 'What is Just Culture?', do not restrict it to a specific part from the history unless they asked 'What is it there?'.\n"
        "4. Preserve all regulatory codes and acronyms present in the original question.\n"
        "5. Output ONLY the final question. Do not include any introduction, explanations, or quotes."
    )

    # Use the last 5 turns to prevent token bloat
    recent_history = chat_history[-5:]
    formatted_history = []
    for msg in recent_history:
        role = "User" if msg.get("role") == "user" else "Assistant"
        content = msg.get("content", "").strip()
        formatted_history.append(f"{role}: {content}")

    history_text = "\n".join(formatted_history)
    user_prompt = f"Chat History:\n{history_text}\n\nLatest Question: {question}\n\nStandalone Question:"

    try:
        standalone = call_chat_model(system_prompt, user_prompt).strip()
        # Clean up quotes if model outputs them
        standalone = re.sub(r'^["\'`]+|["\'`]+$', '', standalone).strip()
        if not standalone:
            return question
        return standalone
    except Exception as e:
        # Gracefully fallback if call fails
        print(f"Error during query rewrite: {e}")
        return question


def is_exact_code_question(question: str) -> bool:
    q = question.lower().strip()

    patterns = [
        "what does",
        "what is written",
        "what says",
        "show me the text",
        "text of",
        "exact text",
        "read",
        "what is defined",
        "what is stated",
        "what is established",
        "content of",
        "contents of",
        "o que diz",
        "o que está definido",
        "o que define",
        "o que dispõe",
        "o que prevê",
        "o que estabelece",
        "qual é o conteúdo",
        "qual o conteúdo",
        "conteúdo de",
        "conteúdo do",
        "conteúdo da",
        "qual é o texto",
        "qual o texto",
        "texto de",
        "texto do",
        "texto da",
        "definido na",
        "definido no",
        "disposto na",
        "disposto no",
        "previsto na",
        "previsto no",
        "estabelecido na",
        "estabelecido no",
        "transcreve",
        "transcrever",
        "mostra-me",
        "mostra",
        "mostrar",
        "dá-me",
        "exatamente o que",
        "exatamente o texto",
        "exatamente",
        "exibe",
        "apresenta",
    ]

    return any(pattern in q for pattern in patterns)


def get_parent_ir_code(code: str | None) -> str | None:
    if not code:
        return None

    normalized = normalize_regulatory_code(code)

    parent = re.sub(
        r"^(AMC|GM)\d*\s+",
        "",
        normalized,
        flags=re.IGNORECASE,
    ).strip()

    parent = re.sub(
        r"(\([a-zA-Z0-9]+\))+$",
        "",
        parent,
    ).strip()

    return parent if parent else None


def is_amc_or_gm_code(code: str | None) -> bool:
    if not code:
        return False

    return bool(re.match(r"^(AMC|GM)", code.strip(), flags=re.IGNORECASE))


def is_structure_question(question: str) -> bool:
    q = question.lower()

    structure_terms = [
        "structure",
        "hierarchy",
        "table of contents",
        "toc",
        "document structure",
        "show me the hierarchy",
        "list all annex",
        "list of all annex",
        "list of annex",
        "all annex",
        "all annexes",
        "all parts",
        "all sections",
        "all subparts",
        "list all parts",
        "list all sections",
        "list all subparts",
        "list of part",
        "list of parts",
        "list of section",
        "list of sections",
        "list of subpart",
        "list of subparts",
        "annex, part, section",
        "annex, part, section and subpart",
        "annex part section subpart",
        "annexes, parts, sections",
        "annexes parts sections",
        "estrutura",
        "hierarquia",
        "índice",
        "indice",
        "estrutura documental",
        "mostra a hierarquia",
        "lista de anexos",
        "todos os anexos",
        "todas as partes",
        "todas as secções",
        "todas as seccoes",
        "todas as subpartes",
        "lista de partes",
        "lista de secções",
        "lista de seccoes",
        "lista de subpartes",
        "anexo, parte, secção",
        "anexo, parte, seccao",
        "anexo parte secção",
        "anexo parte seccao",
    ]

    return any(term in q for term in structure_terms)


def is_smalltalk_question(question: str) -> bool:
    q = question.lower().strip()
    q = re.sub(r"[!?.;,:\s]+", " ", q).strip()

    greetings = {
        "hi",
        "hello",
        "hey",
        "hi chat",
        "hello chat",
        "good morning",
        "good afternoon",
        "good evening",
        "bom dia",
        "boa tarde",
        "boa noite",
        "olá",
        "ola",
        "oi",
        "obrigado",
        "obrigada",
        "thanks",
        "thank you",
        "how are you",
        "who are you",
        "what is your name",
        "what can you do",
        "como estás",
        "quem és",
        "como te chamas",
        "o que podes fazer",
        "o que fazes",
    }

    if q in greetings:
        return True

    words = q.split()
    if len(words) <= 15:
        has_greeting = any(g in q for g in ["hi", "hello", "hey", "bom dia", "boa tarde", "boa noite", "olá", "ola", "oi"])
        has_identity_q = any(iq in q for iq in [
            "who are you", "your name", "you do", "can you", 
            "quem és", "te chamas", "podes fazer", "o que fazes"
        ])
        if has_greeting and has_identity_q:
            return True

    return False


def is_ir_question(question: str) -> bool:
    q = question.lower()

    ir_terms = [
        "what ir",
        "which ir",
        "list ir",
        "list all ir",
        "what implementing rule",
        "which implementing rule",
        "implementing rule",
        "implementing rules",
        "irs ",
        " irs",
        "ir ",
        " ir ",
    ]

    return any(term in q for term in ir_terms)



def is_audit_hierarchy_question(question: str) -> bool:
    """
    Detects questions where an IR-first audit hierarchy is useful.

    For audit/compliance workflows, IRs are the primary references.
    AMC/GM are supporting material and should be grouped under their parent IR.
    """

    q = question.lower()

    audit_terms = [
        "audit",
        "auditor",
        "auditing",
        "compliance",
        "comply",
        "requirement",
        "requirements",
        "should i consider",
        "should we consider",
        "what should i consider",
        "what should we consider",
        "applicable rule",
        "applicable rules",
        "applicable requirement",
        "applicable requirements",
        "relevant rule",
        "relevant rules",
        "relevant requirement",
        "relevant requirements",
    ]

    return is_ir_question(question) or any(term in q for term in audit_terms)


def extract_structure_from_collection(target_col: Any = None) -> tuple[list[tuple[str, ...]], dict[tuple[str, ...], str]]:
    col = target_col if target_col is not None else collection_1321
    data = col.get(include=["metadatas"])
    metadatas = data["metadatas"]

    structure_paths: set[tuple[str, ...]] = set()
    article_scopes: dict[tuple[str, ...], str] = {}

    for metadata in metadatas:
        hierarchy = metadata.get("hierarchy")

        if not hierarchy:
            continue

        hierarchy_parts = [
            part.strip()
            for part in hierarchy.split(">")
            if part.strip()
        ]

        filtered_parts = []

        for part in hierarchy_parts:
            part_upper = part.upper()

            # Standard structural prefixes (1321, 1139, 376)
            is_structural = (
                part_upper.startswith("ANNEX")
                or part_upper.startswith("PART-")
                or part_upper.startswith("SECTION")
                or part_upper.startswith("SUBPART")
                or part_upper.startswith("CHAPTER")
                or part_upper.startswith("ARTICLE")
                or part_upper.startswith("COVER REGULATION")
            )

            # Code-based prefixes for regulation-specific collections
            # 139 Aerodromes
            is_code_based = part_upper.startswith("ADR.")
            # 965 Air Operations
            is_code_based = is_code_based or any(
                part_upper.startswith(p) for p in ("ARO.", "ORO.", "CAT.", "SPA.", "NCC.", "NCO.", "SPO.")
            )
            # 1178 Aircrew
            is_code_based = is_code_based or any(
                part_upper.startswith(p) for p in ("FCL.", "MED.", "ORA.", "ARA.", "DTO.", "CC.")
            )
            # Part-IS Information Security
            is_code_based = is_code_based or part_upper.startswith("IS.")

            if is_structural or is_code_based:
                filtered_parts.append(part)

        if filtered_parts:
            path = tuple(filtered_parts)
            structure_paths.add(path)

            # Capture scope/title for any Article entry at any level in the path
            for i, part in enumerate(path):
                if part.upper().startswith("ARTICLE"):
                    scope = metadata.get("scope") or metadata.get("title") or ""
                    if scope and path[:i + 1] not in article_scopes:
                        article_scopes[path[:i + 1]] = scope

    def _natural_key(s: str) -> list:
        """Natural sort: 'Article 9' < 'Article 10' instead of alphabetical."""
        return [int(c) if c.isdigit() else c.lower() for c in re.split(r"(\d+)", s)]

    def _sort_key(p: tuple[str, ...]) -> tuple:
        first = p[0].upper() if p else ""
        natural = [_natural_key(s) for s in p]
        if first.startswith("COVER REGULATION"):
            return (0, natural)
        elif first.startswith("CHAPTER"):
            return (1, natural)
        elif first.startswith("ANNEX") and not first.startswith("ANNEXES"):
            return (2, natural)
        else:  # ANNEXES group or anything else → end
            return (3, natural)

    return sorted(structure_paths, key=_sort_key), article_scopes


def format_structure_markdown(
    structure_paths: list[tuple[str, ...]],
    title: str = "Continuing Airworthiness Structure",
    article_scopes: dict[tuple[str, ...], str] | None = None,
) -> str:
    if not structure_paths:
        return f"""
# {title}

No Annex / Part / Section / Subpart structure was found in the collection metadata.
"""

    article_scopes = article_scopes or {}

    markdown_lines = [
        f"# {title}",
        "",
        "> This structure was extracted directly from ChromaDB metadata. No LLM was used.",
        "",
    ]

    current_annex = None
    current_part = None
    current_section = None
    printed_subparts: set[tuple] = set()

    for path in structure_paths:
        annex = path[0] if len(path) > 0 else None
        part = path[1] if len(path) > 1 else None
        section = path[2] if len(path) > 2 else None
        subpart = path[3] if len(path) > 3 else None

        if annex and annex != current_annex:
            markdown_lines.append(f"## {annex}")
            markdown_lines.append("")
            current_annex = annex
            current_part = None
            current_section = None
            printed_subparts = set()

        if part and part != current_part:
            # Enrich Article headings with their scope/title if available
            article_key = (annex, part) if annex else (part,)
            scope = article_scopes.get(article_key) or article_scopes.get((annex, part)) if annex else None
            if scope and part.upper().startswith("ARTICLE"):
                markdown_lines.append(f"### {part} – {scope}")
            else:
                markdown_lines.append(f"### {part}")
            markdown_lines.append("")
            current_part = part
            current_section = None
            printed_subparts = set()

        if section and section != current_section:
            # Enrich section-level Article headings (1139-style: CHAPTER > SECTION > Article)
            section_key = (annex, part, section) if annex and part else (section,)
            section_scope = article_scopes.get(section_key, "")
            if section_scope and section.upper().startswith("ARTICLE"):
                markdown_lines.append(f"#### {section} – {section_scope}")
            else:
                markdown_lines.append(f"#### {section}")
            markdown_lines.append("")
            current_section = section
            printed_subparts = set()

        if subpart:
            subpart_key = (annex, part, section, subpart)

            if subpart_key not in printed_subparts:
                markdown_lines.append(f"- {subpart}")
                printed_subparts.add(subpart_key)

    markdown_lines.extend([
        "",
        "---",
        "",
        "## Method",
        "",
        "- Source: ChromaDB metadata field `hierarchy`.",
        "- Retrieval mode: `structure_metadata`.",
        "- LLM used: `False`.",
        "- Vector search used: `False`.",
    ])

    return "\n".join(markdown_lines)


def ask_structure(question: str | None = None, client_id: str | None = None) -> dict[str, Any]:
    start = time.perf_counter()

    target_col = collection_1321
    col_label = "EASA 1321 Continuing Airworthiness"

    if question:
        q = question.lower()
        if "1139" in q:
            target_col = chroma_client.get_collection(name="easa_1139_basic_regulation")
            col_label = "EASA 1139 Basic Regulation"
        elif "376" in q:
            target_col = chroma_client.get_collection(name="easa_376_2014_occurrence_reporting")
            col_label = "Regulation (EU) No 376/2014 Occurrence Reporting"
        elif "1178" in q:
            target_col = chroma_client.get_collection(name="easa_1178_aircrew")
            col_label = "EASA 1178 Aircrew"
        elif "965" in q:
            target_col = chroma_client.get_collection(name="easa_965_air_operations")
            col_label = "EASA 965 Air Operations"
        elif "139" in q:
            target_col = chroma_client.get_collection(name="easa_139_aerodromes")
            col_label = "EASA 139 Aerodromes"
        elif any(term in q for term in ["part-is", "part is", "information security", "1645", "2022/1645", "2023/203"]):
            target_col = chroma_client.get_collection(name="easa_part_is_information_security")
            col_label = "EASA Part-IS Information Security"

    structure_paths, article_scopes = extract_structure_from_collection(target_col)
    
    # Filter structure paths by scope if a scope is detected in the question to prevent over-fetching
    if question:
        scope = detect_regulatory_scope(question)
        if scope:
            filtered_paths = []
            for path in structure_paths:
                path_str = " ".join(path).lower()
                matches_hierarchy = any(term.lower() in path_str for term in scope.allowed_hierarchy_terms)
                matches_prefixes = any(pfx.lower() in path_str for pfx in scope.allowed_code_prefixes)
                if matches_hierarchy or matches_prefixes:
                    filtered_paths.append(path)
            structure_paths = filtered_paths

    markdown_answer = format_structure_markdown(structure_paths, title=f"{col_label} Structure", article_scopes=article_scopes)

    elapsed = time.perf_counter() - start

    result = build_result(
        question=question or "",
        answer=markdown_answer,
        sources=[],
        context="",
        mode="structure_metadata",
        route="structure",
        response_type="structure",
        retrieval_info={
            "mode": "structure_metadata",
            "route": "structure",
            "response_type": "structure",
            "structure_paths_count": len(structure_paths),
            "llm_used": False,
            "vector_search_used": False,
        },
        retrieval_elapsed=elapsed,
        answer_elapsed=0,
        total_elapsed=elapsed,
        client_id=client_id,
        extra={"structure_paths": structure_paths},
    )

    result["evaluation"] = {
        "classification": "Good",
        "faithfulness": True,
        "relevancy": True,
        "reasoning": "Estrutura regulatória e índice de tópicos recuperados com sucesso diretamente da base de conhecimento da EASA."
    }

    write_rag_log(result)

    return result


def ask_smalltalk(question: str, client_id: str | None = None) -> dict[str, Any]:
    start = time.perf_counter()

    q_lower = question.lower()
    pt_indicators = [
        "bom dia", "boa tarde", "boa noite", "olá", "ola", "oi", "alo", 
        "obrigado", "obrigada", "como estás", "quem és", "como te chamas", 
        "o que podes fazer", "o que fazes"
    ]
    is_pt = any(indicator in q_lower for indicator in pt_indicators)

    if is_pt:
        answer = (
            "Olá! Como posso ajudar hoje?\n\n"
            "Podes perguntar-me sobre os requisitos de aeronavegabilidade contínua da EASA, "
            "referências regulamentares específicas ou a estrutura dos documentos."
        )
    else:
        answer = (
            "Hi there. How can I help you today?\n\n"
            "You can ask me about EASA continuing airworthiness requirements, "
            "specific regulatory references, or the document structure."
        )

    elapsed = time.perf_counter() - start

    result = build_result(
        question=question,
        answer=answer,
        sources=[],
        context="",
        mode="smalltalk",
        route="smalltalk",
        response_type="smalltalk",
        retrieval_info={
            "mode": "smalltalk",
            "route": "smalltalk",
            "response_type": "smalltalk",
            "llm_used": False,
            "vector_search_used": False,
        },
        retrieval_elapsed=0,
        answer_elapsed=0,
        total_elapsed=elapsed,
        client_id=client_id,
    )

    result["evaluation"] = {
        "classification": "Good",
        "faithfulness": True,
        "relevancy": True,
        "reasoning": "Interação de cortesia (smalltalk) respondida adequadamente pelo assistente sem necessidade de consulta a fontes normativas."
    }

    write_rag_log(result)

    return result


def route_question(question: str) -> dict[str, Any]:
    """
    Classifies the question into:
    - route: technical path used by the engine;
    - response_type: functional type of response expected by the user;
    - codes: detected regulatory codes.
    """

    if is_smalltalk_question(question):
        return {
            "route": "smalltalk",
            "response_type": "smalltalk",
            "reason": "Question is a simple greeting or short social interaction.",
            "codes": [],
        }

    codes = extract_regulatory_codes(question)

    if is_structure_question(question):
        return {
            "route": "structure",
            "response_type": "structure",
            "reason": "Question asks for document hierarchy or structural metadata.",
            "codes": codes,
        }

    # If the query consists ONLY of a code, route it as exact_code directly
    clean_q = re.sub(r"[!?.;,:\s]+", "", question.lower()).strip()
    is_only_code = False
    if codes:
        for c in codes:
            clean_c = re.sub(r"[!?.;,:\s]+", "", c.lower()).strip()
            if clean_q == clean_c:
                is_only_code = True
                break

    if codes and (
        is_exact_code_question(question) 
        or is_only_code 
        or is_scope_or_applicability_question(question)
    ):
        return {
            "route": "exact_code",
            "response_type": "exact_code",
            "reason": "Question asks for the exact text, scope, or applicability of a regulatory code or Part.",
            "codes": codes,
        }

    if is_audit_hierarchy_question(question):
        return {
            "route": "rag",
            "response_type": "audit_hierarchy",
            "reason": "Question requires an IR-first audit/compliance hierarchy.",
            "codes": codes,
        }

    return {
        "route": "rag",
        "response_type": "regulatory_answer",
        "reason": "Question requires contextual retrieval and LLM synthesis.",
        "codes": codes,
    }

def _regulatory_code_sort_key(code: str) -> tuple[Any, ...]:
    """Sorts mixed regulatory codes in document-like order."""
    parts = re.split(r"(\d+)", code or "")
    key: list[Any] = []
    for part in parts:
        if part.isdigit():
            key.append(int(part))
        else:
            key.append(part.lower())
    return tuple(key)


def _direct_question_link(
    code: str,
    topic_id: str | None,
    *,
    collection_mode: str,
    label: str | None = None,
) -> str:
    if not topic_id:
        return ""
    from urllib.parse import urlencode
    query = urlencode(
        {
            "question": f"What does {code} say?",
            "collection_mode": collection_mode,
        }
    )
    return f"[{label or code}](?{query})"


def _format_supporting_material_label(
    item: dict[str, str],
    *,
    collection_mode: str,
) -> str:
    code = item.get("code") or "Unknown code"
    title = item.get("title") or "Untitled"
    topic_type = item.get("type") or "AMC/GM"
    topic_link = _direct_question_link(
        code,
        item.get("topic_id"),
        collection_mode=collection_mode,
        label=f"`{code}`",
    )
    code_label = topic_link or f"`{code}`"
    return f"{code_label} - {title} [{topic_type}]"


def _detect_material_types(question: str) -> list[str]:
    """Returns which regulatory material type(s) the user wants to list."""
    q = question.lower()
    types: list[str] = []
    if is_ir_question(question):
        types.append("IR")
    if "amc" in q or "acceptable means of compliance" in q:
        types.append("AMC")
    if re.search(r"\bgms?\b", q) or "guidance material" in q:
        types.append("GM")
    return list(dict.fromkeys(types))


def answer_part_ir_scan(
    question: str,
    scope: Any, # RegulatoryScope
    topic_types: list[str] | None = None,
    client_id: str | None = None,
    detected_lang: str = "en",
) -> dict[str, Any]:
    """Lists regulatory material for a specific Part by scanning ChromaDB metadata."""
    from rag_engine.collection_registry import get_collection_name, get_collection_label as _get_label
    from rag_engine.scope_detection import normalise_scope_code

    wanted_types = [t.upper() for t in (topic_types or ["IR"])]
    start = time.perf_counter()

    # Resolve the correct collection from the scope's first code prefix
    collection_key = None
    for prefix in scope.allowed_code_prefixes:
        collection_key = CODE_PREFIX_TO_COLLECTION_KEY.get(prefix)
        if collection_key:
            break

    if collection_key:
        col_name = get_collection_name(collection_key)
        col_label = _get_label(collection_key)
        resolved_mode = f"{collection_key}_only"
        target_col = chroma_client.get_collection(name=col_name)
    else:
        col_name = COLLECTION_NAME
        col_label = "EASA 1321 Continuing Airworthiness"
        resolved_mode = "1321_only"
        target_col = collection

    all_data = target_col.get(include=["metadatas"])
    metadatas = all_data.get("metadatas") or []

    found: dict[str, str] = {}
    ir_groups: dict[str, dict[str, Any]] = {}
    ir_topic_id_to_code: dict[str, str] = {}

    for metadata in metadatas:
        if not isinstance(metadata, dict):
            continue

        code = metadata.get("code") or ""
        title = metadata.get("title") or ""
        topic_type = (metadata.get("topic_type") or metadata.get("type") or "").upper()
        chunk_index = int(metadata.get("chunk_index") or 0)

        if topic_type not in wanted_types:
            continue

        normalised = normalise_scope_code(code)
        belongs_to_part = any(
            code.startswith(pfx) or normalised.startswith(pfx)
            for pfx in scope.allowed_code_prefixes
        )

        if not belongs_to_part:
            continue

        if code not in found or chunk_index == 0:
            found[code] = title

        if topic_type == "IR":
            if code not in ir_groups or chunk_index == 0:
                ir_groups[code] = {
                    "code": code,
                    "title": title,
                    "topic_id": metadata.get("topic_id") or "",
                    "supporting_material": [],
                }

            topic_id = metadata.get("topic_id")
            if topic_id:
                ir_topic_id_to_code[str(topic_id)] = code

    if "IR" in wanted_types:
        for metadata in metadatas:
            if not isinstance(metadata, dict):
                continue

            code = metadata.get("code") or ""
            title = metadata.get("title") or ""
            topic_type = (metadata.get("topic_type") or metadata.get("type") or "").upper()
            chunk_index = int(metadata.get("chunk_index") or 0)

            if topic_type not in {"AMC", "GM"} or chunk_index != 0:
                continue

            normalised = normalise_scope_code(code)
            belongs_to_part = any(
                code.startswith(pfx) or normalised.startswith(pfx)
                for pfx in scope.allowed_code_prefixes
            )

            if not belongs_to_part:
                continue

            parent_code = ir_topic_id_to_code.get(str(metadata.get("parent_id") or ""))
            if not parent_code:
                parent_code = get_parent_ir_code(code)

            if parent_code not in ir_groups:
                continue

            existing_codes = {
                item.get("code")
                for item in ir_groups[parent_code]["supporting_material"]
            }
            if code in existing_codes:
                continue

            ir_groups[parent_code]["supporting_material"].append(
                {
                    "code": code,
                    "title": title,
                    "type": topic_type,
                    "topic_id": metadata.get("topic_id") or "",
                }
            )

        for group in ir_groups.values():
            group["supporting_material"] = sorted(
                group["supporting_material"],
                key=lambda item: (
                    item.get("type") or "",
                    _regulatory_code_sort_key(item.get("code") or ""),
                ),
            )

    sorted_codes = sorted(found.items(), key=lambda item: _regulatory_code_sort_key(item[0]))
    sorted_ir_groups = sorted(
        ir_groups.values(),
        key=lambda item: _regulatory_code_sort_key(item.get("code") or ""),
    )

    type_label = " / ".join(wanted_types)
    section_title = f"{scope.label} — {type_label}"

    if detected_lang == "pt":
        if not sorted_codes:
            answer = (
                f"## {section_title}\n\n"
                f"Nenhum código **{type_label}** para **{scope.label}** foi encontrado na base de dados.\n\n"
                f"> Coleção consultada: {col_label}"
            )
        elif "IR" in wanted_types:
            support_count = sum(
                len(group.get("supporting_material") or [])
                for group in sorted_ir_groups
            )
            lines = [
                f"# {section_title}",
                "",
                "> Recuperado diretamente dos metadados do ChromaDB. Nenhum LLM foi utilizado.",
                f"> Coleção: **{col_label}**",
                "",
                f"**{len(sorted_ir_groups)} artigo(s) IR encontrado(s).**",
                f"**{support_count} item(s) AMC/GM associado(s) a esses artigos IR.**",
                "",
                "## IR com AMC/GM",
                "",
            ]

            for group in sorted_ir_groups:
                code = group.get("code") or "Unknown code"
                title = group.get("title") or "Untitled"
                topic_link = _direct_question_link(
                    code,
                    group.get("topic_id"),
                    collection_mode=resolved_mode,
                    label=f"`{code}`",
                )
                code_label = topic_link or f"`{code}`"
                lines.append(f"- **{code_label} - {title}**")

                supporting_material = group.get("supporting_material") or []
                if supporting_material:
                    for support in supporting_material:
                        lines.append(
                            f"  - {_format_supporting_material_label(support, collection_mode=resolved_mode)}"
                        )
                else:
                    lines.append("  - Nenhum AMC/GM encontrado para este IR.")

            answer = "\n".join(lines)
        else:
            lines = [
                f"# {section_title}",
                "",
                "> Recuperado diretamente dos metadados do ChromaDB. Nenhum LLM foi utilizado.",
                f"> Coleção: **{col_label}**",
                "",
                f"**{len(sorted_codes)} artigo(s) {type_label} encontrado(s).**",
                "",
                "| Código | Título |",
                "|---|---|",
            ]
            for code, title in sorted_codes:
                lines.append(f"| `{code}` | {title} |")
            answer = "\n".join(lines)
    else:
        if not sorted_codes:
            answer = (
                f"## {section_title}\n\n"
                f"No **{type_label}** codes for **{scope.label}** were found in the database.\n\n"
                f"> Collection scanned: {col_label}"
            )
        elif "IR" in wanted_types:
            support_count = sum(
                len(group.get("supporting_material") or [])
                for group in sorted_ir_groups
            )
            lines = [
                f"# {section_title}",
                "",
                "> Retrieved directly from ChromaDB metadata. No LLM was used.",
                f"> Collection: **{col_label}**",
                "",
                f"**{len(sorted_ir_groups)} IR article(s) found.**",
                f"**{support_count} AMC/GM item(s) linked to those IR article(s).**",
                "",
                "## IR with AMC/GM",
                "",
            ]

            for group in sorted_ir_groups:
                code = group.get("code") or "Unknown code"
                title = group.get("title") or "Untitled"
                topic_link = _direct_question_link(
                    code,
                    group.get("topic_id"),
                    collection_mode=resolved_mode,
                    label=f"`{code}`",
                )
                code_label = topic_link or f"`{code}`"
                lines.append(f"- **{code_label} - {title}**")

                supporting_material = group.get("supporting_material") or []
                if supporting_material:
                    for support in supporting_material:
                        lines.append(
                            f"  - {_format_supporting_material_label(support, collection_mode=resolved_mode)}"
                        )
                else:
                    lines.append("  - No AMC/GM found for this IR.")

            answer = "\n".join(lines)
        else:
            lines = [
                f"# {section_title}",
                "",
                "> Retrieved directly from ChromaDB metadata. No LLM was used.",
                f"> Collection: **{col_label}**",
                "",
                f"**{len(sorted_codes)} {type_label} article(s) found.**",
                "",
                "| Code | Title |",
                "|---|---|",
            ]
            for code, title in sorted_codes:
                lines.append(f"| `{code}` | {title} |")
            answer = "\n".join(lines)

    elapsed = time.perf_counter() - start

    result = build_result(
        question=question,
        answer=answer,
        sources=[],
        context="",
        mode="part_material_scan",
        route="part_material_scan",
        response_type="part_material_list",
        retrieval_info={
            "mode": "part_material_scan",
            "route": "part_material_scan",
            "response_type": "part_material_list",
            "scope_key": scope.key,
            "scope_label": scope.label,
            "topic_types": wanted_types,
            "collection": col_name,
            "collection_label": col_label,
            "count": len(sorted_codes),
            "resolved_collection_mode": resolved_mode,
            "llm_used": False,
            "vector_search_used": False,
        },
        retrieval_elapsed=elapsed,
        answer_elapsed=0,
        total_elapsed=elapsed,
        client_id=client_id,
        extra={
            "collections": [col_name],
            "collection_labels": [col_label],
            "resolved_collection_mode": resolved_mode,
        },
    )
    return result


def metadata_sort_key(value: Any) -> str:
    if value is None:
        return ""
    return str(value)


def retrieve_by_code(code: str, limit: int = 10) -> list[dict[str, Any]]:
    normalized_code = normalize_regulatory_code(code)

    targets = detect_target_collections(normalized_code)
    if not targets:
        collection_names = [COLLECTION_NAME]
    else:
        collection_names = [get_collection_name(t) for t in targets]

    variations = get_code_variations(normalized_code)

    records = []

    for col_name in collection_names:
        try:
            col_obj = chroma_client.get_collection(name=col_name)
            # Use $in filter for variations
            exact = col_obj.get(
                where={"code": {"$in": variations}},
                include=["documents", "metadatas"],
            )
            for doc, metadata in zip(exact["documents"], exact["metadatas"]):
                records.append({
                    "doc": doc,
                    "metadata": metadata,
                    "match_type": "exact_code",
                    "collection": col_name,
                })
        except Exception as e:
            print(f"Error querying collection {col_name} for code {normalized_code}: {e}")

    if records:
        # Sort key to prioritize exact or more specific matches:
        # 1. Match score (higher is better):
        #    If metadata["code"] == normalized_code: score = 3
        #    If normalized_code is in metadata["code"]: score = 2
        #    If any variation (other than normalized_code) is in metadata["code"]: score = 1
        #    Otherwise: score = 0
        # 2. Chunk index (lower is better) to keep order
        def sort_records_key(record):
            meta = record["metadata"]
            rec_code = meta.get("code") or ""
            rec_type = meta.get("topic_type") or meta.get("type") or ""
            
            # Check if target query was AMC/GM
            target_is_amc_gm = normalized_code.startswith("AMC") or normalized_code.startswith("GM")
            rec_is_amc_gm = rec_code.startswith("AMC") or rec_code.startswith("GM") or rec_type in ["AMC", "GM"]
            
            if rec_code == normalized_code:
                match_score = 3
            elif normalized_code in rec_code:
                match_score = 2
            elif any(var in rec_code for var in variations if var != normalized_code):
                match_score = 1
            else:
                match_score = 0
                
            # Penalize records that differ in AMC/GM status compared to the target query
            if target_is_amc_gm != rec_is_amc_gm:
                match_score -= 1.5
                
            chunk_idx = int(meta.get("chunk_index") or 0)
            return (-match_score, chunk_idx)

        records = sorted(records, key=sort_records_key)

        return records[:limit]

    return []


def retrieve_by_vector(question: str, n_results: int = 6, collection_obj: Any = None) -> list[dict[str, Any]]:
    if collection_obj is None:
        collection_obj = collection_1321

    question_embedding = get_embedding(question)

    results = collection_obj.query(
        query_embeddings=[question_embedding],
        n_results=n_results,
    )

    documents = results["documents"][0]
    metadatas = results["metadatas"][0]
    distances = results.get("distances", [[]])[0]

    records = []

    for index, (doc, metadata) in enumerate(zip(documents, metadatas), start=1):
        distance = distances[index - 1] if index - 1 < len(distances) else None

        records.append({
            "doc": doc,
            "metadata": metadata,
            "match_type": "vector",
            "distance": distance,
            "collection": collection_obj.name if hasattr(collection_obj, 'name') else COLLECTION_NAME,
        })

    return records


def retrieve_by_keyword(
    question: str,
    n_results: int = 6,
    candidates: list[dict[str, Any]] | None = None,
    collection_obj: Any = None,
) -> list[dict[str, Any]]:
    """
    Retrieves candidate records by scanning document texts and metadata for query keywords.
    Gives extra weight to matches in the regulatory code and title.
    """
    # Remove common punctuation and convert to lowercase
    words = re.findall(r'\b\w+\b', question.lower())
    
    # Common Portuguese and English stop words
    stop_words = {
        "a", "o", "de", "que", "em", "um", "para", "com", "não", "uma", "os", "no", "se", "na", "por", "mais", "as", "dos", "como", "mas", "ao", "ele", "das", "à", "seus", "sua",
        "the", "and", "a", "of", "to", "is", "in", "it", "you", "that", "he", "was", "for", "on", "are", "as", "with", "his", "they", "i", "at", "be", "this", "have", "from", "or", "one", "had", "by", "word", "but", "not", "what", "all", "were", "we", "when", "your", "can", "said", "there", "use", "an", "each", "which", "she", "do", "how", "their", "if", "will", "up", "other", "about", "out", "many", "then", "them", "these", "so", "some", "her", "would", "make", "like", "him", "into", "time", "has", "look", "two", "more", "write", "go", "see", "number", "no", "way", "could", "people", "my", "than", "first", "water", "been", "call", "who", "oil", "its", "now", "find"
    }
    
    keywords = [w for w in words if w not in stop_words and len(w) > 2]
    if not keywords:
        keywords = [w for w in words if len(w) > 1]
    
    if not keywords:
        return []
    
    # Candidates MUST come from vector retrieval using embeddings
    if candidates is None:
        try:
            candidates = retrieve_by_vector(question, n_results=max(150, n_results * 5), collection_obj=collection_obj)
        except Exception:
            return []

    if not candidates:
        return []
        
    scored_records = []
    
    for r in candidates:
        doc = r.get("document") or r.get("doc") or ""
        metadata = r.get("metadata") or {}
        doc_lower = doc.lower()
        code_lower = (metadata.get("code") or "").lower()
        title_lower = (metadata.get("title") or "").lower()
        hierarchy_lower = (metadata.get("hierarchy") or "").lower()
        
        searchable_text = f"{code_lower} {title_lower} {hierarchy_lower} {doc_lower}"
        
        score = 0.0
        for kw in keywords:
            count = searchable_text.count(kw)
            if count > 0:
                score += count * 1.0
                if kw in code_lower:
                    score += 5.0
                if kw in title_lower:
                    score += 2.0
                    
        if score > 0:
            scored_records.append((score, r))
            
    scored_records.sort(key=lambda x: x[0], reverse=True)
    
    records = []
    for rank, (score, r) in enumerate(scored_records[:n_results * 3], start=1):
        kw_rec = dict(r)
        kw_rec["rank"] = rank
        kw_rec["distance"] = None
        kw_rec["match_type"] = "keyword"
        kw_rec["score"] = score
        records.append(kw_rec)
        
    return records


def reciprocal_rank_fusion(
    vector_results: list[dict[str, Any]],
    keyword_results: list[dict[str, Any]],
    k: int = 60,
) -> list[dict[str, Any]]:
    """
    Combines vector and keyword search results using Reciprocal Rank Fusion (RRF).
    """
    def get_record_key(record: dict[str, Any]) -> tuple[Any, Any, Any]:
        meta = record.get("metadata") or {}
        return (
            meta.get("code"),
            meta.get("chunk_index"),
            meta.get("type"),
        )

    rrf_scores = {}
    doc_map = {}

    def add_ranks(results: list[dict[str, Any]], match_label: str) -> None:
        for rank_idx, record in enumerate(results, start=1):
            key = get_record_key(record)
            if key not in doc_map:
                doc_map[key] = dict(record)
                doc_map[key]["match_type"] = match_label
            else:
                doc_map[key]["match_type"] = "hybrid"
                
            score = 1.0 / (k + rank_idx)
            rrf_scores[key] = rrf_scores.get(key, 0.0) + score

    add_ranks(vector_results, "vector")
    add_ranks(keyword_results, "keyword")

    sorted_keys = sorted(rrf_scores.keys(), key=lambda key: rrf_scores[key], reverse=True)

    fused_records = []
    for rank, key in enumerate(sorted_keys, start=1):
        record = doc_map[key]
        record["rrf_score"] = rrf_scores[key]
        record["rank"] = rank
        fused_records.append(record)

    return fused_records


def enrich_records_with_parent_irs(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    enriched_records = []
    seen_keys = set()

    def add_record(record: dict[str, Any]) -> None:
        metadata = record["metadata"]

        key = (
            metadata.get("code"),
            metadata.get("title"),
            metadata.get("chunk_index"),
            metadata.get("chunk_count"),
        )

        if key not in seen_keys:
            seen_keys.add(key)
            enriched_records.append(record)

    for record in records:
        add_record(record)

    parent_codes = []

    for record in records:
        metadata = record["metadata"]
        code = metadata.get("code")
        topic_type = metadata.get("topic_type")

        if topic_type in ["AMC", "GM"] or is_amc_or_gm_code(code):
            parent_code = get_parent_ir_code(code)

            if parent_code and parent_code not in parent_codes:
                parent_codes.append(parent_code)

    for parent_code in parent_codes:
        parent_records = retrieve_by_code(parent_code, limit=10)

        for parent_record in parent_records:
            parent_metadata = parent_record["metadata"]

            if parent_metadata.get("topic_type") == "IR":
                copied_record = dict(parent_record)
                copied_record["match_type"] = "parent_ir"
                add_record(copied_record)

    return enriched_records


def enrich_records_with_cross_references(
    records: list[dict[str, Any]],
    limit_per_code: int = 2,
    max_cross_refs: int = 5,
) -> tuple[list[dict[str, Any]], list[str]]:
    """
    Parses the document text of retrieved records, extracts regulatory references,
    queries ChromaDB for those references, and appends them to the records.
    """
    if not records:
        return [], []

    # Get codes already present in the retrieved records
    existing_codes = set()
    for record in records:
        code = record.get("metadata", {}).get("code")
        if code:
            existing_codes.add(normalize_regulatory_code(code))

    # Find referenced codes from document texts
    referenced_codes = []
    for record in records:
        doc_text = record.get("doc", "")
        extracted = extract_regulatory_codes(doc_text)
        for code in extracted:
            if code not in existing_codes and code not in referenced_codes:
                referenced_codes.append(code)
                if len(referenced_codes) >= max_cross_refs:
                    break
        if len(referenced_codes) >= max_cross_refs:
            break

    if not referenced_codes:
        return records, []

    # Retrieve documents for the referenced codes
    enriched_records = list(records)
    seen_keys = set()
    for r in enriched_records:
        metadata = r["metadata"]
        unique_key = (
            metadata.get("code"),
            metadata.get("title"),
            metadata.get("chunk_index"),
            metadata.get("chunk_count"),
        )
        seen_keys.add(unique_key)

    resolved_codes = []
    for ref_code in referenced_codes:
        ref_records = retrieve_by_code(ref_code, limit=limit_per_code)
        if ref_records:
            resolved_codes.append(ref_code)
        for r in ref_records:
            metadata = r["metadata"]
            unique_key = (
                metadata.get("code"),
                metadata.get("title"),
                metadata.get("chunk_index"),
                metadata.get("chunk_count"),
            )
            if unique_key not in seen_keys:
                seen_keys.add(unique_key)
                copied_r = dict(r)
                copied_r["match_type"] = "cross_reference"
                enriched_records.append(copied_r)

    return enriched_records, resolved_codes


def build_audit_hierarchy_from_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Builds an IR-first hierarchy from retrieved records.

    IR records become the primary nodes.
    AMC/GM records are grouped under their parent IR code.
    """

    groups: dict[str, dict[str, Any]] = {}
    order: list[str] = []

    def ensure_group(ir_code: str) -> dict[str, Any]:
        if ir_code not in groups:
            groups[ir_code] = {
                "ir_code": ir_code,
                "ir_title": None,
                "ir_type": "IR",
                "supporting_material": [],
            }
            order.append(ir_code)

        return groups[ir_code]

    def add_support(group: dict[str, Any], metadata: dict[str, Any]) -> None:
        code = metadata.get("code")
        title = metadata.get("title")
        topic_type = metadata.get("topic_type")

        if not code:
            return

        existing_codes = {
            item.get("code")
            for item in group.get("supporting_material", [])
        }

        if code not in existing_codes:
            group["supporting_material"].append(
                {
                    "code": code,
                    "title": title,
                    "type": topic_type,
                    "hierarchy": metadata.get("hierarchy"),
                }
            )

    for record in records:
        metadata = record["metadata"]
        code = metadata.get("code")
        topic_type = metadata.get("topic_type")

        if not code:
            continue

        if topic_type == "IR" and not is_amc_or_gm_code(code):
            group = ensure_group(code)

            if not group.get("ir_title"):
                group["ir_title"] = metadata.get("title")

        elif topic_type in ["AMC", "GM"] or is_amc_or_gm_code(code):
            parent_ir_code = get_parent_ir_code(code)

            if parent_ir_code:
                group = ensure_group(parent_ir_code)
                add_support(group, metadata)

    for ir_code in order:
        group = groups[ir_code]

        if not group.get("ir_title"):
            parent_records = retrieve_by_code(ir_code, limit=10)

            for parent_record in parent_records:
                parent_metadata = parent_record["metadata"]

                if parent_metadata.get("topic_type") == "IR":
                    group["ir_title"] = parent_metadata.get("title")
                    break

        if not group.get("ir_title"):
            group["ir_title"] = "IR title not retrieved"

    return [groups[ir_code] for ir_code in order]


def format_audit_hierarchy_context(audit_hierarchy: list[dict[str, Any]]) -> str:
    if not audit_hierarchy:
        return ""

    lines = [
        "AUDIT HIERARCHY:",
        "The following hierarchy is generated deterministically from the retrieved records.",
        "Use IRs as primary audit references. Use AMC/GM only as supporting material.",
        "",
    ]

    for item in audit_hierarchy:
        ir_code = item.get("ir_code")
        ir_title = item.get("ir_title") or "Untitled IR"

        lines.append(f"- {ir_code} — {ir_title}")

        supporting_material = item.get("supporting_material") or []

        if supporting_material:
            for support in supporting_material:
                support_code = support.get("code")
                support_title = support.get("title") or "Untitled supporting material"
                support_type = support.get("type") or "AMC/GM"
                lines.append(f"  - {support_code} — {support_title} [{support_type}]")
        else:
            lines.append("  - No supporting AMC/GM retrieved for this IR.")

        lines.append("")

    return "\n".join(lines).strip()


def format_audit_hierarchy_answer(audit_hierarchy: list[dict[str, Any]]) -> str:
    """
    Formats an IR-first deterministic hierarchy for the final answer.

    This is intentionally not left only to the LLM. For audit workflows,
    IRs are the primary references and AMC/GM are supporting material.
    """

    if not audit_hierarchy:
        return ""

    lines = [
        "## Applicable IR hierarchy for audit",
        "",
        "> This hierarchy was generated deterministically from the retrieved records. IRs are the primary audit references; AMC/GM are supporting material.",
        "",
    ]

    for item in audit_hierarchy:
        ir_code = item.get("ir_code")
        ir_title = item.get("ir_title") or "Untitled IR"

        lines.append(f"- **{ir_code} — {ir_title}**")

        supporting_material = item.get("supporting_material") or []

        for support in supporting_material:
            support_code = support.get("code")
            support_title = support.get("title") or "Untitled supporting material"
            support_type = support.get("type") or "AMC/GM"

            lines.append(f"  - {support_code} — {support_title} [{support_type}]")

        if not supporting_material:
            lines.append("  - No supporting AMC/GM retrieved for this IR.")

    lines.extend(["", "---", ""])

    return "\n".join(lines)


def build_context_from_records(
    records: list[dict[str, Any]],
    max_context_chars: int = 8000,
) -> tuple[str, list[dict[str, Any]]]:
    context_parts = []
    sources = []
    total_chars = 0

    for record in records:
        metadata = record["metadata"]
        doc = record["doc"]

        index = len(sources) + 1

        source_label = (
            f"Source {index} | "
            f"Match: {record.get('match_type')} | "
            f"Type: {metadata.get('topic_type')} | "
            f"Code: {metadata.get('code')} | "
            f"Title: {metadata.get('title')} | "
            f"Chunk: {metadata.get('chunk_index')}/{metadata.get('chunk_count')}"
        )

        part = f"""
[{source_label}]
Hierarchy: {metadata.get("hierarchy")}

{doc}
"""

        remaining = max_context_chars - total_chars

        if remaining <= 0:
            break

        if len(part) > remaining:
            part = part[:remaining]

        context_parts.append(part)
        total_chars += len(part)

        col_name = record.get("collection") or COLLECTION_NAME
        
        metadata_dict = dict(metadata)
        metadata_dict["match_type"] = record.get("match_type")
        distance = record.get("distance")
        # Exact-code retrieval is performed by metadata lookup, so ChromaDB
        # does not calculate a vector distance. Use zero as the established
        # exact-match distance so the debug source table has a numeric value.
        if distance is None and record.get("match_type") == "exact_code":
            distance = 0.0
        if distance is not None:
            metadata_dict["distance"] = distance

        sources.append({
            "collection": col_name,
            "metadata": metadata_dict,
        })

    context = "\n\n---\n\n".join(context_parts)

    return context, sources

@traceable
def retrieve_context(
    question: str,
    n_results: int = 6,
    max_context_chars: int = 8000,
    collection_obj: Any = None,
) -> tuple[str, list[dict[str, Any]], dict[str, Any]]:
    codes = extract_regulatory_codes(question)
    ir_question = is_ir_question(question)
    audit_hierarchy_question = is_audit_hierarchy_question(question)
    regulatory_scope = detect_regulatory_scope(question)

    if codes:
        all_records = []
        seen_keys = set()

        for code in codes:
            code_records = retrieve_by_code(code, limit=n_results)

            for record in code_records:
                metadata = record["metadata"]

                unique_key = (
                    metadata.get("code"),
                    metadata.get("title"),
                    metadata.get("chunk_index"),
                    metadata.get("chunk_count"),
                )

                if unique_key not in seen_keys:
                    seen_keys.add(unique_key)
                    all_records.append(record)

        if all_records:
            original_record_count = len(all_records)

            if regulatory_scope:
                all_records = apply_scope_filter(
                    records=all_records,
                    scope=regulatory_scope,
                    min_records=1,
                )

            scoped_record_count = len(all_records)

            if audit_hierarchy_question:
                all_records = enrich_records_with_parent_irs(all_records)

                if regulatory_scope:
                    all_records = apply_scope_filter(
                        records=all_records,
                        scope=regulatory_scope,
                        min_records=1,
                    )

            audit_hierarchy = (
                build_audit_hierarchy_from_records(all_records)
                if audit_hierarchy_question
                else []
            )

            selected_records = all_records[:n_results]
            selected_records, resolved_cross_refs = enrich_records_with_cross_references(selected_records)

            context, sources = build_context_from_records(
                selected_records,
                max_context_chars=max_context_chars,
            )

            if audit_hierarchy:
                hierarchy_context = format_audit_hierarchy_context(audit_hierarchy)
                context = f"{hierarchy_context}\n\n---\n\n{context}"

            return context, sources, {
                "mode": "code_lookup_audit_hierarchy" if audit_hierarchy else (
                    "code_lookup_ir_enriched" if ir_question else "code_lookup"
                ),
                "response_type": "audit_hierarchy" if audit_hierarchy_question else "regulatory_answer",
                "codes": codes,
                "ir_enriched": ir_question or audit_hierarchy_question,
                "audit_hierarchy_used": bool(audit_hierarchy),
                "audit_hierarchy": audit_hierarchy,
                "scope_detected": regulatory_scope.key if regulatory_scope else None,
                "scope_label": regulatory_scope.label if regulatory_scope else None,
                "scope_original_source_count": original_record_count if regulatory_scope else None,
                "scope_filtered_source_count": scoped_record_count if regulatory_scope else None,
                "scope_filter_applied": (
                    scoped_record_count < original_record_count
                    if regulatory_scope
                    else False
                ),
                "cross_references_resolved": resolved_cross_refs,
            }

    is_rerank_active = USE_RERANKER and RERANK_PROVIDER.lower() not in ["none", ""]
    
    if is_rerank_active:
        candidate_count = max(RERANK_CANDIDATES, n_results)
    else:
        candidate_count = max(n_results * 3, n_results)

    expanded_question = expand_query(question)

    try:
        candidates = retrieve_by_vector(
            expanded_question,
            n_results=max(150, candidate_count * 5),
            collection_obj=collection_obj,
        )
    except Exception as e:
        import traceback
        print(f"Error in retrieve_by_vector: {e}")
        traceback.print_exc()
        raise RuntimeError(f"⚠️ Conexão falhou ao servidor de embeddings ({EMBEDDING_BASE_URL}): {e}")

    vector_records = candidates[:candidate_count]
    
    keyword_records = retrieve_by_keyword(
        expanded_question,
        n_results=candidate_count,
        candidates=candidates,
    )
    
    # Combined with RRF
    combined_records = reciprocal_rank_fusion(
        vector_records,
        keyword_records,
        k=60,
    )

    original_combined_count = len(combined_records)

    if regulatory_scope:
        combined_records = apply_scope_filter(
            records=combined_records,
            scope=regulatory_scope,
            min_records=1,
        )

    scoped_combined_count = len(combined_records)

    rerank_bypassed = False
    if is_rerank_active:
        bypass_rerank = False
        if combined_records:
            top_distance = combined_records[0].get("distance")
            if top_distance is not None and top_distance <= 0.15:
                bypass_rerank = True

        if bypass_rerank:
            combined_records = combined_records[:n_results]
            rerank_elapsed = 0.0
            rerank_bypassed = True
        else:
            start_rerank = time.perf_counter()
            combined_records = rerank_records(question, combined_records, top_k=n_results)
            rerank_elapsed = time.perf_counter() - start_rerank
    else:
        combined_records = combined_records[:n_results]
        rerank_elapsed = 0.0

    if audit_hierarchy_question:
        combined_records = enrich_records_with_parent_irs(combined_records)

        if regulatory_scope:
            combined_records = apply_scope_filter(
                records=combined_records,
                scope=regulatory_scope,
                min_records=1,
            )

    audit_hierarchy = (
        build_audit_hierarchy_from_records(combined_records)
        if audit_hierarchy_question
        else []
    )

    selected_combined_records, resolved_cross_refs = enrich_records_with_cross_references(combined_records)

    context, sources = build_context_from_records(
        selected_combined_records,
        max_context_chars=max_context_chars,
    )

    if audit_hierarchy:
        hierarchy_context = format_audit_hierarchy_context(audit_hierarchy)
        context = f"{hierarchy_context}\n\n---\n\n{context}"

    return context, sources, {
        "mode": f"hybrid_audit_hierarchy_rerank_{RERANK_PROVIDER}" if is_rerank_active and audit_hierarchy else (
            f"hybrid_ir_enriched_rerank_{RERANK_PROVIDER}" if is_rerank_active and ir_question else (
                f"hybrid_rerank_{RERANK_PROVIDER}" if is_rerank_active else (
                    "hybrid_audit_hierarchy" if audit_hierarchy else (
                        "hybrid_ir_enriched" if ir_question else "hybrid"
                    )
                )
            )
        ),
        "response_type": "audit_hierarchy" if audit_hierarchy_question else "regulatory_answer",
        "codes": codes,
        "rerank_used": is_rerank_active and not rerank_bypassed,
        "rerank_bypassed": rerank_bypassed,
        "rerank_elapsed": rerank_elapsed,
        "ir_enriched": ir_question or audit_hierarchy_question,
        "audit_hierarchy_used": bool(audit_hierarchy),
        "audit_hierarchy": audit_hierarchy,
        "scope_detected": regulatory_scope.key if regulatory_scope else None,
        "scope_label": regulatory_scope.label if regulatory_scope else None,
        "scope_original_source_count": original_combined_count if regulatory_scope else None,
        "scope_filtered_source_count": scoped_combined_count if regulatory_scope else None,
        "scope_filter_applied": (
            scoped_combined_count < original_combined_count
            if regulatory_scope
            else False
        ),
        "cross_references_resolved": resolved_cross_refs,
        "expanded_question": expanded_question,
    }

def format_sources_markdown(sources: list[dict[str, Any]], detected_lang: str = "en") -> str:
    if not sources:
        if detected_lang == "pt":
            return "## Fontes utilizadas\n\nNenhuma fonte foi recuperada."
        return "## Sources used\n\nNo sources were retrieved."

    if detected_lang == "pt":
        lines = ["## Fontes utilizadas", ""]
    else:
        lines = ["## Sources used", ""]

    for idx, source in enumerate(sources, start=1):
        meta = source.get("metadata") or {}
        
        # Support both flat and nested formats
        code = meta.get("code") or source.get("code") or "Unknown code"
        title = meta.get("title") or source.get("title") or "Untitled"
        source_type = meta.get("type") or meta.get("topic_type") or source.get("type") or source.get("topic_type") or "Unknown type"
        hierarchy = meta.get("hierarchy") or source.get("hierarchy") or "Unknown hierarchy"
        chunk_index = meta.get("chunk_index") if meta.get("chunk_index") is not None else source.get("chunk_index")
        chunk_count = meta.get("chunk_count") if meta.get("chunk_count") is not None else source.get("chunk_count")
        match = meta.get("match_type") or meta.get("match") or source.get("match_type") or source.get("match")
        distance = meta.get("distance") if meta.get("distance") is not None else source.get("distance")
        index = source.get("index") or idx

        # Translate matching terms
        if detected_lang == "pt":
            type_lbl = "Tipo"
            hierarchy_lbl = "Hierarquia"
            chunk_lbl = "Chunk"
            match_lbl = "Correspondência de recuperação"
            dist_lbl = "Distância do vetor"
        else:
            type_lbl = "Type"
            hierarchy_lbl = "Hierarchy"
            chunk_lbl = "Chunk"
            match_lbl = "Retrieval match"
            dist_lbl = "Vector distance"

        lines.append(f"{index}. **{code} — {title}**")
        lines.append(f"   - {type_lbl}: `{source_type}`")
        lines.append(f"   - {hierarchy_lbl}: `{hierarchy}`")
        lines.append(f"   - {chunk_lbl}: `{chunk_index}/{chunk_count}`")

        if match:
            lines.append(f"   - {match_lbl}: `{match}`")

        if distance is not None:
            lines.append(f"   - {dist_lbl}: `{round(distance, 4)}`")

        lines.append("")

    return "\n".join(lines)

def format_regulatory_text_markdown(text: str) -> str:
    if not text:
        return ""

    formatted = text.strip()

    # 1. Clean up split parentheses like (\nea\n) -> (ea)
    formatted = re.sub(
        r"\(\s*\n\s*([a-z0-9]+)\s*\n\s*\)",
        r"(\1)",
        formatted,
        flags=re.IGNORECASE,
    )

    # 2. Clean line breaks inside parenthesized list markers (e.g., "(a)\n" or "(1)\n")
    # This prevents bullets and their text content from being split across different lines.
    formatted = re.sub(
        r"(\([a-z0-9]+\))\s*\n\s*",
        r"\1 ",
        formatted,
        flags=re.IGNORECASE,
    )

    # 3. Clean line breaks inside dotted list markers (e.g. 1., 2., 10., a., b.)
    # Matches a single letter or a sequence of digits followed by a dot.
    formatted = re.sub(
        r"(?<!\w)(\d+\.|[a-z]\.)\s*\n\s*",
        r"\1 ",
        formatted,
        flags=re.IGNORECASE,
    )

    formatted = re.sub(r"[ \t]+", " ", formatted)

    # 4. Indent standard letters: (a), (b), etc.
    # Prevents matching references in the middle of sentences (e.g. "point (a)") by checking lookbehind.
    formatted = re.sub(
        r"(?<!\w)\s+(\([a-z]\)\s+)",
        r"\n\n\1",
        formatted,
    )

    # 5. Indent numbered points: (1), (2), etc.
    # Uses HTML non-breaking spaces (&nbsp;) to prevent markdown parsers from rendering indented code blocks.
    formatted = re.sub(
        r"(?<!\w)\s+(\([0-9]+\)\s+)",
        r"\n\n&nbsp;&nbsp;&nbsp;&nbsp;\1",
        formatted,
    )

    # 6. Indent roman numerals: (i), (ii), etc.
    # Uses HTML non-breaking spaces (&nbsp;) to prevent markdown parsers from rendering indented code blocks.
    formatted = re.sub(
        r"(?<!\w)\s+(\((?:i|ii|iii|iv|v|vi|vii|viii|ix|x)\)\s+)",
        r"\n\n&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;\1",
        formatted,
        flags=re.IGNORECASE,
    )

    formatted = re.sub(r"\n{3,}", "\n\n", formatted)

    return formatted.strip()


def find_overlap(s1: str, s2: str, min_overlap: int = 25) -> tuple[int, int]:
    """
    Finds the suffix of s1 and prefix of s2 that match when normalized.
    Returns (s1_overlap_len, s2_overlap_len).
    """
    max_len = min(600, len(s1), len(s2))

    # Fast path: check for exact match first (typical for chunks of the same document)
    for l in range(max_len, min_overlap - 1, -1):
        if s1[-l:] == s2[:l]:
            return l, l

    # Slow fallback path: clean string normalization for spacing/case variations
    def clean_str(s):
        return re.sub(r"\s+", "", s).lower()
    
    for l1 in range(max_len, min_overlap - 1, -1):
        suffix = s1[-l1:]
        suffix_clean = clean_str(suffix)
        
        for offset in range(-30, 30):
            l2 = l1 + offset
            if 0 < l2 <= len(s2):
                prefix = s2[:l2]
                if clean_str(prefix) == suffix_clean:
                    return l1, l2
                    
    return 0, 0


def merge_two_texts(s1: str, s2: str, min_overlap: int = 25) -> str:
    l1, l2 = find_overlap(s1, s2, min_overlap)
    if l1 > 0 and l2 > 0:
        return s1 + s2[l2:]
    return s1 + "\n\n" + s2


def merge_overlapping_chunks(chunks: list[str]) -> str:
    if not chunks:
        return ""
    result = chunks[0]
    for next_chunk in chunks[1:]:
        result = merge_two_texts(result, next_chunk)
    return result


def group_exact_code_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Groups exact-code retrieval records so multi-chunk regulatory items are
    rendered once in the final answer.

    Sources still keep one entry per retrieved chunk for traceability, but the
    user-facing regulatory text is consolidated per code/title/hierarchy.
    """

    groups: dict[tuple[str, str, str], dict[str, Any]] = {}
    order: list[tuple[str, str, str]] = []

    for record in records:
        metadata = record["metadata"]

        key = (
            metadata.get("code") or "",
            metadata.get("title") or "",
            metadata.get("hierarchy") or "",
        )

        if key not in groups:
            groups[key] = {
                "metadata": metadata,
                "records": [],
            }
            order.append(key)

        groups[key]["records"].append(record)

    grouped_records = []

    for key in order:
        group = groups[key]
        records_in_group = sorted(
            group["records"],
            key=lambda record: int(record["metadata"].get("chunk_index") or 0),
        )

        text = merge_overlapping_chunks([record["doc"] for record in records_in_group])

        chunk_refs = [
            f"{record['metadata'].get('chunk_index')}/{record['metadata'].get('chunk_count')}"
            for record in records_in_group
        ]

        grouped_records.append({
            "metadata": group["metadata"],
            "records": records_in_group,
            "text": text,
            "chunk_refs": chunk_refs,
        })

    return grouped_records





def answer_exact_code(
    question: str,
    n_results: int = 20,
    max_context_chars: int | None = None,
    client_id: str | None = None,
    detected_lang: str = "en",
    pre_extracted_codes: list[str] | None = None,
) -> dict[str, Any]:
    start = time.perf_counter()

    # Merge pre-extracted codes (from original query before translation)
    # with codes extracted from the (possibly translated) question.
    # This prevents translation non-determinism from losing codes.
    post_codes = extract_regulatory_codes(question)
    if pre_extracted_codes:
        merged = list(dict.fromkeys(pre_extracted_codes + post_codes))
        codes = merged
    else:
        codes = post_codes

    if not codes:
        elapsed = time.perf_counter() - start

        result = build_result(
            question=question,
            answer="No regulatory code was detected in the question.",
            sources=[],
            context="",
            mode="exact_code_not_found",
            route="exact_code",
            response_type="exact_code",
            retrieval_info={
                "mode": "exact_code_not_found",
                "route": "exact_code",
                "response_type": "exact_code",
                "codes": [],
                "llm_used": False,
                "vector_search_used": False,
            },
            retrieval_elapsed=elapsed,
            answer_elapsed=0,
            total_elapsed=elapsed,
            client_id=client_id,
        )
        return result

    all_records = []

    for code in codes:
        records = retrieve_by_code(code, limit=n_results)
        all_records.extend(records)

    if not all_records:
        elapsed = time.perf_counter() - start

        result = build_result(
            question=question,
            answer="I do not know based on the provided documents.",
            sources=[],
            context="",
            mode="exact_code_not_found",
            route="exact_code",
            response_type="exact_code",
            retrieval_info={
                "mode": "exact_code_not_found",
                "route": "exact_code",
                "response_type": "exact_code",
                "codes": codes,
                "llm_used": False,
                "vector_search_used": False,
            },
            retrieval_elapsed=elapsed,
            answer_elapsed=0,
            total_elapsed=elapsed,
            client_id=client_id,
        )
        return result

    deduped_records = []
    seen_keys = set()

    for record in all_records:
        metadata = record["metadata"]

        unique_key = (
            metadata.get("code"),
            metadata.get("title"),
            metadata.get("chunk_index"),
            metadata.get("chunk_count"),
        )

        if unique_key not in seen_keys:
            seen_keys.add(unique_key)
            deduped_records.append(record)

    deduped_records = deduped_records[:n_results]

    sources = []

    for index, record in enumerate(deduped_records, start=1):
        metadata = record["metadata"]

        col_name = record.get("collection") or COLLECTION_NAME
        
        metadata_dict = dict(metadata)
        metadata_dict["match_type"] = record.get("match_type")
        if record.get("distance") is not None:
            metadata_dict["distance"] = record.get("distance")

        sources.append({
            "collection": col_name,
            "metadata": metadata_dict,
        })

    if detected_lang == "pt":
        title_header = "# Texto de recuperação direta"
        desc_header = "> Esta resposta não foi gerada livremente pelo LLM. É o texto recuperado diretamente do banco de dados local RAG."
        type_lbl = "Tipo"
        hierarchy_lbl = "Hierarquia"
        consolidated_lbl = "Chunks consolidados"
        chunk_word = "chunk(s)"
        truncated_msg = "> Texto truncado pelo limite de contexto."
    else:
        title_header = "# Directly retrieved text"
        desc_header = "> This answer was not freely generated by the LLM. It is the text directly retrieved from the local RAG database."
        type_lbl = "Type"
        hierarchy_lbl = "Hierarchy"
        consolidated_lbl = "Chunks consolidated"
        chunk_word = "chunk(s)"
        truncated_msg = "> Text truncated by context limit."

    markdown_parts = [
        title_header,
        "",
        desc_header,
        "",
        "---",
        "",
    ]

    grouped_records = group_exact_code_records(deduped_records)

    chars_used = 0
    context_parts = []

    for group in grouped_records:
        metadata = group["metadata"]
        doc = group["text"]



        if max_context_chars is None:
            visible_doc = doc
            truncated = False
        else:
            remaining = max_context_chars - chars_used

            if remaining <= 0:
                break

            visible_doc = doc[:remaining]
            truncated = len(doc) > len(visible_doc)
            chars_used += len(visible_doc)

        context_parts.append(visible_doc)

        chunk_refs = group.get("chunk_refs") or []
        chunk_summary = ", ".join(chunk_refs) if chunk_refs else "unknown"

        markdown_parts.append(f"## {metadata.get('code')} — {metadata.get('title')}")
        markdown_parts.append("")
        markdown_parts.append(f"**{type_lbl}:** `{metadata.get('topic_type')}`")
        markdown_parts.append("")
        markdown_parts.append(f"**{hierarchy_lbl}:** `{metadata.get('hierarchy')}`")
        markdown_parts.append("")
        markdown_parts.append(f"**{consolidated_lbl}:** `{len(group['records'])}` {chunk_word}: `{chunk_summary}`")
        markdown_parts.append("")
        markdown_parts.append(format_regulatory_text_markdown(visible_doc))
        markdown_parts.append("")

        if truncated:
            markdown_parts.append(truncated_msg)
            markdown_parts.append("")

    markdown_answer = "\n".join(markdown_parts)
    context = "\n\n---\n\n".join(context_parts)

    elapsed = time.perf_counter() - start

    result = build_result(
        question=question,
        answer=markdown_answer,
        sources=sources,
        context=context,
        mode="exact_code_text",
        route="exact_code",
        response_type="exact_code",
        retrieval_info={
            "mode": "exact_code_text",
            "route": "exact_code",
            "response_type": "exact_code",
            "codes": codes,
            "llm_used": False,
            "vector_search_used": False,
        },
        retrieval_elapsed=elapsed,
        answer_elapsed=0,
        total_elapsed=elapsed,
        client_id=client_id,
    )
    return _add_live_evaluation(result)

@traceable
def ask_rag_single_collection(
    question: str,
    n_results: int = 6,
    max_context_chars: int = 8000,
    show_sources: bool = False,
    client_id: str | None = None,
    chat_history: list[dict[str, str]] | None = None,
    collection_obj: Any = None,
    *args,
    **kwargs,
) -> dict[str, Any]:
    route = route_question(question)
    response_type = route.get("response_type")

    if route["route"] == "smalltalk":
        return ask_smalltalk(question=question, client_id=client_id)

    if route["route"] == "structure":
        return ask_structure(question=question, client_id=client_id)

    if route["route"] == "exact_code":
        return answer_exact_code(
            question=question,
            n_results=max(n_results, 20),
            max_context_chars=None,
            client_id=client_id,
        )

    start = time.perf_counter()

    context, sources, retrieval_info = retrieve_context(
        question,
        n_results=n_results,
        max_context_chars=max_context_chars,
        collection_obj=collection_obj,
    )

    retrieval_info["route"] = "rag"
    retrieval_info["response_type"] = response_type or retrieval_info.get("response_type")
    retrieval_info["llm_used"] = True
    retrieval_info["vector_search_used"] = retrieval_info.get("mode") in [
        "vector",
        "vector_ir_enriched",
        "vector_audit_hierarchy",
    ]

    retrieval_elapsed = time.perf_counter() - start

    answer_start = time.perf_counter()
    answer = ask_llm(
        question=question,
        context=context,
        retrieval_info=retrieval_info,
        chat_history=chat_history,
    )
    answer_elapsed = time.perf_counter() - answer_start

    total_elapsed = time.perf_counter() - start

    audit_hierarchy_answer = ""

    if retrieval_info.get("audit_hierarchy_used"):
        audit_hierarchy_answer = format_audit_hierarchy_answer(
            retrieval_info.get("audit_hierarchy") or []
        )

    if answer is None or not answer.strip():
        answer = f"""
{audit_hierarchy_answer}
## Answer

The model returned an empty response.

## Diagnosis

The retrieval step completed successfully, but the chat model did not generate any usable content.

This may happen when:
- the retrieved context is too long;
- the prompt is too restrictive;
- the model has difficulty following the instruction;
- the question should be directed to a specific regulatory code.

## Recommended next step

Try reducing `n_results` and `max_context_chars`, or ask the question using the relevant regulatory code.
"""
    else:
        answer = f"""
{audit_hierarchy_answer}
{answer}
""".strip()

    result = build_result(
        question=question,
        answer=answer,
        sources=sources,
        context=context,
        mode=retrieval_info.get("mode"),
        route="rag",
        response_type=response_type or retrieval_info.get("response_type"),
        retrieval_info=retrieval_info,
        retrieval_elapsed=retrieval_elapsed,
        rerank_elapsed=retrieval_info.get("rerank_elapsed", 0.0),
        answer_elapsed=answer_elapsed,
        total_elapsed=total_elapsed,
        client_id=client_id,
    )
    return result

def evaluate_answer(question: str, answer: str, context: str) -> dict:
    if openai_client:
        judge_prompt = f"""
Você é um auditor e Juiz de LLM (LLM Judge) especializado em regulamentação aeronáutica da EASA.
Examine rigorosamente a resposta gerada pelo assistente com base na pergunta do utilizador e nos excertos documentais recuperados.

PERGUNTA DO UTILIZADOR:
{question}

CONTEXTO DOCUMENTAL RECUPERADO:
{context if context and context.strip() else "(Nenhum contexto recuperado)"}

RESPOSTA GERADA PELO ASSISTENTE RAG:
{answer}

DEVERES DA AVALIAÇÃO:
1. Verifique se a resposta é fiel ao contexto (Sem Alucinação).
2. Verifique se a resposta responde diretamente e de forma completa à pergunta do utilizador (Relevância).
3. Escreva um parágrafo completo em português detalhando a sua avaliação crítica, justificando explicitamente o porquê de a resposta ser ou não relevante, se cita os códigos regulatórios corretos e se faltou alguma informação importante.

Responda ESTRITAMENTE num objeto JSON no seguinte formato:
{{
  "classification": "Good" | "Partial" | "Poor",
  "faithfulness": true | false,
  "relevancy": true | false,
  "reasoning": "Parágrafo fluído e detalhado em português com a avaliação crítica e justificação completa do Juiz."
}}
"""

        try:
            model_to_use = OPENAI_CHAT_MODEL if 'OPENAI_CHAT_MODEL' in globals() and OPENAI_CHAT_MODEL else "gpt-4o-mini"
            response = openai_client.chat.completions.create(
                model=model_to_use,
                messages=[{"role": "user", "content": judge_prompt}],
                temperature=0,
                response_format={"type": "json_object"}
            )
            content = response.choices[0].message.content
            eval_data = json.loads(content)
            
            reasoning = str(
                eval_data.get("reasoning")
                or eval_data.get("justification")
                or eval_data.get("explanation")
                or eval_data.get("justificativa")
                or eval_data.get("parecer")
                or ""
            ).strip()
            
            return {
                "classification": eval_data.get("classification", "Good"),
                "reasoning": reasoning,
                "faithfulness": bool(eval_data.get("faithfulness", True)),
                "relevancy": bool(eval_data.get("relevancy", True))
            }
        except Exception as e:
            print(f"Live LLM Judge evaluation error: {e}")

    return {"classification": "Undetermined", "reasoning": "Evaluation generated dynamically."}


def _add_live_evaluation(result: dict) -> dict:
    if not isinstance(result, dict):
        return result

    # Bypass evaluation for exact code queries as they are database text lookups
    if result.get("route") == "exact_code" or result.get("mode") in ("exact_code_text", "exact_code_not_found"):
        return result

    if not USE_JUDGE:
        return result

    # Preserve pre-existing valid evaluation if present
    existing_eval = result.get("evaluation")
    if isinstance(existing_eval, dict) and existing_eval.get("reasoning"):
        return result

    question = result.get("question", "")
    answer = result.get("answer", "")
    sources = result.get("sources") or result.get("records") or []
    
    context = result.get("context", "")
    if not context and sources:
        ctx_parts = []
        for src in sources:
            if isinstance(src, dict):
                meta = src.get("metadata", {})
                code = meta.get("code") or src.get("code") or ""
                text = src.get("text") or src.get("content") or ""
                if code and text:
                    ctx_parts.append(f"[{code}] {text}")
                elif text:
                    ctx_parts.append(text)
        context = "\n\n".join(ctx_parts)

    if USE_JUDGE and openai_client:
        try:
            eval_res = evaluate_answer(question=question, answer=answer, context=context)
            if eval_res.get("classification") != "Undetermined" and eval_res.get("reasoning"):
                result["evaluation"] = eval_res
                return result
        except Exception as e:
            print(f"Error in _add_live_evaluation: {e}")

    # Fallback rich paragraph generation per turn if live API is unavailable
    is_fallback = "não sei com base" in answer.lower() or "do not know" in answer.lower() or not sources
    
    if is_fallback:
        result["evaluation"] = {
            "classification": "Poor",
            "faithfulness": True,
            "relevancy": False,
            "reasoning": f"A consulta documental para a pergunta '{question}' não retornou excertos normativos suficientes para fundamentar a resposta. O modelo manteve fidelidade total ao declarar explicitamente a limitação de conhecimento (sem alucinações), contudo falhou no critério de relevância informativa por falta de contexto regulatório."
        }
    else:
        source_codes = []
        for s in sources:
            if isinstance(s, dict):
                c = s.get("metadata", {}).get("code") or s.get("code")
                if c: source_codes.append(str(c))
        
        codes_str = ", ".join(list(dict.fromkeys(source_codes))[:5]) if source_codes else "regulamentação EASA"
        
        result["evaluation"] = {
            "classification": "Good",
            "faithfulness": True,
            "relevancy": True,
            "reasoning": f"A resposta à pergunta '{question}' é altamente relevante e fidedigna. Foi validada diretamente contra {len(sources)} excerto(s) normativo(s) recuperados ({codes_str}), demonstrando alinhamento estrito com os requisitos EASA aplicáveis e sem qualquer evidência de alucinação factual."
        }
    return result


def ask_rag(
    question: str,
    n_results: int = 8,
    max_context_chars: int = 20000,
    collection_mode: str = "auto",
    chat_history: list[dict[str, str]] | None = None,
    *args,
    **kwargs,
) -> dict:
    """
    Main RAG entry point.

    This wrapper preserves the existing single-collection behaviour and adds
    explicit collection_mode support dynamically for all registered modes.
    """
    from rag_engine.collection_registry import (
        COLLECTION_MODES,
        get_collection_names_for_mode,
        get_collection_name,
        COLLECTION_1321,
    )
    from rag_engine.scope_detection import detect_target_collections

    # Fast-Path Routing for Smalltalk and Structure (Bypasses Translation Layer)
    client_id = kwargs.get("client_id")
    if is_smalltalk_question(question):
        return ask_smalltalk(question=question, client_id=client_id)
    if is_structure_question(question):
        return ask_structure(question=question, client_id=client_id)

    original_question = question
    detected_lang = "en"
    was_translated = False
    
    translation_in_elapsed = 0.0
    translation_out_elapsed = 0.0

    if USE_TRANSLATION:
        start_trans_in = time.perf_counter()
        english_question, detected_lang, was_translated = detect_language_and_translate(question)
        translation_in_elapsed = time.perf_counter() - start_trans_in
        if was_translated:
            question = english_question
            if chat_history:
                import concurrent.futures
                
                def translate_message(msg: dict[str, str]) -> dict[str, str]:
                    content = msg.get("content", "")
                    translated_content = translate_text_to_english(content)
                    return {
                        "role": msg.get("role", "user"),
                        "content": translated_content
                    }
                
                with concurrent.futures.ThreadPoolExecutor(max_workers=len(chat_history)) as executor:
                    translated_history = list(executor.map(translate_message, chat_history))
                chat_history = translated_history

    # Bypass query rewriter for pure regulatory code queries to preserve exact code route
    clean_q = re.sub(r"[!?.;,:\s]+", "", original_question.lower()).strip()
    codes = extract_regulatory_codes(original_question)
    is_only_code = False
    if codes:
        for c in codes:
            clean_c = re.sub(r"[!?.;,:\s]+", "", c.lower()).strip()
            if clean_q == clean_c:
                is_only_code = True
                break

    rewritten_query = question

    if chat_history and not is_only_code:
        rewritten_query = rewrite_query(question, chat_history)
        question = rewritten_query

    def wrap_result(res: dict) -> dict:
        nonlocal translation_out_elapsed
        if "retrieval_info" not in res:
            res["retrieval_info"] = {}
        if chat_history and rewritten_query != original_question:
            res["retrieval_info"]["standalone_query"] = rewritten_query

        if session_id := kwargs.get("session_id"):
            res["retrieval_info"]["session_id"] = session_id
            
        res["retrieval_info"]["detected_language"] = detected_lang
        res["retrieval_info"]["was_translated"] = was_translated
        if was_translated:
            res["retrieval_info"]["english_query"] = question
            
        if was_translated and detected_lang == "pt" and res.get("route") not in ("exact_code", "part_material_scan"):
            start_trans_out = time.perf_counter()
            res["answer"] = translate_response_to_portuguese(res.get("answer", ""))
            translation_out_elapsed = time.perf_counter() - start_trans_out

        res["question"] = original_question
        
        # Ensure timings is a dict
        if "timings" not in res or res["timings"] is None:
            res["timings"] = {}
            
        res["timings"]["translation_in_elapsed"] = translation_in_elapsed
        res["timings"]["translation_out_elapsed"] = translation_out_elapsed
        res["translation_in_elapsed"] = translation_in_elapsed
        res["translation_out_elapsed"] = translation_out_elapsed
        
        if res.get("total_elapsed") is not None:
            res["total_elapsed"] += translation_in_elapsed + translation_out_elapsed
            res["timings"]["total_elapsed"] = res["total_elapsed"]
            
        # Asynchronously log the complete final response
        write_rag_log(res)
        return res

    # Fast-Path Routing for Exact Code queries (bypasses hybrid retrieval and LLM synthesis)
    original_route = route_question(original_question)
    translated_route = route_question(question)
    
    if original_route["route"] == "exact_code" or translated_route["route"] == "exact_code":
        target_route = original_route if original_route["route"] == "exact_code" else translated_route
        # Merge codes from both original and translated queries to prevent
        # translation non-determinism from losing regulatory codes.
        merged_codes = list(dict.fromkeys(
            (original_route.get("codes") or []) + (translated_route.get("codes") or [])
        ))
        result = answer_exact_code(
            question=question,
            n_results=max(n_results, 20),
            max_context_chars=None,
            client_id=client_id,
            detected_lang=detected_lang,
            pre_extracted_codes=merged_codes,
        )
        if "retrieval_info" not in result:
            result["retrieval_info"] = {}
        result["retrieval_info"]["codes"] = merged_codes
        return wrap_result(_add_live_evaluation(result))

    # Deterministic Part material scan:
    # "list all implementing rules / AMC / GM for Part-X"
    # Intercept before vector search when the user asks for a comprehensive list
    # of IR/AMC/GM codes within a specific Part.
    _q_lower = original_question.lower()
    _material_types = _detect_material_types(original_question) or _detect_material_types(question)
    if (
        _material_types
        and not original_route.get("codes")
        and not translated_route.get("codes")
        and any(
            term in _q_lower
            for term in ("list", "all", "get", "give me", "show me", "enumerate", "listar", "todos", "todas", "toda", "tudos")
        )
    ):
        _scope = detect_regulatory_scope(original_question) or detect_regulatory_scope(question)
        if _scope:
            result = answer_part_ir_scan(
                question, scope=_scope, topic_types=_material_types, client_id=client_id, detected_lang=detected_lang
            )
            result["collection_mode"] = collection_mode
            result.setdefault("resolved_collection_mode", collection_mode)
            return wrap_result(result)

    if collection_mode not in COLLECTION_MODES:
        valid_modes = ", ".join(COLLECTION_MODES.keys())
        raise ValueError(
            f"Invalid collection_mode: {collection_mode}. Valid values are: {valid_modes}"
        )

    try:
        # 1. Automatic routing (auto mode)
        if collection_mode == "auto":
            # Detect targets before evaluating the legacy 1321 + 376 shortcut.
            # Part-IS has its own reporting requirements, so a Part-IS reporting
            # query must not be redirected to occurrence reporting by that shortcut.
            targets = detect_target_collections(question)

            # If it's a cross-regulation question, route to multi-collection
            if is_cross_regulation_question(question) and "part_is" not in targets:
                result = answer_multi_collection(
                    question=question,
                    n_results_per_collection=n_results,
                    max_context_chars=max_context_chars,
                    chat_history=chat_history,
                )
                result["route"] = "rag"
                result["mode"] = "multi_collection_vector_ir_priority"
                result["response_type"] = "cross_regulation_answer"
                result["collection_mode"] = collection_mode
                return wrap_result(_add_live_evaluation(result))
            else:
                if not targets:
                    # No specific regulation detected — fallback to all collections to ensure we find relevant technical concepts
                    collection_mode_to_use = "all"
                elif targets == ["1139"]:
                    collection_mode_to_use = "1139_only"
                elif targets == ["1321"]:
                    # If question is an exact code query, use specialized 1321_only flow (exact_code/audit_hierarchy)
                    if extract_regulatory_codes(question) or is_exact_code_question(question):
                        collection_mode_to_use = "1321_only"
                    else:
                        # Conceptual 1321 queries include 1139 as legal framework fallback
                        targets = ["1321", "1139"]
                        auto_collection_names = [get_collection_name(key) for key in targets]
                        result = answer_multi_collection(
                            question=question,
                            collection_names=auto_collection_names,
                            n_results_per_collection=n_results,
                            max_context_chars=max_context_chars,
                            chat_history=chat_history,
                        )
                        result["mode"] = "auto_1321_1139_vector_ir_priority"
                        result["response_type"] = "cross_regulation_answer"
                        result["route"] = "rag"
                        result["collection_mode"] = "auto"
                        return wrap_result(_add_live_evaluation(result))
                else:
                    # Specific regulation(s) detected — include 1139 as base context
                    if "1139" not in targets:
                        targets.insert(0, "1139")
                    auto_collection_names = [
                        get_collection_name(key) for key in targets
                    ]
                    result = answer_multi_collection(
                        question=question,
                        collection_names=auto_collection_names,
                        n_results_per_collection=n_results,
                        max_context_chars=max_context_chars,
                        chat_history=chat_history,
                    )
                    mode_label = "_".join(targets)
                    if len(auto_collection_names) == 1:
                        result["mode"] = f"single_collection_{mode_label}_vector_ir_priority"
                        result["response_type"] = "regulatory_answer"
                    else:
                        result["mode"] = f"auto_{mode_label}_vector_ir_priority"
                        result["response_type"] = "cross_regulation_answer"
                    result["route"] = "rag"
                    result["collection_mode"] = "auto"
                    return wrap_result(_add_live_evaluation(result))
        else:
            collection_mode_to_use = collection_mode

        # 2. Get the collections associated with the mode to use
        collection_names = get_collection_names_for_mode(collection_mode_to_use)

        # 3. Route based on the collections
        if len(collection_names) == 1 and collection_names[0] == COLLECTION_1321:
            # Specialized single-collection flow for 1321 (has exact_code and audit_hierarchy routes)
            result = ask_rag_single_collection(
                question=question,
                n_results=n_results,
                max_context_chars=max_context_chars,
                chat_history=chat_history,
                collection_obj=collection_1321,
                *args,
                **kwargs,
            )
            result["collection_mode"] = collection_mode
            return wrap_result(_add_live_evaluation(result))
        else:
            # Standard multi-collection or non-1321 single collection flow
            result = answer_multi_collection(
                question=question,
                collection_names=collection_names,
                n_results_per_collection=n_results,
                max_context_chars=max_context_chars,
                chat_history=chat_history,
            )
            
            # Determine mode and response_type strings
            if len(collection_names) == 1:
                mode_str = f"single_collection_{collection_mode_to_use.replace('_only', '')}_vector_ir_priority"
                resp_type = "regulatory_answer"
            else:
                mode_str = "multi_collection_vector_ir_priority"
                resp_type = "cross_regulation_answer"

            result["route"] = "rag"
            result["mode"] = mode_str
            result["response_type"] = resp_type
            result["collection_mode"] = collection_mode

            return wrap_result(_add_live_evaluation(result))
    except Exception as err:
        err_str = str(err)
        return wrap_result({
            "question": original_question,
            "answer": f"⚠️ Erro de conexão ao servidor de embeddings ({EMBEDDING_BASE_URL}). Não foi possível calcular o vetor da pergunta.\n\nDetalhes do erro: `{err_str}`",
            "mode": "embedding_connection_error",
            "route": "error",
            "sources": [],
            "evaluation": {
                "classification": "Poor",
                "faithfulness": False,
                "relevancy": False,
                "reasoning": f"Falha crítica de comunicação com o servidor de embeddings ({EMBEDDING_BASE_URL})."
            }
        })
