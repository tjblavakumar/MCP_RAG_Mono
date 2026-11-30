import logging
import traceback
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException

from mcp_server.config import get_mcp_settings
from mcp_server.mcp_guard import McpGuard, check_key
from mcp_server.mcp_tools import READ_ONLY_TOOLS, build_mcp
from mcp_server.models.schemas import (
    ChatRequest,
    ExtractLinksRequest,
    IngestLocalRequest,
    IngestURLRequest,
    QueryRequest,
    ToolPayload,
)
from mcp_server.services.rag import embed_progress
from mcp_server.tools import kb_ops
from mcp_server.tools.kb_ops import (
    kb_chat,
    kb_chat_structured,
    kb_delete_doc,
    kb_health,
    kb_ingest_local,
    kb_ingest_url,
    kb_list_docs,
    kb_query,
    storage,
)
from mcp_server.tools.link_extractor import url_extract_links

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("mcp_server")

# Silence noisy boto3/botocore debug logs
logging.getLogger("botocore").setLevel(logging.WARNING)
logging.getLogger("boto3").setLevel(logging.WARNING)
logging.getLogger("urllib3").setLevel(logging.WARNING)


_settings = get_mcp_settings()
mcp = build_mcp()
_mcp_asgi = mcp.streamable_http_app()  # serves POST /mcp (Streamable HTTP, stateless JSON)

if not _settings.mcp_api_key:
    logger.error("MCP_API_KEY is not set: /mcp and /kb/status answer 503 (fail closed)")


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    async with mcp.session_manager.run():
        yield


app = FastAPI(title="Local MCP Server", version="0.2.0", lifespan=_lifespan)


def _require_key(x_yoda_key: str | None = Header(default=None)) -> None:
    status = check_key(x_yoda_key, _settings.mcp_api_key)
    if status == 503:
        raise HTTPException(status_code=503, detail="mcp_disabled")
    if status != 200:
        logger.warning("kb/status auth failed")
        raise HTTPException(status_code=401, detail="unauthorized")


@app.get("/kb/status")
def kb_status(_: None = Depends(_require_key)) -> dict[str, Any]:
    health = kb_ops.kb_health()
    return {
        "ok": True,
        "document_count": health["document_count"],
        "chunk_count": health["chunk_count"],
        "tools": list(READ_ONLY_TOOLS),
    }


# ── Health & Progress ───────────────────────────────────────────────


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "ok": True,
        "server": "local-mcp",
        "version": "0.2.0",
        "tools": [
            "url_extract_links",
            "kb_ingest_url",
            "kb_ingest_local",
            "kb_list_docs",
            "kb_delete_doc",
            "kb_query",
            "kb_chat",
            "kb_chat_structured",
            "kb_health",
        ],
    }


@app.get("/progress")
def progress() -> dict[str, Any]:
    total = embed_progress["total"]
    current = embed_progress["current"]
    percent = int((current / total) * 100) if total > 0 else 0
    return {
        "status": embed_progress["status"],
        "current": current,
        "total": total,
        "percent": percent,
        "label": embed_progress["label"],
    }


# ── MCP Manifest ───────────────────────────────────────────────────


@app.get("/resources/server-manifest")
def server_manifest() -> dict[str, Any]:
    return {
        "name": "local-mcp",
        "version": "0.2.0",
        "tools": [
            {
                "name": "url_extract_links",
                "input": ["url"],
                "description": "Scans a webpage and returns direct PDF/CSV document links that can be added to KB.",
            },
            {
                "name": "kb_ingest_url",
                "input": ["href", "doc_name"],
                "description": "Downloads a document from URL, extracts content, chunks it, and stores it in the KB.",
            },
            {
                "name": "kb_ingest_local",
                "input": ["file_path", "doc_name"],
                "description": "Ingests a local file from disk into the KB with embeddings for retrieval.",
            },
            {
                "name": "kb_list_docs",
                "input": [],
                "description": "Lists all documents currently stored in the KB with metadata and chunk counts.",
            },
            {
                "name": "kb_delete_doc",
                "input": ["doc_id"],
                "description": "Deletes one document and its related chunks from the KB.",
            },
            {
                "name": "kb_query",
                "input": ["question", "top_k", "doc_ids"],
                "description": "Searches the KB for the most relevant chunks for a user question.",
            },
            {
                "name": "kb_chat",
                "input": ["question", "top_k", "doc_ids"],
                "description": "RAG chat: retrieves context and generates an answer with citations.",
            },
            {
                "name": "kb_chat_structured",
                "input": ["question", "top_k", "doc_ids"],
                "description": "Structured RAG chat: returns answer with confidence, sources, and follow-up suggestions.",
            },
            {
                "name": "kb_health",
                "input": [],
                "description": "Returns MCP/KB health details such as document and chunk totals.",
            },
        ],
    }


# ── MCP Tool Endpoint (legacy) ─────────────────────────────────────


@app.post("/tools/{tool_name}")
def call_tool(tool_name: str, payload: ToolPayload) -> dict[str, Any]:
    data = payload.data
    logger.info(">>> Tool called: %s", tool_name)
    logger.debug(">>> Payload: %s", data)

    try:
        if tool_name == "url_extract_links":
            return url_extract_links(url=data["url"])
        if tool_name == "kb_ingest_url":
            logger.info("Ingesting from URL: href=%s, doc_name=%s", data.get("href"), data.get("doc_name"))
            result = kb_ingest_url(href=data["href"], doc_name=data["doc_name"])
            logger.info("Ingest result: status=%s, chunks=%s", result.get("status"), result.get("chunk_count"))
            return result
        if tool_name == "kb_ingest_local":
            logger.info("Ingesting local file: path=%s, doc_name=%s", data.get("file_path"), data.get("doc_name"))
            result = kb_ingest_local(file_path=data["file_path"], doc_name=data["doc_name"])
            logger.info("Ingest result: status=%s, chunks=%s", result.get("status"), result.get("chunk_count"))
            return result
        if tool_name == "kb_list_docs":
            return kb_list_docs()
        if tool_name == "kb_delete_doc":
            return kb_delete_doc(doc_id=data["doc_id"])
        if tool_name == "kb_query":
            return kb_query(
                question=data["question"],
                top_k=int(data.get("top_k", 5)),
                doc_ids=data.get("doc_ids"),
            )
        if tool_name == "kb_chat":
            return kb_chat(
                question=data["question"],
                top_k=int(data.get("top_k", 10)),
                doc_ids=data.get("doc_ids"),
            )
        if tool_name == "kb_chat_structured":
            return kb_chat_structured(
                question=data["question"],
                top_k=int(data.get("top_k", 10)),
                doc_ids=data.get("doc_ids"),
            )
        if tool_name == "kb_health":
            return kb_health()
    except Exception as exc:
        logger.error("!!! Tool '%s' failed with error: %s", tool_name, exc)
        logger.error("!!! Traceback:\n%s", traceback.format_exc())
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    raise HTTPException(status_code=404, detail=f"Unknown tool: {tool_name}")


# ── REST API Endpoints ──────────────────────────────────────────────


@app.get("/documents")
def rest_list_documents() -> dict[str, Any]:
    return kb_list_docs()


@app.get("/documents/{doc_id}")
def rest_get_document(doc_id: str) -> dict[str, Any]:
    doc = storage.get_document(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail=f"Document not found: {doc_id}")
    return doc


@app.post("/documents/ingest/url")
def rest_ingest_url(request: IngestURLRequest) -> dict[str, Any]:
    logger.info("REST ingest from URL: href=%s, doc_name=%s", request.href, request.doc_name)
    result = kb_ingest_url(href=request.href, doc_name=request.doc_name)
    logger.info("Ingest result: status=%s, chunks=%s", result.get("status"), result.get("chunk_count"))
    return result


@app.post("/documents/ingest/file")
def rest_ingest_local(request: IngestLocalRequest) -> dict[str, Any]:
    logger.info("REST ingest local: path=%s, doc_name=%s", request.file_path, request.doc_name)
    result = kb_ingest_local(file_path=request.file_path, doc_name=request.doc_name)
    logger.info("Ingest result: status=%s, chunks=%s", result.get("status"), result.get("chunk_count"))
    return result


@app.delete("/documents/{doc_id}")
def rest_delete_document(doc_id: str) -> dict[str, Any]:
    return kb_delete_doc(doc_id=doc_id)


@app.post("/query")
def rest_query(request: QueryRequest) -> dict[str, Any]:
    return kb_query(
        question=request.question,
        top_k=request.top_k,
        doc_ids=request.doc_ids,
    )


@app.post("/chat")
def rest_chat(request: ChatRequest) -> dict[str, Any]:
    return kb_chat_structured(
        question=request.question,
        top_k=request.top_k,
        doc_ids=request.doc_ids,
    )


@app.post("/extract-links")
def rest_extract_links(request: ExtractLinksRequest) -> dict[str, Any]:
    return url_extract_links(url=request.url)


# Real MCP endpoint (read-only tools, shared-secret guard). Mounted last so the REST routes above win.
app.mount("/", McpGuard(_mcp_asgi, lambda: _settings.mcp_api_key))
