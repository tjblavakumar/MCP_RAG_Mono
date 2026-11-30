"""Real MCP endpoint (official MCP Python SDK, Streamable HTTP) with READ-ONLY tools only.

Ingest, delete and link-extraction stay in YODA's own REST API and web UI. They are never MCP tools.
"""
import logging
from typing import Any

import anyio.to_thread
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations

from mcp_server.tools import kb_ops

logger = logging.getLogger("mcp_tools")

# Single source of truth for the tool names the server may publish.
READ_ONLY_TOOLS = ("kb_list_docs", "kb_query", "kb_chat_structured", "kb_health")

MAX_QUESTION_CHARS = 2000
MAX_TEXT_CHARS = 1400
MAX_DOC_IDS = 50
_READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)


def _clean_question(question: Any) -> str:
    if not isinstance(question, str) or not question.strip():
        raise ToolError("invalid_argument: question")
    question = question.strip()
    if len(question) > MAX_QUESTION_CHARS:
        raise ToolError("invalid_argument: question")
    return question


def _clean_doc_ids(doc_ids: Any) -> list[str] | None:
    if doc_ids is None:
        return None
    if (
        not isinstance(doc_ids, list)
        or len(doc_ids) > MAX_DOC_IDS
        or not all(isinstance(d, str) and 1 <= len(d) <= 64 for d in doc_ids)
    ):
        raise ToolError("invalid_argument: doc_ids")
    return doc_ids or None


def _clamp(value: Any, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ToolError("invalid_argument: top_k")
    return max(low, min(high, value))


async def _run(tool: str, func: Any, *args: Any, store_error: str = "The knowledge base store is unavailable") -> Any:
    """Run blocking KB code off the event loop; never leak exception text to the caller."""
    try:
        return await anyio.to_thread.run_sync(func, *args)
    except ToolError:
        raise
    except Exception:
        logger.exception("MCP tool %s failed", tool)
        raise ToolError(store_error) from None


_EMBED_ERROR = "The knowledge base could not complete the request (embedding service unavailable)"


def build_mcp() -> FastMCP:
    mcp = FastMCP(
        "YODA Knowledge Base",
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )

    @mcp.tool(annotations=_READ_ONLY)
    async def kb_list_docs() -> dict[str, Any]:
        """List the documents in the knowledge base with chunk counts."""
        result = await _run("kb_list_docs", kb_ops.kb_list_docs)
        docs = [
            {
                "doc_id": d.get("doc_id"),
                "name": d.get("name"),
                "file_type": d.get("file_type"),
                "chunk_count": d.get("chunk_count"),
                "ingested_at": d.get("ingested_at"),
            }
            for d in result.get("documents", [])
        ]
        return {"documents": docs, "count": len(docs)}

    @mcp.tool(annotations=_READ_ONLY)
    async def kb_query(question: str, top_k: int = 5, doc_ids: list[str] | None = None) -> dict[str, Any]:
        """Search the knowledge base. Returns the most relevant passages with document name and page."""
        question = _clean_question(question)
        k = _clamp(top_k, 1, 8)
        ids = _clean_doc_ids(doc_ids)
        result = await _run("kb_query", kb_ops.kb_query, question, k, ids, store_error=_EMBED_ERROR)
        matches = []
        for m in result.get("matches", []):
            meta = m.get("metadata") or {}
            page = meta.get("page_number", -1)
            matches.append(
                {
                    "doc_id": meta.get("doc_id"),
                    "doc_name": meta.get("doc_name"),
                    "page": page if isinstance(page, int) and page >= 1 else None,
                    "section": meta.get("section") or None,
                    "text": (m.get("text") or "")[:MAX_TEXT_CHARS],
                    "distance": m.get("distance"),
                }
            )
        return {"matches": matches, "count": len(matches)}

    @mcp.tool(annotations=_READ_ONLY)
    async def kb_chat_structured(
        question: str, top_k: int = 8, doc_ids: list[str] | None = None
    ) -> dict[str, Any]:
        """Ask YODA for its own answer: answer, confidence, sources, citations and follow-up suggestions."""
        question = _clean_question(question)
        k = _clamp(top_k, 1, 10)
        ids = _clean_doc_ids(doc_ids)
        result = await _run("kb_chat_structured", kb_ops.kb_chat_structured, question, k, ids, store_error=_EMBED_ERROR)
        return {key: value for key, value in result.items() if key != "context_used"}

    @mcp.tool(annotations=_READ_ONLY)
    async def kb_health() -> dict[str, Any]:
        """Document and chunk counts and the models in use."""
        return await _run("kb_health", kb_ops.kb_health)

    return mcp
