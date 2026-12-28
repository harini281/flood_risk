"""MAP_REGION=US: the map, search, automatic rivers and replays cover the United States."""

import re
from datetime import date

import httpx
import pytest
import respx
from pydantic import SecretStr
from sqlalchemy import select

from app import showcase
from app.config import settings
from app.db_models import FloodThreshold, Location, RiskSnapshot, geog_point, utcnow
from app.services import us_replay
from tests.test_alert_service import ADMIN, _mock_flood, _subscribe, watched  # noqa: F401  (fixture)


@pytest.fixture(autouse=True)
def us(monkeypatch):
    monkeypatch.setattr(settings, "map_region", "US")
    monkeypatch.setattr(settings, "admin_token", ADMIN["X-Admin-Token"])


async def _river(session_factory, name: str, lat: float, lon: float) -> int:
    async with session_factory() as s:
        loc = Location(name=name, river_name=name, requested_lat=lat, requested_lon=lon, requested_point=geog_point(lat, lon),
                       river_lat=lat, river_lon=lon, river_point=geog_point(lat, lon), river_confirmed=True, kind="showcase")
        s.add(loc)
        await s.commit()
        return loc.id


@pytest.mark.asyncio
async def test_the_public_map_shows_only_us_rivers(client, session_factory):
    await _river(session_factory, "Mississippi", 35.15, -90.07)
    await _river(session_factory, "Rhine", 51.23, 6.77)
    assert [p["name"] for p in (await client.get("/public/locations")).json()] == ["Mississippi"]
    assert (await client.get("/public/brand")).json()["region"] == "US"


@pytest.mark.asyncio
async def test_place_search_offers_us_places_only(client):
    found = [{"name": "Paris", "country": c, "country_code": k, "latitude": 1.0, "longitude": 2.0} for c, k in (("France", "FR"), ("United States", "US"))]
    with respx.mock() as mock:
        mock.get(url__startswith=settings.geocoding_api_url).respond(json={"results": found})
        places = (await client.get("/public/places/search", params={"q": "Paris"})).json()
    assert [p["country_code"] for p in places] == ["US"]


def test_every_automatic_river_is_in_the_us():
    rivers = showcase.region_rivers()
    assert len(rivers) == 16 and all(showcase.is_us(r) for r in rivers)


@pytest.mark.asyncio
async def test_missing_rivers_are_placed_once(session_factory, monkeypatch):
    placed = []

    async def place(session, river, dry_run):
        placed.append(river.river)
        return {"status": "placed"}

    monkeypatch.setattr(showcase, "place_river", place)
    await _river(session_factory, "Mississippi", 35.15, -90.07)
    async with session_factory() as s:
        assert await showcase.place_missing(s, spacing=0) == 15
    assert "Mississippi" not in placed


@pytest.mark.asyncio
async def test_a_river_an_admin_removed_stays_off_the_map(client, session_factory, monkeypatch):
    placed = []

    async def place(session, river, dry_run):
        placed.append(river.river)
        return {"status": "placed"}

    monkeypatch.setattr(showcase, "place_river", place)
    monkeypatch.setattr(settings, "admin_token", ADMIN["X-Admin-Token"])
    await _river(session_factory, "Mississippi", 35.15, -90.07)
    async with session_factory() as s:
        river_id = (await s.scalars(select(Location.id))).one()
    assert (await client.delete(f"/locations/{river_id}", headers=ADMIN)).status_code == 204
    async with session_factory() as s:
        assert await showcase.place_missing(s, spacing=0) == 15
    assert "Mississippi" not in placed


@pytest.mark.asyncio
async def test_forecasts_are_saved_without_a_telegram_token(client, session_factory, watched, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "telegram_bot_token", SecretStr(""))
    await _subscribe(session_factory, watched, "111")
    with respx.mock(assert_all_called=False) as mock:
        _mock_flood(mock, 400.0)
        telegram = mock.post(re.compile("api.telegram.org")).respond(json={"ok": True})
        resp = await client.post("/admin/alerts/run", headers=ADMIN)
    body = resp.json()
    assert resp.status_code == 200 and body["telegram_ready"] is False
    assert body["locations_scored"] == 1 and body["alerts_sent"] == 0 and body["failed"] == 0
    assert not telegram.called
    async with session_factory() as s:
        assert (await s.execute(select(RiskSnapshot))).scalars().first() is not None


@pytest.mark.parametrize(("flow", "level"), [(None, None), (90, "Low"), (110, "Elevated"), (160, "High"), (230, "Severe")])
def test_a_replay_day_gets_the_highest_level_it_passes(flow, level):
    assert us_replay.level_for(flow, 100, 150, 220) == level


@pytest.mark.asyncio
async def test_a_replay_is_built_from_the_model_record_and_cached(client, session_factory, monkeypatch):
    flood = us_replay.flood_by_id("memphis-2011")
    calls = []

    async def candidates(db, lat, lon):
        calls.append("cells")
        return {"candidates": [{"river_lat": 35.125, "river_lon": -90.075, "mean_discharge_m3s": 9000.0}]}

    async def levels(db, lat, lon):
        return FloodThreshold(level_2y=100, level_5y=150, level_20y=220, years_used=26, computed_at=utcnow()), True

    async def history(lat, lon):
        return {"dates": ["2011-05-09", "2011-05-10"], "values": [120.0, 230.0]}

    monkeypatch.setattr(us_replay.trip_data, "river_candidates", candidates)
    monkeypatch.setattr(us_replay, "get_or_compute_thresholds", levels)
    monkeypatch.setattr(us_replay, "fetch_discharge_history", history)
    with respx.mock() as mock:
        rain = mock.get(url__startswith=settings.weather_archive_url).mock(
            return_value=httpx.Response(200, json={"daily": {"time": ["2011-05-10"], "precipitation_sum": [12.5]}}))
        first = (await client.get("/public/replays/memphis-2011")).json()
        again = (await client.get("/public/replays/memphis-2011")).json()
        assert rain.call_count == 1
    assert first == again and calls == ["cells"]
    days = {d["date"]: d for d in first["days"]}
    assert len(days) == (flood.end - flood.start).days + 1
    assert days["2011-05-10"] == {"date": "2011-05-10", "discharge": 230.0, "pct_2y": 230.0, "level": "Severe", "rain_mm": 12.5}
    assert days["2011-04-10"]["level"] is None  # no value stays no data, never a guess
    assert first["crest"]["feet"] == 48.03
    assert (await client.get("/public/replays/nope")).status_code == 404


def test_the_crest_falls_inside_each_replay():
    for f in us_replay.FLOODS:
        assert f.start < f.crest < f.end < date(2022, 12, 31)
