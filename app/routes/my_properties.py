"""A signed-in user's saved properties and their flood reports. Private to their owner.

A report is a full property check, made by this server and kept as it was that day. The
page never sends results in, so a saved report cannot be made up.
"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts.sessions import Current, require_user
from app.alerts.authorities import UNITED_STATES, country_hint_for
from app.db import get_session
from app.db_models import PropertyReport, SavedProperty, utcnow
from app.property import service
from app.ratelimit import RateLimit
from app.routes.me import _limited

MAX_PROPERTIES = 10
MAX_REPORTS = 10  # per property; the oldest goes first
check_limit = RateLimit(6, 60)

router = APIRouter(prefix="/me/properties", tags=["my properties"])


class PropertyIn(BaseModel):
    address: str = Field(min_length=1, max_length=200)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)

    @field_validator("address")
    @classmethod
    def tidy(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("Give the property an address or a name")
        return value


def _report_out(r: PropertyReport) -> dict[str, Any]:
    return {"id": r.id, "score": r.score, "band": r.band, "zone": r.zone, "created_at": r.created_at.isoformat()}


def _property_out(p: SavedProperty, reports: list[PropertyReport]) -> dict[str, Any]:
    return {
        "id": p.id, "address": p.address, "lat": p.lat, "lon": p.lon, "created_at": p.created_at.isoformat(),
        "reports": [_report_out(r) for r in reports],
    }


async def _own(db: AsyncSession, current: Current, property_id: int) -> SavedProperty:
    row = await db.get(SavedProperty, property_id)
    if row is None or row.user_id != current.user.id:  # someone else's looks the same as none
        raise HTTPException(status_code=404, detail="That saved property was not found.")
    return row


async def _reports(db: AsyncSession, property_id: int) -> list[PropertyReport]:
    query = select(PropertyReport).where(PropertyReport.property_id == property_id).order_by(PropertyReport.id.desc())
    return list((await db.scalars(query)).all())


def _make_report(property_id: int, result: dict[str, Any]) -> PropertyReport:
    zone = (result["layers"]["fema_zone"]["data"] or {}).get("zone")
    exposure = result["exposure"]
    return PropertyReport(
        property_id=property_id, score=exposure["value"], band=exposure["band"], zone=zone,
        result=jsonable_encoder(result), created_at=utcnow(),
    )


@router.get("")
async def list_properties(
    current: Current = Depends(require_user), db: AsyncSession = Depends(get_session)
) -> list[dict[str, Any]]:
    mine = select(SavedProperty).where(SavedProperty.user_id == current.user.id).order_by(SavedProperty.id.desc())
    return [_property_out(p, await _reports(db, p.id)) for p in (await db.scalars(mine)).all()]


@router.post("", status_code=201)
async def save_property(
    body: PropertyIn, current: Current = Depends(require_user), db: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    """Save a property together with its first report."""
    user_id, lat, lon = current.user.id, round(body.lat, 5), round(body.lon, 5)
    if country_hint_for(lat, lon) != UNITED_STATES:
        raise HTTPException(status_code=422, detail="Property checks cover the United States only.")
    mine = select(func.count()).select_from(SavedProperty).where(SavedProperty.user_id == user_id)
    if await db.scalar(mine.where(SavedProperty.lat == lat, SavedProperty.lon == lon)):
        raise HTTPException(status_code=409, detail="You have already saved this property.")
    if (await db.scalar(mine) or 0) >= MAX_PROPERTIES:
        raise HTTPException(status_code=409, detail=f"You can save up to {MAX_PROPERTIES} properties. Remove one first.")
    _limited(check_limit, f"user:{user_id}")
    result = await service.assess(db, lat, lon)
    row = SavedProperty(user_id=user_id, address=body.address, lat=lat, lon=lon, created_at=utcnow())
    db.add(row)
    try:
        await db.flush()
    except IntegrityError as exc:  # pressed twice at the same moment
        await db.rollback()
        raise HTTPException(status_code=409, detail="You have already saved this property.") from exc
    report = _make_report(row.id, result)
    db.add(report)
    await db.commit()
    return _property_out(row, [report])


@router.delete("/{property_id}", status_code=204)
async def remove_property(
    property_id: int, current: Current = Depends(require_user), db: AsyncSession = Depends(get_session)
) -> None:
    await db.delete(await _own(db, current, property_id))
    await db.commit()


@router.post("/{property_id}/reports", status_code=201)
async def check_again(
    property_id: int, current: Current = Depends(require_user), db: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    """Run the check again and keep it as a new report."""
    row = await _own(db, current, property_id)
    _limited(check_limit, f"user:{current.user.id}")
    result = await service.assess(db, row.lat, row.lon)
    report = _make_report(property_id, result)
    db.add(report)
    await db.flush()
    old = [r.id for r in (await _reports(db, property_id))[MAX_REPORTS:]]
    if old:
        await db.execute(delete(PropertyReport).where(PropertyReport.id.in_(old)))
    await db.commit()
    return _report_out(report)


@router.get("/{property_id}/reports/{report_id}")
async def get_report(
    property_id: int, report_id: int, current: Current = Depends(require_user), db: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    row = await _own(db, current, property_id)
    report = await db.get(PropertyReport, report_id)
    if report is None or report.property_id != row.id:
        raise HTTPException(status_code=404, detail="That report was not found.")
    return {**_report_out(report), "address": row.address, "result": report.result}
