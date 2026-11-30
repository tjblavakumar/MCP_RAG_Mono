"""Shared-secret guard for the MCP endpoint and /kb/status.

The Gateway sends `X-Yoda-Key: Bearer <key>`; other callers may send the bare key.
"""
import hmac
import json
import logging
import re
from typing import Callable

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger("mcp_guard")

KEY_HEADER = b"x-yoda-key"
MAX_KEY_BYTES = 256
MAX_BODY_BYTES = 256 * 1024
_PREFIXED_TOOL = re.compile(r"^[A-Za-z0-9-]+___(.+)$")


def check_key(header_value: str | None, expected: str) -> int:
    """Return 200 when the key is valid, 401 when not, 503 when the server has no key configured."""
    if not expected:
        return 503
    if not header_value:
        return 401
    value = header_value[len("Bearer "):] if header_value.startswith("Bearer ") else header_value
    raw = value.encode("utf-8", "ignore")
    if not raw or len(raw) > MAX_KEY_BYTES:
        return 401
    return 200 if hmac.compare_digest(raw, expected.encode("utf-8")) else 401


def _status_response(status: int) -> JSONResponse:
    if status == 503:
        return JSONResponse({"error": "mcp_disabled"}, status_code=503)
    return JSONResponse({"error": "unauthorized"}, status_code=401)


def _strip_target_prefix(payload: object) -> bool:
    changed = False
    items = payload if isinstance(payload, list) else [payload]
    for item in items:
        if not isinstance(item, dict) or item.get("method") != "tools/call":
            continue
        params = item.get("params")
        if isinstance(params, dict) and isinstance(params.get("name"), str):
            match = _PREFIXED_TOOL.match(params["name"])
            if match:
                params["name"] = match.group(1)
                changed = True
    return changed


class McpGuard:
    """Pure ASGI middleware: key check, then strip a `<target>___` tool-name prefix from tools/call."""

    def __init__(self, app: ASGIApp, get_key: Callable[[], str]) -> None:
        self.app = app
        self.get_key = get_key

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers") or [])
        provided = headers.get(KEY_HEADER, b"").decode("latin-1")
        status = check_key(provided, self.get_key())
        if status != 200:
            if status == 401:
                logger.warning("mcp auth failed path=%s", scope.get("path", ""))
            await _status_response(status)(scope, receive, send)
            return
        if scope.get("method") != "POST":
            await self.app(scope, receive, send)
            return

        body = b""
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body += message.get("body", b"")
            if len(body) > MAX_BODY_BYTES:
                await JSONResponse({"error": "payload_too_large"}, status_code=413)(scope, receive, send)
                return
            if not message.get("more_body", False):
                break

        try:
            payload = json.loads(body)
            if _strip_target_prefix(payload):
                body = json.dumps(payload).encode("utf-8")
                scope = dict(scope)
                scope["headers"] = [
                    (k, str(len(body)).encode() if k == b"content-length" else v) for k, v in scope["headers"]
                ]
        except ValueError:
            pass  # let the MCP SDK report the malformed body

        sent = False

        async def replay() -> Message:
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        await self.app(scope, replay, send)
