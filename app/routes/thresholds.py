from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.data_sources.openmeteo import OpenMeteoError, fetch_discharge_history, locate_river_point
from app.db import get_session
from app.db_models import FloodThreshold
from app.risk.thresholds import InsufficientDataError, annual_maxima, gumbel_return_levels

router = APIRouter(prefix="/thresholds", tags=["thresholds"])

CACHE_MAX_AGE = timedelta(days=30)


def _response(
    lat: float, lon: float, row: FloodThreshold, cached: bool
) -> dict[str, Any]:
    return {
        "requested": {"latitude": lat, "longitude": lon},
        "river_point": {"latitude": row.river_lat, "longitude": row.river_lon},
        "level_2y": row.level_2y,
        "level_5y": row.level_5y,
        "level_20y": row.level_20y,
        "years_used": row.years_used,
        "computed_at": row.computed_at.isoformat(),
        "cached": cached,
    }


async def _get_saved(session: AsyncSession, river_lat: float, river_lon: float) -> FloodThreshold | None:
    stmt = select(FloodThreshold).where(
        FloodThreshold.river_lat == river_lat,
        FloodThreshold.river_lon == river_lon,
    )
    return (await session.execute(stmt)).scalar_one_or_none()


@router.get("")
async def thresholds(
    lat: float = Query(..., ge=-90, le=90, description="Latitude in decimal degrees"),
    lon: float = Query(..., ge=-180, le=180, description="Longitude in decimal degrees"),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    """2, 5 and 20 year flood discharge levels for the river grid cell nearest to a point."""
    try:
        # Find the grid cell with a cheap call first, so a cache hit skips the
        # 26-year history download.
        async with httpx.AsyncClient(timeout=settings.http_timeout_seconds) as client:
            point = await locate_river_point(client, lat, lon)

        saved = await _get_saved(session, point["latitude"], point["longitude"])
        if saved and datetime.now(UTC) - saved.computed_at < CACHE_MAX_AGE:
            return _response(lat, lon, saved, cached=True)

        history = await fetch_discharge_history(lat, lon)
    except OpenMeteoError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    river = history["river_point"]
    try:
        fit = gumbel_return_levels(annual_maxima(history["dates"], history["values"]).values())
    except InsufficientDataError as exc:
        raise HTTPException(
            status_code=404,
            detail=(
                f"No usable discharge history for river point "
                f"({river['latitude']}, {river['longitude']}): {exc}"
            ),
        ) from exc

    values = {
        "river_lat": river["latitude"],
        "river_lon": river["longitude"],
        "level_2y": fit.levels[2],
        "level_5y": fit.levels[5],
        "level_20y": fit.levels[20],
        "gumbel_loc": fit.loc,
        "gumbel_scale": fit.scale,
        "years_used": fit.years_used,
        "computed_at": datetime.now(UTC),
    }
    stmt = insert(FloodThreshold).values(**values)
    stmt = stmt.on_conflict_do_update(
        constraint="uq_flood_thresholds_point",
        set_={k: stmt.excluded[k] for k in values if k not in ("river_lat", "river_lon")},
    ).returning(FloodThreshold)
    row = (await session.execute(stmt)).scalar_one()
    await session.commit()
    return _response(lat, lon, row, cached=False)
