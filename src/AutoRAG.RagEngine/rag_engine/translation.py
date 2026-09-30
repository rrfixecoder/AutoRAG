from __future__ import annotations

import json
import os
import re
from typing import Any
import requests

from openai import OpenAI
import httpx

from rag_engine.config import (
    ACTIVE_PROVIDER,
    CHAT_MODEL,
    OLLAMA_BASE_URL,
    OLLAMA_CHAT_MODEL,
    OPENAI_API_KEY,
    OPENAI_CHAT_MODEL,
    USE_OLLAMA,
)
from rag_engine.scope_detection import extract_regulatory_codes

try:
    from langsmith.wrappers import wrap_openai
except ImportError:
    def wrap_openai(client):
        return client

openai_client = None
if not USE_OLLAMA and OPENAI_API_KEY:
    try:
        _raw_client = OpenAI(api_key=OPENAI_API_KEY)
    except TypeError:
        _raw_client = OpenAI(api_key=OPENAI_API_KEY, http_client=httpx.Client())
    openai_client = wrap_openai(_raw_client)


def call_chat_model_translation(system_prompt: str, user_prompt: str) -> str:
    """
    Directly queries the active chat LLM provider with system and user prompts.
    Isolated from core.py to prevent circular import issues.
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
                "options": {"temperature": 0, "num_predict": 1200},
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
            max_tokens=1200,
        )
        return response.choices[0].message.content or ""


def detect_language_and_translate(question: str) -> tuple[str, str, bool]:
    """
    Detects if the query language is Portuguese or another non-English language.
    If it is, translates it to English.
    Returns: (translated_text, detected_language_code, was_translated)
    """
    # Bypass translation LLM call for queries consisting solely of a regulatory code
    clean_q = re.sub(r"[!?.;,:\s]+", "", question.lower()).strip()
    codes = extract_regulatory_codes(question)
    if codes:
        is_only_code = False
        for c in codes:
            clean_c = re.sub(r"[!?.;,:\s]+", "", c.lower()).strip()
            if clean_q == clean_c:
                is_only_code = True
                break
        if is_only_code:
            return question, "en", False
    system_prompt = (
        "You are a language detection and translation assistant.\n"
        "Analyze the user query. If the query is in Portuguese or any language other than English, "
        "translate it to English. If it is already in English, return it exactly as-is.\n\n"
        "Respond ONLY with a JSON object in this format:\n"
        "{\n"
        "  \"detected_language\": \"pt\" | \"en\" | \"other\",\n"
        "  \"translated_text\": \"the translated text in English or the original if it was already English\"\n"
        "}\n"
        "Do not include any extra text, markdown code blocks, or explanations."
    )

    user_prompt = f"Query: {question}"

    try:
        content = call_chat_model_translation(system_prompt, user_prompt)
        content = content.strip()
        
        # Strip markdown json code block wraps if present
        if content.startswith("```"):
            content = re.sub(r"^```(?:json)?\n", "", content)
            content = re.sub(r"\n```$", "", content)
            content = content.strip()

        data = json.loads(content)
        detected_lang = data.get("detected_language", "en").lower().strip()
        translated_text = data.get("translated_text", question).strip()

        was_translated = detected_lang != "en" and translated_text != question
        return translated_text, detected_lang, was_translated

    except Exception as e:
        print(f"Error in detect_language_and_translate: {e}")
        # Fallback to English but assume no translation happened
        return question, "en", False


def translate_text_to_english(text: str) -> str:
    """
    Translates arbitrary text (such as single chat history messages) to English.
    """
    system_prompt = (
        "You are a translator. Translate the following text to English.\n"
        "Keep all placeholders, codes, and names exactly as they are.\n"
        "Output ONLY the translated text. No introduction, notes, or explanations."
    )
    user_prompt = f"Text to translate:\n{text}"
    try:
        return call_chat_model_translation(system_prompt, user_prompt).strip()
    except Exception as e:
        print(f"Error translating history message: {e}")
        return text


def get_all_terms_to_protect(text: str) -> list[str]:
    """
    Identifies regulatory codes and specific terms to protect from translation.
    """
    # 1. Base regulatory codes (e.g. CAMO.A.160, 145.A.50(a))
    codes = extract_regulatory_codes(text)

    # 2. Part names (e.g. Part-145, Part 145, Part-CAMO)
    part_matches = re.findall(r"\bPart[- ](?:145|CAMO|M|ML|CC|MED|FCL|CAT|ORO|DTO|147|66|CAO|T)\b", text, flags=re.IGNORECASE)

    # 3. Specific Regulation formats (e.g. Regulation (EU) No 1321/2014 or 1321/2014)
    regulation_matches = re.findall(r"\b(?:Regulation\s+)?\(?[a-zA-Z\d\s/)]*\d{3,4}/\d{4}\b", text, flags=re.IGNORECASE)

    # Combined terms
    all_terms = set(codes + part_matches + regulation_matches)

    # Filter out empty or very short terms
    all_terms = {t for t in all_terms if len(t.strip()) > 2}

    # Return sorted by length descending so that longer replacements happen first
    return sorted(list(all_terms), key=len, reverse=True)


def protect_terms(text: str, terms: list[str]) -> tuple[str, dict[str, str]]:
    """
    Replaces terms with placeholders in the format __REG_CODE_PLACEHOLDER_N__.
    """
    placeholders = {}
    protected_text = text

    for idx, term in enumerate(terms):
        placeholder = f"__REG_CODE_PLACEHOLDER_{idx}__"
        placeholders[placeholder] = term

        # Replace occurrences. We escape the term because it might contain regex characters like dots or parentheses
        escaped_term = re.escape(term)
        protected_text = re.sub(escaped_term, placeholder, protected_text)

    return protected_text, placeholders


def restore_terms(text: str, placeholders: dict[str, str]) -> str:
    """
    Restores original terms from placeholders, accommodating potential spacing changes from the LLM.
    """
    pattern = r"__\s*REG_CODE_PLACEHOLDER_(\d+)\s*__"

    def replace_match(match: re.Match) -> str:
        idx_str = match.group(1)
        placeholder_key = f"__REG_CODE_PLACEHOLDER_{idx_str}__"
        return placeholders.get(placeholder_key, match.group(0))

    return re.sub(pattern, replace_match, text)


def translate_response_to_portuguese(text: str) -> str:
    """
    Translates the final English response to Portuguese while keeping EASA codes protected.
    """
    # 1. Get terms to protect
    terms = get_all_terms_to_protect(text)

    # 2. Protect them
    protected_text, placeholders = protect_terms(text, terms)

    # 3. Translate using the LLM
    system_prompt = (
        "You are an expert technical translator specializing in EASA aviation regulations.\n"
        "Translate the following text from English to Portuguese.\n\n"
        "Critical instructions:\n"
        "1. Keep all Markdown formatting, structure, lists, code blocks, and headers.\n"
        "2. Keep all numbers, percentages, and dates exactly as they are.\n"
        "3. CRITICAL: Do NOT translate, modify, or add/remove spaces to placeholders "
        "in the format '__REG_CODE_PLACEHOLDER_N__' (where N is a number). Leave them exactly as they are in the text.\n"
        "4. Translate headings to their Portuguese equivalents:\n"
        "   - '## Relevant code(s)' -> '## Código(s) relevante(s)'\n"
        "   - '## Answer based on the context' -> '## Resposta baseada no contexto'\n"
        "   - '## Limitations' -> '## Limitações'\n"
        "   - '## Directly retrieved text' -> '## Texto de recuperação direta'\n"
        "   - '## Applicable IR hierarchy for audit' -> '## Hierarquia de IR aplicável para auditoria'\n"
        "   - '## Sources used' -> '## Fontes utilizadas'\n"
        "5. Output ONLY the translated text. Do not include any introduction, notes, or explanations."
    )

    user_prompt = f"Text to translate:\n{protected_text}"

    try:
        translated = call_chat_model_translation(system_prompt, user_prompt)
        translated = translated.strip()
        return restore_terms(translated, placeholders)
    except Exception as e:
        print(f"Error during response translation: {e}")
        # Return original text on failure
        return text
