"""The worldwide explorer and public place search. Open-Meteo is mocked; no live calls.

The mocked grid: the point (6.91, 80.08) is nearest to a small stream cell at
(6.925, 80.075) carrying 2 m³/s; the cell one step west, (6.925, 80.025), is a river
carrying 300 m³/s. Flood levels for both are saved up front, so no history download.
"""

import math
from datetime import timedelta

import httpx
import pytest
import pytest_asyncio
import respx
from sqlalchemy import func, select

from app.config import settings
from app.db_models import FloodThreshold, Location, utcnow
from app.routes.explore import explore_rate_limit, search_rate_limit
from tests.test_series import TODAY, _days, _weather

POINT = {"lat": 6.91, "lon": 80.08}
STREAM = (6.925, 80.075)
RIVER = (6.925, 80.025)


def _snap(v: float) -> float:
    return round(math.floor(v / 0.05) * 0.05 + 0.025, 3)


def _flow(lat: float, lon: float) -> float:
    return 300.0 if (lat, lon) == RIVER else 2.0


@pytest.fixture(autouse=True)
def fresh_limits():
    explore_rate_limit.reset()
    search_rate_limit.reset()
    yield
    explore_rate_limit.reset()
    search_rate_limit.reset()


@pytest_asyncio.fixture
async def levels(session_factory):
    async with session_factory() as session:
        for lat, lon in (STREAM, RIVER):
            session.add(FloodThreshold(
                river_lat=lat, river_lon=lon, level_2y=100.0, level_5y=200.0, level_20y=300.0,
                gumbel_loc=1.0, gumbel_scale=1.0, years_used=26, computed_at=utcnow(),
            ))
        await session.commit()


def _mock(mock: respx.MockRouter, flood_status: int = 200) -> dict[str, respx.Route]:
    def flood(request: httpx.Request) -> httpx.Response:
        if flood_status != 200:
            return httpx.Response(flood_status, json={"reason": "Hourly API request limit exceeded"})
        p = request.url.params
        lat, lon = _snap(float(p["latitude"])), _snap(float(p["longitude"]))
        flow = _flow(lat, lon)
        if p.get("ensemble") == "true":
            daily = {"time": _days(TODAY, 7), "river_discharge": [flow] * 7}
            daily |= {f"river_discharge_member{i:02d}": [flow * 0.5] * 7 for i in range(1, 51)}
        elif p.get("past_days"):
            daily = {"time": _days(TODAY - timedelta(days=30), 30), "river_discharge": [flow] * 30}
        else:
            daily = {"time": [TODAY.isoformat()], "river_discharge": [flow]}
        return httpx.Response(200, json={"latitude": lat, "longitude": lon, "daily": daily})

    return {
        "flood": mock.get(url__startswith=settings.flood_api_url).mock(side_effect=flood),
        "weather": mock.get(url__startswith=settings.weather_api_url).respond(200, json=_weather()),
    }


async def _locations(session_factory) -> int:
    async with session_factory() as session:
        return (await session.execute(select(func.count()).select_from(Location))).scalar_one()


@pytest.mark.asyncio
async def test_explore_follows_the_nearest_cell_and_offers_the_larger_river(client, session_factory, levels):
    with respx.mock(assert_all_called=False) as mock:
        _mock(mock)
        resp = await client.get("/public/explore", params=POINT)
    assert resp.status_code == 200
    data = resp.json()
    assert (data["river_latitude"], data["river_longitude"]) == STREAM
    assert len(data["candidates"]) == 9
    assert data["candidates"][0]["mean_discharge_m3s"] == 300.0  # largest first
    hint = data["small_stream"]
    assert hint["message"].startswith("This place may follow a small stream. A larger river is")
    assert (hint["larger"]["river_lat"], hint["larger"]["river_lon"]) == RIVER
    assert data["warning"] and "larger river is close by" in data["warning"]
    assert len(data["days"]) == 7 and len(data["strip"]) == 7
    assert len(data["series"]["past_discharge"]) == 30 and len(data["series"]["hourly_rain"]) == 48
    assert data["flood_levels"] == {"level_2y": 100.0, "level_5y": 200.0, "level_20y": 300.0}
    assert await _locations(session_factory) == 0  # explore never saves a location


@pytest.mark.asyncio
async def test_switching_to_the_larger_river(client, levels):
    with respx.mock(assert_all_called=False) as mock:
        _mock(mock)
        resp = await client.get("/public/explore", params={**POINT, "river_lat": RIVER[0], "river_lon": RIVER[1]})
    data = resp.json()
    assert (data["river_latitude"], data["river_longitude"]) == RIVER
    assert data["small_stream"] is None
    assert data["highest_level"] == "Warning"  # every run at 150: above the 2 year level, below the 20 year


@pytest.mark.asyncio
@pytest.mark.parametrize("params", [{"river_lat": 1.0, "river_lon": 1.0}, {"river_lat": RIVER[0]}])
async def test_unknown_or_half_given_cells_are_refused(client, levels, params):
    with respx.mock(assert_all_called=False) as mock:
        _mock(mock)
        resp = await client.get("/public/explore", params={**POINT, **params})
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_results_are_cached_per_cell(client, levels):
    with respx.mock(assert_all_called=False) as mock:
        routes = _mock(mock)
        await client.get("/public/explore", params=POINT)
        calls = routes["flood"].call_count + routes["weather"].call_count
        again = await client.get("/public/explore", params=POINT)
        assert again.status_code == 200
        assert routes["flood"].call_count + routes["weather"].call_count == calls  # no new calls


@pytest.mark.asyncio
async def test_a_busy_open_meteo_gives_a_friendly_try_again(client, levels):
    with respx.mock(assert_all_called=False) as mock:
        _mock(mock, flood_status=429)
        resp = await client.get("/public/explore", params=POINT)
    assert resp.status_code == 503
    assert resp.headers["retry-after"] == "60"
    assert resp.json()["detail"] == "The forecast service is busy right now. Please try again in a minute."


@pytest.mark.asyncio
async def test_explore_is_rate_limited_per_visitor(client, levels):
    with respx.mock(assert_all_called=False) as mock:
        _mock(mock)
        codes = [(await client.get("/public/explore", params=POINT)).status_code for _ in range(9)]
    assert codes[:8] == [200] * 8
    assert codes[8] == 429


@pytest.mark.asyncio
async def test_no_river_data_is_a_clear_not_found(client):
    def sea(request: httpx.Request) -> httpx.Response:
        p = request.url.params
        return httpx.Response(200, json={"latitude": _snap(float(p["latitude"])), "longitude": _snap(float(p["longitude"])),
                                         "daily": {"time": [], "river_discharge": []}})

    with respx.mock(assert_all_called=False) as mock:
        mock.get(url__startswith=settings.flood_api_url).mock(side_effect=sea)
        resp = await client.get("/public/explore", params={"lat": 0.0, "lon": -30.0})
    assert resp.status_code == 404
    assert "no river data" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_public_place_search_needs_no_account_and_names_the_country(client):
    answer = {"results": [{"name": "Hanwella", "admin1": "Western", "admin2": "Colombo", "country": "Sri Lanka",
                           "country_code": "LK", "latitude": 6.9, "longitude": 80.08}]}
    with respx.mock as mock:
        mock.get(url__startswith=settings.geocoding_api_url).respond(200, json=answer)
        resp = await client.get("/public/places/search", params={"q": "Hanwella"})
    assert resp.status_code == 200
    assert resp.json() == [{"name": "Hanwella", "region": "Western", "subregion": "Colombo", "country": "Sri Lanka",
                            "country_code": "LK", "lat": 6.9, "lon": 80.08}]


@pytest.mark.asyncio
async def test_a_busy_place_search_asks_to_try_again(client):
    with respx.mock as mock:
        mock.get(url__startswith=settings.geocoding_api_url).respond(429, json={"reason": "limit"})
        resp = await client.get("/public/places/search", params={"q": "Kandy"})
    assert resp.status_code == 503
