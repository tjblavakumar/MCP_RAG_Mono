from typing import Any

import httpx

from web_app.config import get_settings


class MCPClientError(Exception):
    def __init__(self, message: str, status_code: int = 500, details: Any | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.details = details


class MCPClient:
    """HTTP client for the MCP KB RAG server.

    Provides both legacy tool-based methods and new REST API methods.
    """

    def __init__(self) -> None:
        self.settings = get_settings()
        self._base = self.settings.mcp_server_base_url

    # ── Helper ────────────────────────────────────────────────────────

    def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        timeout: float = 600.0,
    ) -> dict[str, Any]:
        url = f"{self._base}{path}"
        with httpx.Client(timeout=timeout) as http:
            try:
                response = http.request(method, url, json=json)
                response.raise_for_status()
                return response.json()
            except httpx.HTTPStatusError as exc:
                details: Any = None
                try:
                    details = exc.response.json()
                except Exception:
                    details = exc.response.text
                message = details.get("detail") if isinstance(details, dict) else str(details)
                raise MCPClientError(
                    message=message or f"MCP request {method} {path} failed",
                    status_code=exc.response.status_code,
                    details=details,
                ) from exc
            except httpx.RequestError as exc:
                raise MCPClientError(
                    message=f"Cannot reach MCP server at {self._base}",
                    status_code=503,
                    details=str(exc),
                ) from exc

    # ── Legacy tool / resource endpoints ──────────────────────────────

    def call_tool(self, tool_name: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", f"/tools/{tool_name}", json=payload)

    def get_resource(self, resource_name: str) -> dict[str, Any]:
        return self._request("GET", f"/resources/{resource_name}", timeout=20.0)

    def health(self) -> dict[str, Any]:
        return self._request("GET", "/health", timeout=10.0)

    # ── REST API: Documents ───────────────────────────────────────────

    def list_documents(self) -> dict[str, Any]:
        return self._request("GET", "/documents", timeout=20.0)

    def get_document(self, doc_id: str) -> dict[str, Any]:
        return self._request("GET", f"/documents/{doc_id}", timeout=20.0)

    def delete_document(self, doc_id: str) -> dict[str, Any]:
        return self._request("DELETE", f"/documents/{doc_id}", timeout=30.0)

    def ingest_url(self, href: str, doc_name: str) -> dict[str, Any]:
        return self._request("POST", "/documents/ingest/url", json={"href": href, "doc_name": doc_name})

    def ingest_file(self, file_path: str, doc_name: str) -> dict[str, Any]:
        return self._request("POST", "/documents/ingest/file", json={"file_path": file_path, "doc_name": doc_name})

    # ── REST API: Query & Chat ────────────────────────────────────────

    def query(self, question: str, top_k: int = 10, doc_ids: list[str] | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {"question": question, "top_k": top_k}
        if doc_ids is not None:
            payload["doc_ids"] = doc_ids
        return self._request("POST", "/query", json=payload)

    def chat(self, question: str, top_k: int = 10, doc_ids: list[str] | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {"question": question, "top_k": top_k}
        if doc_ids is not None:
            payload["doc_ids"] = doc_ids
        return self._request("POST", "/chat", json=payload)

    def chat_structured(self, question: str, top_k: int = 10, doc_ids: list[str] | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {"question": question, "top_k": top_k, "structured": True}
        if doc_ids is not None:
            payload["doc_ids"] = doc_ids
        return self._request("POST", "/chat", json=payload)

    # ── REST API: Link extraction ─────────────────────────────────────

    def extract_links(self, url: str) -> dict[str, Any]:
        return self._request("POST", "/extract-links", json={"url": url}, timeout=30.0)
