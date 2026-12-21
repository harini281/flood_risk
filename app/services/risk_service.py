"""Daily flood risk for a river point: ensemble forecast against its own flood levels."""

import asyncio
import math
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.data_sources.openmeteo import OpenMeteoError, fetch_ensemble_forecast
from app.risk.levels import (
    LEVEL_ORDER,
    classify,
    closest_approach_pct,
    discharge_summary,
    exceedance_probabilities,
    explain,
)
from app.services.thresholds_service import get_or_compute_thresholds


class RiverPointMismatchError(Exception):
    """The forecast and the flood levels belong to different river points."""


def _same_point(a_lat: float, a_lon: float, b_lat: float, b_lon: float) -> bool:
    return math.isclose(a_lat, b_lat, abs_tol=1e-6) and math.isclose(a_lon, b_lon, abs_tol=1e-6)


async def compute_risk(
    session: AsyncSession, lat: float, lon: float, days: int = 7
) -> dict[str, Any]:
    """Risk per day, plus the earliest day with the most severe level.

    Raises OpenMeteoError, NoUsableHistoryError or RiverPointMismatchError.
    """
    (row, _cached), ensemble = await asyncio.gather(
        get_or_compute_thresholds(session, lat, lon),
        fetch_ensemble_forecast(lat, lon, days),
    )

    ens_point = ensemble["river_point"]
    if not _same_point(row.river_lat, row.river_lon, ens_point["latitude"], ens_point["longitude"]):
        raise RiverPointMismatchError(
            f"Forecast river point ({ens_point['latitude']}, {ens_point['longitude']}) "
            f"differs from the flood-level river point ({row.river_lat}, {row.river_lon}); "
            "cannot compare them."
        )

    levels = {2: row.level_2y, 5: row.level_5y, 20: row.level_20y}
    day_results = []
    for date, members in zip(ensemble["dates"], ensemble["members"]):
        try:
            p = exceedance_probabilities(members, levels)
        except ValueError as exc:
            raise OpenMeteoError(f"Ensemble forecast has no member values for {date}") from exc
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
                # The ensemble's spread, for charts (m³/s).
                "discharge": discharge_summary(members),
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
