from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.data_sources.openmeteo import OpenMeteoError
from app.services.river_candidates import find_river_candidates

router = APIRouter(prefix="/river-candidates", tags=["rivers"])


@router.get("")
async def river_candidates(
    lat: float = Query(..., ge=-90, le=90, description="Latitude in decimal degrees"),
    lon: float = Query(..., ge=-180, le=180, description="Longitude in decimal degrees"),
) -> dict[str, Any]:
    """Nearby river grid cells ranked by 30-day mean discharge, so the user can pick theirs."""
    try:
        result = await find_river_candidates(lat, lon)
    except OpenMeteoError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    if not result["candidates"]:
        raise HTTPException(status_code=404, detail="No river data found near this point")
    return {
        "requested": {"latitude": lat, "longitude": lon},
        "candidates": result["candidates"],
        "warning": result["warning"],
    }
