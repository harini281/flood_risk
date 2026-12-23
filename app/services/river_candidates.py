"""Find nearby river grid cells so a user can confirm which river affects a place.

The flood model's grid is 0.05 degrees (~5 km), so the nearest cell can be a small
side stream next to the main river. We check the nearest cell and its 8 neighbours.
"""

import asyncio
import math
from collections.abc import Sequence
from typing import Any

import httpx

from app.config import settings
from app.data_sources.openmeteo import fetch_recent_mean_discharge

GRID_STEP_DEG = 0.05
MAX_CONCURRENT_REQUESTS = 4
LARGER_RIVER_RATIO = 10.0
# The gentler hint for people choosing a place: a chosen cell this small, or a nearby
# cell this many times larger, may mean the place follows a side stream. The stricter
# LARGER_RIVER_RATIO above still decides river_confirmed.
SMALL_STREAM_M3S = 5.0
SMALL_STREAM_RATIO = 3.0
# Cells are 0.05 degrees apart, so this tolerance matches exactly one cell.
CELL_MATCH_TOLERANCE_DEG = 0.01


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def same_cell(lat1: float, lon1: float, lat2: float, lon2: float) -> bool:
    return (
        abs(lat1 - lat2) <= CELL_MATCH_TOLERANCE_DEG
        and abs(lon1 - lon2) <= CELL_MATCH_TOLERANCE_DEG
    )


def rank_candidates(
    lat: float,
    lon: float,
    cells: Sequence[dict[str, Any]],
    nearest: tuple[float, float],
) -> dict[str, Any]:
    """Sort cells by mean discharge and warn if a much larger river is close by.

    `cells` items have "latitude", "longitude" and "mean" (None = no data).
    `nearest` is the grid cell the flood API picks for (lat, lon).
    Pure function: no HTTP or database.
    """
    candidates = [
        {
            "river_lat": c["latitude"],
            "river_lon": c["longitude"],
            "mean_discharge_m3s": round(c["mean"], 2),
            "distance_km": round(haversine_km(lat, lon, c["latitude"], c["longitude"]), 2),
            "is_nearest": same_cell(c["latitude"], c["longitude"], *nearest),
        }
        for c in cells
        if c["mean"] is not None
    ]
    # Cells on the same big river often have identical discharge; prefer the closer one.
    candidates.sort(key=lambda c: (-c["mean_discharge_m3s"], c["distance_km"]))

    nearest_cell = next((c for c in candidates if c["is_nearest"]), None)
    warning = None
    if nearest_cell is None and candidates:
        warning = (
            "The nearest grid cell has no river data. "
            "Choose the river that affects this place from the candidates."
        )
    elif nearest_cell is not None:
        top = candidates[0]
        threshold = LARGER_RIVER_RATIO * nearest_cell["mean_discharge_m3s"]
        if not top["is_nearest"] and top["mean_discharge_m3s"] > threshold:
            ratio = (
                f"about {top['mean_discharge_m3s'] / nearest_cell['mean_discharge_m3s']:.0f} times"
                if nearest_cell["mean_discharge_m3s"] > 0
                else "far more than"
            )
            warning = (
                f"A larger river is close by: the cell at ({top['river_lat']}, {top['river_lon']}), "
                f"{top['distance_km']} km away, carries {ratio} the discharge of the nearest cell. "
                "Confirm which river affects this place."
            )

    return {"candidates": candidates, "warning": warning}


def _neighbour_points(cell_lat: float, cell_lon: float) -> list[tuple[float, float]]:
    points = []
    for dlat in (-GRID_STEP_DEG, 0.0, GRID_STEP_DEG):
        for dlon in (-GRID_STEP_DEG, 0.0, GRID_STEP_DEG):
            if dlat == 0.0 and dlon == 0.0:
                continue
            nlat = cell_lat + dlat
            if not -90 <= nlat <= 90:
                continue
            nlon = (cell_lon + dlon + 180) % 360 - 180
            points.append((nlat, nlon))
    return points


async def find_river_candidates(lat: float, lon: float) -> dict[str, Any]:
    """Nearest grid cell plus its 8 neighbours, ranked by 30-day mean discharge.

    Raises OpenMeteoError if the provider fails.
    """
    semaphore = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)

    async with httpx.AsyncClient(timeout=settings.http_timeout_seconds) as client:

        async def fetch(p_lat: float, p_lon: float) -> dict[str, Any]:
            async with semaphore:
                return await fetch_recent_mean_discharge(client, p_lat, p_lon)

        nearest = await fetch(lat, lon)
        neighbours = await asyncio.gather(
            *(fetch(p_lat, p_lon) for p_lat, p_lon in _neighbour_points(nearest["latitude"], nearest["longitude"]))
        )

    # Near the poles or coasts several requests can snap to the same cell.
    unique: dict[tuple[float, float], dict[str, Any]] = {}
    for cell in [nearest, *neighbours]:
        unique.setdefault((round(cell["latitude"], 4), round(cell["longitude"], 4)), cell)

    result = rank_candidates(lat, lon, list(unique.values()), (nearest["latitude"], nearest["longitude"]))
    result["nearest_point"] = {"latitude": nearest["latitude"], "longitude": nearest["longitude"]}
    return result


def match_candidate(
    candidates: Sequence[dict[str, Any]], river_lat: float, river_lon: float
) -> dict[str, Any] | None:
    """The candidate cell matching a user-supplied river point, if any."""
    return next(
        (c for c in candidates if same_cell(c["river_lat"], c["river_lon"], river_lat, river_lon)),
        None,
    )


def small_stream_hint(
    candidates: Sequence[dict[str, Any]], river_lat: float, river_lon: float
) -> dict[str, Any] | None:
    """A hint when the chosen cell may be a small stream, with the larger river to switch to.

    Shown when the chosen cell's 30 day mean flow is under SMALL_STREAM_M3S, or a nearby
    cell carries at least SMALL_STREAM_RATIO times more. Pure function.
    """
    chosen = match_candidate(candidates, river_lat, river_lon)
    if chosen is None:
        return None
    flow = chosen["mean_discharge_m3s"]
    larger = [c for c in candidates if c["mean_discharge_m3s"] > flow and not same_cell(c["river_lat"], c["river_lon"], river_lat, river_lon)]
    biggest = max(larger, key=lambda c: (c["mean_discharge_m3s"], -c["distance_km"]), default=None)
    much_larger = biggest is not None and biggest["mean_discharge_m3s"] >= SMALL_STREAM_RATIO * flow
    if flow >= SMALL_STREAM_M3S and not much_larger:
        return None
    if biggest is None:
        return {
            "message": "This place may follow a small stream, and no larger river is among the nearby cells.",
            "larger": None,
        }
    return {
        "message": (
            f"This place may follow a small stream. A larger river is {biggest['distance_km']:g} km away; "
            "choose the river that could affect you."
        ),
        "larger": biggest,
    }
