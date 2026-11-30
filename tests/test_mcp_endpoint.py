import pytest
from fastapi.testclient import TestClient

from mcp_server import server
from mcp_server.mcp_tools import READ_ONLY_TOOLS
from mcp_server.tools import kb_ops

KEY = "test-mcp-key-dummy"  # dummy value set in conftest.py
HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


def rpc(method, params=None, rid=1):
    body = {"jsonrpc": "2.0", "id": rid, "method": method}
    if params is not None:
        body["params"] = params
    return body


@pytest.fixture(scope="module")
def client():
    # The MCP session manager can only run once per process, so one client serves the whole module.
    with TestClient(server.app) as c:
        yield c


@pytest.fixture(autouse=True)
def fake_kb(monkeypatch):
    monkeypatch.setattr(
        kb_ops,
        "kb_list_docs",
        lambda: {
            "documents": [
                {"doc_id": "d1", "name": "Doc One", "file_type": "pdf", "chunk_count": 3,
                 "ingested_at": "2026-01-01", "source_file_path": "/hidden/path", "file_hash": "hiddenhash"}
            ],
            "count": 1,
        },
    )
    monkeypatch.setattr(
        kb_ops,
        "kb_query",
        lambda q, k, ids: {
            "matches": [{"chunk_id": "c1", "text": "pinned libs " * 200,
                         "metadata": {"doc_id": "d1", "doc_name": "Doc One", "page_number": 2, "section": ""},
                         "distance": 0.1}],
            "count": 1,
        },
    )
    monkeypatch.setattr(
        kb_ops,
        "kb_chat_structured",
        lambda q, k, ids: {"answer": "A", "confidence": "high", "sources": [], "follow_up_suggestions": [],
                           "citations": [], "context_used": [{"text": "hidden-context"}]},
    )
    monkeypatch.setattr(
        kb_ops, "kb_health",
        lambda: {"ok": True, "document_count": 1, "chunk_count": 3, "embedding_model": "m", "llm_provider": "bedrock"},
    )


def auth(value=KEY):
    return {**HEADERS, "X-Yoda-Key": value}


def call(client, name, arguments, key=KEY):
    r = client.post("/mcp", json=rpc("tools/call", {"name": name, "arguments": arguments}), headers=auth(key))
    assert r.status_code == 200
    return r.json()["result"]


def test_tool_list_is_read_only(client):
    r = client.post("/mcp", json=rpc("tools/list"), headers=auth())
    assert r.status_code == 200
    tools = r.json()["result"]["tools"]
    assert sorted(t["name"] for t in tools) == ["kb_chat_structured", "kb_health", "kb_list_docs", "kb_query"]
    assert sorted(READ_ONLY_TOOLS) == sorted(t["name"] for t in tools)
    for t in tools:
        assert t["annotations"]["readOnlyHint"] is True
        assert t["annotations"]["destructiveHint"] is False
        assert not any(word in t["name"] for word in ("ingest", "delete", "extract"))


@pytest.mark.parametrize("value", [None, "", "wrong-key", "Bearer ", "Bearer wrong-key", "bearer " + KEY])
def test_secret_is_required(client, value):
    headers = dict(HEADERS)
    if value is not None:
        headers["X-Yoda-Key"] = value
    r = client.post("/mcp", json=rpc("tools/list"), headers=headers)
    assert r.status_code == 401
    assert "kb_query" not in r.text


@pytest.mark.parametrize("value", [KEY, f"Bearer {KEY}"])
def test_both_key_forms_are_accepted(client, value):
    assert client.post("/mcp", json=rpc("tools/list"), headers=auth(value)).status_code == 200


def test_no_server_key_fails_closed(client, monkeypatch):
    monkeypatch.setattr(server._settings, "mcp_api_key", "")
    assert client.post("/mcp", json=rpc("tools/list"), headers=auth()).status_code == 503
    assert client.get("/kb/status", headers={"X-Yoda-Key": KEY}).status_code == 503


def test_kb_query_returns_doc_name_and_page(client):
    result = call(client, "kb_query", {"question": "pinned?"})
    assert not result.get("isError")
    match = result["structuredContent"]["matches"][0]
    assert match["doc_name"] == "Doc One" and match["page"] == 2
    assert len(match["text"]) <= 1400


def test_kb_list_docs_hides_internal_fields(client):
    result = call(client, "kb_list_docs", {})
    docs = result["structuredContent"]["documents"]
    assert docs[0]["name"] == "Doc One"
    assert "source_file_path" not in docs[0] and "file_hash" not in docs[0]


def test_kb_chat_structured_drops_context(client):
    result = call(client, "kb_chat_structured", {"question": "q"})
    assert result["structuredContent"]["answer"] == "A"
    assert "context_used" not in result["structuredContent"]


def test_gateway_prefixed_tool_name_is_accepted(client):
    result = call(client, "yoda-kb___kb_health", {}, key=f"Bearer {KEY}")
    assert not result.get("isError")
    assert result["structuredContent"]["chunk_count"] == 3


def test_invalid_question_is_a_tool_error(client):
    assert call(client, "kb_query", {"question": "   "})["isError"] is True
    assert call(client, "kb_query", {"question": "x" * 2001})["isError"] is True


def test_tool_failure_does_not_leak_details(client, monkeypatch):
    def boom(q, k, ids):
        raise RuntimeError("internal-detail-xyz")

    monkeypatch.setattr(kb_ops, "kb_query", boom)
    r = client.post("/mcp", json=rpc("tools/call", {"name": "kb_query", "arguments": {"question": "x"}}), headers=auth())
    assert r.json()["result"]["isError"] is True
    assert "internal-detail-xyz" not in r.text


def test_write_tools_are_not_callable(client):
    for name in ("kb_ingest_url", "kb_ingest_local", "kb_delete_doc", "url_extract_links", "kb_chat"):
        assert call(client, name, {})["isError"] is True


def test_kb_status_needs_key(client):
    assert client.get("/kb/status").status_code == 401
    assert client.get("/kb/status", headers={"X-Yoda-Key": "nope"}).status_code == 401
    ok = client.get("/kb/status", headers={"X-Yoda-Key": f"Bearer {KEY}"})
    assert ok.status_code == 200
    assert ok.json() == {"ok": True, "document_count": 1, "chunk_count": 3, "tools": list(READ_ONLY_TOOLS)}


def test_rest_routes_still_work(client):
    assert client.get("/health").json()["ok"] is True


def test_official_mcp_client_lists_only_read_only_tools():
    """Full Streamable HTTP exchange with the official MCP client against the ASGI app."""
    import anyio
    import httpx
    from mcp import ClientSession
    from mcp.client.streamable_http import streamablehttp_client

    async def run():
        mcp = server.build_mcp()
        asgi = server.McpGuard(mcp.streamable_http_app(), lambda: KEY)

        def factory(headers=None, timeout=None, auth=None):
            return httpx.AsyncClient(transport=httpx.ASGITransport(app=asgi), base_url="http://yoda",
                                     headers=headers, timeout=timeout, auth=auth)

        async with mcp.session_manager.run():
            async with streamablehttp_client("http://yoda/mcp", headers={"X-Yoda-Key": f"Bearer {KEY}"},
                                             httpx_client_factory=factory) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    listed = await session.list_tools()
                    return sorted(t.name for t in listed.tools)

    assert anyio.run(run) == sorted(READ_ONLY_TOOLS)
