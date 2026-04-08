from typing import Any

from fastapi import HTTPException, Request


def get_current_user(request: Request) -> dict[str, Any]:
    """Extract user_id and group from session. Raises 401 if missing."""
    user_id = request.session.get("user_id")
    group = request.session.get("group")
    if not user_id or not group:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return {"user_id": user_id, "group": group}


def require_admin(request: Request) -> dict[str, Any]:
    """Like get_current_user but also checks group == 'Admin'."""
    user = get_current_user(request)
    if user["group"] != "Admin":
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    return user
