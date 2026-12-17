from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.alerts.telegram import TelegramError, TelegramNotConfiguredError, fetch_recent_chats
from app.auth import require_admin
from app.db import get_session
from app.db_models import Location, Subscriber
from app.services.alert_service import run_alert_check, send_test_alert

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


class TestAlertRequest(BaseModel):
    subscriber_id: int


@router.get("/telegram/chats")
async def telegram_chats() -> list[dict[str, Any]]:
    """Who wrote to the bot recently, to find a chat id. Send the bot a message first."""
    try:
        return await fetch_recent_chats()
    except TelegramNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except TelegramError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/alerts/run")
async def run_alerts(session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    """Check every watched location now and send any alerts that are due."""
    try:
        return await run_alert_check(session)
    except TelegramNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/alerts/test")
async def test_alert(
    body: TestAlertRequest, session: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    """Send a clearly marked test message to one subscriber."""
    sub = await session.get(Subscriber, body.subscriber_id)
    if sub is None:
        raise HTTPException(status_code=404, detail=f"Subscriber {body.subscriber_id} not found")
    if sub.channel != "telegram" or not sub.active:
        raise HTTPException(status_code=409, detail="Not an active Telegram subscriber")
    loc = await session.get(Location, sub.location_id)
    try:
        row = await send_test_alert(session, sub, loc)
    except TelegramNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if row.status == "failed":
        raise HTTPException(status_code=502, detail=row.error)
    return {"subscriber_id": sub.id, "kind": row.kind, "status": row.status}
