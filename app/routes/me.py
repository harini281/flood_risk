"""A signed-in user's own places, warnings and Telegram alerts. Private to their owner.

Every route needs a session; changes also need the CSRF header (require_user checks it).
"""

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts.sessions import Current, require_user
from app.alerts.telegram import TelegramError, TelegramNotConfiguredError, is_configured, send_message, welcome_buttons
from app.alerts.templates import build_test_message, country_hint_for
from app.db import get_session
from app.db_models import PlaceAlertSent, TelegramChat, Trip, UserPlace, utcnow
from app.ratelimit import RateLimit
from app.services.place_service import MAX_PLACES_PER_USER, PROVIDER_ERRORS, place_highest, round_coord, user_warnings

router = APIRouter(prefix="/me", tags=["me"])

warnings_limit = RateLimit(20, 60)
test_message_limit = RateLimit(3, 60)


def today_utc() -> date:
    return utcnow().date()


def _limited(limit: RateLimit, key: str) -> None:
    wait = limit.check(key)
    if wait is not None:
        raise HTTPException(
            status_code=429, detail="Too many requests. Please wait a minute and try again.",
            headers={"Retry-After": str(max(1, int(wait + 0.999)))},
        )


class PlaceIn(BaseModel):
    label: str = Field(..., min_length=1, max_length=60)
    lat: float = Field(..., ge=-90, le=90)
    lon: float = Field(..., ge=-180, le=180)
    river_lat: float | None = Field(None, ge=-90, le=90)
    river_lon: float | None = Field(None, ge=-180, le=180)

    @field_validator("label")
    @classmethod
    def tidy_label(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("Give the place a name, such as Home or Work")
        return value

    @model_validator(mode="after")
    def river_complete(self) -> "PlaceIn":
        if (self.river_lat is None) != (self.river_lon is None):
            raise ValueError("Give both river_lat and river_lon, or neither")
        return self


class PlaceUpdate(BaseModel):
    label: str | None = Field(None, min_length=1, max_length=60)
    alerts_enabled: bool | None = None


def _place_out(p: UserPlace) -> dict[str, Any]:
    return {
        "id": p.id, "label": p.label, "lat": p.lat, "lon": p.lon,
        "river_lat": p.river_lat, "river_lon": p.river_lon, "alerts_enabled": p.alerts_enabled,
    }


async def _own_place(db: AsyncSession, current: Current, place_id: int) -> UserPlace:
    place = await db.get(UserPlace, place_id)
    if place is None or place.user_id != current.user.id:  # someone else's place looks the same as none
        raise HTTPException(status_code=404, detail="Place not found")
    return place


@router.get("/places")
async def list_places(current: Current = Depends(require_user), db: AsyncSession = Depends(get_session)) -> list[dict[str, Any]]:
    rows = await db.execute(select(UserPlace).where(UserPlace.user_id == current.user.id).order_by(UserPlace.id))
    return [_place_out(p) for p in rows.scalars()]


@router.get("/places/outlook")
async def places_outlook(current: Current = Depends(require_user), db: AsyncSession = Depends(get_session)) -> list[dict[str, Any]]:
    """Each saved place with its highest level in the next 7 days (None when unavailable)."""
    _limited(warnings_limit, f"user:{current.user.id}")
    rows = (await db.execute(select(UserPlace).where(UserPlace.user_id == current.user.id).order_by(UserPlace.id))).scalars()
    out = []
    for place in rows:
        try:
            best = await place_highest(db, place)
        except PROVIDER_ERRORS:
            best = None
        out.append({
            **_place_out(place),
            "level": best["level"] if best else None,
            "date": best["date"] if best else None,
            "followed_lat": best["river_lat"] if best else None,
            "followed_lon": best["river_lon"] if best else None,
        })
    return out


@router.post("/places", status_code=201)
async def save_place(
    body: PlaceIn, current: Current = Depends(require_user), db: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    """Save a place. Its position is rounded to about 1 km before it is stored."""
    count = await db.scalar(select(func.count()).select_from(UserPlace).where(UserPlace.user_id == current.user.id))
    if (count or 0) >= MAX_PLACES_PER_USER:
        raise HTTPException(status_code=409, detail=f"You can save up to {MAX_PLACES_PER_USER} places. Remove one first.")
    place = UserPlace(
        user_id=current.user.id, label=body.label, lat=round_coord(body.lat), lon=round_coord(body.lon),
        river_lat=body.river_lat, river_lon=body.river_lon, alerts_enabled=True, created_at=utcnow(),
    )
    db.add(place)
    await db.commit()
    await db.refresh(place)
    return _place_out(place)


@router.patch("/places/{place_id}")
async def change_place(
    place_id: int, body: PlaceUpdate, current: Current = Depends(require_user), db: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    place = await _own_place(db, current, place_id)
    if body.label is not None:
        label = " ".join(body.label.split())
        if not label:
            raise HTTPException(status_code=422, detail="Give the place a name, such as Home or Work")
        place.label = label
    if body.alerts_enabled is not None:
        place.alerts_enabled = body.alerts_enabled
    await db.commit()
    return _place_out(place)


@router.delete("/places/{place_id}", status_code=204)
async def delete_place(place_id: int, current: Current = Depends(require_user), db: AsyncSession = Depends(get_session)) -> None:
    place = await _own_place(db, current, place_id)
    await db.delete(place)
    await db.commit()


@router.get("/warnings")
async def warnings(current: Current = Depends(require_user), db: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    """Saved places and trip stops at Elevated or above in the next 7 days, worst first."""
    _limited(warnings_limit, f"user:{current.user.id}")
    return await user_warnings(db, current.user, today_utc())


@router.get("/telegram")
async def telegram_status(current: Current = Depends(require_user), db: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    """Whether Telegram is connected, and which places and trips send alerts there."""
    chat_id = current.user.telegram_chat_id
    chat = await db.get(TelegramChat, chat_id) if chat_id else None
    places = (await db.execute(select(UserPlace).where(UserPlace.user_id == current.user.id).order_by(UserPlace.id))).scalars()
    trips = (await db.execute(select(Trip).where(Trip.user_id == current.user.id).order_by(Trip.id))).scalars()
    return {
        "ready": is_configured(),
        "connected": chat_id is not None,
        "first_name": chat.first_name if chat else None,
        "email_verified": current.user.email_verified_at is not None,
        "places": [{"id": p.id, "label": p.label, "alerts_enabled": p.alerts_enabled} for p in places],
        "trips": [{"id": t.id, "name": t.name, "alerts_enabled": t.alerts_enabled} for t in trips],
    }


@router.post("/telegram/test")
async def telegram_test(current: Current = Depends(require_user), db: AsyncSession = Depends(get_session)) -> dict[str, str]:
    """Send the TEST message to the linked chat, so people can see alerts arrive."""
    chat_id = current.user.telegram_chat_id
    if chat_id is None:
        raise HTTPException(status_code=409, detail="Connect Telegram first.")
    _limited(test_message_limit, f"user:{current.user.id}")
    first = (await db.execute(select(UserPlace).where(UserPlace.user_id == current.user.id).order_by(UserPlace.id))).scalars().first()
    name = first.label if first else "your places"
    hint = country_hint_for(first.lat, first.lon) if first else None
    try:
        await send_message(chat_id, build_test_message(name, hint, "en"), buttons=welcome_buttons())
    except TelegramNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail="Telegram is not set up on this server yet.") from exc
    except TelegramError as exc:
        raise HTTPException(status_code=502, detail="Telegram did not accept the message. Try again in a minute.") from exc
    if first:
        db.add(PlaceAlertSent(place_id=first.id, level="Low", risk_date=today_utc(), kind="test", status="sent", sent_at=utcnow()))
        await db.commit()
    return {"message": "Test message sent. Check your Telegram chat."}
