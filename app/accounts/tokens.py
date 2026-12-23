"""Single-use codes for emailed links and the Telegram link."""

from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts.security import new_token, token_hash
from app.config import settings
from app.db_models import User, UserToken, utcnow

VERIFY_EMAIL = "verify_email"
RESET_PASSWORD = "reset_password"
LINK_TELEGRAM = "link_telegram"


async def issue(db: AsyncSession, user: User, purpose: str, nbytes: int = 32) -> str:
    """A new code; any earlier unused code for the same purpose stops working."""
    now = utcnow()
    await db.execute(
        update(UserToken)
        .where(UserToken.user_id == user.id, UserToken.purpose == purpose, UserToken.used_at.is_(None))
        .values(used_at=now)
    )
    raw = new_token(nbytes)
    db.add(
        UserToken(
            user_id=user.id,
            purpose=purpose,
            token_hash=token_hash(raw),
            expires_at=now + timedelta(minutes=settings.email_link_minutes),
        )
    )
    await db.flush()
    return raw


async def consume(db: AsyncSession, raw: str, purpose: str) -> User | None:
    """The user the code belongs to, marking it used; None if unknown, used or expired."""
    if not raw or len(raw) > 100:
        return None
    row = (
        await db.execute(
            select(UserToken).where(UserToken.token_hash == token_hash(raw), UserToken.purpose == purpose)
        )
    ).scalar_one_or_none()
    now = utcnow()
    if row is None or row.used_at is not None or row.expires_at <= now:
        return None
    row.used_at = now
    return await db.get(User, row.user_id)
