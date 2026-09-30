"""
Multi-collection retrieval for EASA RAG.

Promotes the logic validated in notebook:
    notebooks/04.4_perguntar_multi_collection_1321_376.ipynb

Current supported collections:
    - easa_1321_continuing_airworthiness
    - easa_376_2014_occurrence_reporting

Main public function:
    answer_multi_collection(question: str, ...)
"""

from __future__ import annotations

import os
import logging
from typing import Any

logger = logging.getLogger(__name__)

import chromadb
import requests

from rag_engine.collection_registry import (
    COLLECTION_1321,
    COLLECTION_376,
    get_collection_names_for_mode,
)

DEFAULT_COLLECTION_MODE = "1321_376"
DEFAULT_MULTI_COLLECTIONS = get_collection_names_for_mode(DEFAULT_COLLECTION_MODE)

from rag_engine.config import (
    ACTIVE_PROVIDER,
    CHAT_MODEL,
    DB_PATH,
    EMBED_MODEL,
    OLLAMA_BASE_URL,
    EMBEDDING_BASE_URL,
    RERANK_PROVIDER,
    RERANK_TOP_K,
    RERANK_CANDIDATES,
    USE_RERANKER,
)
from rag_engine.reranker import rerank_records
from rag_engine.utils import requests_post_with_retry
from rag_engine.scope_detection import (
    normalize_regulatory_code,
    extract_regulatory_codes,
    detect_regulatory_scope,
    apply_scope_filter,
    annotate_scope_metadata,
)
from rag_engine.acronyms import expand_query






def get_chroma_client() -> chromadb.PersistentClient:
    return chromadb.PersistentClient(path=str(DB_PATH))


def get_collections(collection_names: list[str] | None = None) -> dict[str, Any]:
    client = get_chroma_client()
    collection_names = collection_names or DEFAULT_MULTI_COLLECTIONS

    available = [item.name for item in client.list_collections()]
    missing = [name for name in collection_names if name not in available]

    if missing:
        raise ValueError(f"Missing Chroma collections: {missing}. Available collections: {available}")

    return {
        name: client.get_collection(name)
        for name in collection_names
    }


def embed_texts_ollama(texts: list[str]) -> list[list[float]]:
    response = requests_post_with_retry(
        f"{EMBEDDING_BASE_URL}/api/embed",
        json={
            "model": EMBED_MODEL,
            "input": texts,
        },
        timeout=180,
    )

    payload = response.json()

    if "embeddings" in payload:
        return payload["embeddings"]

    if "embedding" in payload:
        return [payload["embedding"]]

    raise ValueError(f"Unexpected Ollama embedding response keys: {payload.keys()}")


def call_chat_model_multi(
    system_prompt: str,
    user_prompt: str,
    chat_history: list[dict[str, str]] | None = None,
) -> str:
    if ACTIVE_PROVIDER == "ollama":
        messages = [{"role": "system", "content": system_prompt}]
        if chat_history:
            for msg in chat_history:
                messages.append({"role": msg.get("role"), "content": msg.get("content")})
        messages.append({"role": "user", "content": user_prompt})

        response = requests.post(
            f"{OLLAMA_BASE_URL}/api/chat",
            json={
                "model": CHAT_MODEL,
                "messages": messages,
                "stream": False,
            },
            timeout=300,
        )
        response.raise_for_status()

        payload = response.json()

        return payload["message"]["content"]

    if ACTIVE_PROVIDER == "openai":
        from openai import OpenAI
        import httpx
        try:
            client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        except TypeError:
            client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"), http_client=httpx.Client())

        messages = [{"role": "system", "content": system_prompt}]
        if chat_history:
            for msg in chat_history:
                messages.append({"role": msg.get("role"), "content": msg.get("content")})
        messages.append({"role": "user", "content": user_prompt})

        response = client.chat.completions.create(
            model=CHAT_MODEL,
            messages=messages,
            temperature=0.1,
        )

        return response.choices[0].message.content or ""

    raise ValueError(f"Unsupported ACTIVE_PROVIDER: {ACTIVE_PROVIDER}")


def infer_priority_terms(collection_name: str, question: str) -> list[str]:
    q = question.lower()
    terms: list[str] = []

    if collection_name == COLLECTION_1321:
        if "just culture" in q or "protection" in q or "reporter" in q:
            pass
        elif "occurrence" in q or "reporting" in q:
            terms.extend(
                [
                    "Occurrence reporting",
                    "145.A.60",
                    "CAMO.A.160",
                    "M.A.202",
                    "ML.A.202",
                ]
            )

        if "part-145" in q or "part 145" in q or "145" in q:
            terms.extend(
                [
                    "145.A.60",
                    "Occurrence reporting",
                ]
            )

        if "camo" in q:
            terms.extend(
                [
                    "CAMO.A.160",
                    "Occurrence reporting",
                ]
            )

    if collection_name == COLLECTION_376:
        if "occurrence" in q or "reporting" in q or "mandatory" in q:
            terms.extend(
                [
                    "Article 4",
                    "Article 4 - (376/2014)",
                    "Mandatory reporting",
                    "Article 5",
                    "Voluntary reporting",
                    "Article 6",
                    "Collection and storage of information",
                    "Article 7",
                    "Quality and content of occurrence reports",
                    "Article 13",
                    "Occurrence analysis and follow-up at national level",
                    "ANNEX I",
                    "COMMON MANDATORY DATA FIELDS",
                ]
            )

        if "just culture" in q or "protection" in q or "reporter" in q:
            terms.extend(
                [
                    "Article 15",
                    "Article 16",
                    "Confidentiality and appropriate use of information",
                    "Protection of the information source",
                    "just culture",
                ]
            )

    return list(dict.fromkeys(terms))


def important_sort_order(text: str) -> int:
    text = text.lower()

    order = [
        "145.a.60",
        "camo.a.160",
        "m.a.202",
        "ml.a.202",
        "article 4",
        "article 5",
        "article 6",
        "article 7",
        "article 13",
        "annex i",
        "article 15",
        "article 16",
    ]

    for index, term in enumerate(order):
        if term in text:
            return index

    return 100


def get_priority_records(
    collection_name: str,
    question: str,
    collections: dict[str, Any],
    limit: int = 8,
    candidates: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    priority_terms = infer_priority_terms(collection_name, question)

    if not priority_terms:
        return []

    # If candidates are not provided, we fall back to a quick vector lookup to get them
    if candidates is None:
        collection = collections[collection_name]
        try:
            # Query the database for top 150 candidates by vector similarity to match priority terms
            candidates = vector_retrieve_collection(
                collection_name=collection_name,
                question=question,
                collections=collections,
                n_results=150,
            )
        except Exception:
            return []

    collection = collections[collection_name]
    extended_candidates = list(candidates) if candidates else []
    for term in priority_terms:
        term_clean = term.strip()
        # Only query directly if the code/term is explicitly mentioned in the question
        if term_clean.lower() in question.lower():
            if any(c in term_clean for c in [".", "-", "/"]) or term_clean.lower().startswith("article"):
                try:
                    direct_res = collection.get(
                        where={"code": term_clean},
                        include=["documents", "metadatas"]
                    )
                    if direct_res and direct_res.get("ids"):
                        for idx, doc_id in enumerate(direct_res["ids"]):
                            meta = direct_res["metadatas"][idx]
                            doc = direct_res["documents"][idx]
                            cand = {
                                "id": doc_id,
                                "document": doc,
                                "metadata": meta,
                                "distance": 0.05,
                                "collection": collection_name,
                            }
                            if not any(
                                c.get("metadata", {}).get("unique_code") == meta.get("unique_code")
                                and c.get("metadata", {}).get("chunk_index") == meta.get("chunk_index")
                                for c in extended_candidates
                            ):
                                extended_candidates.append(cand)
                except Exception:
                    pass
    candidates = extended_candidates

    records: list[dict[str, Any]] = []
    code_counts = {}

    for r in candidates:
        document = r.get("document") or r.get("doc") or ""
        metadata = r.get("metadata") or {}
        code = metadata.get("code") or ""
        title = metadata.get("title") or ""
        hierarchy = metadata.get("hierarchy") or ""

        searchable = f"{code} {title} {hierarchy} {document}".lower()

        if any(term.lower() in searchable for term in priority_terms):
            code_key = code.strip().lower()
            if code_counts.get(code_key, 0) >= 8:
                continue
            code_counts[code_key] = code_counts.get(code_key, 0) + 1

            pri_rec = dict(r)
            pri_rec["rank"] = 0
            pri_rec["original_distance"] = r.get("distance", 999.0)
            pri_rec["distance"] = 0.0
            pri_rec["match"] = "deterministic_ir_priority"
            records.append(pri_rec)

    records = sorted(
        records,
        key=lambda record: record.get("original_distance", 999.0),
    )

    return records[:limit]


def vector_retrieve_collection(
    collection_name: str,
    question: str,
    collections: dict[str, Any],
    n_results: int = 8,
    query_embedding: list[float] | None = None,
) -> list[dict[str, Any]]:
    collection = collections[collection_name]
    embedding = query_embedding or embed_texts_ollama([question])[0]

    result = collection.query(
        query_embeddings=[embedding],
        n_results=n_results,
        include=["documents", "metadatas", "distances"],
    )

    records: list[dict[str, Any]] = []

    for index, metadata in enumerate(result["metadatas"][0]):
        records.append(
            {
                "rank": index + 1,
                "distance": result["distances"][0][index],
                "document": result["documents"][0][index],
                "metadata": metadata,
                "collection": collection_name,
                "code": metadata.get("code"),
                "type": metadata.get("type"),
                "title": metadata.get("title"),
                "hierarchy": metadata.get("hierarchy"),
                "chunk_index": metadata.get("chunk_index"),
                "chunk_count": metadata.get("chunk_count"),
                "match": "vector",
            }
        )

    return records


def keyword_retrieve_collection(
    collection_name: str,
    question: str,
    collections: dict[str, Any],
    n_results: int = 8,
    candidates: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """
    Retrieves candidate records from a specific collection by scanning document texts and metadata for query keywords.
    Gives extra weight to matches in the regulatory code and title.
    """
    import re
    words = re.findall(r'\b\w+\b', question.lower())
    stop_words = {
        "a", "o", "de", "que", "em", "um", "para", "com", "não", "uma", "os", "no", "se", "na", "por", "mais", "as", "dos", "como", "mas", "ao", "ele", "das", "à", "seus", "sua",
        "the", "and", "a", "of", "to", "is", "in", "it", "you", "that", "he", "was", "for", "on", "are", "as", "with", "his", "they", "i", "at", "be", "this", "have", "from", "or", "one", "had", "by", "word", "but", "not", "what", "all", "were", "we", "when", "your", "can", "said", "there", "use", "an", "each", "which", "she", "do", "how", "their", "if", "will", "up", "other", "about", "out", "many", "then", "them", "these", "so", "some", "her", "would", "make", "like", "him", "into", "time", "has", "look", "two", "more", "write", "go", "see", "number", "no", "way", "could", "people", "my", "than", "first", "water", "been", "call", "who", "oil", "its", "now", "find"
    }
    keywords = [w for w in words if w not in stop_words and len(w) > 2]
    if not keywords:
        keywords = [w for w in words if len(w) > 1]
    if not keywords:
        return []
        
    # If candidates are not provided, we fall back to a quick vector lookup to get them
    if candidates is None:
        try:
            candidates = vector_retrieve_collection(
                collection_name=collection_name,
                question=question,
                collections=collections,
                n_results=150,
            )
        except Exception:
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
        kw_rec["match"] = "keyword"
        kw_rec["score"] = score
        records.append(kw_rec)
        
    return records


def reciprocal_rank_fusion_multi(
    vector_results: list[dict[str, Any]],
    keyword_results: list[dict[str, Any]],
    k: int = 60,
) -> list[dict[str, Any]]:
    """
    Combines vector and keyword search results across collections using Reciprocal Rank Fusion (RRF).
    """
    def get_record_key(record: dict[str, Any]) -> tuple[Any, Any, Any, Any]:
        meta = record.get("metadata") or {}
        return (
            record.get("collection"),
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
                doc_map[key]["match"] = match_label
            else:
                doc_map[key]["match"] = "hybrid"
                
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


def deduplicate_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen = set()
    output: list[dict[str, Any]] = []

    for record in records:
        metadata = record.get("metadata") or {}

        key = (
            record.get("collection"),
            metadata.get("unique_code"),
            metadata.get("chunk_index"),
            metadata.get("code"),
            metadata.get("title"),
        )

        if key in seen:
            continue

        seen.add(key)
        output.append(record)

    return output


def sort_multi_records(records: list[dict[str, Any]], collection_names: list[str] | None = None) -> list[dict[str, Any]]:
    def sort_key(record: dict[str, Any]):
        col = record.get("collection")
        if collection_names and col in collection_names:
            collection_priority = collection_names.index(col)
        else:
            collection_priority = 0 if col == COLLECTION_1321 else 1
        match_priority = 0 if record.get("match") == "deterministic_ir_priority" else 1

        type_ = record.get("type") or ""
        type_priority = 0 if type_ == "IR" else 1 if type_ == "AMC" else 2

        important_priority = important_sort_order(
            f"{record.get('code') or ''} {record.get('title') or ''}"
        )

        distance = record.get("distance")
        distance_value = float(distance) if distance is not None else 9999.0

        return (
            collection_priority,
            match_priority,
            type_priority,
            important_priority,
            distance_value,
        )

    records = sorted(records, key=sort_key)

    for index, record in enumerate(records, start=1):
        record["rank"] = index

    return records


def retrieve_by_code_multi(
    collection_name: str,
    code: str,
    collections: dict[str, Any],
    limit: int = 10,
) -> list[dict[str, Any]]:
    collection = collections[collection_name]
    code = normalize_regulatory_code(code)

    records = []

    try:
        exact = collection.get(
            where={"code": code},
            include=["documents", "metadatas"],
        )
    except Exception:
        exact = collection.get(
            include=["documents", "metadatas"],
        )

    documents = exact.get("documents") or []
    metadatas = exact.get("metadatas") or []

    for index, metadata in enumerate(metadatas):
        records.append({
            "rank": index + 1,
            "distance": 0.0,
            "document": documents[index],
            "metadata": metadata,
            "collection": collection_name,
            "code": metadata.get("code"),
            "type": metadata.get("type"),
            "title": metadata.get("title"),
            "hierarchy": metadata.get("hierarchy"),
            "chunk_index": metadata.get("chunk_index"),
            "chunk_count": metadata.get("chunk_count"),
            "match": "exact_code",
        })

    if records:
        records = sorted(
            records,
            key=lambda record: int(record.get("chunk_index") or 0),
        )
        return records[:limit]

    return []


def enrich_multi_records_with_cross_references(
    records: list[dict[str, Any]],
    collections: dict[str, Any],
    limit_per_code: int = 2,
    max_cross_refs: int = 5,
) -> tuple[list[dict[str, Any]], list[str]]:
    if not records:
        return [], []

    existing_codes = set()
    for record in records:
        code = record.get("code")
        if code:
            existing_codes.add(normalize_regulatory_code(code))

    referenced_codes = []
    for record in records:
        doc_text = record.get("document", "")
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

    enriched_records = list(records)
    seen_keys = set()
    for r in enriched_records:
        metadata = r["metadata"]
        unique_key = (
            r.get("collection"),
            metadata.get("code"),
            metadata.get("title"),
            metadata.get("chunk_index"),
            metadata.get("chunk_count"),
        )
        seen_keys.add(unique_key)

    resolved_codes = []
    for ref_code in referenced_codes:
        ref_resolved = False
        for col_name in collections.keys():
            ref_records = retrieve_by_code_multi(col_name, ref_code, collections, limit=limit_per_code)
            if ref_records:
                ref_resolved = True
            for r in ref_records:
                metadata = r["metadata"]
                unique_key = (
                    r.get("collection"),
                    metadata.get("code"),
                    metadata.get("title"),
                    metadata.get("chunk_index"),
                    metadata.get("chunk_count"),
                )
                if unique_key not in seen_keys:
                    seen_keys.add(unique_key)
                    copied_r = dict(r)
                    copied_r["match"] = "cross_reference"
                    enriched_records.append(copied_r)
        if ref_resolved:
            resolved_codes.append(ref_code)

    return enriched_records, resolved_codes



def retrieve_multi_collection(
    question: str,
    collection_names: list[str] | None = None,
    n_results_per_collection: int = 8,
    priority_limit_per_collection: int = 8,
) -> dict[str, Any]:
    collection_names = collection_names or DEFAULT_MULTI_COLLECTIONS
    collections = get_collections(collection_names)

    is_rerank_active = USE_RERANKER and RERANK_PROVIDER.lower() not in ["none", ""]
    
    if is_rerank_active:
        query_n_results = max(RERANK_CANDIDATES, n_results_per_collection)
        query_priority_limit = max(RERANK_CANDIDATES, priority_limit_per_collection)
    else:
        query_n_results = n_results_per_collection
        query_priority_limit = priority_limit_per_collection

    priority_records: list[dict[str, Any]] = []
    all_vector_records: list[dict[str, Any]] = []
    all_keyword_records: list[dict[str, Any]] = []

    expanded_question = expand_query(question)
    # The embedding represents the query, not the collection. Compute it once
    # and reuse it across all selected collections to avoid one remote Ollama
    # request per collection.
    query_embedding = embed_texts_ollama([expanded_question])[0]

    for collection_name in collection_names:
        # Retrieve vector candidates once (e.g. 150-250 candidates) to run priority and keyword matching locally in memory
        candidate_depth = max(250, query_n_results * 8) if COLLECTION_376 in collection_name else max(150, query_n_results * 5)
        try:
            candidates = vector_retrieve_collection(
                collection_name=collection_name,
                question=expanded_question,
                collections=collections,
                n_results=candidate_depth,
                query_embedding=query_embedding,
            )
        except Exception as e:
            import traceback
            print(f"Error in vector_retrieve_collection for {collection_name}: {e}")
            traceback.print_exc()
            candidates = []

        priority_records.extend(
            get_priority_records(
                collection_name=collection_name,
                question=expanded_question,
                collections=collections,
                limit=query_priority_limit,
                candidates=candidates,
            )
        )

        all_vector_records.extend(candidates[:query_n_results])

        all_keyword_records.extend(
            keyword_retrieve_collection(
                collection_name=collection_name,
                question=expanded_question,
                collections=collections,
                n_results=query_n_results,
                candidates=candidates,
            )
        )

    # Combine vector and keyword using global RRF
    fused_records = reciprocal_rank_fusion_multi(
        all_vector_records,
        all_keyword_records,
        k=60,
    )

    # Prepend priority records and deduplicate
    combined_all = priority_records + fused_records
    records = deduplicate_records(combined_all)

    # Detect scope and apply filtering if found
    regulatory_scope = detect_regulatory_scope(question)
    original_count = len(records)
    if regulatory_scope:
        records = apply_scope_filter(records, regulatory_scope)
    filtered_count = len(records)

    import time
    rerank_bypassed = True
    rerank_elapsed = 0.0

    col_data = {}
    has_strong_match = False

    for collection_name in collection_names:
        col_recs = [r for r in records if r.get("collection") == collection_name]
        if not col_recs:
            continue

        best_dist = 999.0
        has_priority = False
        for r in col_recs:
            dist = r.get("distance")
            if dist is not None:
                best_dist = min(best_dist, float(dist))
            if r.get("match") == "deterministic_ir_priority":
                has_priority = True
                best_dist = 0.0

        col_data[collection_name] = {
            "recs": col_recs,
            "best_dist": best_dist,
            "has_priority": has_priority
        }
        if best_dist < 0.45 or has_priority:
            has_strong_match = True

    sliced_records = []
    for collection_name in collection_names:
        if collection_name not in col_data:
            continue

        data = col_data[collection_name]
        col_recs = data["recs"]

        if has_strong_match and data["best_dist"] >= 0.50 and not data["has_priority"]:
            logger.info(f"Pruning collection '{collection_name}' because it has only weak matches (best_dist={data['best_dist']:.3f}) and no priority matches.")
            continue

        # Prioritize priority matches and IR (Implementing Rules) over AMC/GM before slicing.
        def col_sort_key(r):
            meta = r.get("metadata") or {}
            is_priority_match = 0 if r.get("match") == "deterministic_ir_priority" else 1
            topic_type = meta.get("topic_type") or ""
            if topic_type == "IR":
                type_pri = 1
            elif topic_type == "AMC":
                type_pri = 2
            elif topic_type == "GM":
                type_pri = 3
            else:
                type_pri = 4
            dist = r.get("distance")
            dist_val = float(dist) if dist is not None else 999.0
            return (is_priority_match, type_pri, dist_val)

        col_recs = sorted(col_recs, key=col_sort_key)

        if is_rerank_active:
            col_bypass_rerank = False
            top_rec = col_recs[0]
            top_distance = top_rec.get("distance")
            is_priority = top_rec.get("match") == "deterministic_ir_priority"
            if top_distance is not None and top_distance <= 0.15 and not is_priority:
                col_bypass_rerank = True

            if col_bypass_rerank:
                col_recs = col_recs[:n_results_per_collection]
            else:
                rerank_bypassed = False
                start_rerank = time.perf_counter()
                
                # Split priority and normal records to protect priority records from being discarded
                priority_recs = [r for r in col_recs if r.get("match") == "deterministic_ir_priority"]
                normal_recs = [r for r in col_recs if r.get("match") != "deterministic_ir_priority"]
                
                needed_normal = max(0, n_results_per_collection - len(priority_recs))
                if needed_normal > 0 and normal_recs:
                    reranked_normal = rerank_records(question, normal_recs, top_k=needed_normal)
                else:
                    reranked_normal = []
                    
                col_recs = priority_recs + reranked_normal
                col_recs = col_recs[:n_results_per_collection]
                
                rerank_elapsed += (time.perf_counter() - start_rerank)
        else:
            col_recs = col_recs[:n_results_per_collection]

        sliced_records.extend(col_recs)

    records = sliced_records
    records = sort_multi_records(records, collection_names)

    res = {
        "question": question,
        "expanded_question": expanded_question,
        "records": records,
        "collections": collection_names,
        "response_type": "cross_regulation_answer",
        "mode": f"multi_collection_hybrid_ir_priority_rerank_{RERANK_PROVIDER}" if is_rerank_active and not rerank_bypassed else "multi_collection_hybrid_ir_priority",
        "rerank_used": is_rerank_active and not rerank_bypassed,
        "rerank_bypassed": rerank_bypassed,
        "rerank_elapsed": rerank_elapsed,
        "priority_used": any(
            record.get("match") == "deterministic_ir_priority"
            for record in records
        ),
    }

    if regulatory_scope:
        res = annotate_scope_metadata(res, regulatory_scope, original_count, filtered_count)

    return res


def build_multi_context(
    records: list[dict[str, Any]],
    max_context_chars: int = 26000,
    collection_names: list[str] | None = None,
) -> str:
    from rag_engine.collection_registry import get_collection_config_by_name

    sections: list[str] = []

    if not collection_names:
        collection_names = []
        for r in records:
            col = r.get("collection")
            if col and col not in collection_names:
                collection_names.append(col)

    custom_titles = {
        COLLECTION_1321: "PRIMARY REGULATION CONTEXT - EASA 1321 CONTINUING AIRWORTHINESS",
        COLLECTION_376: "COMPLEMENTARY OCCURRENCE REPORTING FRAMEWORK - REGULATION (EU) No 376/2014",
    }

    for collection_name in collection_names:
        section_records = [
            record
            for record in records
            if record.get("collection") == collection_name
        ]

        if not section_records:
            continue

        title = custom_titles.get(collection_name)
        if not title:
            try:
                config = get_collection_config_by_name(collection_name)
                title = f"REGULATION CONTEXT - {config.label.upper()}"
            except Exception:
                title = f"REGULATION CONTEXT - {collection_name.replace('_', ' ').upper()}"

        parts = [f"# {title}"]

        for record in section_records:
            metadata = record["metadata"]

            parts.append(
                f"""
[SOURCE {record['rank']}]
Collection: {record['collection']}
Match: {record.get('match')}
Code: {metadata.get('code')}
Type: {metadata.get('type')}
Title: {metadata.get('title')}
Hierarchy: {metadata.get('hierarchy')}
Chunk: {metadata.get('chunk_index')}/{metadata.get('chunk_count')}

{record['document']}
""".strip()
            )

        sections.append("\n\n---\n\n".join(parts))

    context = "\n\n==============================\n\n".join(sections)

    if len(context) > max_context_chars:
        context = context[:max_context_chars]

    return context


def answer_multi_collection(
    question: str,
    collection_names: list[str] | None = None,
    n_results_per_collection: int = 8,
    max_context_chars: int = 26000,
    chat_history: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    import time
    start_total = time.perf_counter()
    start_retrieve = time.perf_counter()
    retrieved = retrieve_multi_collection(
        question=question,
        collection_names=collection_names,
        n_results_per_collection=n_results_per_collection,
    )
    retrieval_elapsed = time.perf_counter() - start_retrieve

    records = retrieved["records"]
    collections = get_collections(retrieved["collections"])
    enriched_records, resolved_cross_refs = enrich_multi_records_with_cross_references(
        records,
        collections,
        limit_per_code=2,
    )

    context = build_multi_context(
        records=enriched_records,
        max_context_chars=max_context_chars,
        collection_names=retrieved["collections"],
    )

    if set(retrieved["collections"]) == {COLLECTION_1321, COLLECTION_376}:
        system_prompt = """
You are an aviation regulatory assistant for audit and compliance use cases.

Answer using only the provided context.

You have two regulatory contexts:
1. EASA 1321 Continuing Airworthiness - primary organisation/continuing-airworthiness requirements.
2. Regulation (EU) No 376/2014 Occurrence Reporting - complementary occurrence-reporting framework.

Rules:
- Do not invent references.
- Separate primary 1321 references from complementary 376/2014 references.
- Prefer IR / Article / Annex references before GM guidance.
- Use GM only as supporting explanation.
- If the user's question associates a topic with the wrong regulation, but the correct information is found in another regulation in the context, explicitly explain this mismatch in your answer (naming both regulations).
- If the context is insufficient, say exactly what is missing.
- Write in clear Markdown.
""".strip()
    else:
        # Build dynamic prompt
        context_desc_lines = []
        from rag_engine.collection_registry import get_collection_config_by_name
        for index, col_name in enumerate(retrieved["collections"], start=1):
            try:
                config = get_collection_config_by_name(col_name)
                context_desc_lines.append(f"{index}. {config.label} - {config.description}")
            except Exception:
                context_desc_lines.append(f"{index}. {col_name}")

        context_descriptions = "\n".join(context_desc_lines)
        system_prompt = f"""
You are an aviation regulatory assistant for audit and compliance use cases.

Answer using only the provided context.

You have the following regulatory contexts:
{context_descriptions}

Rules:
- Do not invent references.
- Clearly separate and structure references from the different regulations in your answer.
- Prefer IR / Article / Annex references before GM guidance.
- Use GM only as supporting explanation.
- If the user's question associates a topic with the wrong regulation, but the correct information is found in another regulation in the context, explicitly explain this mismatch in your answer (naming both regulations).
- If the context is insufficient, say exactly what is missing.
- Write in clear Markdown.
""".strip()

    user_prompt = f"""
Question:
{question}

Context:
{context}
""".strip()

    start_answer = time.perf_counter()
    answer = call_chat_model_multi(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        chat_history=chat_history,
    )
    answer_elapsed = time.perf_counter() - start_answer
    total_elapsed = time.perf_counter() - start_total

    sources = []
    for record in enriched_records:
        metadata = record.get("metadata") or {}
        metadata_dict = dict(metadata)
        metadata_dict["match_type"] = record.get("match") or record.get("match_type")
        distance = record.get("distance")
        if distance is not None:
            metadata_dict["distance"] = distance

        sources.append({
            "collection": record.get("collection") or "",
            "metadata": metadata_dict,
        })

    return {
        "question": question,
        "answer": answer,
        "context": context,
        "records": enriched_records,
        "sources": sources,
        "collections": retrieved["collections"],
        "response_type": retrieved["response_type"],
        "mode": retrieved["mode"],
        "priority_used": retrieved["priority_used"],
        "timings": {
            "retrieval_elapsed": retrieval_elapsed,
            "rerank_elapsed": retrieved.get("rerank_elapsed", 0.0),
            "answer_elapsed": answer_elapsed,
            "total_elapsed": total_elapsed,
        },
        "retrieval_info": {
            **retrieved.get("retrieval_info", {}),
            "collections": retrieved["collections"],
            "mode": retrieved["mode"],
            "priority_used": retrieved["priority_used"],
            "source_count": len(enriched_records),
            "cross_references_resolved": resolved_cross_refs,
        },
    }


def is_cross_regulation_question(question: str) -> bool:
    q = question.lower()

    has_occurrence_reporting = (
        "occurrence" in q
        or "reporting" in q
        or "mandatory reporting" in q
    )

    has_1321_context = (
        "part-145" in q
        or "part 145" in q
        or "145" in q
        or "camo" in q
        or "continuing airworthiness" in q
        or "easa 1321" in q
        or "1321" in q
        or "audit" in q
    )

    has_376_context = (
        "376" in q
        or "regulation 376" in q
        or "mandatory reporting" in q
        or "just culture" in q
        or "annex i" in q
    )

    return has_occurrence_reporting and (has_1321_context or has_376_context)
