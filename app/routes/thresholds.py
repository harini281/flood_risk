from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.data_sources.openmeteo import OpenMeteoError
from app.db import get_session
from app.db_models import FloodThreshold
from app.services.thresholds_service import NoUsableHistoryError, get_or_compute_thresholds

router = APIRouter(prefix="/thresholds", tags=["thresholds"])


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


@router.get("")
async def thresholds(
    lat: float = Query(..., ge=-90, le=90, description="Latitude in decimal degrees"),
    lon: float = Query(..., ge=-180, le=180, description="Longitude in decimal degrees"),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    """2, 5 and 20 year flood discharge levels for the river grid cell nearest to a point."""
    try:
        row, cached = await get_or_compute_thresholds(session, lat, lon)
    except OpenMeteoError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except NoUsableHistoryError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _response(lat, lon, row, cached)
