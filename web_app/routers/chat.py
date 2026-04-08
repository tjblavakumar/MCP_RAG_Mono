from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates

from web_app.config import get_settings
from web_app.dependencies import get_current_user
from web_app.services.access_control import AccessControlService
from web_app.services.mcp_client import MCPClient, MCPClientError

router = APIRouter(tags=["chat"])
templates = Jinja2Templates(directory="templates")

settings = get_settings()
client = MCPClient()
acl = AccessControlService(db_path=settings.access_control_db)


@router.get("/chat", response_class=HTMLResponse)
def chat_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse("chat.html", {"request": request})


@router.post("/api/chat")
def chat(payload: dict, request: Request) -> JSONResponse:
    question = (payload.get("question") or "").strip()
    if not question:
        return JSONResponse({"error": "Question is required"}, status_code=400)

    user = get_current_user(request)
    
    # For Admin users, fetch all documents from MCP server
    all_doc_ids = None
    if user["group"] == "Admin":
        try:
            docs_response = client.list_documents()
            all_doc_ids = [doc["doc_id"] for doc in docs_response.get("documents", [])]
        except MCPClientError:
            pass  # Fall back to permission-based access
    
    allowed_doc_ids = acl.get_allowed_doc_ids(user["group"], all_doc_ids=all_doc_ids)

    if not allowed_doc_ids:
        return JSONResponse({
            "answer": "No documents are accessible to your group.",
            "confidence": "high",
            "sources": [],
            "follow_up_suggestions": [],
            "citations": [],
            "context_used": [],
        })

    try:
        result = client.chat_structured(
            question=question,
            top_k=settings.top_k,
            doc_ids=allowed_doc_ids,
        )
        return JSONResponse(result)
    except MCPClientError as exc:
        return JSONResponse(
            {"error": exc.message, "details": exc.details},
            status_code=exc.status_code,
        )
