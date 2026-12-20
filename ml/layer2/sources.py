"""Downloads for Layer 2: USGS gauges, GloFAS river cells and rainfall, all cached.

Every download is saved under ml/data/layer2/cache/ (gitignored) and read from there on
later runs, so the pipeline only calls each API once per item. Calls run one at a time
with retries and a pause on rate limits, to be polite to the free services.

USGS: the OGC API at api.waterdata.usgs.gov (the "daily" and "monitoring-locations"
collections). This is the documented replacement direction for the older NWIS
WaterServices endpoints and exposes the monitoring-location and daily collections
with explicit parameter/statistic metadata. `dataretrieval` remains useful for
legacy NWIS/EPA workflows, but for this reproducible 1997-2022 download the direct
OGC API maps better to one collection query and makes unit/statistic handling visible.
Daily mean discharge is parameter 00060 with statistic 00003, normally in ft³/s.
"""

import asyncio
import json
import time
from datetime import date
from pathlib import Path
from typing import Any

import httpx

from app.config import settings
from app.data_sources.openmeteo import HISTORY_MODEL
from app.services.river_candidates import GRID_STEP_DEG

CACHE = Path(__file__).resolve().parents[1] / "data" / "layer2" / "cache"
USGS_API = "https://api.waterdata.usgs.gov/ogcapi/v1/collections"
WEATHER_ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"

START = date(1997, 1, 1)  # first year of the GloFAS reanalysis
END = date(2022, 12, 31)  # last year of the GloFAS reanalysis

# Choosing a gauge's cell compares 9 cells. To stay inside Open-Meteo's free daily
# limit, that comparison uses only these training years; the chosen cell then gets its
# full history. Both ranges are inside the 1997-2014 training period, so test years
# never influence the choice.
MATCH_START = date(2008, 1, 1)
MATCH_END = date(2014, 12, 31)

CFS_TO_M3S = 0.028316846592  # cubic feet per second -> cubic metres per second
SQMI_TO_KM2 = 2.589988110336

USER_AGENT = "flood-alert-research/0.1 (open-source flood model; python httpx)"


class SourceError(RuntimeError):
    """A download failed after its retries."""


def _cache_path(kind: str, key: str) -> Path:
    return CACHE / kind / f"{key}.json"


def _read_cache(kind: str, key: str) -> Any | None:
    path = _cache_path(kind, key)
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def _write_cache(kind: str, key: str, data: Any) -> None:
    path = _cache_path(kind, key)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    tmp.replace(path)  # never leave a half-written cache file


async def _get(url: str, params: dict[str, Any] | None = None, *, attempts: int = 6) -> Any:
    """GET JSON with retries: waits out rate limits (429) and retries server errors."""
    delay = 5.0
    for attempt in range(attempts):
        try:
            async with httpx.AsyncClient(
                timeout=max(settings.http_timeout_seconds, 120), headers={"User-Agent": USER_AGENT}
            ) as client:
                response = await client.get(url, params=params)
            if response.status_code == 429:
                wait = float(response.headers.get("Retry-After") or 65)
                reason = response.text[:200].replace("\n", " ")
                if "daily" in reason.lower():
                    # Waiting will not help today; the caches let the next run resume.
                    raise SourceError(f"{httpx.URL(url).host} returned 429: {reason}")
                if "hourly" in reason.lower():
                    wait = 60 * (61 - time.gmtime().tm_min)  # until just after the hour
                print(f"  {httpx.URL(url).host} rate limited: {reason}; waiting {wait:.0f} s", flush=True)
                await asyncio.sleep(wait)
                continue
            if response.status_code >= 500:
                raise httpx.HTTPStatusError("server error", request=response.request, response=response)
            response.raise_for_status()
            return response.json()
        except (httpx.TransportError, httpx.HTTPStatusError) as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            if status is not None and status < 500 or attempt == attempts - 1:
                raise SourceError(f"{url} failed: {exc}") from exc
            print(f"  {type(exc).__name__}, retrying in {delay:.0f} s", flush=True)
            await asyncio.sleep(delay)
            delay *= 2
    raise SourceError(f"{url}: still rate limited after {attempts} attempts")


# --- USGS --------------------------------------------------------------------------


async def usgs_site(site_id: str) -> dict[str, Any]:
    """Name, position and drainage area (km²) of one USGS monitoring location."""
    cached = _read_cache("usgs_site", site_id)
    if cached is None:
        data = await _get(f"{USGS_API}/monitoring-locations/items/USGS-{site_id}", {"f": "json"})
        p = data["properties"]
        lon, lat = data["geometry"]["coordinates"][:2]
        cached = {
            "site_id": site_id,
            "name": p.get("monitoring_location_name"),
            "state": p.get("state_name"),
            "lat": round(lat, 5),
            "lon": round(lon, 5),
            "drainage_area_km2": (
                round(p["drainage_area"] * SQMI_TO_KM2, 1) if p.get("drainage_area") else None
            ),
        }
        _write_cache("usgs_site", site_id, cached)
    return cached


async def usgs_daily_flow(site_id: str, start: date = START, end: date = END) -> dict[str, float]:
    """Daily mean discharge in m³/s by ISO date. Missing days are simply absent."""
    key = f"{site_id}_{start}_{end}"
    cached = _read_cache("usgs_daily", key)
    if cached is not None:
        return cached
    url = f"{USGS_API}/daily/items"
    params: dict[str, Any] | None = {
        "monitoring_location_id": f"USGS-{site_id}",
        "parameter_code": "00060",
        "statistic_id": "00003",
        "time": f"{start}/{end}",
        "properties": "time,value,unit_of_measure",
        "skipGeometry": "true",
        "limit": 10000,
        "f": "json",
    }
    flow: dict[str, float] = {}
    while url:
        page = await _get(url, params)
        for feature in page.get("features", []):
            p = feature["properties"]
            if p.get("value") in (None, ""):
                continue
            unit = (p.get("unit_of_measure") or "").lower()
            value = float(p["value"])
            if unit in ("ft^3/s", "ft3/s", "cfs"):
                value *= CFS_TO_M3S
            elif unit not in ("m^3/s", "m3/s"):
                raise SourceError(f"USGS {site_id}: unexpected unit {unit!r}")
            flow[p["time"][:10]] = round(value, 4)
        url = next((link["href"] for link in page.get("links", []) if link.get("rel") == "next"), None)
        params = None  # the "next" link already carries the query
        time.sleep(0.5)
    _write_cache("usgs_daily", key, flow)
    return flow


# --- GloFAS cells ------------------------------------------------------------------


async def nearest_cell(lat: float, lon: float) -> tuple[float, float]:
    """The GloFAS cell the flood API picks for a point."""
    key = f"{lat:.5f}_{lon:.5f}"
    cached = _read_cache("nearest_cell", key)
    if cached is None:
        data = await _get(
            settings.flood_api_url,
            {"latitude": lat, "longitude": lon, "daily": "river_discharge", "forecast_days": 1},
        )
        cached = [round(data["latitude"], 4), round(data["longitude"], 4)]
        _write_cache("nearest_cell", key, cached)
    return cached[0], cached[1]


def neighbour_cells(cell: tuple[float, float]) -> list[tuple[float, float]]:
    """The cell and its 8 neighbours on the 0.05 degree grid, as the river-candidates endpoint uses."""
    lat, lon = cell
    return [
        (round(lat + dy * GRID_STEP_DEG, 4), round(lon + dx * GRID_STEP_DEG, 4))
        for dy in (-1, 0, 1)
        for dx in (-1, 0, 1)
    ]


async def glofas_history(cell: tuple[float, float], start: date = START, end: date = END) -> dict[str, float]:
    """Daily GloFAS v4 reanalysis discharge (m³/s) for one cell, by ISO date."""
    key = f"{cell[0]:.4f}_{cell[1]:.4f}_{start}_{end}"
    cached = _read_cache("glofas", key)
    if cached is not None:
        return cached
    full = _read_cache("glofas", f"{cell[0]:.4f}_{cell[1]:.4f}_{START}_{END}")
    if full is not None and START <= start and end <= END:
        # A shorter range is a slice of the full history: no download needed.
        return {d: v for d, v in full.items() if d == "_cell" or start.isoformat() <= d <= end.isoformat()}
    data = await _get(
        settings.flood_api_url,
        {
            "latitude": cell[0],
            "longitude": cell[1],
            "daily": "river_discharge",
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "models": HISTORY_MODEL,
        },
    )
    daily = data["daily"]
    values_key = next(k for k in daily if k.startswith("river_discharge"))
    history = {t: v for t, v in zip(daily["time"], daily[values_key]) if v is not None}
    history["_cell"] = [data["latitude"], data["longitude"]]  # the cell the API actually used
    _write_cache("glofas", key, history)
    return history


# --- rainfall -------------------------------------------------------------------------


async def daily_rain(lat: float, lon: float, start: date = START, end: date = END) -> dict[str, float]:
    """Daily precipitation (mm) from the Open-Meteo historical weather archive, local days."""
    key = f"{lat:.4f}_{lon:.4f}_{start}_{end}"
    cached = _read_cache("rain", key)
    if cached is not None:
        return cached
    data = await _get(
        WEATHER_ARCHIVE_URL,
        {
            "latitude": lat,
            "longitude": lon,
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "daily": "precipitation_sum",
            "timezone": "auto",
        },
    )
    rain = {t: v for t, v in zip(data["daily"]["time"], data["daily"]["precipitation_sum"]) if v is not None}
    _write_cache("rain", key, rain)
    return rain
