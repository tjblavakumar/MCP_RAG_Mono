from typing import Any

from pydantic import BaseModel


# ── Request Models ──────────────────────────────────────────────────

class ToolPayload(BaseModel):
    data: dict[str, Any]


class IngestURLRequest(BaseModel):
    href: str
    doc_name: str


class IngestLocalRequest(BaseModel):
    file_path: str
    doc_name: str


class QueryRequest(BaseModel):
    question: str
    top_k: int = 5
    doc_ids: list[str] | None = None


class ChatRequest(BaseModel):
    question: str
    top_k: int = 10
    doc_ids: list[str] | None = None


class ExtractLinksRequest(BaseModel):
    url: str


# ── Response Models ─────────────────────────────────────────────────

class SourceDetail(BaseModel):
    source_ref: str
    relevant_excerpt: str


class StructuredChatResponse(BaseModel):
    answer: str
    confidence: str  # "high", "medium", "low"
    sources: list[SourceDetail]
    follow_up_suggestions: list[str]
    citations: list[dict[str, Any]]
    context_used: list[dict[str, Any]]


class DocumentResponse(BaseModel):
    doc_id: str
    name: str
    file_type: str
    source_url: str | None = None
    source_file_path: str | None = None
    ingested_at: str | None = None
    chunk_count: int
    file_hash: str | None = None


class IngestResponse(BaseModel):
    doc_id: str
    name: str
    file_type: str
    chunk_count: int
    status: str
    error: str | None = None
