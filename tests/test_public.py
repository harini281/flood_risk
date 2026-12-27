from datetime import timedelta

import pytest
import pytest_asyncio
import respx
from sqlalchemy import func, select

from app.config import settings
from app.db_models import Location, RiskSnapshot, Subscriber, geog_point, utcnow
from app.risk.levels import discharge_summary
from app.routes.public import is_stale, public_rate_limit
from tests.test_alert_service import (  # noqa: F401  (fixtures are found by name)
    ADMIN,
    TOKEN,
    _mock_flood,
    _mock_send,
    _subscribe,
    tokens,
    watched,
)

SUMMARY_FIELDS = {
    "id", "name", "latitude", "longitude", "river_latitude", "river_longitude",
    "highest_level", "highest_level_date", "computed_at", "stale", "strip",
    "kind", "river_name", "continent", "timezone", "peak_pct_2y",
}
DETAIL_FIELDS = SUMMARY_FIELDS | {"flood_levels", "days", "series", "candidates", "authority_line"}
DAY_FIELDS = {"date", "p2", "p5", "p20", "level", "closest_approach_pct", "discharge"}


@pytest.fixture(autouse=True)
def fresh_rate_limit():
    public_rate_limit.reset()
    yield
    public_rate_limit.reset()


@pytest_asyncio.fixture
async def showcase(session_factory, watched) -> int:
    """The test place, as a showcase river: the only kind the public map shows."""
    async with session_factory() as session:
        (await session.get(Location, watched)).kind = "showcase"
        await session.commit()
    return watched


async def _run_check(client, discharge: float) -> dict:
    with respx.mock(assert_all_called=False) as mock:
        _mock_flood(mock, discharge)
        _mock_send(mock)
        resp = await client.post("/admin/alerts/run", headers=ADMIN)
    assert resp.status_code == 200
    return resp.json()


async def _snapshots(session_factory) -> list[RiskSnapshot]:
    async with session_factory() as session:
        return list((await session.execute(select(RiskSnapshot).order_by(RiskSnapshot.id))).scalars())


async def _add_location(session_factory, name: str, confirmed: bool) -> int:
    async with session_factory() as session:
        loc = Location(
            name=name,
            kind="showcase",
            requested_lat=50.94,
            requested_lon=6.96,
            requested_point=geog_point(50.94, 6.96),
            river_lat=50.925,
            river_lon=6.925,
            river_point=geog_point(50.925, 6.925),
            river_confirmed=confirmed,
        )
        session.add(loc)
        await session.commit()
        return loc.id


# --- what is public -----------------------------------------------------------------


@pytest.mark.asyncio
async def test_public_locations_need_no_token_and_list_only_confirmed_places(
    client, session_factory, showcase
):
    await _add_location(session_factory, "Unconfirmed town", confirmed=False)
    resp = await client.get("/public/locations")  # no admin token
    assert resp.status_code == 200
    assert resp.json() == [
        {
            "id": showcase,
            "name": "Test town",
            "latitude": 6.91,
            "longitude": 80.08,
            "river_latitude": 6.975006,
            "river_longitude": 80.07501,
            "highest_level": None,
            "highest_level_date": None,
            "computed_at": None,
            "stale": True,
            "strip": [],
            "kind": "showcase",
            "river_name": None,
            "continent": "Asia",
            "timezone": None,
            "peak_pct_2y": None,
        }
    ]


@pytest.mark.asyncio
async def test_unconfirmed_and_unknown_locations_are_not_found(client, session_factory, showcase):
    unconfirmed = await _add_location(session_factory, "Unconfirmed town", confirmed=False)
    assert (await client.get(f"/public/locations/{unconfirmed}")).status_code == 404
    assert (await client.get("/public/locations/9999")).status_code == 404


@pytest.mark.asyncio
async def test_public_endpoints_never_return_contacts_or_tokens(client, session_factory, showcase):
    await _subscribe(session_factory, showcase, "7862654822")
    await client.post(
        "/subscribers",
        json={"location_id": showcase, "channel": "email", "contact": "private@example.com"},
    )
    await _run_check(client, 150.0)
    async with session_factory() as session:
        unsubscribe_tokens = [s.unsubscribe_token for s in (await session.execute(select(Subscriber))).scalars()]

    listing = await client.get("/public/locations")
    detail = await client.get(f"/public/locations/{showcase}")
    assert set(listing.json()[0]) == SUMMARY_FIELDS
    assert set(detail.json()) == DETAIL_FIELDS
    assert all(set(day) == DAY_FIELDS for day in detail.json()["days"])
    secrets = ["7862654822", "private@example.com", "telegram", "email", "subscriber",
               TOKEN, settings.admin_token, *unsubscribe_tokens]
    for text in (listing.text, detail.text):
        for secret in secrets:
            assert secret not in text


# --- snapshots ------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_alert_check_saves_a_snapshot_served_by_the_public_endpoints(
    client, session_factory, showcase
):
    before = utcnow()
    summary = await _run_check(client, 400.0)  # above the 20 year level: Severe on day 2
    assert summary["locations_scored"] == 1

    [snap] = await _snapshots(session_factory)
    assert snap.location_id == showcase
    assert (snap.highest_level, snap.highest_level_date.isoformat()) == ("Severe", "2026-12-18")
    assert (snap.level_2y, snap.level_5y, snap.level_20y) == (100.0, 200.0, 300.0)
    assert before - timedelta(seconds=1) <= snap.computed_at <= utcnow()

    detail = (await client.get(f"/public/locations/{showcase}")).json()
    assert detail["stale"] is False
    assert (detail["highest_level"], detail["highest_level_date"]) == ("Severe", "2026-12-18")
    assert detail["flood_levels"] == {"level_2y": 100.0, "level_5y": 200.0, "level_20y": 300.0}
    assert detail["days"] == [
        {"date": "2026-12-17", "p2": 0.0, "p5": 0.0, "p20": 0.0, "level": "Low",
         "closest_approach_pct": 10.0,
         "discharge": {"mean": 10.0, "max": 10.0, "p25": 10.0, "p75": 10.0}},
        {"date": "2026-12-18", "p2": 1.0, "p5": 1.0, "p20": 1.0, "level": "Severe",
         "closest_approach_pct": 400.0,
         "discharge": {"mean": 400.0, "max": 400.0, "p25": 400.0, "p75": 400.0}},
    ]
    [row] = (await client.get("/public/locations")).json()
    assert (row["highest_level"], row["stale"]) == ("Severe", False)


@pytest.mark.asyncio
async def test_every_check_adds_a_snapshot_and_the_latest_is_shown(client, session_factory, showcase):
    await _run_check(client, 400.0)
    await _run_check(client, 20.0)
    assert [s.highest_level for s in await _snapshots(session_factory)] == ["Severe", "Low"]
    [row] = (await client.get("/public/locations")).json()
    assert row["highest_level"] == "Low"


@pytest.mark.asyncio
async def test_unconfirmed_locations_get_no_snapshot(client, session_factory, showcase):
    await _add_location(session_factory, "Unconfirmed town", confirmed=False)
    summary = await _run_check(client, 150.0)
    assert summary["locations_scored"] == 2  # both scored, as before
    assert [s.location_id for s in await _snapshots(session_factory)] == [showcase]


@pytest.mark.asyncio
async def test_failed_scoring_keeps_the_previous_snapshot(client, session_factory, showcase):
    await _run_check(client, 150.0)
    first = (await client.get(f"/public/locations/{showcase}")).json()
    with respx.mock(assert_all_called=False) as mock:
        mock.get(url__startswith=settings.flood_api_url).respond(500, json={})
        _mock_send(mock)
        summary = (await client.post("/admin/alerts/run", headers=ADMIN)).json()
    assert summary["score_errors"] == 1
    assert len(await _snapshots(session_factory)) == 1
    assert (await client.get(f"/public/locations/{showcase}")).json() == first


# --- stale flag -------------------------------------------------------------------------


def test_is_stale_after_twelve_hours():
    now = utcnow()
    assert is_stale(None, now)
    assert not is_stale(now - timedelta(hours=11, minutes=59), now)
    assert is_stale(now - timedelta(hours=12, minutes=1), now)


@pytest.mark.asyncio
@pytest.mark.parametrize(("age_hours", "stale"), [(1, False), (11.5, False), (13, True), (48, True)])
async def test_public_stale_flag(client, session_factory, showcase, age_hours, stale):
    async with session_factory() as session:
        session.add(
            RiskSnapshot(
                location_id=showcase,
                computed_at=utcnow() - timedelta(hours=age_hours),
                highest_level="Elevated",
                highest_level_date=utcnow().date(),
                level_2y=100.0,
                level_5y=200.0,
                level_20y=300.0,
                days=[],
            )
        )
        await session.commit()
    [row] = (await client.get("/public/locations")).json()
    detail = (await client.get(f"/public/locations/{showcase}")).json()
    assert row["stale"] is stale and detail["stale"] is stale
    assert row["highest_level"] == "Elevated"  # the last level is still shown, flagged


# --- rate limit and CORS -------------------------------------------------------------------


@pytest.mark.asyncio
async def test_public_endpoints_are_rate_limited(client, showcase):
    for _ in range(public_rate_limit.limit):
        assert (await client.get("/public/locations")).status_code == 200
    resp = await client.get(f"/public/locations/{showcase}")
    assert resp.status_code == 429
    assert int(resp.headers["retry-after"]) >= 1


def test_rate_limit_window_frees_up():
    now = [0.0]
    from app.ratelimit import RateLimit

    limit = RateLimit(limit=2, window=60.0, clock=lambda: now[0])
    assert limit.check("a") is None and limit.check("a") is None
    assert limit.check("a") == pytest.approx(60.0)
    assert limit.check("b") is None  # per client
    now[0] = 60.0
    assert limit.check("a") is None


@pytest.mark.asyncio
async def test_cors_allows_the_dashboard_origin(client):
    resp = await client.get("/public/locations", headers={"Origin": "http://localhost:5173"})
    assert resp.headers["access-control-allow-origin"] == "http://localhost:5173"


@pytest.mark.asyncio
async def test_cors_lets_the_dashboard_send_the_admin_header(client):
    resp = await client.options(
        "/admin/alerts/run",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "x-admin-token",
        },
    )
    assert resp.status_code == 200
    assert "x-admin-token" in resp.headers["access-control-allow-headers"].lower()


@pytest.mark.asyncio
@pytest.mark.parametrize("origin", ["http://localhost:3000", "https://evil.example.com"])
async def test_cors_rejects_other_origins(client, origin):
    resp = await client.get("/public/locations", headers={"Origin": origin})
    assert "access-control-allow-origin" not in resp.headers
    preflight = await client.options(
        "/admin/alerts/run",
        headers={"Origin": origin, "Access-Control-Request-Method": "POST",
                 "Access-Control-Request-Headers": "x-admin-token"},
    )
    assert "access-control-allow-origin" not in preflight.headers


# --- admin subscriber counts ---------------------------------------------------------------


@pytest.mark.asyncio
async def test_subscriber_counts_need_the_admin_token(client):
    assert (await client.get("/admin/subscriber-counts")).status_code == 401
    assert (await client.get("/admin/subscriber-counts", headers={"X-Admin-Token": "wrong"})).status_code == 403


@pytest.mark.asyncio
async def test_subscriber_counts_are_counts_only(client, session_factory, showcase):
    await _subscribe(session_factory, showcase, "7862654822")
    await _subscribe(session_factory, showcase, "555", active=False)
    await _subscribe(session_factory, showcase, "someone@example.com", channel="email")
    other = await _add_location(session_factory, "Cologne", confirmed=True)

    resp = await client.get("/admin/subscriber-counts", headers=ADMIN)
    assert resp.json() == [
        {"location_id": showcase, "name": "Test town", "river_confirmed": True,
         "active_telegram": 1, "active_email": 1, "stopped": 1},
        {"location_id": other, "name": "Cologne", "river_confirmed": True,
         "active_telegram": 0, "active_email": 0, "stopped": 0},
    ]
    for contact in ("7862654822", "555", "someone@example.com", "token-"):
        assert contact not in resp.text


# --- discharge summary -------------------------------------------------------------------------


def test_discharge_summary():
    assert discharge_summary([4.0, 1.0, 3.0, 2.0, 5.0]) == {"mean": 3.0, "max": 5.0, "p25": 2.0, "p75": 4.0}
    assert discharge_summary([1.0, 2.0]) == {"mean": 1.5, "max": 2.0, "p25": 1.25, "p75": 1.75}
    with pytest.raises(ValueError):
        discharge_summary([])


@pytest.mark.asyncio
async def test_snapshots_are_deleted_with_their_location(session_factory, showcase):
    async with session_factory() as session:
        session.add(RiskSnapshot(location_id=showcase, computed_at=utcnow(), highest_level="Low",
                                 highest_level_date=utcnow().date(), level_2y=1, level_5y=2,
                                 level_20y=3, days=[]))
        await session.commit()
        await session.delete(await session.get(Location, showcase))
        await session.commit()
        assert (await session.execute(select(func.count()).select_from(RiskSnapshot))).scalar() == 0


@pytest.mark.asyncio
async def test_test_and_pilot_places_are_never_public(client, session_factory, watched):
    """A confirmed place that is not a showcase river (a test or pilot place) stays private."""
    assert (await client.get("/public/locations")).json() == []
    assert (await client.get(f"/public/locations/{watched}")).status_code == 404
    names = [p["name"] for p in (await client.get("/public/locations")).json()]
    assert "Hanwella" not in names and "Cologne" not in names


@pytest.mark.asyncio
async def test_overview_gives_counts_and_check_status_only(client, session_factory):
    from datetime import timedelta

    from app.db_models import JobRun, Subscriber, AlertSent, Location, utcnow

    async with session_factory() as session:
        loc = Location(name="Overview river", requested_lat=1.0, requested_lon=2.0, river_lat=1.0, river_lon=2.0,
                       requested_point=geog_point(1.0, 2.0), river_point=geog_point(1.0, 2.0),
                       river_confirmed=True, kind="showcase")
        session.add(loc)
        await session.flush()
        sub = Subscriber(location_id=loc.id, channel="telegram", contact="555000111", language="en",
                         active=True, unsubscribe_token="tok-overview")
        session.add(sub)
        await session.flush()
        now = utcnow()
        session.add_all([
            AlertSent(subscriber_id=sub.id, location_id=loc.id, level="Elevated", kind="alert", status="sent", sent_at=now),
            AlertSent(subscriber_id=sub.id, location_id=loc.id, level="Low", kind="all_clear", status="sent", sent_at=now),
            AlertSent(subscriber_id=sub.id, location_id=loc.id, level="Elevated", kind="alert", status="failed", sent_at=now),
            AlertSent(subscriber_id=sub.id, location_id=loc.id, level="Elevated", kind="alert", status="sent",
                      sent_at=now - timedelta(days=9)),
            JobRun(job_name="scheduled_alert_check", status="success", started_at=now, finished_at=now),
        ])
        await session.commit()

    body = (await client.get("/public/overview")).json()
    assert body["activity"] == {"alert": 1, "all_clear": 1, "test": 0, "failed": 1}
    assert body["activity_days"] == 7
    assert body["latest_check"]["status"] == "success"
    text = str(body)
    assert "555000111" not in text and "tok-overview" not in text and "Overview river" not in text
