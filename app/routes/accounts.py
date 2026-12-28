"""Accounts: sign up, sign in and out, email verification, password reset, account page.

Sign in and sign up give the same answer whether or not the email has an account.
Passwords are only ever hashed (argon2id); they are never stored or logged.
"""

import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts import mailer, tokens
from app.accounts.telegram_login import TelegramLoginError, verify as verify_telegram_login
from app.accounts.security import hash_password, needs_rehash, password_problem, verify_password
from app.accounts.sessions import (
    Current,
    check_origin,
    clear_cookie,
    end_other_sessions,
    end_session,
    optional_user,
    require_user,
    start_session,
)
from app.config import settings
from app.db import get_session
from app.db_models import Subscriber, TelegramChat, Trip, User, utcnow
from app.ratelimit import RateLimit

router = APIRouter(tags=["accounts"])

EMAIL_PATTERN = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]+$")
BAD_LOGIN = "Email or password is incorrect."
SIGNED_UP = (
    "Thanks. We have sent a link to confirm your email address; it works for 30 minutes. "
    "You can sign in now."
)
RESET_SENT = "If that email has an account, we have sent a link to reset the password. It works for 30 minutes."
TOO_MANY = "Too many attempts. Please wait a few minutes and try again."

# Per client address and per email address.
signin_ip_limit = RateLimit(10, 60)
signin_email_limit = RateLimit(5, 15 * 60)
signup_ip_limit = RateLimit(5, 10 * 60)
forgot_ip_limit = RateLimit(5, 10 * 60)
forgot_email_limit = RateLimit(3, 60 * 60)
ALL_LIMITS = (signin_ip_limit, signin_email_limit, signup_ip_limit, forgot_ip_limit, forgot_email_limit)


def _limit(*checks: tuple[RateLimit, str]) -> None:
    for limit, key in checks:
        wait = limit.check(key)
        if wait is not None:
            raise HTTPException(
                status_code=429, detail=TOO_MANY, headers={"Retry-After": str(max(1, int(wait + 0.999)))}
            )


def _ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _normalise(email: str) -> str:
    return email.strip().lower()


def _check_password(password: str) -> None:
    problem = password_problem(password)
    if problem:
        raise HTTPException(status_code=422, detail=problem)


def _link(path: str, token: str) -> str:
    return f"{settings.dashboard_url.rstrip('/')}/#/{path}?token={token}"


def me_out(current: Current) -> dict[str, Any]:
    user = current.user
    return {
        "email": user.email,
        "email_verified": user.email_verified_at is not None,
        "telegram_linked": user.telegram_chat_id is not None,
        "created_at": user.created_at.isoformat(),
        "is_admin": user.is_admin and user.email_verified_at is not None,
        "csrf_token": current.session.csrf_token,
    }


class SignUp(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=200)


class SignIn(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=200)


class TokenIn(BaseModel):
    token: str = Field(max_length=200)


class EmailIn(BaseModel):
    email: str = Field(max_length=320)


class ResetIn(BaseModel):
    token: str = Field(max_length=200)
    password: str = Field(max_length=200)


class ChangePassword(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: str = Field(max_length=200)


class TelegramLoginData(BaseModel):
    """Exactly what Telegram's login widget passes to the page."""

    model_config = ConfigDict(extra="forbid")
    id: int
    first_name: str | None = Field(default=None, max_length=200)
    last_name: str | None = Field(default=None, max_length=200)
    username: str | None = Field(default=None, max_length=100)
    photo_url: str | None = Field(default=None, max_length=500)
    auth_date: int
    hash: str = Field(max_length=128)


class DeleteAccount(BaseModel):
    password: str = Field(max_length=200)


@router.post("/auth/signup", status_code=202)
async def signup(body: SignUp, request: Request, db: AsyncSession = Depends(get_session)) -> dict[str, str]:
    """Create an account and email a confirmation link. Same answer if the email is taken."""
    check_origin(request)
    _limit((signup_ip_limit, _ip(request)))
    email = _normalise(body.email)
    if not EMAIL_PATTERN.match(email):
        raise HTTPException(status_code=422, detail="Enter a valid email address.")
    _check_password(body.password)
    new_hash = hash_password(body.password)  # always, so both paths take as long
    existing = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if existing is not None:
        await mailer.send_already_registered_email(email)
        return {"message": SIGNED_UP}
    user = User(email=email, password_hash=new_hash)
    db.add(user)
    await db.flush()
    raw = await tokens.issue(db, user, tokens.VERIFY_EMAIL)
    await db.commit()
    await mailer.send_verify_email(email, _link("verify", raw))
    return {"message": SIGNED_UP}


@router.post("/auth/signin")
async def signin(
    body: SignIn, request: Request, response: Response, db: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    check_origin(request)
    email = _normalise(body.email)
    _limit((signin_ip_limit, _ip(request)), (signin_email_limit, email))
    user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if not verify_password(user.password_hash if user else None, body.password) or user is None:
        raise HTTPException(status_code=401, detail=BAD_LOGIN)
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
    row = await start_session(db, user, request, response)
    await db.commit()
    return me_out(Current(user, row))


@router.post("/auth/signout")
async def signout(
    request: Request, response: Response, current: Current = Depends(require_user),
    db: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    await end_session(db, current)
    await db.commit()
    clear_cookie(request, response)
    return {"message": "Signed out."}


@router.get("/auth/me")
async def me(current: Current | None = Depends(optional_user)) -> dict[str, Any]:
    """The signed-in user and the CSRF token for this session, or {"user": null}."""
    return {"user": me_out(current) if current else None}


@router.post("/auth/verify")
async def verify_email(body: TokenIn, request: Request, db: AsyncSession = Depends(get_session)) -> dict[str, str]:
    check_origin(request)
    user = await tokens.consume(db, body.token, tokens.VERIFY_EMAIL)
    if user is None:
        raise HTTPException(status_code=400, detail="This link has expired or was already used.")
    user.email_verified_at = user.email_verified_at or utcnow()
    await db.commit()
    return {"message": "Your email address is confirmed."}


@router.post("/auth/verify/resend", status_code=202)
async def resend_verification(
    current: Current = Depends(require_user), db: AsyncSession = Depends(get_session)
) -> dict[str, str]:
    _limit((forgot_email_limit, current.user.email))
    if current.user.email_verified_at is not None:
        return {"message": "Your email address is already confirmed."}
    raw = await tokens.issue(db, current.user, tokens.VERIFY_EMAIL)
    await db.commit()
    await mailer.send_verify_email(current.user.email, _link("verify", raw))
    return {"message": "We have sent a new link. It works for 30 minutes."}


@router.post("/auth/password/forgot", status_code=202)
async def forgot_password(body: EmailIn, request: Request, db: AsyncSession = Depends(get_session)) -> dict[str, str]:
    check_origin(request)
    email = _normalise(body.email)
    _limit((forgot_ip_limit, _ip(request)), (forgot_email_limit, email))
    user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if user is not None:
        raw = await tokens.issue(db, user, tokens.RESET_PASSWORD)
        await db.commit()
        await mailer.send_reset_email(email, _link("reset", raw))
    return {"message": RESET_SENT}


@router.post("/auth/password/reset")
async def reset_password(body: ResetIn, request: Request, db: AsyncSession = Depends(get_session)) -> dict[str, str]:
    """Set a new password from an emailed link. Signs out every browser."""
    check_origin(request)
    _check_password(body.password)
    user = await tokens.consume(db, body.token, tokens.RESET_PASSWORD)
    if user is None:
        raise HTTPException(status_code=400, detail="This link has expired or was already used.")
    user.password_hash = hash_password(body.password)
    # The link proves the address works.
    user.email_verified_at = user.email_verified_at or utcnow()
    await end_other_sessions(db, user.id, keep_id=None)
    await db.commit()
    return {"message": "Your password has been changed. Please sign in."}


@router.post("/me/password")
async def change_password(
    body: ChangePassword, current: Current = Depends(require_user), db: AsyncSession = Depends(get_session)
) -> dict[str, str]:
    """Change the password; signs out every other browser."""
    _limit((signin_email_limit, current.user.email))
    if not verify_password(current.user.password_hash, body.current_password):
        raise HTTPException(status_code=400, detail="Your current password is incorrect.")
    _check_password(body.new_password)
    current.user.password_hash = hash_password(body.new_password)
    await end_other_sessions(db, current.user.id, keep_id=current.session.id)
    await db.commit()
    return {"message": "Your password has been changed. Other browsers have been signed out."}


@router.post("/me/telegram/link")
async def telegram_link(current: Current = Depends(require_user), db: AsyncSession = Depends(get_session)) -> dict[str, str]:
    """A one-time t.me link that connects this account to a Telegram chat."""
    if current.user.email_verified_at is None:
        raise HTTPException(status_code=409, detail="Confirm your email address before linking Telegram.")
    raw = await tokens.issue(db, current.user, tokens.LINK_TELEGRAM, nbytes=24)
    await db.commit()
    return {
        "url": f"https://t.me/{settings.telegram_bot_username}?start=link_{raw}",
        "expires_in_minutes": str(int(settings.email_link_minutes)),
    }


@router.post("/me/telegram/unlink")
async def telegram_unlink(current: Current = Depends(require_user), db: AsyncSession = Depends(get_session)) -> dict[str, str]:
    current.user.telegram_chat_id = None
    await db.execute(update(Trip).where(Trip.user_id == current.user.id).values(alerts_enabled=False))
    await db.commit()
    return {"message": "Telegram is no longer linked. Trip alerts are off."}


@router.post("/me/delete")
async def delete_account(
    body: DeleteAccount, request: Request, response: Response,
    current: Current = Depends(require_user), db: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    """Delete the account and everything stored for it: sessions, codes, trips and stops,
    trip alerts, and the linked Telegram chat's subscriptions."""
    _limit((signin_email_limit, current.user.email))
    if not verify_password(current.user.password_hash, body.password):
        raise HTTPException(status_code=400, detail="Your password is incorrect.")
    chat_id = current.user.telegram_chat_id
    if chat_id:
        await db.execute(delete(Subscriber).where(Subscriber.channel == "telegram", Subscriber.contact == chat_id))
        await db.execute(delete(TelegramChat).where(TelegramChat.chat_id == chat_id))
    await db.execute(delete(User).where(User.id == current.user.id))  # cascades to the rest
    await db.commit()
    clear_cookie(request, response)
    return {"message": "Your account and its data have been deleted."}


# --- Log in with Telegram ---------------------------------------------------------------

NO_LINKED_ACCOUNT = (
    "No account is linked to this Telegram account yet. Sign in with your email, then use "
    "'Link Telegram' on your account page; after that you can log in with Telegram."
)


def _telegram_login_enabled() -> bool:
    return bool(settings.telegram_login_domain.strip())


def _checked_telegram_id(body: TelegramLoginData) -> str:
    if not _telegram_login_enabled():
        raise HTTPException(status_code=404, detail="Log in with Telegram is not enabled")
    data = body.model_dump(exclude_none=True)
    try:
        return str(verify_telegram_login(data, settings.telegram_bot_token.get_secret_value().strip()))
    except TelegramLoginError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


@router.get("/auth/config")
async def auth_config() -> dict[str, Any]:
    """What the sign-in page offers: Telegram login only when TELEGRAM_LOGIN_DOMAIN is set."""
    enabled = _telegram_login_enabled()
    return {"telegram_login": enabled, "telegram_bot": settings.telegram_bot_username if enabled else None}


@router.post("/auth/telegram")
async def telegram_login(
    body: TelegramLoginData, request: Request, response: Response, db: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    """Sign in with Telegram, only to an account that has already linked this Telegram account.

    Accounts are never matched by name or created here, so nobody can take over an
    account by logging in with a Telegram account that was not linked to it.
    """
    check_origin(request)
    _limit((signin_ip_limit, _ip(request)))
    telegram_id = _checked_telegram_id(body)
    user = (await db.execute(select(User).where(User.telegram_chat_id == telegram_id))).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=404, detail=NO_LINKED_ACCOUNT)
    row = await start_session(db, user, request, response)
    await db.commit()
    return me_out(Current(user, row))


@router.post("/me/telegram/widget")
async def telegram_widget_link(
    body: TelegramLoginData, current: Current = Depends(require_user), db: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    """Link Telegram from the account page with the login widget (signed in, email confirmed).

    The signed widget data proves the Telegram account; the session proves the email
    account. A Telegram account linked elsewhere moves here, as with the bot's link.
    """
    if current.user.email_verified_at is None:
        raise HTTPException(status_code=409, detail="Confirm your email address before linking Telegram.")
    telegram_id = _checked_telegram_id(body)
    await db.execute(
        update(User).where(User.telegram_chat_id == telegram_id, User.id != current.user.id).values(telegram_chat_id=None)
    )
    await db.flush()
    current.user.telegram_chat_id = telegram_id
    await db.commit()
    return me_out(current)
