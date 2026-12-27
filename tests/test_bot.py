"""Telegram bot commands, rate limit and translations. Telegram is mocked; no live calls."""

import json
import logging
from datetime import date
from pathlib import Path

import pytest
import pytest_asyncio
import respx
from pydantic import SecretStr
from sqlalchemy import select

from app.alerts import templates
from app.alerts.templates import (
    LANGUAGES,
    STOP_LINE,
    TEST_PREFIX,
    build_alert_message,
    build_all_clear_message,
    build_test_message,
    render_alert,
    render_all_clear,
    render_test,
    translations,
)
from app.bot.commands import BAD_SIGN_UP_LINK, SLOW_DOWN, UNKNOWN, WELCOME, RateLimiter, handle_message
from app.bot.worker import poll_once, process_update
from app.config import settings
from app.db_models import BotState, Location, LocationRisk, Subscriber, TelegramChat, geog_point, utcnow

TOKEN = "12345:FAKE-test-token"
TELEGRAM = f"https://api.telegram.org/bot{TOKEN}"
ADMIN = {"X-Admin-Token": "test-admin-token"}
CHAT = "777"
APP = Path(__file__).resolve().parents[1] / "app"


@pytest.fixture(autouse=True)
def tokens(monkeypatch):
    monkeypatch.setattr(settings, "telegram_bot_token", SecretStr(TOKEN))
    monkeypatch.setattr(settings, "admin_token", "test-admin-token")


@pytest_asyncio.fixture
async def places(session_factory) -> dict[str, int]:
    """Two confirmed places and one unconfirmed; Riverton has a saved risk score."""
    ids = {}
    async with session_factory() as session:
        for name, confirmed in (("Riverton", True), ("Lakeside", True), ("Unsure", False)):
            loc = Location(
                name=name, requested_lat=6.91, requested_lon=80.08, requested_point=geog_point(6.91, 80.08),
                river_lat=6.925, river_lon=80.025, river_point=geog_point(6.925, 80.025),
                river_confirmed=confirmed,
            )
            session.add(loc)
            await session.flush()
            ids[name] = loc.id
        session.add(LocationRisk(location_id=ids["Riverton"], level="High", risk_date=date(2026, 12, 21),
                                 scored_at=utcnow()))
        await session.commit()
    return ids


async def _say(session_factory, text: str, chat: str = CHAT) -> str:
    async with session_factory() as session:
        return await handle_message(session, chat, text)


async def _subs(session_factory, chat: str = CHAT) -> list[Subscriber]:
    async with session_factory() as session:
        return list((await session.execute(
            select(Subscriber).where(Subscriber.contact == chat).order_by(Subscriber.location_id))).scalars())


# --- commands ---------------------------------------------------------------------


@pytest.mark.asyncio
async def test_start_welcomes_and_explains_how_to_subscribe(session_factory):
    reply = await _say(session_factory, "/start")
    assert reply == WELCOME
    assert "/locations" in reply and "/subscribe" in reply
    assert "Follow official warnings from your national disaster authority" in reply


@pytest.mark.asyncio
async def test_start_with_sign_up_link_subscribes_in_english(session_factory, places):
    reply = await _say(session_factory, f"/start sub_{places['Riverton']}")
    assert "Subscribed" in reply and "Riverton" in reply and "English" in reply
    assert "Follow official warnings from your national disaster authority" in reply
    [sub] = await _subs(session_factory)
    assert (sub.location_id, sub.channel, sub.language, sub.active) == (places["Riverton"], "telegram", "en", True)
    # Following the link again changes nothing.
    assert "already" in await _say(session_factory, f"/start sub_{places['Riverton']}")
    assert len(await _subs(session_factory)) == 1


@pytest.mark.asyncio
async def test_sign_up_link_keeps_an_existing_language_and_reactivates_a_stopped_one(session_factory, places):
    await _say(session_factory, f"/subscribe {places['Riverton']} ta")
    assert "already" in await _say(session_factory, f"/start sub_{places['Riverton']}")
    assert [s.language for s in await _subs(session_factory)] == ["ta"]
    await _say(session_factory, "/stop")
    assert "Subscribed" in await _say(session_factory, f"/start sub_{places['Riverton']}")
    [sub] = await _subs(session_factory)
    assert (sub.active, sub.language) == (True, "en")


@pytest.mark.asyncio
@pytest.mark.parametrize("payload", ["sub_999", "sub_{unsure}"])
async def test_sign_up_link_rejects_unknown_or_unconfirmed_places(session_factory, places, payload):
    reply = await _say(session_factory, "/start " + payload.format(unsure=places["Unsure"]))
    assert reply == BAD_SIGN_UP_LINK
    assert await _subs(session_factory) == []


@pytest.mark.asyncio
@pytest.mark.parametrize("payload", ["hello", "sub_", "sub_abc", "sub_-1", "sub_1_2", "sub_12345678901"])
async def test_other_start_payloads_just_welcome(session_factory, places, payload):
    assert await _say(session_factory, f"/start {payload}") == WELCOME
    assert await _subs(session_factory) == []


@pytest.mark.asyncio
async def test_help_lists_every_command(session_factory):
    reply = await _say(session_factory, "/help")
    for command in ("/locations", "/subscribe", "/status", "/stop", "/help"):
        assert command in reply


@pytest.mark.asyncio
@pytest.mark.parametrize("text", ["hello", "", "/unknown", "subscribe 1"])
async def test_unknown_text_gets_short_help(session_factory, text):
    assert await _say(session_factory, text) == UNKNOWN


@pytest.mark.asyncio
async def test_commands_work_with_bot_name_and_capitals(session_factory):
    assert await _say(session_factory, "/START@nexor_flood_alert_bot") == WELCOME


@pytest.mark.asyncio
async def test_locations_lists_only_confirmed_places(session_factory, places):
    reply = await _say(session_factory, "/locations")
    assert f"{places['Riverton']} - Riverton" in reply
    assert f"{places['Lakeside']} - Lakeside" in reply
    assert "Unsure" not in reply


@pytest.mark.asyncio
async def test_subscribe_defaults_to_english(session_factory, places):
    reply = await _say(session_factory, f"/subscribe {places['Riverton']}")
    assert "Subscribed" in reply and "Riverton" in reply and "English" in reply
    [sub] = await _subs(session_factory)
    assert (sub.location_id, sub.channel, sub.language, sub.active) == (places["Riverton"], "telegram", "en", True)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("args", "expected"),
    [("", "Usage"), ("abc", "Usage"), ("1 2 3", "Usage"), ("999", "no place with id 999"), ("{id} fr", "Unknown language")],
)
async def test_subscribe_validates_location_and_language(session_factory, places, args, expected):
    reply = await _say(session_factory, f"/subscribe {args.format(id=places['Riverton'])}")
    assert expected in reply
    assert await _subs(session_factory) == []


@pytest.mark.asyncio
async def test_unconfirmed_places_cannot_be_subscribed(session_factory, places):
    reply = await _say(session_factory, f"/subscribe {places['Unsure']}")
    assert "no place with id" in reply
    assert await _subs(session_factory) == []


@pytest.mark.asyncio
async def test_unreviewed_language_is_accepted_but_explained(session_factory, places):
    reply = await _say(session_factory, f"/subscribe {places['Riverton']} ta")
    assert "Tamil" in reply and "in English until then" in reply
    [sub] = await _subs(session_factory)
    assert sub.language == "ta"


@pytest.mark.asyncio
async def test_stop_deactivates_every_subscription_of_this_chat_only(session_factory, places):
    await _say(session_factory, f"/subscribe {places['Riverton']}")
    await _say(session_factory, f"/subscribe {places['Lakeside']} si")
    await _say(session_factory, f"/subscribe {places['Riverton']}", chat="888")
    reply = await _say(session_factory, "/stop")
    assert "Stopped" in reply and "2 places" in reply
    assert [s.active for s in await _subs(session_factory)] == [False, False]
    assert [s.active for s in await _subs(session_factory, "888")] == [True]
    assert "Nothing to stop" in await _say(session_factory, "/stop")


@pytest.mark.asyncio
async def test_resubscribing_after_stop_reactivates(session_factory, places):
    await _say(session_factory, f"/subscribe {places['Riverton']} ta")
    await _say(session_factory, "/stop")
    reply = await _say(session_factory, f"/subscribe {places['Riverton']} en")
    assert "Subscribed" in reply
    [sub] = await _subs(session_factory)
    assert (sub.active, sub.language) == (True, "en")
    assert "already" in await _say(session_factory, f"/subscribe {places['Riverton']} en")


@pytest.mark.asyncio
async def test_status_shows_level_and_date_for_followed_places(session_factory, places):
    assert "do not follow any places" in await _say(session_factory, "/status")
    await _say(session_factory, f"/subscribe {places['Riverton']}")
    await _say(session_factory, f"/subscribe {places['Lakeside']}")
    reply = await _say(session_factory, "/status")
    assert "Riverton: High (on 2026-12-21" in reply
    assert "Lakeside: not scored yet" in reply
    assert "Follow official warnings" in reply


# --- rate limit ------------------------------------------------------------------------


def test_rate_limit_warns_once_then_drops_then_recovers():
    now = [0.0]
    limiter = RateLimiter(limit=3, window=60, clock=lambda: now[0])
    assert [limiter.allow("a") for _ in range(3)] == ["ok", "ok", "ok"]
    assert limiter.allow("a") == "warn"
    assert limiter.allow("a") == "drop"
    assert limiter.allow("b") == "ok"  # other chats are not affected
    now[0] = 61
    assert limiter.allow("a") == "ok"


@pytest.mark.asyncio
async def test_worker_replies_and_rate_limits(session_factory, places):
    sent = []

    async def send(chat_id, text, **_buttons):
        sent.append((chat_id, text))

    limiter = RateLimiter(limit=2, window=60)
    for _ in range(4):
        update = {"update_id": 1, "message": {"chat": {"id": 777, "first_name": "Asha"}, "text": "/help"}}
        await process_update(session_factory, update, limiter, send=send)
    assert [t for _, t in sent][2] == SLOW_DOWN
    assert len(sent) == 3  # two replies, one slow-down notice, then silence
    async with session_factory() as session:
        chat = await session.get(TelegramChat, "777")
    assert (chat.first_name, chat.last_text) == ("Asha", "/help")


# --- getUpdates is the worker's alone ---------------------------------------------------


def test_only_the_worker_calls_get_updates():
    # A call names the API method as a string; comments that mention it do not count.
    callers = [p.relative_to(APP).as_posix() for p in APP.rglob("*.py")
               if '"getUpdates"' in p.read_text(encoding="utf-8") or "'getUpdates'" in p.read_text(encoding="utf-8")]
    assert callers == ["bot/worker.py"]


@pytest.mark.asyncio
async def test_admin_chats_reads_the_table_not_telegram(client, session_factory):
    async with session_factory() as session:
        session.add(TelegramChat(chat_id="42", first_name="Asha", last_text="/start", last_seen_at=utcnow()))
        await session.commit()
    with respx.mock(assert_all_called=False) as mock:
        updates = mock.post(f"{TELEGRAM}/getUpdates")
        resp = await client.get("/admin/telegram/chats", headers=ADMIN)
    assert updates.call_count == 0
    [row] = resp.json()
    assert (row["chat_id"], row["first_name"], row["text"]) == (42, "Asha", "/start")


@pytest.mark.asyncio
async def test_poll_once_answers_and_remembers_the_offset(session_factory, places):
    update = {"update_id": 500, "message": {"chat": {"id": 777, "first_name": "Asha"}, "text": "/locations"}}
    with respx.mock as mock:
        get = mock.post(f"{TELEGRAM}/getUpdates").respond(200, json={"ok": True, "result": [update]})
        send = mock.post(f"{TELEGRAM}/sendMessage").respond(200, json={"ok": True, "result": {}})
        assert await poll_once(session_factory, RateLimiter()) == 1
        assert await poll_once(session_factory, RateLimiter()) == 1
    assert "offset" not in json.loads(get.calls[0].request.content)
    assert json.loads(get.calls[1].request.content)["offset"] == 501  # never re-reads update 500
    assert "Riverton" in json.loads(send.calls[0].request.content)["text"]
    async with session_factory() as session:
        assert (await session.get(BotState, "telegram_update_offset")).value == 501


# --- translations ------------------------------------------------------------------------


def _all(language: str, hint: str | None, render: bool) -> list[str]:
    if render:  # the draft text itself, as a reviewer would see it
        alerts = [render_alert(language, "Town", lvl, "2026-12-19", 0.6, 0.3, 120, hint) for lvl in ("Elevated", "High", "Severe")]
        return [*alerts, render_all_clear(language, "Town", hint), render_test(language, "Town", hint)]
    alerts = [build_alert_message("Town", lvl, "2026-12-19", 0.6, 0.3, 120, hint, language) for lvl in ("Elevated", "High", "Severe")]
    return [*alerts, build_all_clear_message("Town", hint, language), build_test_message("Town", hint, language)]


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("hint", ["LK", None])
def test_every_message_in_every_language_has_the_official_warnings_line(language, hint):
    strings = translations()[language]["strings"]
    official = strings["official_lk" if hint == "LK" else "official"]
    for message in _all(language, hint, render=True):
        assert official in message
        assert strings["stop"] == message.splitlines()[-1]
    if hint == "LK":
        assert "DMC" in official


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_has_every_string_with_the_same_placeholders(language):
    import string

    english = translations()["en"]["strings"]
    strings = translations()[language]["strings"]
    assert set(strings) == set(english)
    for key, text in english.items():
        fields = {f for _, f, _, _ in string.Formatter().parse(text) if f}
        assert fields == {f for _, f, _, _ in string.Formatter().parse(strings[key]) if f}, key


@pytest.mark.parametrize("language", LANGUAGES)
def test_test_messages_start_with_the_english_test_prefix_in_every_language(language):
    assert render_test(language, "Town", "LK").startswith(TEST_PREFIX)


def test_tamil_and_sinhala_are_drafts_until_reviewed():
    assert translations()["en"]["reviewed"] is True
    assert translations()["ta"]["reviewed"] is False
    assert translations()["si"]["reviewed"] is False


@pytest.mark.parametrize("language", ["ta", "si"])
def test_unreviewed_languages_are_sent_in_english_and_logged(language, caplog):
    with caplog.at_level(logging.INFO, logger="app.alerts.templates"):
        sent = _all(language, "LK", render=False)
    assert sent == _all("en", "LK", render=False)
    assert "awaiting review" in caplog.text


def test_a_reviewed_language_is_sent_as_written(monkeypatch):
    data = json.loads(json.dumps(translations()))
    data["ta"]["reviewed"] = True
    monkeypatch.setattr(templates, "translations", lambda: data)
    message = build_all_clear_message("Town", "LK", "ta")
    assert message == render_all_clear("ta", "Town", "LK")
    assert data["ta"]["strings"]["official_lk"] in message


def test_stop_line_constant_matches_english():
    assert translations()["en"]["strings"]["stop"] == STOP_LINE


def test_translation_review_page_is_up_to_date():
    from app.alerts.translation_review import DOC, render_doc

    assert DOC.read_text(encoding="utf-8") == render_doc(), "run: python -m app.alerts.translation_review"
    for language in LANGUAGES:
        for text in translations()[language]["strings"].values():
            assert text.replace("|", "\\|") in DOC.read_text(encoding="utf-8")


@pytest.mark.parametrize(("old", "new"), [("Watch", "Elevated"), ("Warning", "High")])
def test_buttons_on_messages_from_before_the_rename_still_work(old, new):
    from app.bot.commands import what_to_do

    assert what_to_do(old) == what_to_do(new)
    assert what_to_do(new).startswith(f"What to do at {new}:")
