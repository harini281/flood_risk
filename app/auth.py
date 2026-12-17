import secrets

from fastapi import Header, HTTPException

from app.config import settings


def require_admin(x_admin_token: str | None = Header(None)) -> None:
    """Allow only requests whose X-Admin-Token matches ADMIN_TOKEN."""
    configured = settings.admin_token
    if not configured or configured.startswith("change-me"):
        raise HTTPException(status_code=403, detail="Admin access is not configured")
    if not x_admin_token:
        raise HTTPException(status_code=401, detail="Missing X-Admin-Token header")
    if not secrets.compare_digest(x_admin_token.encode(), configured.encode()):
        raise HTTPException(status_code=403, detail="Invalid admin token")
