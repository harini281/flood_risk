"""Saved places, the warnings banner, the Telegram page, inline buttons and place alerts.
No live calls: Open-Meteo and Telegram are mocked.
"""

import json
from datetime import date, timedelta

import httpx
import pytest
import pytest_asyncio
import respx
from pydantic import SecretStr
from sqlalchemy import func, select

from app.alerts import telegram
from app.alerts.templates import OFFICIAL_WARNINGS, TEST_PREFIX
from app.bot.commands import buttons_for, handle_callback, what_to_do
from app.bot.commands import RateLimiter
from app.bot.worker import process_update
from app.config import settings
from app.db_models import PlaceAlertSent, User, UserPlace
from app.routes import accounts, me
from app.services import place_service, trip_data
from app.services.place_service import round_coord, sort_warnings

TOKEN = "12345:FAKE-test-token"
TELEGRAM = f"https://api.telegram.org/bot{TOKEN}"
NEAREST = {"river_lat": 6.925, "river_lon": 79.825, "mean_discharge_m3s": 2.0, "distance_km": 1.2, "is_nearest": True}
LARGER = {"river_lat": 6.925, "river_lon": 79.875, "mean_discharge_m3s": 120.0, "distance_km": 3.1, "is_nearest": False}
CANDIDATES = {"candidates": [LARGER, NEAREST], "warning": None, "nearest_point": {"latitude": 6.925, "longitude": 79.825}}


def _days(levels: list[str], start: date | None = None) -> list[dict]:
    start = start or date.today()
    return [
        {"date": (start + timedelta(days=i)).isoformat(), "level": lvl, "p2": 0.6, "p5": 0.2, "p20": 0.0,
         "closest_approach_pct": 120.0}
        for i, lvl in enumerate(levels)
    ]


class Forecast:
    """The fake forecast per river cell; tests set the levels they need."""

    def __init__(self):
        self.levels: dict[tuple[float, float], list[str]] = {}
        self.asked: list[tuple[float, float]] = []

    async def risk(self, db, river_lat, river_lon):
        self.asked.append((river_lat, river_lon))
        return {"days": _days(self.levels.get((river_lat, river_lon), ["Low"] * 7))}


@pytest.fixture
def forecast(monkeypatch) -> Forecast:
    for limit in (*accounts.ALL_LIMITS, me.warnings_limit, me.test_message_limit):
        limit.reset()
    monkeypatch.setattr(settings, "telegram_bot_token", SecretStr(TOKEN))
    monkeypatch.setattr(settings, "dashboard_url", "http://localhost:5173")

    async def fake_candidates(lat, lon):
        return CANDIDATES

    monkeypatch.setattr(trip_data, "find_river_candidates", fake_candidates)
    f = Forecast()
    monkeypatch.setattr(trip_data, "cell_risk", f.risk)
    return f


async def _user(client, email: str) -> dict[str, str]:
    await client.post("/auth/signup", json={"email": email, "password": "a long password"})
    r = await client.post("/auth/signin", json={"email": email, "password": "a long password"})
    return {"X-CSRF-Token": r.json()["csrf_token"]}


@pytest_asyncio.fixture
async def ana(client, forecast) -> dict[str, str]:
    return await _user(client, "ana@example.com")


async def _link_telegram(session_factory, email: str, chat_id: str) -> None:
    async with session_factory() as s:
        user = (await s.execute(select(User).where(User.email == email))).scalar_one()
        user.telegram_chat_id = chat_id
        await s.commit()


# --- saved places -------------------------------------------------------------------


def test_coordinates_are_rounded_to_about_a_kilometre():
    assert round_coord(6.912345) == 6.91
    assert round_coord(-33.86789) == -33.87
    assert round_coord(80.0) == 80.0


@pytest.mark.asyncio
async def test_saved_places_are_rounded_and_private(client, ana, session_factory):
    r = await client.post("/me/places", json={"label": "  Home  ", "lat": 6.912345, "lon": 80.081234}, headers=ana)
    assert r.status_code == 201
    place = r.json()
    assert (place["label"], place["lat"], place["lon"]) == ("Home", 6.91, 80.08)
    async with session_factory() as s:
        row = await s.get(UserPlace, place["id"])
        assert (row.lat, row.lon) == (6.91, 80.08)  # only the rounded position is stored

    client.cookies.clear()
    ben = await _user(client, "ben@example.com")
    assert (await client.get("/me/places")).json() == []
    assert (await client.patch(f"/me/places/{place['id']}", json={"label": "Mine"}, headers=ben)).status_code == 404
    assert (await client.delete(f"/me/places/{place['id']}", headers=ben)).status_code == 404


@pytest.mark.asyncio
async def test_saving_places_needs_sign_in_and_csrf(client, forecast):
    assert (await client.get("/me/places")).status_code == 401
    await _user(client, "cara@example.com")
    assert (await client.post("/me/places", json={"label": "Home", "lat": 1, "lon": 2})).status_code == 403


@pytest.mark.asyncio
async def test_saved_place_limit_label_and_river_choice(client, ana, monkeypatch):
    monkeypatch.setattr(me, "MAX_PLACES_PER_USER", 2)
    body = {"label": "Work", "lat": 6.93, "lon": 79.85, "river_lat": 6.925, "river_lon": 79.875}
    assert (await client.post("/me/places", json=body, headers=ana)).json()["river_lon"] == 79.875
    assert (await client.post("/me/places", json={**body, "label": "Parents' house"}, headers=ana)).status_code == 201
    assert (await client.post("/me/places", json={**body, "label": "Third"}, headers=ana)).status_code == 409
    assert (await client.post("/me/places", json={**body, "label": "   "}, headers=ana)).status_code == 422
    half = {"label": "X", "lat": 1, "lon": 2, "river_lat": 1}
    assert (await client.post("/me/places", json=half, headers=ana)).status_code == 422


@pytest.mark.asyncio
async def test_deleting_the_account_deletes_saved_places(client, ana, session_factory):
    await client.post("/me/places", json={"label": "Home", "lat": 6.9, "lon": 80.0}, headers=ana)
    r = await client.post("/me/delete", json={"password": "a long password"}, headers=ana)
    assert r.status_code == 200
    async with session_factory() as s:
        assert await s.scalar(select(func.count()).select_from(UserPlace)) == 0


# --- warnings banner ----------------------------------------------------------------


def test_banner_keeps_watch_and_above_worst_first_then_soonest():
    items = [
        {"name": "A", "level": "Low", "date": "2027-01-01"},
        {"name": "B", "level": "Elevated", "date": "2027-01-01"},
        {"name": "C", "level": "Severe", "date": "2027-01-05"},
        {"name": "D", "level": "High", "date": "2027-01-03"},
        {"name": "E", "level": "Severe", "date": "2027-01-02"},
    ]
    assert [i["name"] for i in sort_warnings(items)] == ["E", "C", "D", "B"]


@pytest.mark.asyncio
async def test_warnings_cover_saved_places_and_trip_stops(client, ana, forecast):
    await client.post("/me/places", json={"label": "Home", "lat": 6.93, "lon": 79.85}, headers=ana)
    await client.post(
        "/me/places",
        json={"label": "Work", "lat": 6.93, "lon": 79.85, "river_lat": 6.925, "river_lon": 79.875},
        headers=ana,
    )
    forecast.levels[(6.925, 79.825)] = ["Low", "Elevated", "Low", "Low", "Low", "Low", "Low"]  # Home: nearest cell
    forecast.levels[(6.925, 79.875)] = ["Low", "Low", "Low", "Severe", "Low", "Low", "Low"]  # Work: chosen cell
    trip = (await client.post("/trips", json={"name": "Coast"}, headers=ana)).json()
    arrive = date.today() + timedelta(days=4)  # days 5 and 6: Low on every cell above
    stop = {"name": "Galle", "lat": 6.03, "lon": 80.22, "arrive": arrive.isoformat(),
            "leave": (arrive + timedelta(days=1)).isoformat()}
    await client.post(f"/trips/{trip['id']}/stops", json=stop, headers=ana)

    body = (await client.get("/me/warnings")).json()
    got = [(i["source"], i["name"], i["level"]) for i in body["items"]]
    assert got == [("place", "Work", "Severe"), ("place", "Home", "Elevated")]  # the Low trip stop is left out
    assert body["unchecked"] == 0

    forecast.levels[(6.925, 79.825)] = ["Low", "Elevated", "Low", "Low", "Low", "High", "Low"]
    body = (await client.get("/me/warnings")).json()
    sources = {i["source"] for i in body["items"]}
    assert sources == {"place", "trip"}  # the stop follows Home's cell, now at High on its day
    trip_item = next(i for i in body["items"] if i["source"] == "trip")
    assert trip_item["name"] == "Galle (Coast)" and trip_item["level"] == "High"


@pytest.mark.asyncio
async def test_warnings_need_sign_in(client, forecast):
    assert (await client.get("/me/warnings")).status_code == 401


# --- Telegram page ------------------------------------------------------------------


@pytest.mark.asyncio
async def test_telegram_status_connected_or_not(client, ana, session_factory):
    await client.post("/me/places", json={"label": "Home", "lat": 6.9, "lon": 80.0}, headers=ana)
    status = (await client.get("/me/telegram")).json()
    assert status["connected"] is False and status["places"][0]["alerts_enabled"] is True
    assert (await client.post("/me/telegram/test", headers=ana)).status_code == 409
    await _link_telegram(session_factory, "ana@example.com", "4242")
    assert (await client.get("/me/telegram")).json()["connected"] is True


@pytest.mark.asyncio
async def test_test_message_goes_to_the_linked_chat_with_buttons(client, ana, session_factory):
    await client.post("/me/places", json={"label": "Home", "lat": 6.9, "lon": 80.0}, headers=ana)
    await _link_telegram(session_factory, "ana@example.com", "4242")
    with respx.mock(assert_all_called=True) as mock:
        route = mock.post(f"{TELEGRAM}/sendMessage").mock(return_value=httpx.Response(200, json={"ok": True, "result": {}}))
        r = await client.post("/me/telegram/test", headers=ana)
    assert r.status_code == 200
    sent = json.loads(route.calls[0].request.content)
    assert sent["chat_id"] == "4242" and sent["text"].startswith(TEST_PREFIX)
    assert "DMC" in sent["text"]  # Home is in Sri Lanka
    assert sent["reply_markup"]["inline_keyboard"]
    assert TOKEN not in r.text


@pytest.mark.asyncio
async def test_place_alert_toggle(client, ana):
    place = (await client.post("/me/places", json={"label": "Home", "lat": 6.9, "lon": 80.0}, headers=ana)).json()
    r = await client.patch(f"/me/places/{place['id']}", json={"alerts_enabled": False}, headers=ana)
    assert r.json()["alerts_enabled"] is False


# --- inline buttons and bot replies -------------------------------------------------


def _buttons(rows):
    return [b for row in rows for b in row]


def test_alert_buttons_skip_links_telegram_cannot_open(monkeypatch):
    monkeypatch.setattr(settings, "dashboard_url", "http://localhost:5173")
    texts = [b["text"] for b in _buttons(telegram.alert_buttons("High", location_id=3))]
    assert texts == ["What to do", "Stop alerts"]
    monkeypatch.setattr(settings, "dashboard_url", "https://floods.example.org/")
    buttons = _buttons(telegram.alert_buttons("High", location_id=3))
    assert buttons[0] == {"text": "Open on map", "url": "https://floods.example.org/#/locations/3"}
    assert {"text": "What to do", "callback_data": "prepare:High"} in buttons
    assert {"text": "Stop alerts", "callback_data": "stop"} in buttons
    explore = _buttons(telegram.alert_buttons("Elevated", explore=(6.9123, 80.0811)))[0]
    assert explore["url"] == "https://floods.example.org/#/explore?lat=6.9123&lon=80.0811"


def test_welcome_buttons_for_plain_start_only(monkeypatch):
    monkeypatch.setattr(settings, "dashboard_url", "http://localhost:5173")
    texts = [b["text"] for b in _buttons(buttons_for("/start"))]
    assert texts == ["Check a place", "My places", "Help"]
    assert buttons_for("/start sub_3") is None and buttons_for("/status") is None


def test_what_to_do_is_the_checklist_marked_as_a_draft():
    text = what_to_do("Severe")
    assert text.startswith("What to do at Severe:")
    assert "draft" in text and OFFICIAL_WARNINGS in text
    assert what_to_do("nonsense").startswith("What to do at Elevated:")


@pytest.mark.asyncio
async def test_button_presses_get_replies(session_factory):
    async with session_factory() as s:
        assert (await handle_callback(s, "1", "prepare:High")).startswith("What to do at High:")
        assert "Commands:" in await handle_callback(s, "1", "help")
        assert "/locations" in await handle_callback(s, "1", "check")
        assert "Nothing to stop" in await handle_callback(s, "1", "stop")


@pytest.mark.asyncio
async def test_worker_answers_a_button_press_then_replies(session_factory):
    answered, sent = [], []

    async def answer(callback_id):
        answered.append(callback_id)

    async def send(chat_id, text, **kwargs):
        sent.append((chat_id, text))

    update = {"update_id": 9, "callback_query": {
        "id": "cb1", "data": "help", "from": {"first_name": "Asha"},
        "message": {"chat": {"id": 777, "first_name": "Asha"}, "text": "an alert"},
    }}
    await process_update(session_factory, update, RateLimiter(), send=send, answer=answer)
    assert answered == ["cb1"]
    assert sent[0][0] == "777" and "Commands:" in sent[0][1]


@pytest.mark.asyncio
async def test_stop_turns_off_saved_place_alerts(client, ana, session_factory):
    await client.post("/me/places", json={"label": "Home", "lat": 6.9, "lon": 80.0}, headers=ana)
    await _link_telegram(session_factory, "ana@example.com", "4242")
    async with session_factory() as s:
        reply = await handle_callback(s, "4242", "stop")
    assert "1 saved place" in reply
    async with session_factory() as s:
        assert (await s.execute(select(UserPlace))).scalar_one().alerts_enabled is False


# --- saved place alerts -------------------------------------------------------------


@pytest.mark.asyncio
async def test_place_alerts_send_on_a_rise_and_record_failures(client, ana, forecast, session_factory):
    await client.post("/me/places", json={"label": "Home", "lat": 6.9, "lon": 80.0}, headers=ana)
    await client.post("/me/places", json={"label": "Work", "lat": 6.9, "lon": 80.0}, headers=ana)
    await _link_telegram(session_factory, "ana@example.com", "4242")
    forecast.levels[(6.925, 79.825)] = ["Low", "High", "Low", "Low", "Low", "Low", "Low"]

    calls = {"n": 0}

    def reply(request):
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(400, json={"ok": False, "description": "Bad Request: chat not found"})
        return httpx.Response(200, json={"ok": True, "result": {}})

    with respx.mock(assert_all_called=False) as mock:
        route = mock.post(f"{TELEGRAM}/sendMessage").mock(side_effect=reply)
        async with session_factory() as s:
            summary = await place_service.run_place_alerts(s)
    assert summary["place_alerts_failed"] == 1 and summary["place_alerts_sent"] == 1  # one failure, the other still sent
    second = json.loads(route.calls[1].request.content)
    assert "Level: High" in second["text"] and second["text"].startswith("\u25c6 ")
    assert [b["text"] for b in _buttons(second["reply_markup"]["inline_keyboard"])] == ["What to do", "Stop alerts"]
    async with session_factory() as s:
        rows = (await s.execute(select(PlaceAlertSent).order_by(PlaceAlertSent.id))).scalars().all()
    assert [(r.status, r.kind) for r in rows] == [("failed", "alert"), ("sent", "alert")]
    assert all(TOKEN not in (r.error or "") for r in rows)

    # The same level again: the sent place is skipped; the failed one is tried again.
    with respx.mock(assert_all_called=False) as mock:
        mock.post(f"{TELEGRAM}/sendMessage").mock(return_value=httpx.Response(200, json={"ok": True, "result": {}}))
        async with session_factory() as s:
            summary = await place_service.run_place_alerts(s)
    assert summary["place_alerts_sent"] == 1


@pytest.mark.asyncio
async def test_place_alert_for_a_new_rise_after_a_drop(client, ana, forecast, session_factory):
    await client.post("/me/places", json={"label": "Home", "lat": 6.9, "lon": 80.0}, headers=ana)
    await _link_telegram(session_factory, "ana@example.com", "4242")

    async def check(level: str) -> int:
        forecast.levels[(6.925, 79.825)] = ["Low", level, "Low", "Low", "Low", "Low", "Low"]
        with respx.mock(assert_all_called=False) as mock:
            mock.post(f"{TELEGRAM}/sendMessage").mock(return_value=httpx.Response(200, json={"ok": True, "result": {}}))
            async with session_factory() as s:
                return (await place_service.run_place_alerts(s))["place_alerts_sent"]

    assert [await check("Severe"), await check("Elevated")] == [1, 0]
    async with session_factory() as s:
        row = (await s.execute(select(PlaceAlertSent))).scalar_one()
        assert row.lowest_since == "Elevated"
        row.sent_at -= timedelta(hours=13)
        await s.commit()
    assert await check("Severe") == 1


@pytest.mark.asyncio
async def test_place_alerts_need_telegram_and_the_toggle(client, ana, forecast, session_factory):
    place = (await client.post("/me/places", json={"label": "Home", "lat": 6.9, "lon": 80.0}, headers=ana)).json()
    forecast.levels[(6.925, 79.825)] = ["Severe"] * 7
    async with session_factory() as s:
        assert (await place_service.run_place_alerts(s))["places_checked"] == 0  # not linked
    await _link_telegram(session_factory, "ana@example.com", "4242")
    await client.patch(f"/me/places/{place['id']}", json={"alerts_enabled": False}, headers=ana)
    async with session_factory() as s:
        assert (await place_service.run_place_alerts(s))["places_checked"] == 0  # turned off


@pytest.mark.asyncio
async def test_places_outlook_shows_every_level(client, ana, forecast):
    await client.post("/me/places", json={"label": "Home", "lat": 6.9, "lon": 80.0}, headers=ana)
    out = (await client.get("/me/places/outlook")).json()
    assert [(p["label"], p["level"], p["followed_lon"]) for p in out] == [("Home", "Low", 79.825)]


@pytest.mark.asyncio
async def test_public_checklist_says_whether_it_was_reviewed(client):
    body = (await client.get("/public/prepare")).json()
    assert set(body["levels"]) == {"Low", "Elevated", "High", "Severe"}
    assert body["reviewed_by"] is None  # still a draft
