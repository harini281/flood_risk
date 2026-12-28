"""Who may use admin endpoints: a signed-in admin account, or the server's own ADMIN_TOKEN.

People sign in with an account marked is_admin (see app/accounts/make_admin.py). ADMIN_TOKEN
is for scripts on the server, sent as X-Admin-Token; the dashboard never asks for it.
"""

import secrets

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts.sessions import require_user
from app.config import settings
from app.db import get_session


def _check_token(sent: str) -> None:
    configured = settings.admin_token
    if not configured or configured.startswith("change-me"):
        raise HTTPException(status_code=403, detail="Admin access is not configured")
    if not secrets.compare_digest(sent.encode(), configured.encode()):
        raise HTTPException(status_code=403, detail="Invalid admin token")


async def require_admin(
    request: Request, x_admin_token: str | None = Header(None), db: AsyncSession = Depends(get_session)
) -> None:
    """401 when signed out, 403 for everyone who is not an admin. Changes also need the CSRF header."""
    if x_admin_token is not None:  # scripts on the server
        _check_token(x_admin_token)
        return
    current = await require_user(request, db)
    if not current.user.is_admin or current.user.email_verified_at is None:
        raise HTTPException(status_code=403, detail="This page is for administrators only.")


async def require_server_key(
    request: Request, x_admin_token: str | None = Header(None), db: AsyncSession = Depends(get_session)
) -> None:
    """For the few endpoints that return people's contacts: only the server's ADMIN_TOKEN, so
    no administrator account can read them."""
    await require_admin(request, x_admin_token, db)
    if x_admin_token is None:
        raise HTTPException(status_code=403, detail="This needs the server's own key, not an account.")
