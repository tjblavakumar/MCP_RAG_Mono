from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from web_app.config import get_settings
from web_app.services.access_control import AccessControlService

router = APIRouter(tags=["auth"])
templates = Jinja2Templates(directory="templates")
settings = get_settings()
acl = AccessControlService(db_path=settings.access_control_db)


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse("login.html", {"request": request, "error": None})


@router.post("/login", response_model=None)
def login_submit(request: Request, user_id: str = Form(...)):
    user_id = user_id.strip()
    user = acl.get_user(user_id)
    if not user:
        return templates.TemplateResponse(
            "login.html",
            {"request": request, "error": "User ID not found. Please try again."},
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
