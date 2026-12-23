"""Rain and river flow series for the dashboard's hydrograph.

Everything here is a model estimate or a forecast, never a measurement:
- past_discharge: GloFAS river discharge for the last 30 days (m³/s), from the flood
  API's past days. Model estimates, not a river gauge.
- past_rain and forecast_rain: daily rain (mm) from Open-Meteo's weather models, for the
  30 days before today and for today plus the next 6 days, as days in the place's time zone.
- hourly_rain: the next 48 hours of rain (mm per hour), and rain_last_24h_mm the sum of
  the 24 hours before now.
"""

from typing import Any

import httpx

from app.config import settings
from app.data_sources.openmeteo import (
    SERIES_FORECAST_DAYS,
    SERIES_FORECAST_HOURS,
    SERIES_PAST_DAYS,
    SERIES_PAST_HOURS,
    OpenMeteoError,
    fetch_recent_series,
)


def _num(value: Any) -> float | None:
    return round(float(value), 2) if isinstance(value, (int, float)) else None


def build_series(flood: dict[str, Any], weather: dict[str, Any]) -> dict[str, Any]:
    """Pure: the two raw API answers -> the series stored in a risk snapshot.

    Raises OpenMeteoError when an answer is shorter than asked for, so a broken answer
    is never stored as if it were complete.
    """
    fd = flood.get("daily") or {}
    wd = weather.get("daily") or {}
    wh = weather.get("hourly") or {}
    f_dates, f_values = fd.get("time") or [], fd.get("river_discharge") or []
    w_dates, w_values = wd.get("time") or [], wd.get("precipitation_sum") or []
    h_times, h_values = wh.get("time") or [], wh.get("precipitation") or []

    if len(f_dates) < SERIES_PAST_DAYS or len(f_values) != len(f_dates):
        raise OpenMeteoError("Past river discharge is shorter than 30 days")
    if len(w_dates) != SERIES_PAST_DAYS + SERIES_FORECAST_DAYS or len(w_values) != len(w_dates):
        raise OpenMeteoError("Daily rain does not cover 30 past and 7 forecast days")
    if len(h_times) != SERIES_PAST_HOURS + SERIES_FORECAST_HOURS or len(h_values) != len(h_times):
        raise OpenMeteoError("Hourly rain does not cover 24 past and 48 forecast hours")

    rain = [{"date": d, "mm": _num(v)} for d, v in zip(w_dates, w_values)]
    past_hours = [_num(v) for v in h_values[:SERIES_PAST_HOURS]]
    known = [v for v in past_hours if v is not None]
    return {
        "timezone": weather.get("timezone") or "GMT",
        "utc_offset_seconds": int(weather.get("utc_offset_seconds") or 0),
        "past_discharge": [
            {"date": d, "m3s": _num(v)}
            for d, v in list(zip(f_dates, f_values))[-SERIES_PAST_DAYS:]
        ],
        "past_rain": rain[:SERIES_PAST_DAYS],
        "forecast_rain": rain[SERIES_PAST_DAYS:],
        "rain_last_24h_mm": round(sum(known), 2) if known else None,
        "hourly_rain": [
            {"time": t, "mm": _num(v)}
            for t, v in zip(h_times[SERIES_PAST_HOURS:], h_values[SERIES_PAST_HOURS:])
        ],
    }


async def fetch_series(lat: float, lon: float) -> dict[str, Any]:
    """Fetch and build the series for a river cell. Raises OpenMeteoError."""
    async with httpx.AsyncClient(timeout=settings.http_timeout_seconds) as client:
        try:
            raw = await fetch_recent_series(client, lat, lon)
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            raise OpenMeteoError(f"Series request failed: {type(exc).__name__}") from exc
    return build_series(raw["flood"], raw["weather"])

