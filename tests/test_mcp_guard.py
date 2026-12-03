import asyncio
import json

from mcp_server.mcp_guard import McpGuard, check_key


def test_check_key_rules():
    assert check_key("k", "") == 503  # fails closed with no server key
    assert check_key(None, "k") == 401
    assert check_key("", "k") == 401
    assert check_key("Bearer ", "k") == 401
    assert check_key("x" * 300, "x" * 300) == 401  # longer than 256 bytes
    assert check_key("k", "k") == 200
    assert check_key("Bearer k", "k") == 200
    assert check_key("bearer k", "k") == 401  # prefix is case-sensitive


def _call(get_key, headers, body=b"{}", method="POST"):
    sent = []
    seen = {}

    async def inner(scope, receive, send):
        message = await receive()
        seen["body"] = message["body"]
        seen["headers"] = dict(scope["headers"])
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message):
        sent.append(message)

    scope = {"type": "http", "method": method, "path": "/mcp",
             "headers": [(k.encode(), v.encode()) for k, v in headers.items()]}
    asyncio.run(McpGuard(inner, get_key)(scope, receive, send))
    return sent[0]["status"], seen


def test_no_server_key_returns_503():
    assert _call(lambda: "", {"x-yoda-key": "anything"})[0] == 503


def test_prefix_is_stripped_from_tools_call():
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "yoda-kb___kb_query"}}).encode()
    status, seen = _call(lambda: "k", {"x-yoda-key": "Bearer k", "content-length": str(len(body))}, body)
    assert status == 200
    assert json.loads(seen["body"])["params"]["name"] == "kb_query"
    assert seen["headers"][b"content-length"] == str(len(seen["body"])).encode()


def test_other_bodies_pass_unchanged():
    body = b'{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
    status, seen = _call(lambda: "k", {"x-yoda-key": "k"}, body)
    assert status == 200 and seen["body"] == body


def test_oversized_body_is_rejected():
    status, _ = _call(lambda: "k", {"x-yoda-key": "k"}, b"x" * (256 * 1024 + 1))
    assert status == 413


def test_array_body_prefix_is_stripped_and_length_matches():
    body = json.dumps([
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "yoda-kb___kb_query"}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    ]).encode()
    status, seen = _call(lambda: "k", {"x-yoda-key": "k", "content-length": str(len(body))}, body)
    assert status == 200
    parsed = json.loads(seen["body"])
    assert parsed[0]["params"]["name"] == "kb_query"
    assert seen["headers"][b"content-length"] == str(len(seen["body"])).encode()
