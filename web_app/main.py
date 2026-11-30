import logging

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from web_app.config import get_settings
from web_app.middleware import AuthEnforcementMiddleware
from web_app.routers.admin import router as admin_router
from web_app.routers.auth import router as auth_router
from web_app.routers.chat import router as chat_router
from web_app.services.access_control import AccessControlService

settings = get_settings()
if settings.web_app_password and settings.session_secret_key == "change-me-in-production":
    raise RuntimeError("SESSION_SECRET_KEY must be set when WEB_APP_PASSWORD is set")

app = FastAPI(title="Local MCP RAG Assistant", version="0.2.0")

# Middleware stack (execution order: Session → Auth → App)
# add_middleware wraps in reverse order, so add Auth first, then Session
app.add_middleware(AuthEnforcementMiddleware)
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.session_secret_key,
    https_only=settings.session_https_only,
    same_site="lax",
)

# Mount static BEFORE adding auth middleware wrapper
app.mount("/static", StaticFiles(directory="static"), name="static")
app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(chat_router)

# Initialize access control database on startup
acl = AccessControlService(db_path=settings.access_control_db)
acl.init_db()


@app.get("/")
def root() -> RedirectResponse:
    return RedirectResponse(url="/login", status_code=302)
