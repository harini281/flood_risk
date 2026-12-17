import asyncio
import math
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.data_sources.openmeteo import OpenMeteoError, fetch_ensemble_forecast
from app.db import get_session
from app.risk.levels import (
    LEVEL_ORDER,
    classify,
    closest_approach_pct,
    exceedance_probabilities,
    explain,
)
from app.services.thresholds_service import NoUsableHistoryError, get_or_compute_thresholds

router = APIRouter(prefix="/risk", tags=["risk"])


def _same_point(a_lat: float, a_lon: float, b_lat: float, b_lon: float) -> bool:
    return math.isclose(a_lat, b_lat, abs_tol=1e-6) and math.isclose(a_lon, b_lon, abs_tol=1e-6)


@router.get("")
async def risk(
    lat: float = Query(..., ge=-90, le=90, description="Latitude in decimal degrees"),
    lon: float = Query(..., ge=-180, le=180, description="Longitude in decimal degrees"),
    days: int = Query(7, ge=1, le=7, description="Number of forecast days"),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    """Daily flood risk from the ensemble forecast compared with the point's own flood levels."""
    try:
        (row, _cached), ensemble = await asyncio.gather(
            get_or_compute_thresholds(session, lat, lon),
            fetch_ensemble_forecast(lat, lon, days),
        )
    except OpenMeteoError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except NoUsableHistoryError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    ens_point = ensemble["river_point"]
    if not _same_point(row.river_lat, row.river_lon, ens_point["latitude"], ens_point["longitude"]):
        raise HTTPException(
            status_code=409,
            detail=(
                f"Forecast river point ({ens_point['latitude']}, {ens_point['longitude']}) "
                f"differs from the flood-level river point ({row.river_lat}, {row.river_lon}); "
                "cannot compare them."
            ),
        )

    levels = {2: row.level_2y, 5: row.level_5y, 20: row.level_20y}
    day_results = []
    for date, members in zip(ensemble["dates"], ensemble["members"]):
        try:
            p = exceedance_probabilities(members, levels)
        except ValueError as exc:
            raise HTTPException(
                status_code=502, detail=f"Ensemble forecast has no member values for {date}"
            ) from exc
        level = classify(p[2], p[5], p[20])
        day_results.append(
            {
                "date": date,
                "p2": round(p[2], 2),
                "p5": round(p[5], 2),
                "p20": round(p[20], 2),
                "level": level,
                "explanation": explain(level, p[2], p[5], p[20]),
                # Information only: does not affect the level.
                "closest_approach_pct": closest_approach_pct(members, row.level_2y),
            }
        )

    # Earliest day with the most severe level.
    highest = max(day_results, key=lambda d: LEVEL_ORDER.index(d["level"]), default=None)

    return {
        "requested": {"latitude": lat, "longitude": lon},
        "river_point": {"latitude": row.river_lat, "longitude": row.river_lon},
        "flood_levels": {
            "level_2y": row.level_2y,
            "level_5y": row.level_5y,
            "level_20y": row.level_20y,
        },
        "highest": {"level": highest["level"], "date": highest["date"]} if highest else None,
        "days": day_results,
    }
