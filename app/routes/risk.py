from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.data_sources.openmeteo import OpenMeteoError
from app.db import get_session
from app.services.risk_service import RiverPointMismatchError, compute_risk
from app.services.thresholds_service import NoUsableHistoryError

router = APIRouter(prefix="/risk", tags=["risk"])


@router.get("")
async def risk(
    lat: float = Query(..., ge=-90, le=90, description="Latitude in decimal degrees"),
    lon: float = Query(..., ge=-180, le=180, description="Longitude in decimal degrees"),
    days: int = Query(7, ge=1, le=7, description="Number of forecast days"),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    """Daily flood risk from the ensemble forecast compared with the point's own flood levels."""
    try:
        return await compute_risk(session, lat, lon, days)
    except OpenMeteoError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except NoUsableHistoryError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RiverPointMismatchError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
