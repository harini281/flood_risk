"""Hydrograph series: building them from Open-Meteo answers, saving them in snapshots,
and serving them on the public endpoints. Open-Meteo is mocked; no live calls."""

from datetime import date, timedelta

import httpx
import pytest
import pytest_asyncio
import respx

from app.config import settings
from app.db_models import Location
from app.data_sources.openmeteo import OpenMeteoBusyError, OpenMeteoError
from app.routes.public import public_rate_limit
from app.services.series import build_series
from tests.test_alert_service import (  # noqa: F401  (fixtures are found by name)
    ADMIN,
    RIVER,
    _mock_send,
    tokens,
    watched as confirmed_place,
)

TODAY = date(2026, 12, 23)


@pytest_asyncio.fixture
async def watched(session_factory, confirmed_place) -> int:
    """The confirmed test place, shown publicly like a showcase river (only those are public)."""
    async with session_factory() as session:
        (await session.get(Location, confirmed_place)).kind = "showcase"
        await session.commit()
    return confirmed_place


def _days(start: date, n: int) -> list[str]:
    return [(start + timedelta(days=i)).isoformat() for i in range(n)]


def _flood_past() -> dict:
    """The flood API's past 30 days, ending yesterday."""
    return {
        "latitude": RIVER[0],
        "longitude": RIVER[1],
        "daily": {"time": _days(TODAY - timedelta(days=30), 30), "river_discharge": [50.0 + i for i in range(30)]},
    }


def _weather() -> dict:
    hours = [f"{(TODAY - timedelta(days=1)).isoformat()}T{h:02d}:00" for h in range(13, 24)]
    hours += [f"{(TODAY + timedelta(days=d)).isoformat()}T{h:02d}:00" for d in range(3) for h in range(24)]
    hours = hours[:72]
    return {
        "timezone": "Asia/Colombo",
        "utc_offset_seconds": 19800,
        "daily": {"time": _days(TODAY - timedelta(days=30), 37), "precipitation_sum": [float(i % 5) for i in range(37)]},
        "hourly": {"time": hours, "precipitation": [1.0] * 24 + [0.5] * 48},
    }


# --- build_series (pure) ------------------------------------------------------------------


def test_series_have_the_right_lengths_and_dates():
    s = build_series(_flood_past(), _weather())
    assert s["timezone"] == "Asia/Colombo" and s["utc_offset_seconds"] == 19800
    assert len(s["past_discharge"]) == 30
    assert s["past_discharge"][0] == {"date": "2026-11-23", "m3s": 50.0}
    assert s["past_discharge"][-1]["date"] == "2026-12-22"  # ends yesterday
    assert [d["date"] for d in s["past_rain"]] == _days(TODAY - timedelta(days=30), 30)
    assert [d["date"] for d in s["forecast_rain"]] == _days(TODAY, 7)  # today and 6 more
    assert len(s["hourly_rain"]) == 48
    assert s["rain_last_24h_mm"] == 24.0  # the 24 hours before now, 1 mm each
    assert all(h["mm"] == 0.5 for h in s["hourly_rain"])


@pytest.mark.parametrize(
    "broken",
    [
        lambda f, w: f["daily"].update(time=f["daily"]["time"][:10], river_discharge=f["daily"]["river_discharge"][:10]),
        lambda f, w: w["daily"].update(time=w["daily"]["time"][:30], precipitation_sum=w["daily"]["precipitation_sum"][:30]),
        lambda f, w: w["hourly"].update(time=w["hourly"]["time"][:24], precipitation=w["hourly"]["precipitation"][:24]),
        lambda f, w: w.pop("daily"),
    ],
)
def test_short_answers_are_rejected_not_stored(broken):
    flood, weather = _flood_past(), _weather()
    broken(flood, weather)
    with pytest.raises(OpenMeteoError):
        build_series(flood, weather)


def test_missing_values_stay_missing():
    weather = _weather()
    weather["daily"]["precipitation_sum"][0] = None
    weather["hourly"]["precipitation"] = [None] * 24 + [0.5] * 48
    s = build_series(_flood_past(), weather)
    assert s["past_rain"][0]["mm"] is None
    assert s["rain_last_24h_mm"] is None


# --- saved by the alert check and served publicly ------------------------------------------


@pytest.fixture
def extras(monkeypatch):
    monkeypatch.setattr(settings, "snapshot_extras_enabled", True)
    public_rate_limit.reset()
    yield
    public_rate_limit.reset()


def _mock_openmeteo(mock: respx.MockRouter, weather_status: int = 200) -> None:
    def flood(request: httpx.Request) -> httpx.Response:
        if request.url.params.get("ensemble") == "true":
            days = _days(TODAY, 7)
            daily = {"time": days, "river_discharge": [10.0] * 7}
            daily |= {f"river_discharge_member{i:02d}": [10.0] * 7 for i in range(1, 51)}
            return httpx.Response(200, json={"latitude": RIVER[0], "longitude": RIVER[1], "daily": daily})
        return httpx.Response(200, json=_flood_past())  # past days: series and candidate cells

    mock.get(url__startswith=settings.flood_api_url).mock(side_effect=flood)
    mock.get(url__startswith=settings.weather_api_url).respond(
        weather_status, json=_weather() if weather_status == 200 else {"reason": "Minutely API request limit exceeded"}
    )


async def _run(client, weather_status: int = 200) -> dict:
    with respx.mock(assert_all_called=False) as mock:
        _mock_openmeteo(mock, weather_status)
        _mock_send(mock)
        resp = await client.post("/admin/alerts/run", headers=ADMIN)
    assert resp.status_code == 200
    return resp.json()


@pytest.mark.asyncio
async def test_alert_check_saves_series_and_cells_in_the_snapshot(client, watched, extras):
    await _run(client)
    detail = (await client.get(f"/public/locations/{watched}")).json()
    s = detail["series"]
    assert len(s["past_discharge"]) == 30 and len(s["past_rain"]) == 30
    assert len(s["forecast_rain"]) == 7 and len(s["hourly_rain"]) == 48
    assert s["forecast_rain"][0]["date"] == detail["days"][0]["date"] == TODAY.isoformat()
    assert s["past_discharge"][-1]["date"] == (TODAY - timedelta(days=1)).isoformat()
    assert detail["candidates"] == [
        {"river_lat": RIVER[0], "river_lon": RIVER[1], "mean_discharge_m3s": 64.5, "distance_km": 7.25, "is_nearest": True}
    ]
    assert "candidates" not in s

    places = (await client.get("/public/locations")).json()
    assert [d["date"] for d in places[0]["strip"]] == _days(TODAY, 7)
    assert {d["level"] for d in places[0]["strip"]} == {"Low"}


@pytest.mark.asyncio
async def test_a_busy_weather_api_still_saves_the_snapshot_without_series(client, watched, extras):
    summary = await _run(client, weather_status=429)
    assert summary["locations_scored"] == 1
    detail = (await client.get(f"/public/locations/{watched}")).json()
    assert detail["highest_level"] == "Low"
    assert detail["series"] is None and detail["candidates"] == []


@pytest.mark.asyncio
async def test_open_meteo_429_is_a_busy_error():
    from app.data_sources.openmeteo import fetch_flood

    with respx.mock as mock:
        mock.get(url__startswith=settings.flood_api_url).respond(429, json={"reason": "Hourly API request limit exceeded"})
        async with httpx.AsyncClient() as http:
            with pytest.raises(OpenMeteoBusyError):
                await fetch_flood(http, 1.0, 2.0, 7)
