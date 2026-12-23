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


class OpenMeteoBusyError(OpenMeteoError):
    """Open-Meteo answered 429: its free request limit is used up for now."""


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
        error = OpenMeteoBusyError if exc.response.status_code == 429 else OpenMeteoError
        raise error(f"{url} returned {exc.response.status_code}: {reason}") from exc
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


# GloFAS v4 reanalysis period. Open-Meteo currently serves values only from 1997
# onwards for this range; earlier dates come back as null.
HISTORY_START_DATE = "1984-01-01"
HISTORY_END_DATE = "2022-12-31"

# "consolidated_v4" is the GloFAS v4 reanalysis only. The default ("seamless_v4")
# returns identical values for past dates, but pinning the model keeps thresholds
# from silently changing if Open-Meteo changes its default or blends in forecasts.
HISTORY_MODEL = "consolidated_v4"


async def locate_river_point(client: httpx.AsyncClient, lat: float, lon: float) -> dict[str, float]:
    """Cheap call that returns the flood-model grid cell used for a coordinate."""
    params = {"latitude": lat, "longitude": lon, "daily": "river_discharge", "forecast_days": 1}
    data = await _get_json(client, settings.flood_api_url, params)
    return {"latitude": data["latitude"], "longitude": data["longitude"]}


async def fetch_discharge_history(lat: float, lon: float) -> dict[str, Any]:
    """Daily river discharge from the GloFAS v4 reanalysis for the nearest grid cell."""
    params = {
        "latitude": lat,
        "longitude": lon,
        "daily": "river_discharge",
        "start_date": HISTORY_START_DATE,
        "end_date": HISTORY_END_DATE,
        "models": HISTORY_MODEL,
    }
    async with httpx.AsyncClient(timeout=settings.http_timeout_seconds) as client:
        data = await _get_json(client, settings.flood_api_url, params)

    daily = data["daily"]
    # The model name can be appended to variable names when "models" is set.
    key = next((k for k in daily if k.startswith("river_discharge")), None)
    dates = daily.get("time", [])
    values = daily.get(key) if key else None
    return {
        "river_point": {"latitude": data["latitude"], "longitude": data["longitude"]},
        "dates": dates,
        "values": values if values is not None else [None] * len(dates),
    }


async def fetch_recent_mean_discharge(
    client: httpx.AsyncClient, lat: float, lon: float, past_days: int = 30
) -> dict[str, Any]:
    """Mean river discharge over the last `past_days` days for the nearest grid cell.

    forecast_days=0 makes the API return only past days (ending yesterday).
    The mean is None when the cell has no discharge data (e.g. open sea).
    """
    params = {
        "latitude": lat,
        "longitude": lon,
        "daily": "river_discharge",
        "past_days": past_days,
        "forecast_days": 0,
    }
    data = await _get_json(client, settings.flood_api_url, params)
    values = [v for v in data["daily"].get("river_discharge") or [] if v is not None]
    return {
        "latitude": data["latitude"],
        "longitude": data["longitude"],
        "mean": sum(values) / len(values) if values else None,
    }


ENSEMBLE_MEMBER_PREFIX = "river_discharge_member"


async def fetch_ensemble_forecast(lat: float, lon: float, days: int = 7) -> dict[str, Any]:
    """GloFAS ensemble river discharge forecast.

    With ensemble=true the API returns "river_discharge" (the control run) plus
    "river_discharge_member01" ... "river_discharge_member50" (the 50 perturbed
    members). Only the 50 members are used, so each member is exactly 2%.
    """
    params = {
        "latitude": lat,
        "longitude": lon,
        "daily": "river_discharge",
        "forecast_days": days,
        "ensemble": "true",
    }
    async with httpx.AsyncClient(timeout=settings.http_timeout_seconds) as client:
        data = await _get_json(client, settings.flood_api_url, params)

    daily = data["daily"]
    dates = daily.get("time", [])
    member_keys = sorted(k for k in daily if k.startswith(ENSEMBLE_MEMBER_PREFIX))
    members_by_day = [
        [v for k in member_keys if (v := daily[k][i]) is not None] for i in range(len(dates))
    ]
    return {
        "river_point": {"latitude": data["latitude"], "longitude": data["longitude"]},
        "dates": dates,
        "members": members_by_day,
    }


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


# Past and upcoming rain and river flow for the dashboard's hydrograph.
SERIES_PAST_DAYS = 30
SERIES_FORECAST_DAYS = 7
SERIES_PAST_HOURS = 24
SERIES_FORECAST_HOURS = 48


async def fetch_recent_series(client: httpx.AsyncClient, lat: float, lon: float) -> dict[str, Any]:
    """Raw answers for the hydrograph: past river discharge and past and forecast rain.

    Two calls: the flood API's past days (GloFAS model estimates, ending yesterday in
    UTC) and the weather API's daily and hourly precipitation in the place's time zone.
    Turn the result into series with app.services.series.build_series().
    """
    flood, weather = await asyncio.gather(
        _get_json(
            client,
            settings.flood_api_url,
            {
                "latitude": lat,
                "longitude": lon,
                "daily": "river_discharge",
                "past_days": SERIES_PAST_DAYS,
                "forecast_days": 0,
            },
        ),
        _get_json(
            client,
            settings.weather_api_url,
            {
                "latitude": lat,
                "longitude": lon,
                "daily": "precipitation_sum",
                "hourly": "precipitation",
                "past_days": SERIES_PAST_DAYS,
                "forecast_days": SERIES_FORECAST_DAYS,
                "past_hours": SERIES_PAST_HOURS,
                "forecast_hours": SERIES_FORECAST_HOURS,
                "timezone": "auto",
            },
        ),
    )
    return {"flood": flood, "weather": weather}
