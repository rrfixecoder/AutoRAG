from pydantic import BaseModel, Field
from typing import Any, Literal, List


class ChatMessage(BaseModel):
    role: str
    content: str


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1)
    n_results: int = Field(default=6, ge=1, le=100)
    max_context_chars: int = Field(default=8000, ge=1000, le=100000)
    show_sources: bool = False
    collection_mode: str = "auto"
    chat_history: List[ChatMessage] | None = Field(default=None)
    session_id: str | None = Field(default=None)

class AskResponse(BaseModel):
    question: str
    answer: str
    mode: str | None = None
    route: str | None = None
    response_type: str | None = None
    collection_mode: str | None = None
    retrieval_info: dict[str, Any] | None = None
    sources: list[dict[str, Any]] = Field(default_factory=list)
    collections: list[str] | None = None
    timings: dict[str, float | None] = Field(default_factory=dict)
    evaluation: dict[str, Any] | None = None
