from datetime import datetime
from typing import Any

from pydantic import BaseModel, HttpUrl


class ExtractLinksRequest(BaseModel):
    url: HttpUrl


class LinkCandidate(BaseModel):
    href: str
    text: str
    file_type: str
    accessible: bool


class ExtractLinksResponse(BaseModel):
    links: list[LinkCandidate]


class UrlIngestItem(BaseModel):
    href: str
    doc_name: str


class IngestBulkRequest(BaseModel):
    urls: list[UrlIngestItem] = []


class IngestResult(BaseModel):
    doc_id: str
    name: str
    file_type: str
    chunk_count: int
    status: str
    error: str | None = None


class DocumentRecord(BaseModel):
    doc_id: str
    name: str
    file_type: str
    source_url: str | None = None
    source_file_path: str | None = None
    ingested_at: datetime
    chunk_count: int
    file_hash: str


class ChatRequest(BaseModel):
    question: str


class Citation(BaseModel):
    doc_id: str
    doc_name: str
    chunk_id: str
    page_number: int | None = None


class ChatResponse(BaseModel):
    answer: str
    citations: list[Citation]
    context_used: list[dict[str, Any]]


class CreateUserRequest(BaseModel):
    user_id: str
    group_name: str


class UserResponse(BaseModel):
    user_id: str
    group_name: str
    created_at: str


class GrantPermissionRequest(BaseModel):
    group_name: str
    doc_id: str


class PermissionResponse(BaseModel):
    group_name: str
    doc_id: str
    created_at: str
