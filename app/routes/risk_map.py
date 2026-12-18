from datetime import date, datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.db_models import Location, LocationRisk

router = APIRouter(prefix="/map", tags=["map"])


class MapLocation(BaseModel):
    """Public map data. Only these fields are ever returned: no subscriber data."""

    id: int
    name: str
    latitude: float
    longitude: float
    risk_level: str | None  # Low, Watch, Warning or Severe; None if never scored
    risk_date: date | None  # the day with the highest level in the 7 day forecast
    scored_at: datetime | None


@router.get("/locations", response_model=list[MapLocation])
async def map_locations(session: AsyncSession = Depends(get_session)) -> list[MapLocation]:
    """Every registered place with its latest risk score, for the dashboard map.

    Scores are saved by each alert check. The dashboard shows a score older than
    12 hours as stale.
    """
    rows = await session.execute(
        select(Location, LocationRisk)
        .outerjoin(LocationRisk, LocationRisk.location_id == Location.id)
        .order_by(Location.id)
    )
    return [
        MapLocation(
            id=loc.id,
            name=loc.name,
            latitude=loc.requested_lat,
            longitude=loc.requested_lon,
            risk_level=risk.level if risk else None,
            risk_date=risk.risk_date if risk else None,
            scored_at=risk.scored_at if risk else None,
        )
        for loc, risk in rows
    ]
