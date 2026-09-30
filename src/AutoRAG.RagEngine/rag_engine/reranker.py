from __future__ import annotations
import os
import logging
import requests
from typing import Any
from rag_engine.config import RERANK_PROVIDER, RERANK_MODEL, TAILSCALE_RERANKER_URL
from rag_engine.utils import requests_post_with_retry

logger = logging.getLogger(__name__)

# Lazy initialization placeholders
_cross_encoder_model = None
_cohere_client = None

def get_sentence_transformer_model():
    global _cross_encoder_model
    if _cross_encoder_model is None:
        from sentence_transformers import CrossEncoder
        logger.info(f"Loading local CrossEncoder rerank model: {RERANK_MODEL}...")
        _cross_encoder_model = CrossEncoder(RERANK_MODEL)
        logger.info("Local CrossEncoder rerank model loaded successfully.")
    return _cross_encoder_model

def get_cohere_client():
    global _cohere_client
    if _cohere_client is None:
        cohere_api_key = os.getenv("COHERE_API_KEY")
        if not cohere_api_key:
            raise ValueError("COHERE_API_KEY is required for cohere rerank provider.")
        import cohere
        _cohere_client = cohere.Client(cohere_api_key)
    return _cohere_client

def rerank_records(question: str, records: list[dict[str, Any]], top_k: int) -> list[dict[str, Any]]:
    """
    Reranks a list of candidate records against the user question.
    Annotates each record with `rerank_score` and returns the top_k sorted descending by score.
    """
    if not records:
        return []

    provider = RERANK_PROVIDER.lower()
    if provider == "none" or not provider:
        return records[:top_k]

    texts = [record.get("document") or record.get("doc") or "" for record in records]
    scores = []
    
    try:
        if provider == "sentence_transformers":
            model = get_sentence_transformer_model()
            pairs = [(question, text) for text in texts]
            scores = model.predict(pairs).tolist()
            
        elif provider == "cohere":
            cohere_client = get_cohere_client()
            response = cohere_client.rerank(
                model=RERANK_MODEL,
                query=question,
                documents=texts,
                top_n=len(records)
            )
            scores = [0.0] * len(records)
            for res in response.results:
                scores[res.index] = res.relevance_score
                
        elif provider in ["remote", "tailscale"]:
            logger.info(f"Calling remote rerank server: {TAILSCALE_RERANKER_URL}")
            response = requests_post_with_retry(
                TAILSCALE_RERANKER_URL,
                json={
                    "query": question,
                    "documents": texts,
                },
                timeout=60,
            )
            scores = response.json().get("scores", [])
            
        else:
            logger.warning(f"Unknown reranker provider: '{RERANK_PROVIDER}'. Returning original records list.")
            return records[:top_k]
            
    except Exception as error:
        logger.error(f"Error during re-ranking: {error}. Falling back to original records list.")
        return records[:top_k]

    # Annotate records with scores
    for record, score in zip(records, scores):
        record["rerank_score"] = float(score)
        
    # Sort descending by score
    reranked = sorted(records, key=lambda x: x.get("rerank_score", 0.0), reverse=True)
    
    return reranked[:top_k]
