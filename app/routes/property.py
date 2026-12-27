"""Property flood intelligence: find a US address, assess one point, watch the country live."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.alerts.authorities import UNITED_STATES, country_hint_for
from app.db import get_session
from app.db_models import Location
from app.property import service
from app.property.sources import SourceError
from app.ratelimit import RateLimit

# One new point costs about 20 calls to public services, so visitors get a few a minute.
assess_rate_limit = RateLimit(limit=8, window=60.0)
find_rate_limit = RateLimit(limit=15, window=60.0)
monitor_rate_limit = RateLimit(limit=20, window=60.0)

router = APIRouter(prefix="/public", tags=["property"])


class AddressQuery(BaseModel):
    address: str = Field(min_length=5, max_length=200)


class AddressMatch(BaseModel):
    address: str
    lat: float
    lon: float


# POST, so the address stays out of URLs and access logs.
@router.post("/property/find", response_model=list[AddressMatch], dependencies=[Depends(find_rate_limit)])
async def find(query: AddressQuery) -> list[dict[str, Any]]:
    try:
        return await service.find(query.address.strip())
    except SourceError as exc:
        raise HTTPException(status_code=502, detail="The address service did not answer. Try again in a minute.") from exc


@router.get("/property", dependencies=[Depends(assess_rate_limit)])
async def assess(
    lat: float = Query(ge=-90, le=90), lon: float = Query(ge=-180, le=180), db: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    if country_hint_for(lat, lon) != UNITED_STATES:
        raise HTTPException(status_code=422, detail="Property checks cover the United States only.")
    return await service.assess(db, lat, lon)


@router.get("/monitor", dependencies=[Depends(monitor_rate_limit)])
async def monitor(db: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    rows = (await db.scalars(select(Location).order_by(Location.name))).all()
    rivers = [(r.name, r.river_lat, r.river_lon) for r in rows if country_hint_for(r.river_lat, r.river_lon) == UNITED_STATES]
    return await service.monitor(db, rivers[:40])
