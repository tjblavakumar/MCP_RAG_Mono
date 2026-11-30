import hmac
import logging
import time

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from web_app.config import get_settings
from web_app.services.access_control import AccessControlService

router = APIRouter(tags=["auth"])
templates = Jinja2Templates(directory="templates")
logger = logging.getLogger("web_app.auth")
settings = get_settings()
if not settings.web_app_password:
    logger.warning("WEB_APP_PASSWORD is not set: login needs only a user ID (local development only)")
MAX_PASSWORD_CHARS = 256
MAX_USER_ID_CHARS = 64
BAD_LOGIN = "User ID or password is incorrect."
acl = AccessControlService(db_path=settings.access_control_db)


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        "login.html",
        {"request": request, "error": None, "password_required": bool(settings.web_app_password)},
    )


def _password_ok(supplied: str) -> bool:
    expected = settings.web_app_password
    if not expected:
        return True
    if len(supplied) > MAX_PASSWORD_CHARS:
        return False
    return hmac.compare_digest(supplied.encode("utf-8"), expected.encode("utf-8"))


@router.post("/login", response_model=None)
def login_submit(request: Request, user_id: str = Form(...), password: str = Form("")):
    user_id = user_id.strip()
    password_required = bool(settings.web_app_password)
    if password_required:
        user = acl.get_user(user_id) if 0 < len(user_id) <= MAX_USER_ID_CHARS else None
        if not user or not _password_ok(password):
            logger.info("login refused for user_id=%s", user_id[:MAX_USER_ID_CHARS])
            time.sleep(0.5)
            return templates.TemplateResponse(
                "login.html",
                {"request": request, "error": BAD_LOGIN, "password_required": True},
                status_code=200,
            )
    else:
        user = acl.get_user(user_id)
    if not user:
        return templates.TemplateResponse(
            "login.html",
            {"request": request, "error": "User ID not found. Please try again.", "password_required": False},
            status_code=200,
        )
    request.session["user_id"] = user["user_id"]
    request.session["group"] = user["group_name"]
    if user["group_name"] == "Admin":
        return RedirectResponse(url="/admin", status_code=303)
    return RedirectResponse(url="/chat", status_code=303)


@router.post("/logout")
def logout(request: Request) -> RedirectResponse:
    request.session.clear()
    return RedirectResponse(url="/login", status_code=303)
