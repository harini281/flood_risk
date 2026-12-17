import re
import secrets
from typing import Any, Literal

from email_validator import EmailNotValidError, validate_email
from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_session
from app.db_models import Location, Subscriber

router = APIRouter(prefix="/subscribers", tags=["subscribers"])

TELEGRAM_CHAT_ID = re.compile(r"^-?\d{1,20}$")


class SubscriberCreate(BaseModel):
    location_id: int
    channel: Literal["telegram", "email"]
    contact: str = Field(..., min_length=1, max_length=320)
    language: Literal["en", "ta", "si"] = "en"

    @model_validator(mode="after")
    def check_contact(self) -> "SubscriberCreate":
        contact = self.contact.strip()
        if self.channel == "email":
            try:
                # No DNS lookup: keeps validation fast and testable offline.
                # email-validator only lowercases the domain; lowercase the whole
                # address so "A.B@x.com" and "a.b@x.com" count as one subscriber.
                contact = validate_email(contact, check_deliverability=False).normalized.lower()
            except EmailNotValidError as exc:
                raise ValueError(f"Invalid email address: {exc}") from exc
        elif not TELEGRAM_CHAT_ID.match(contact):
            raise ValueError("Telegram contact must be a numeric chat id")
        self.contact = contact
        return self


def _subscriber_out(sub: Subscriber, include_token: bool = False) -> dict[str, Any]:
    out = {
        "id": sub.id,
        "location_id": sub.location_id,
        "channel": sub.channel,
        "contact": sub.contact,
        "language": sub.language,
        "active": sub.active,
        "created_at": sub.created_at.isoformat(),
    }
    if include_token:
        out["unsubscribe_token"] = sub.unsubscribe_token
    return out


def require_admin(x_admin_token: str | None = Header(None)) -> None:
    """Allow only requests whose X-Admin-Token matches ADMIN_TOKEN."""
    configured = settings.admin_token
    if not configured or configured.startswith("change-me"):
        raise HTTPException(status_code=403, detail="Admin access is not configured")
    if not x_admin_token:
        raise HTTPException(status_code=401, detail="Missing X-Admin-Token header")
    if not secrets.compare_digest(x_admin_token.encode(), configured.encode()):
        raise HTTPException(status_code=403, detail="Invalid admin token")


@router.post("", status_code=status.HTTP_201_CREATED)
async def subscribe(
    body: SubscriberCreate, session: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    """Subscribe to alerts for a location. Returns the unsubscribe token."""
    if await session.get(Location, body.location_id) is None:
        raise HTTPException(status_code=404, detail=f"Location {body.location_id} not found")

    existing = (
        await session.execute(
            select(Subscriber).where(
                Subscriber.location_id == body.location_id,
                Subscriber.channel == body.channel,
                Subscriber.contact == body.contact,
            )
        )
    ).scalar_one_or_none()

    if existing is not None:
        if existing.active:
            raise HTTPException(status_code=409, detail="Already subscribed")
        # Re-subscribing after unsubscribing: reactivate with a fresh token.
        existing.active = True
        existing.language = body.language
        existing.unsubscribe_token = secrets.token_urlsafe(32)
        await session.commit()
        await session.refresh(existing)
        return _subscriber_out(existing, include_token=True)

    sub = Subscriber(
        location_id=body.location_id,
        channel=body.channel,
        contact=body.contact,
        language=body.language,
        active=True,
        unsubscribe_token=secrets.token_urlsafe(32),
    )
    session.add(sub)
    try:
        await session.commit()
    except IntegrityError as exc:  # two identical requests at the same time
        await session.rollback()
        raise HTTPException(status_code=409, detail="Already subscribed") from exc
    await session.refresh(sub)
    return _subscriber_out(sub, include_token=True)


@router.delete("/unsubscribe/{token}")
async def unsubscribe(token: str, session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    """Deactivate the subscription that owns this token."""
    sub = (
        await session.execute(select(Subscriber).where(Subscriber.unsubscribe_token == token))
    ).scalar_one_or_none()
    if sub is None:
        raise HTTPException(status_code=404, detail="Unknown unsubscribe token")
    sub.active = False
    await session.commit()
    return {"unsubscribed": True, "location_id": sub.location_id, "channel": sub.channel}


@router.get("", dependencies=[Depends(require_admin)])
async def list_subscribers(session: AsyncSession = Depends(get_session)) -> list[dict[str, Any]]:
    """All subscribers (admin only). Unsubscribe tokens are never listed."""
    rows = (await session.execute(select(Subscriber).order_by(Subscriber.id))).scalars().all()
    return [_subscriber_out(s) for s in rows]
