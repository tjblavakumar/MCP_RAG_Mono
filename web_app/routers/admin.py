import threading
import uuid
from typing import Any

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates

from web_app.config import get_settings
from web_app.services.access_control import AccessControlService
from web_app.services.mcp_client import MCPClient, MCPClientError

router = APIRouter(tags=["admin"])
templates = Jinja2Templates(directory="templates")
settings = get_settings()
client = MCPClient()
acl = AccessControlService(db_path=settings.access_control_db)

# In-memory job tracker for ingestion progress
_jobs: dict[str, dict[str, Any]] = {}


def _mcp_error_response(exc: MCPClientError) -> JSONResponse:
    return JSONResponse(
        {"error": exc.message, "details": exc.details},
        status_code=exc.status_code,
    )


def _run_ingest_job(job_id: str, items: list[dict[str, Any]]) -> None:
    job = _jobs[job_id]
    total = len(items)
    results: list[Any] = []
    try:
        for i, item in enumerate(items):
            job["doc_current"] = i + 1
            job["label"] = f"Ingesting document {i + 1} of {total}: {item.get('doc_name', '')}"
            inferred_name = item["href"].split("/")[-1] if item.get("href") else "document"
            result = client.call_tool(
                "kb_ingest_url",
                {"data": {"href": item["href"], "doc_name": item.get("doc_name") or inferred_name}},
            )
            results.append(result)
        job["status"] = "done"
        job["label"] = "Ingestion complete"
        job["results"] = results
    except MCPClientError as exc:
        job["status"] = "error"
        job["label"] = f"Failed: {exc.message}"
        job["error"] = exc.message
    except Exception as exc:
        job["status"] = "error"
        job["label"] = f"Failed: {exc}"
        job["error"] = str(exc)


@router.get("/admin", response_class=HTMLResponse)
def admin_dashboard(request: Request) -> HTMLResponse:
    return templates.TemplateResponse("admin/dashboard.html", {"request": request})


@router.get("/admin/url-picker", response_class=HTMLResponse)
def admin_url_picker(request: Request) -> HTMLResponse:
    return templates.TemplateResponse("admin/url_picker.html", {"request": request})


@router.get("/admin/kb-manager", response_class=HTMLResponse)
def admin_kb_manager(request: Request) -> HTMLResponse:
    return templates.TemplateResponse("admin/kb_manager.html", {"request": request})


@router.post("/api/admin/extract-links")
def extract_links(url: str = Form(...)) -> JSONResponse:
    try:
        result = client.call_tool("url_extract_links", {"data": {"url": url}})
        return JSONResponse(result)
    except MCPClientError as exc:
        return _mcp_error_response(exc)


@router.post("/api/admin/ingest-urls")
def ingest_urls(payload: dict) -> JSONResponse:
    items = payload.get("items", [])
    if not items:
        return JSONResponse({"error": "No items provided"}, status_code=400)

    job_id = str(uuid.uuid4())
    _jobs[job_id] = {
        "status": "running",
        "total": len(items),
        "current": 0,
        "label": "Starting ingestion...",
        "results": [],
        "error": None,
    }
    thread = threading.Thread(target=_run_ingest_job, args=(job_id, items), daemon=True)
    thread.start()
    return JSONResponse({"job_id": job_id})


@router.get("/api/admin/ingest-status/{job_id}")
def ingest_status(job_id: str) -> JSONResponse:
    job = _jobs.get(job_id)
    if not job:
        return JSONResponse({"error": "Job not found"}, status_code=404)

    resp: dict[str, Any] = {
        "status": job["status"],
        "label": job["label"],
    }

    if job["status"] == "running":
        # Fetch real-time chunk-level progress from MCP server
        try:
            import httpx
            with httpx.Client(timeout=5.0) as http:
                mcp_progress = http.get(f"{settings.mcp_server_base_url}/progress").json()
            resp["current"] = mcp_progress.get("current", 0)
            resp["total"] = mcp_progress.get("total", 0)
            resp["percent"] = mcp_progress.get("percent", 0)
            resp["label"] = mcp_progress.get("label") or job["label"]
        except Exception:
            resp["current"] = 0
            resp["total"] = 0
            resp["percent"] = 0
    elif job["status"] == "done":
        resp["percent"] = 100
        resp["results"] = job["results"]
        del _jobs[job_id]
    elif job["status"] == "error":
        resp["percent"] = 0
        resp["error"] = job["error"]
        del _jobs[job_id]

    return JSONResponse(resp)


@router.post("/api/admin/upload-file")
async def upload_file(file: UploadFile = File(...), doc_name: str = Form("")) -> JSONResponse:
    safe_name = file.filename or "uploaded_file"
    out_path = settings.upload_path / safe_name

    content = await file.read()
    max_size_bytes = settings.max_upload_mb * 1024 * 1024
    if len(content) > max_size_bytes:
        return JSONResponse({"error": f"File exceeds {settings.max_upload_mb} MB"}, status_code=400)

    out_path.write_bytes(content)
    chosen_name = doc_name.strip() if doc_name.strip() else safe_name
    try:
        result = client.call_tool("kb_ingest_local", {"data": {"file_path": str(out_path), "doc_name": chosen_name}})
        return JSONResponse(result)
    except MCPClientError as exc:
        return _mcp_error_response(exc)


@router.get("/api/admin/kb-docs")
def list_kb_docs() -> JSONResponse:
    try:
        result = client.call_tool("kb_list_docs", {"data": {}})
        return JSONResponse(result)
    except MCPClientError as exc:
        return _mcp_error_response(exc)


@router.delete("/api/admin/kb-docs/{doc_id}")
def delete_kb_doc(doc_id: str) -> JSONResponse:
    try:
        result = client.call_tool("kb_delete_doc", {"data": {"doc_id": doc_id}})
        # Cascade: remove all permissions for this document
        acl.delete_doc_permissions(doc_id)
        return JSONResponse(result)
    except MCPClientError as exc:
        return _mcp_error_response(exc)


@router.get("/api/admin/mcp-status")
def mcp_status() -> JSONResponse:
    try:
        health = client.health()
        manifest = client.get_resource("server-manifest")
        kb_health_result = client.call_tool("kb_health", {"data": {}})
        return JSONResponse({"health": health, "manifest": manifest, "kb": kb_health_result})
    except MCPClientError as exc:
        return _mcp_error_response(exc)


# ── User Management ──────────────────────────────────────────────


@router.get("/admin/user-manager", response_class=HTMLResponse)
def admin_user_manager(request: Request) -> HTMLResponse:
    return templates.TemplateResponse("admin/user_manager.html", {"request": request})


@router.get("/api/admin/users")
def list_users() -> JSONResponse:
    users = acl.list_users()
    return JSONResponse({"users": users})


@router.post("/api/admin/users")
def create_user(payload: dict) -> JSONResponse:
    user_id = (payload.get("user_id") or "").strip()
    group_name = (payload.get("group_name") or "").strip()
    if not user_id:
        return JSONResponse({"detail": "user_id is required"}, status_code=400)
    try:
        user = acl.create_user(user_id=user_id, group_name=group_name)
        return JSONResponse(user, status_code=201)
    except ValueError as exc:
        return JSONResponse({"detail": str(exc)}, status_code=400)
    except FileExistsError as exc:
        return JSONResponse({"detail": str(exc)}, status_code=409)


@router.delete("/api/admin/users/{user_id}")
def delete_user(user_id: str) -> JSONResponse:
    deleted = acl.delete_user(user_id)
    if not deleted:
        return JSONResponse({"detail": "User not found"}, status_code=404)
    return JSONResponse({"status": "deleted", "user_id": user_id})


# ── Permission Management ────────────────────────────────────────


@router.get("/api/admin/permissions/{group_name}")
def get_group_permissions(group_name: str) -> JSONResponse:
    doc_ids = acl.get_group_permissions(group_name)
    return JSONResponse({"group_name": group_name, "doc_ids": doc_ids})


@router.post("/api/admin/permissions")
def grant_permission(payload: dict) -> JSONResponse:
    group_name = (payload.get("group_name") or "").strip()
    doc_id = (payload.get("doc_id") or "").strip()
    if not group_name or not doc_id:
        return JSONResponse({"detail": "group_name and doc_id are required"}, status_code=400)
    # Validate group exists
    try:
        perm = acl.grant_permission(group_name=group_name, doc_id=doc_id)
        return JSONResponse(perm, status_code=201)
    except LookupError as exc:
        return JSONResponse({"detail": str(exc)}, status_code=404)


@router.delete("/api/admin/permissions/{group_name}/{doc_id}")
def revoke_permission(group_name: str, doc_id: str) -> JSONResponse:
    revoked = acl.revoke_permission(group_name=group_name, doc_id=doc_id)
    if not revoked:
        return JSONResponse({"detail": "Permission not found"}, status_code=404)
    return JSONResponse({"status": "revoked", "group_name": group_name, "doc_id": doc_id})


@router.get("/api/admin/doc-permissions/{doc_id}")
def get_doc_permissions(doc_id: str) -> JSONResponse:
    groups = acl.get_doc_permissions(doc_id)
    return JSONResponse({"doc_id": doc_id, "groups": groups})
