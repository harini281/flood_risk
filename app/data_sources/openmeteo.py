"""Client for the free Open-Meteo Flood and Weather APIs (no API key needed)."""

import asyncio
from typing import Any

import httpx

from app.config import settings

FLOOD_DAILY_VARIABLES = [
    "river_discharge",
    "river_discharge_mean",
    "river_discharge_max",
    "river_discharge_p25",
    "river_discharge_p75",
]

# Open-Meteo field name -> name used in our response
FLOOD_FIELD_MAP = {
    "river_discharge": "discharge_m3s",
    "river_discharge_mean": "discharge_mean_m3s",
    "river_discharge_max": "discharge_max_m3s",
    "river_discharge_p25": "discharge_p25_m3s",
    "river_discharge_p75": "discharge_p75_m3s",
}


class OpenMeteoError(Exception):
    """Raised when an Open-Meteo API call fails or returns an unexpected payload."""


async def _get_json(client: httpx.AsyncClient, url: str, params: dict[str, Any]) -> dict[str, Any]:
    try:
        response = await client.get(url, params=params)
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        # Open-Meteo returns {"error": true, "reason": "..."} on bad requests
        try:
            reason = exc.response.json().get("reason", exc.response.text)
        except ValueError:
            reason = exc.response.text
        raise OpenMeteoError(f"{url} returned {exc.response.status_code}: {reason}") from exc
    except httpx.HTTPError as exc:
        raise OpenMeteoError(f"Request to {url} failed: {exc}") from exc

    data = response.json()
    if "daily" not in data:
        raise OpenMeteoError(f"{url} response has no 'daily' block")
    return data


async def fetch_flood(client: httpx.AsyncClient, lat: float, lon: float, days: int) -> dict[str, Any]:
    """River discharge forecast. No timezone parameter: the flood API works in UTC days."""
    params = {
        "latitude": lat,
        "longitude": lon,
        "daily": ",".join(FLOOD_DAILY_VARIABLES),
        "forecast_days": days,
    }
    return await _get_json(client, settings.flood_api_url, params)


async def fetch_weather(client: httpx.AsyncClient, lat: float, lon: float, days: int) -> dict[str, Any]:
    """Daily precipitation forecast in the location's local timezone."""
    params = {
        "latitude": lat,
        "longitude": lon,
        "daily": "precipitation_sum",
        "forecast_days": days,
        "timezone": "auto",
    }
    return await _get_json(client, settings.weather_api_url, params)


def _index_by_date(daily: dict[str, list[Any]], fields: list[str]) -> dict[str, dict[str, Any]]:
    dates = daily.get("time", [])
    out: dict[str, dict[str, Any]] = {}
    for i, date in enumerate(dates):
        out[date] = {f: (daily.get(f) or [None] * len(dates))[i] for f in fields}
    return out


async def get_combined_forecast(lat: float, lon: float, days: int = 7) -> dict[str, Any]:
    """Fetch flood and weather forecasts in parallel and merge them by date."""
    async with httpx.AsyncClient(timeout=settings.http_timeout_seconds) as client:
        flood, weather = await asyncio.gather(
            fetch_flood(client, lat, lon, days),
            fetch_weather(client, lat, lon, days),
        )

    flood_by_date = _index_by_date(flood["daily"], FLOOD_DAILY_VARIABLES)
    rain_by_date = _index_by_date(weather["daily"], ["precipitation_sum"])

    merged_days = []
    for date in sorted(set(flood_by_date) | set(rain_by_date)):
        flood_row = flood_by_date.get(date, {})
        day = {"date": date}
        for src, dst in FLOOD_FIELD_MAP.items():
            day[dst] = flood_row.get(src)
        day["rain_mm"] = rain_by_date.get(date, {}).get("precipitation_sum")
        merged_days.append(day)

    return {
        "requested": {"latitude": lat, "longitude": lon},
        "river_point": {
            "latitude": flood.get("latitude"),
            "longitude": flood.get("longitude"),
        },
        "days": merged_days,
    }
