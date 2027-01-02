"""Trip planner: privacy, limits, forecast versus history, summary, caching, trip alerts.

No live calls: Open-Meteo and Telegram are mocked.
"""

import json
from datetime import date, timedelta

import httpx
import pytest
import pytest_asyncio
import respx
from pydantic import SecretStr
from sqlalchemy import select

from app.config import settings
from app.db_models import ApiCache, Trip, TripAlertSent, TripStop, User, utcnow
from app.routes import accounts, trips
from app.services import trip_alert_service, trip_data
from app.services.trip_outlook import (
    BEYOND_FORECAST,
    HISTORY_NOTE,
    forecast_days,
    month_history,
    months_between,
    stop_mode,
    trip_summary,
)

TODAY = date(2027, 1, 10)
TOKEN = "12345:FAKE-test-token"
TELEGRAM = f"https://api.telegram.org/bot{TOKEN}"
RIVER = {"river_lat": 6.925, "river_lon": 79.875}
CANDIDATES = {
    "candidates": [
        {**RIVER, "mean_discharge_m3s": 120.0, "distance_km": 3.1, "is_nearest": False},
        {"river_lat": 6.925, "river_lon": 79.825, "mean_discharge_m3s": 2.0, "distance_km": 1.2, "is_nearest": True},
    ],
    "warning": "A larger river is close by: the cell at (6.925, 79.875) ...",
    "nearest_point": {"latitude": 6.925, "longitude": 79.825},
}


@pytest.fixture(autouse=True)
def setup(monkeypatch):
    for limit in (*accounts.ALL_LIMITS, trips.search_limit, trips.outlook_limit, trips.stop_limit):
        limit.reset()
    monkeypatch.setattr(settings, "telegram_bot_token", SecretStr(TOKEN))

    async def fake_candidates(lat, lon):
        return CANDIDATES

    monkeypatch.setattr(trip_data, "find_river_candidates", fake_candidates)


def _risk_days(start: date, levels: list[str]) -> list[dict]:
    return [
        {"date": (start + timedelta(days=i)).isoformat(), "level": lvl, "p2": 0.5, "p5": 0.1, "p20": 0.0,
         "closest_approach_pct": 80.0}
        for i, lvl in enumerate(levels)
    ]


# --- pure logic ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "arrive, leave, mode",
    [
        (TODAY - timedelta(days=5), TODAY - timedelta(days=1), "past"),
        (TODAY - timedelta(days=2), TODAY, "forecast"),
        (TODAY, TODAY, "forecast"),
        (TODAY + timedelta(days=6), TODAY + timedelta(days=9), "forecast"),  # starts on day 7
        (TODAY + timedelta(days=7), TODAY + timedelta(days=8), "history"),  # starts on day 8
        (TODAY + timedelta(days=40), TODAY + timedelta(days=42), "history"),
    ],
)
def test_forecast_or_history(arrive, leave, mode):
    assert stop_mode(arrive, leave, TODAY) == mode


def test_forecast_days_cover_the_stop_and_mark_days_beyond_the_forecast():
    risk = _risk_days(TODAY, ["Low"] * 7)
    rain = {TODAY.isoformat(): 12.5}
    rows = forecast_days(TODAY - timedelta(days=1), TODAY + timedelta(days=8), TODAY, risk, rain)
    assert rows[0]["date"] == TODAY.isoformat() and rows[0]["rain_mm"] == 12.5  # past days dropped
    assert [r["level"] for r in rows[:7]] == ["Low"] * 7
    assert rows[7]["level"] is None and rows[7]["note"] == BEYOND_FORECAST
    assert len(rows) == 9


def test_month_history_counts_years_above_the_2_year_level():
    monthly = {"2001-05": 50.0, "2002-05": 150.0, "2003-05": 101.0, "2003-06": 500.0}
    assert month_history(monthly, 100.0, 5) == {
        "month": 5, "years_with_data": 3, "years_above_2y": 2, "first_year": 2001, "last_year": 2003,
    }
    assert month_history(monthly, 100.0, 7)["years_with_data"] == 0


def test_months_between():
    assert months_between(date(2027, 1, 30), date(2027, 2, 2)) == [1, 2]


def test_trip_summary_picks_the_highest_level_then_the_earliest_day():
    stops = [
        {"id": 1, "name": "Colombo", "position": 1, "mode": "forecast",
         "days": [{"date": "2027-01-11", "level": "Elevated"}, {"date": "2027-01-12", "level": "High"}]},
        {"id": 2, "name": "Galle", "position": 2, "mode": "forecast",
         "days": [{"date": "2027-01-11", "level": "High"}]},
        {"id": 3, "name": "Kandy", "position": 3, "mode": "history"},
    ]
    summary = trip_summary(stops)
    assert summary["highest"] == {"level": "High", "date": "2027-01-11", "stop_id": 2, "stop_name": "Galle"}
    assert summary["stops_beyond_forecast"] == 1
    assert trip_summary([stops[2]])["highest"] is None


# --- API ------------------------------------------------------------------------------


async def _user(client, email: str) -> dict[str, str]:
    await client.post("/auth/signup", json={"email": email, "password": "a long password"})
    r = await client.post("/auth/signin", json={"email": email, "password": "a long password"})
    return {"X-CSRF-Token": r.json()["csrf_token"]}


@pytest_asyncio.fixture
async def ana(client) -> dict[str, str]:
    return await _user(client, "ana@example.com")


def _stop(name="Colombo", days_ahead=1, length=2, **extra) -> dict:
    arrive = date.today() + timedelta(days=days_ahead)
    return {"name": name, "region": "Western", "country": "Sri Lanka", "country_code": "LK",
            "lat": 6.93, "lon": 79.85, "arrive": arrive.isoformat(),
            "leave": (arrive + timedelta(days=length - 1)).isoformat(), **extra}


@pytest.mark.asyncio
async def test_users_cannot_see_each_others_trips(client, ana):
    trip = (await client.post("/trips", json={"name": "Mine"}, headers=ana)).json()
    stop = (await client.post(f"/trips/{trip['id']}/stops", json=_stop(), headers=ana)).json()
    client.cookies.clear()
    ben = await _user(client, "ben@example.com")
    assert (await client.get("/trips")).json() == []
    base = f"/trips/{trip['id']}"
    assert (await client.get(base)).status_code == 404
    assert (await client.get(base + "/outlook")).status_code == 404
    assert (await client.patch(base, json={"name": "Theirs"}, headers=ben)).status_code == 404
    assert (await client.post(base + "/stops", json=_stop(), headers=ben)).status_code == 404
    assert (await client.delete(f"{base}/stops/{stop['id']}", headers=ben)).status_code == 404
    assert (await client.delete(base, headers=ben)).status_code == 404


@pytest.mark.asyncio
async def test_stop_follows_the_nearest_cell_and_shows_the_warning(client, ana):
    trip = (await client.post("/trips", json={"name": "T"}, headers=ana)).json()
    stop = (await client.post(f"/trips/{trip['id']}/stops", json=_stop(), headers=ana)).json()
    assert (stop["river"]["lat"], stop["river"]["lon"]) == (6.925, 79.825)
    assert stop["river_warning"].startswith("A larger river is close by")
    # 2 against 120 m3/s: the small stream hint offers the larger river.
    assert stop["small_stream"]["larger"]["river_lon"] == 79.875
    assert "A larger river is 3.1 km away" in stop["small_stream"]["message"]
    # Switch to the larger river; only a candidate is allowed.
    url = f"/trips/{trip['id']}/stops/{stop['id']}"
    r = await client.patch(url, json={"river_lat": 6.925, "river_lon": 79.875}, headers=ana)
    assert r.json()["river"]["mean_discharge_m3s"] == 120.0
    assert r.json()["small_stream"] is None
    assert (await client.patch(url, json={"river_lat": 1.0, "river_lon": 1.0}, headers=ana)).status_code == 422


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "change, status",
    [({"leave": (date.today() - timedelta(days=1)).isoformat(), "arrive": (date.today() - timedelta(days=2)).isoformat()}, 422),
     ({"arrive": (date.today() + timedelta(days=5)).isoformat(), "leave": (date.today() + timedelta(days=4)).isoformat()}, 422),
     ({"arrive": date.today().isoformat(), "leave": (date.today() + timedelta(days=60)).isoformat()}, 422)],
)
async def test_stop_dates_are_checked(client, ana, change, status):
    trip = (await client.post("/trips", json={"name": "T"}, headers=ana)).json()
    r = await client.post(f"/trips/{trip['id']}/stops", json={**_stop(), **change}, headers=ana)
    assert r.status_code == status


@pytest.mark.asyncio
async def test_trip_and_stop_limits(client, ana, monkeypatch):
    monkeypatch.setattr(trips, "MAX_TRIPS_PER_USER", 2)
    for name in ("A", "B"):
        assert (await client.post("/trips", json={"name": name}, headers=ana)).status_code == 201
    assert (await client.post("/trips", json={"name": "C"}, headers=ana)).status_code == 409
    trip_id = (await client.get("/trips")).json()[0]["id"]
    for i in range(10):
        assert (await client.post(f"/trips/{trip_id}/stops", json=_stop(f"S{i}"), headers=ana)).status_code == 201
    assert (await client.post(f"/trips/{trip_id}/stops", json=_stop("S11"), headers=ana)).status_code == 409


@pytest.mark.asyncio
async def test_outlook_forecast_history_summary_and_official_lines(client, ana, monkeypatch):
    today = date.today()

    async def fake_risk(db, lat, lon):
        return {"days": _risk_days(today, ["Low", "Elevated", "High", "Low", "Low", "Low", "Low"]),
                "flood_levels": {"level_2y": 100.0, "level_5y": 150.0, "level_20y": 200.0}}

    async def fake_rain(db, lat, lon):
        return {today.isoformat(): 3.2}

    async def fake_history(db, lat, lon):
        month = (today + timedelta(days=40)).month
        return {"monthly_max": {f"{y}-{month:02d}": (150.0 if y % 3 == 0 else 50.0) for y in range(2000, 2022)},
                "level_2y": 100.0}

    monkeypatch.setattr(trip_data, "cell_risk", fake_risk)
    monkeypatch.setattr(trip_data, "rainfall", fake_rain)
    monkeypatch.setattr(trip_data, "cell_history", fake_history)

    trip = (await client.post("/trips", json={"name": "Coast"}, headers=ana)).json()
    for stop in (_stop("Colombo", 0, 2), _stop("Ratnapura", 2, 2), _stop("Galle", 4, 2), _stop("Kandy", 40, 3)):
        assert (await client.post(f"/trips/{trip['id']}/stops", json=stop, headers=ana)).status_code == 201

    out = (await client.get(f"/trips/{trip['id']}/outlook")).json()
    modes = [s["mode"] for s in out["stops"]]
    assert modes == ["forecast", "forecast", "forecast", "history"]
    assert out["summary"]["highest"]["level"] == "High"
    assert out["summary"]["highest"]["stop_name"] == "Ratnapura"
    assert out["summary"]["stops_beyond_forecast"] == 1
    later = out["stops"][3]
    assert "days" not in later and "highest" not in later
    assert later["history"]["note"] == HISTORY_NOTE
    assert later["history"]["months"][0]["years_with_data"] == 22
    assert later["history"]["months"][0]["years_above_2y"] == 7  # 2001, 2004 ... 2019
    assert out["stops"][0]["days"][0]["rain_mm"] == 3.2
    assert out["prepare"]["level"] == "High" and out["prepare"]["items"]
    assert out["official_line"].startswith("Follow official warnings from your national disaster authority")
    assert "Disaster Management Centre (DMC)" in out["authority_line"]
    assert all("DMC" in s["official_line"] for s in out["stops"])


@pytest.mark.asyncio
async def test_no_authority_line_outside_sri_lanka(client, ana, monkeypatch):
    async def fake_history(db, lat, lon):
        return {"monthly_max": {}, "level_2y": 100.0}

    monkeypatch.setattr(trip_data, "cell_history", fake_history)
    trip = (await client.post("/trips", json={"name": "Rhine"}, headers=ana)).json()
    stop = {**_stop("Cologne", 30, 2), "country": "Germany", "country_code": "DE", "lat": 50.94, "lon": 6.96}
    await client.post(f"/trips/{trip['id']}/stops", json=stop, headers=ana)
    out = (await client.get(f"/trips/{trip['id']}/outlook")).json()
    assert out["authority_line"] is None and "DMC" not in out["stops"][0]["official_line"]
    assert "national disaster authority" in out["stops"][0]["official_line"]


# --- caching --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_place_search_is_cached(client, ana, session_factory):
    payload = {"results": [{"name": "Galle", "admin1": "Southern", "admin2": "Galle District",
                            "country": "Sri Lanka", "country_code": "LK", "latitude": 6.0367, "longitude": 80.217}]}
    with respx.mock(assert_all_called=False) as mock:
        route = mock.get(url__startswith=settings.geocoding_api_url).mock(return_value=httpx.Response(200, json=payload))
        first = (await client.get("/places/search", params={"q": "Galle"})).json()
        second = (await client.get("/places/search", params={"q": "  galle "})).json()
    assert route.call_count == 1
    assert first == second == [{"name": "Galle", "region": "Southern", "subregion": "Galle District",
                                "country": "Sri Lanka", "country_code": "LK", "lat": 6.0367, "lon": 80.217}]


@pytest.mark.asyncio
async def test_risk_is_cached_per_river_cell_for_3_hours(session_factory, monkeypatch):
    calls = []

    async def fake_compute(db, lat, lon, days=7):
        calls.append((lat, lon))
        return {"days": [], "n": len(calls)}

    monkeypatch.setattr(trip_data, "compute_risk", fake_compute)
    async with session_factory() as s:
        a = await trip_data.cell_risk(s, 6.925, 79.875)
        b = await trip_data.cell_risk(s, 6.9250001, 79.875)  # same cell
        assert a == b and len(calls) == 1
        await trip_data.cell_risk(s, 7.025, 79.875)  # another cell
        assert len(calls) == 2
        row = await s.get(ApiCache, "risk:6.925,79.875")
        row.fetched_at = utcnow() - timedelta(hours=3, minutes=1)
        await s.commit()
        c = await trip_data.cell_risk(s, 6.925, 79.875)
    assert len(calls) == 3 and c["n"] == 3


# --- trip alerts ----------------------------------------------------------------------


@pytest_asyncio.fixture
async def alert_trip(session_factory):
    """A linked user's trip with alerts on: one stop from TODAY-1 to TODAY+1."""
    async with session_factory() as s:
        user = User(email="ana@example.com", password_hash="x", telegram_chat_id="555")
        s.add(user)
        await s.flush()
        trip = Trip(user_id=user.id, name="Coast", alerts_enabled=True)
        s.add(trip)
        await s.flush()
        s.add(TripStop(trip_id=trip.id, position=1, name="Galle", country_code="LK", lat=6.03, lon=80.22,
                       arrive=TODAY - timedelta(days=1), leave=TODAY + timedelta(days=1),
                       river_lat=6.025, river_lon=80.225, river_candidates=[], river_warning=None))
        await s.commit()
        return trip.id


async def _trip_check(session_factory, monkeypatch, levels: list[str], today: date) -> tuple[dict, list[str]]:
    async def fake_risk(db, lat, lon):
        return {"days": _risk_days(TODAY, levels)}

    monkeypatch.setattr(trip_data, "cell_risk", fake_risk)
    with respx.mock(assert_all_called=False) as mock:
        route = mock.post(f"{TELEGRAM}/sendMessage").mock(return_value=httpx.Response(200, json={"ok": True, "result": {}}))
        async with session_factory() as s:
            summary = await trip_alert_service.run_trip_alerts(s, today)
    texts = [json.loads(c.request.content)["text"] for c in route.calls]
    return summary, texts


@pytest.mark.asyncio
async def test_trip_alerts_follow_the_send_rules(session_factory, monkeypatch, alert_trip):
    summary, texts = await _trip_check(session_factory, monkeypatch, ["High"] * 7, TODAY)
    assert summary["trip_alerts_sent"] == 1 and len(texts) == 1
    assert "Galle (your trip: Coast)" in texts[0]
    assert "Disaster Management Centre (DMC)" in texts[0]
    # Same level again: nothing new.
    summary, texts = await _trip_check(session_factory, monkeypatch, ["High"] * 7, TODAY)
    assert texts == [] and summary["trip_alerts_sent"] == 0
    # Back to Low: all clear.
    summary, texts = await _trip_check(session_factory, monkeypatch, ["Low"] * 7, TODAY)
    assert summary["trip_all_clears_sent"] == 1


@pytest.mark.asyncio
async def test_trip_alert_for_a_new_rise_after_a_drop(session_factory, monkeypatch, alert_trip):
    for level, messages in (("Severe", 1), ("Elevated", 0)):
        _, texts = await _trip_check(session_factory, monkeypatch, [level] * 7, TODAY)
        assert len(texts) == messages
    async with session_factory() as s:
        row = (await s.execute(select(TripAlertSent))).scalar_one()
        assert row.lowest_since == "Elevated"
        row.sent_at -= timedelta(hours=13)
        await s.commit()
    _, texts = await _trip_check(session_factory, monkeypatch, ["Severe"] * 7, TODAY)
    assert len(texts) == 1 and "Level: Severe" in texts[0]


@pytest.mark.asyncio
@pytest.mark.parametrize("today", [TODAY - timedelta(days=2), TODAY + timedelta(days=2)])
async def test_trip_alerts_only_during_the_trip(session_factory, monkeypatch, alert_trip, today):
    summary, texts = await _trip_check(session_factory, monkeypatch, ["Severe"] * 7, today)
    assert texts == [] and summary["trips_checked"] == 0


@pytest.mark.asyncio
async def test_trip_alerts_need_alerts_on_and_telegram_linked(session_factory, monkeypatch, alert_trip):
    async with session_factory() as s:
        (await s.execute(select(User))).scalar_one().telegram_chat_id = None
        await s.commit()
    summary, texts = await _trip_check(session_factory, monkeypatch, ["Severe"] * 7, TODAY)
    assert texts == [] and summary["trips_checked"] == 0
    async with session_factory() as s:
        (await s.execute(select(User))).scalar_one().telegram_chat_id = "555"
        (await s.execute(select(Trip))).scalar_one().alerts_enabled = False
        await s.commit()
    summary, texts = await _trip_check(session_factory, monkeypatch, ["Severe"] * 7, TODAY)
    assert texts == []


@pytest.mark.asyncio
async def test_failed_trip_alert_is_recorded_and_retried(session_factory, monkeypatch, alert_trip):
    async def fake_risk(db, lat, lon):
        return {"days": _risk_days(TODAY, ["High"] * 7)}

    monkeypatch.setattr(trip_data, "cell_risk", fake_risk)
    with respx.mock(assert_all_called=False) as mock:
        mock.post(f"{TELEGRAM}/sendMessage").mock(return_value=httpx.Response(403, json={"ok": False, "description": "Forbidden"}))
        async with session_factory() as s:
            summary = await trip_alert_service.run_trip_alerts(s, TODAY)
    assert summary["trip_alerts_failed"] == 1
    summary, texts = await _trip_check(session_factory, monkeypatch, ["High"] * 7, TODAY)
    assert len(texts) == 1
    async with session_factory() as s:
        statuses = (await s.execute(select(TripAlertSent.status).order_by(TripAlertSent.id))).scalars().all()
    assert statuses == ["failed", "sent"]


@pytest.mark.asyncio
async def test_stop_command_turns_off_trip_alerts(session_factory, alert_trip):
    from app.bot.commands import handle_message

    async with session_factory() as s:
        reply = await handle_message(s, "555", "/stop")
    assert "Stopped" in reply and "(1 trip)" in reply
    async with session_factory() as s:
        assert (await s.get(Trip, alert_trip)).alerts_enabled is False
