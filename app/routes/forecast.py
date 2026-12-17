from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.data_sources.openmeteo import OpenMeteoError, get_combined_forecast

router = APIRouter(prefix="/forecast", tags=["forecast"])


@router.get("")
async def forecast(
    lat: float = Query(..., ge=-90, le=90, description="Latitude in decimal degrees"),
    lon: float = Query(..., ge=-180, le=180, description="Longitude in decimal degrees"),
    # The weather API forecasts at most 16 days ahead.
    days: int = Query(7, ge=1, le=16, description="Number of forecast days"),
) -> dict[str, Any]:
    """River discharge and rainfall forecast for any point on Earth."""
    try:
        return await get_combined_forecast(lat, lon, days)
    except OpenMeteoError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
