"""Sign-in sessions, CSRF protection and the per-request user.

- The session cookie is httpOnly, SameSite=Lax, and Secure unless the API is on
  localhost. It holds a random token; the database keeps only its SHA-256.
- Every state-changing request from a signed-in browser must send the session's CSRF
  token in X-CSRF-Token. The page gets that token from sign-in or GET /auth/me and keeps
  it in memory only.
- State-changing requests that carry an Origin header must come from an allowed origin,
  which also covers sign-in and sign-up, before there is a session.
"""

import secrets
from dataclasses import dataclass
from datetime import timedelta

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts.security import new_token, token_hash
from app.config import settings
from app.db import get_session
from app.db_models import User, UserSession, utcnow

COOKIE_NAME = "flood_session"
CSRF_HEADER = "X-CSRF-Token"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


@dataclass
class Current:
    user: User
    session: UserSession


def _secure(request: Request) -> bool:
    """Secure cookies always in production; in development, except on localhost."""
    return settings.is_production or (request.url.hostname or "") not in LOCAL_HOSTS


def check_origin(request: Request) -> None:
    """Refuse state-changing requests sent by pages on other sites."""
    if request.method in SAFE_METHODS:
        return
    origin = request.headers.get("origin")
    if origin and origin not in settings.allowed_origins:
        raise HTTPException(status_code=403, detail="Request from a page that is not allowed")


async def start_session(db: AsyncSession, user: User, request: Request, response: Response) -> UserSession:
    token = new_token()
    row = UserSession(
        token_hash=token_hash(token),
        user_id=user.id,
        csrf_token=new_token(24),
        expires_at=utcnow() + timedelta(days=settings.session_days),
    )
    db.add(row)
    await db.flush()
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=int(settings.session_days * 86400),
        httponly=True,
        samesite="lax",
        secure=_secure(request),
        path="/",
    )
    return row


def clear_cookie(request: Request, response: Response) -> None:
    response.delete_cookie(COOKIE_NAME, path="/", httponly=True, samesite="lax", secure=_secure(request))


async def _lookup(request: Request, db: AsyncSession) -> Current | None:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None
    row = (
        await db.execute(select(UserSession).where(UserSession.token_hash == token_hash(token)))
    ).scalar_one_or_none()
    if row is None:
        return None
    if row.expires_at <= utcnow():
        await db.execute(delete(UserSession).where(UserSession.id == row.id))
        await db.commit()
        return None
    user = await db.get(User, row.user_id)
    return Current(user, row) if user else None


async def optional_user(request: Request, db: AsyncSession = Depends(get_session)) -> Current | None:
    return await _lookup(request, db)


async def require_user(request: Request, db: AsyncSession = Depends(get_session)) -> Current:
    """The signed-in user; 401 if none. Unsafe methods also need origin and CSRF checks."""
    check_origin(request)
    current = await _lookup(request, db)
    if current is None:
        raise HTTPException(status_code=401, detail="Please sign in")
    if request.method not in SAFE_METHODS:
        sent = request.headers.get(CSRF_HEADER, "")
        if not sent or not secrets.compare_digest(sent, current.session.csrf_token):
            raise HTTPException(status_code=403, detail="Missing or wrong CSRF token; reload the page")
    return current


async def end_session(db: AsyncSession, current: Current) -> None:
    await db.execute(delete(UserSession).where(UserSession.id == current.session.id))


async def end_other_sessions(db: AsyncSession, user_id: int, keep_id: int | None) -> None:
    query = delete(UserSession).where(UserSession.user_id == user_id)
    if keep_id is not None:
        query = query.where(UserSession.id != keep_id)
    await db.execute(query)
