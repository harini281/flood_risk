"""The rivers a planner trip crosses, and what its days look like: pure functions, no I/O.

The route is the road route from OpenRouteService, or, when that is not available, a
straight line between the stops, labelled as approximate. We take a point every 5 km
along it, look at the 3 x 3 river grid cells around each point (the same 9 cells the
place check uses), and keep the largest river there if it carries at least 5 m3/s.
Neighbouring cells on the same river are merged. Only the largest few crossings are
checked, so one trip never asks the flood service for too many river cells; how many
were left unchecked is reported, never hidden.
"""

import math
from datetime import date, timedelta
from typing import Any

from app.risk.levels import LEVEL_ORDER
from app.services.river_candidates import GRID_STEP_DEG, SMALL_STREAM_M3S, haversine_km

ROUTE_LABEL = "Approximate route. Rivers on your actual road may differ."
ROAD_LABEL = "Road route from OpenRouteService"
MAX_DISPLAY_POINTS = 400
SAMPLE_STEP_KM = 5.0
MAX_ROUTE_KM = 500.0
MAX_CROSSINGS = 6
ALERT_LEVELS = ("Watch", "Warning", "Severe")


def _interpolate(a: tuple[float, float], b: tuple[float, float], f: float) -> tuple[float, float]:
    # Over a few hundred km a straight line in latitude and longitude is close enough
    # for picking 5 km grid cells; it is labelled as approximate.
    return (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)


def route_length_km(points: list[tuple[float, float]]) -> float:
    return sum(haversine_km(*points[i], *points[i + 1]) for i in range(len(points) - 1))


def sample_route(points: list[tuple[float, float]], step_km: float = SAMPLE_STEP_KM) -> list[dict[str, Any]]:
    """A point every step_km along the straight lines between the stops, stops included.

    Each sample has lat, lon, km (distance from the start) and leg (0 = first leg).
    """
    if not points:
        return []
    samples = [{"lat": points[0][0], "lon": points[0][1], "km": 0.0, "leg": 0}]
    done = 0.0
    for leg in range(len(points) - 1):
        a, b = points[leg], points[leg + 1]
        length = haversine_km(*a, *b)
        pieces = max(1, math.ceil(length / step_km))
        for i in range(1, pieces + 1):
            lat, lon = _interpolate(a, b, i / pieces)
            samples.append({"lat": lat, "lon": lon, "km": round(done + length * i / pieces, 1), "leg": leg})
        done += length
    return samples


def resample_path(path: list[tuple[float, float]], step_km: float = SAMPLE_STEP_KM) -> list[dict[str, Any]]:
    """A point every step_km along a detailed path (a road route), both ends included.

    Same shape as sample_route; leg is always 0 because a road route is one line.
    """
    if not path:
        return []
    samples = [{"lat": path[0][0], "lon": path[0][1], "km": 0.0, "leg": 0}]
    done = 0.0  # km along the path at the start of the current segment
    next_at = step_km
    for a, b in zip(path, path[1:]):
        length = haversine_km(*a, *b)
        while length > 0 and next_at <= done + length:
            lat, lon = _interpolate(a, b, (next_at - done) / length)
            samples.append({"lat": lat, "lon": lon, "km": round(next_at, 1), "leg": 0})
            next_at += step_km
        done += length
    if samples[-1]["km"] < round(done, 1):
        samples.append({"lat": path[-1][0], "lon": path[-1][1], "km": round(done, 1), "leg": 0})
    return samples


def thin_path(path: list[tuple[float, float]], max_points: int = MAX_DISPLAY_POINTS) -> list[list[float]]:
    """At most max_points of a path for drawing on the map, ends kept."""
    if len(path) <= max_points:
        return [[round(a, 5), round(b, 5)] for a, b in path]
    step = (len(path) - 1) / (max_points - 1)
    picked = [path[round(i * step)] for i in range(max_points)]
    return [[round(a, 5), round(b, 5)] for a, b in picked]


def grid_cell(lat: float, lon: float) -> tuple[float, float]:
    """Centre of the 0.05 degree river grid cell holding a point (cells end in .x25 / .x75)."""
    half = GRID_STEP_DEG / 2

    def snap(v: float) -> float:
        return round(round((v - half) / GRID_STEP_DEG) * GRID_STEP_DEG + half, 3)

    return snap(lat), snap(lon)


def cells_around(lat: float, lon: float) -> list[tuple[float, float]]:
    """The cell holding the point and its 8 neighbours."""
    c_lat, c_lon = grid_cell(lat, lon)
    return [
        (round(c_lat + dlat, 3), round(c_lon + dlon, 3))
        for dlat in (-GRID_STEP_DEG, 0.0, GRID_STEP_DEG)
        for dlon in (-GRID_STEP_DEG, 0.0, GRID_STEP_DEG)
    ]


def route_cells(samples: list[dict[str, Any]]) -> list[tuple[float, float]]:
    """Every distinct cell around the samples, in route order."""
    seen: dict[tuple[float, float], None] = {}
    for s in samples:
        for cell in cells_around(s["lat"], s["lon"]):
            seen.setdefault(cell, None)
    return list(seen)


def _neighbours(a: tuple[float, float], b: tuple[float, float]) -> bool:
    step = GRID_STEP_DEG + 1e-6
    return abs(a[0] - b[0]) <= step and abs(a[1] - b[1]) <= step


def pick_crossings(
    samples: list[dict[str, Any]],
    cell_means: dict[tuple[float, float], float | None],
    max_crossings: int | None = MAX_CROSSINGS,
) -> list[dict[str, Any]]:
    """The rivers the route passes, in route order.

    For each sample, the largest of its 9 cells counts if it carries at least
    SMALL_STREAM_M3S. A cell next to a larger chosen cell is the same river and is
    dropped. At most max_crossings are kept, the largest first (None keeps all).
    """
    first_km: dict[tuple[float, float], float] = {}
    for s in samples:
        best = None
        for cell in cells_around(s["lat"], s["lon"]):
            mean = cell_means.get(cell)
            if mean is not None and mean >= SMALL_STREAM_M3S and (best is None or mean > cell_means[best]):
                best = cell
        if best is not None:
            first_km.setdefault(best, s["km"])

    by_flow = sorted(first_km, key=lambda c: (-(cell_means[c] or 0), first_km[c]))
    kept: list[tuple[float, float]] = []
    for cell in by_flow:
        if any(_neighbours(cell, k) for k in kept):
            continue
        kept.append(cell)
        if max_crossings is not None and len(kept) == max_crossings:
            break
    kept.sort(key=lambda c: first_km[c])
    return [
        {"river_lat": c[0], "river_lon": c[1], "mean_discharge_m3s": round(cell_means[c] or 0, 1), "km": first_km[c]}
        for c in kept
    ]


def window_days(start: date, end: date) -> list[date]:
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


def travel_window(start: date | None, end: date | None, regular: bool, today: date, forecast_days: int = 7) -> tuple[date, date]:
    """The days the trip covers. A regular trip (a commute) is always the next 7 days."""
    if regular or start is None or end is None:
        return today, today + timedelta(days=forecast_days - 1)
    return max(start, today), end


def _rank(level: str | None) -> int:
    return LEVEL_ORDER.index(level) if level in LEVEL_ORDER else -1


def day_worst(crossings: list[dict[str, Any]], day: str) -> str | None:
    """The highest level any crossing has on this day, or None if none has a forecast."""
    levels = [c["days"].get(day) for c in crossings if c.get("days")]
    levels = [lvl for lvl in levels if lvl is not None]
    return max(levels, key=_rank) if levels else None


def worst_day(day_levels: dict[str, str | None]) -> dict[str, str] | None:
    """The worst level on the trip and the first day it happens."""
    best = None
    for day in sorted(day_levels):
        level = day_levels[day]
        if level is not None and (best is None or _rank(level) > _rank(best[1])):
            best = (day, level)
    return {"date": best[0], "level": best[1]} if best else None


def best_day(day_levels: dict[str, str | None]) -> dict[str, str] | None:
    """The day in the window with the lowest worst level; the earliest such day wins.

    Days without a forecast (beyond 7 days) are not candidates.
    """
    best = None
    for day in sorted(day_levels):
        level = day_levels[day]
        if level is not None and (best is None or _rank(level) < _rank(best[1])):
            best = (day, level)
    return {"date": best[0], "level": best[1]} if best else None


def at_or_above(level: str | None, threshold: str) -> str:
    """The level as the trip's alerts see it: below the chosen warning level counts as Low.

    So the send rules warn when the route reaches the chosen level and send an all clear
    when it drops below it again.
    """
    if level is None or _rank(level) < _rank(threshold):
        return "Low"
    return level


def alerts_active(start: date | None, end: date | None, regular: bool, today: date, forecast_days: int = 7) -> bool:
    """Trip alerts run while some day of the trip is in the 7 day forecast, until it ends."""
    if regular:
        return True
    if start is None or end is None or today > end:
        return False
    return start <= today + timedelta(days=forecast_days - 1)
