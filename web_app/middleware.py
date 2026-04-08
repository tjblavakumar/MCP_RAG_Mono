from starlette.requests import Request
from starlette.responses import JSONResponse, RedirectResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send


class AuthEnforcementMiddleware:
    """Pure ASGI middleware to enforce session auth on every route except login and static assets."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        path: str = scope.get("path", "")

        # Always allow static files and login
        if path.startswith("/static/") or path == "/login":
            await self.app(scope, receive, send)
            return

        # Build a request to read session (session middleware runs before us)
        request = Request(scope)
        user_id = request.session.get("user_id")
        group = request.session.get("group")

        if not user_id or not group:
            if path.startswith("/api/"):
                response = JSONResponse({"detail": "Not authenticated"}, status_code=401)
            else:
                response = RedirectResponse(url="/login", status_code=302)
            await response(scope, receive, send)
            return

        # Admin route protection
        is_admin_route = path.startswith("/admin") or path.startswith("/api/admin")
        if is_admin_route and group != "Admin":
            response = JSONResponse({"detail": "Insufficient privileges"}, status_code=403)
            await response(scope, receive, send)
            return

        await self.app(scope, receive, send)
