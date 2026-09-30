from __future__ import annotations

import sys
from pathlib import Path

# Garantir que a pasta do motor está no path
CURRENT_DIR = Path(__file__).resolve().parent
if str(CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(CURRENT_DIR))

from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from rag_engine.config import (
    ACTIVE_PROVIDER,
    CHAT_MODEL,
    COLLECTION_NAME,
    EMBED_MODEL,
    RAG_API_KEYS,
    get_client_id_from_api_key,
    get_config_summary,
    validate_config,
)
from rag_engine.core import ask_rag, get_collection_count
from rag_engine.schemas import AskRequest, AskResponse


validate_config(require_api_keys=False)

app = FastAPI(
    title="AutoRAG Engine API",
    description="REST API para orquestração e consulta do motor RAG autónomo.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def authenticate_client(x_api_key: str | None) -> str:
    if not RAG_API_KEYS:
        return "default_user"
    if not x_api_key:
        raise HTTPException(status_code=401, detail="Missing API key.")

    client_id = get_client_id_from_api_key(x_api_key)
    if not client_id:
        raise HTTPException(status_code=401, detail="Invalid API key.")

    return client_id


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "service": "AutoRAG.RagEngine",
        "collection_name": COLLECTION_NAME,
        "collection_count": get_collection_count(),
        "active_provider": ACTIVE_PROVIDER,
        "chat_model": CHAT_MODEL,
        "embedding_model": EMBED_MODEL,
    }


@app.get("/config")
def config(x_api_key: str | None = Header(default=None, alias="X-API-Key")) -> dict:
    client_id = authenticate_client(x_api_key)

    return {
        "client_id": client_id,
        "config": get_config_summary(include_secrets=False),
        "collection_count": get_collection_count(),
    }


@app.post("/ask", response_model=AskResponse)
def ask(
    request: AskRequest,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> AskResponse:
    client_id = authenticate_client(x_api_key)

    chat_history_dicts = (
        [{"role": msg.role, "content": msg.content} for msg in request.chat_history]
        if request.chat_history
        else None
    )

    result = ask_rag(
        question=request.question,
        n_results=request.n_results,
        max_context_chars=request.max_context_chars,
        collection_mode=request.collection_mode,
        show_sources=request.show_sources,
        client_id=client_id,
        chat_history=chat_history_dicts,
        session_id=request.session_id,
    )

    return AskResponse(
        question=result.get("question") or request.question,
        answer=result.get("answer") or "",
        mode=result.get("mode"),
        route=result.get("route"),
        response_type=result.get("response_type"),
        collection_mode=result.get("collection_mode"),
        retrieval_info=result.get("retrieval_info"),
        sources=result.get("sources") or result.get("records") or [],
        collections=result.get("collections"),
        timings=result.get("timings") or {},
        evaluation=result.get("evaluation"),
    )
