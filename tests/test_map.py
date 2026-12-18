from datetime import datetime, timedelta

import pytest
import respx
from sqlalchemy import select

from app.config import settings
from app.db_models import Location, LocationRisk, Subscriber, geog_point, utcnow
from tests.test_alert_service import (  # noqa: F401  (fixtures are found by name)
    ADMIN,
    _mock_flood,
    _mock_send,
    _subscribe,
    tokens,
    watched,
)

FIELDS = {"id", "name", "latitude", "longitude", "risk_level", "risk_date", "scored_at"}


async def _run_check(client, discharge: float) -> dict:
    with respx.mock(assert_all_called=False) as mock:
        _mock_flood(mock, discharge)
        _mock_send(mock)
        resp = await client.post("/admin/alerts/run", headers=ADMIN)
    assert resp.status_code == 200
    return resp.json()


@pytest.mark.asyncio
async def test_map_lists_locations_without_a_token(client, location_id):
    resp = await client.get("/map/locations")  # public: no admin token
    assert resp.status_code == 200
    assert resp.json() == [
        {
            "id": location_id,
            "name": "Test town",
            "latitude": 6.91,
            "longitude": 80.08,
            "risk_level": None,
            "risk_date": None,
            "scored_at": None,
        }
    ]


@pytest.mark.asyncio
async def test_map_never_returns_subscriber_data(client, session_factory, watched):
    await _subscribe(session_factory, watched, "7862654822")
    await client.post(
        "/subscribers",
        json={"location_id": watched, "channel": "email", "contact": "private@example.com"},
    )
    await _run_check(client, 150.0)
    async with session_factory() as session:
        tokens_ = [s.unsubscribe_token for s in (await session.execute(select(Subscriber))).scalars()]

    resp = await client.get("/map/locations")
    [row] = resp.json()
    assert set(row) == FIELDS
    for secret in ["7862654822", "private@example.com", "telegram", "email", *tokens_]:
        assert secret not in resp.text


@pytest.mark.asyncio
async def test_alert_check_saves_the_score_shown_on_the_map(client, session_factory, watched):
    before = utcnow()
    await _subscribe(session_factory, watched, "111")
    summary = await _run_check(client, 400.0)  # above the 20 year level: Severe
    assert summary["locations_scored"] == 1

    [row] = (await client.get("/map/locations")).json()
    assert (row["risk_level"], row["risk_date"]) == ("Severe", "2026-12-18")
    assert before - timedelta(seconds=1) <= datetime.fromisoformat(row["scored_at"]) <= utcnow()

    await _run_check(client, 20.0)
    [row] = (await client.get("/map/locations")).json()
    assert row["risk_level"] == "Low"


@pytest.mark.asyncio
async def test_locations_without_subscribers_are_scored_but_not_alerted(
    client, session_factory, watched
):
    summary = await _run_check(client, 150.0)
    assert (summary["locations_scored"], summary["locations_checked"]) == (1, 0)
    [row] = (await client.get("/map/locations")).json()
    assert row["risk_level"] == "Warning"


@pytest.mark.asyncio
async def test_failed_scoring_keeps_the_previous_score(client, session_factory, watched):
    await _run_check(client, 150.0)
    [first] = (await client.get("/map/locations")).json()

    with respx.mock(assert_all_called=False) as mock:
        mock.get(url__startswith=settings.flood_api_url).respond(500, json={})
        _mock_send(mock)
        summary = (await client.post("/admin/alerts/run", headers=ADMIN)).json()
    assert summary["score_errors"] == 1

    [after] = (await client.get("/map/locations")).json()
    assert after == first


@pytest.mark.asyncio
async def test_map_lists_every_location_in_id_order(client, session_factory, location_id):
    async with session_factory() as session:
        other = Location(
            name="Cologne",
            requested_lat=50.94,
            requested_lon=6.96,
            requested_point=geog_point(50.94, 6.96),
            river_lat=50.925003,
            river_lon=6.925003,
            river_point=geog_point(50.925003, 6.925003),
        )
        session.add(other)
        await session.flush()
        session.add(
            LocationRisk(location_id=other.id, level="Watch", risk_date=utcnow().date(), scored_at=utcnow())
        )
        await session.commit()

    rows = (await client.get("/map/locations")).json()
    assert [(r["name"], r["risk_level"]) for r in rows] == [("Test town", None), ("Cologne", "Watch")]


# --- CORS -------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_cors_allows_the_dashboard_origin(client):
    resp = await client.get("/map/locations", headers={"Origin": "http://localhost:5173"})
    assert resp.headers["access-control-allow-origin"] == "http://localhost:5173"


@pytest.mark.asyncio
@pytest.mark.parametrize("origin", ["http://localhost:3000", "https://evil.example.com"])
async def test_cors_rejects_other_origins(client, origin):
    resp = await client.get("/map/locations", headers={"Origin": origin})
    assert "access-control-allow-origin" not in resp.headers

