import json
import logging
from datetime import timedelta

import httpx
import pytest
import pytest_asyncio
import respx
from pydantic import SecretStr
from sqlalchemy import select

from app.alerts.telegram import TelegramError, TelegramNotConfiguredError, send_message
from app.config import settings
from app.db_models import AlertSent, FloodThreshold, JobRun, Location, Subscriber, utcnow

TOKEN = "12345:FAKE-test-token"
TELEGRAM = f"https://api.telegram.org/bot{TOKEN}"
ADMIN = {"X-Admin-Token": "test-admin-token"}
RIVER = (6.975006, 80.07501)  # river cell of the location_id fixture


@pytest.fixture(autouse=True)
def tokens(monkeypatch):
    monkeypatch.setattr(settings, "telegram_bot_token", SecretStr(TOKEN))
    monkeypatch.setattr(settings, "admin_token", "test-admin-token")


@pytest_asyncio.fixture
async def watched(session_factory, location_id) -> int:
    """The test location, confirmed and with saved flood levels of 100, 200 and 300."""
    async with session_factory() as session:
        (await session.get(Location, location_id)).river_confirmed = True
        session.add(
            FloodThreshold(
                river_lat=RIVER[0],
                river_lon=RIVER[1],
                level_2y=100.0,
                level_5y=200.0,
                level_20y=300.0,
                gumbel_loc=1.0,
                gumbel_scale=1.0,
                years_used=26,
                computed_at=utcnow(),
            )
        )
        await session.commit()
    return location_id


async def _subscribe(
    session_factory, location_id: int, contact: str, channel: str = "telegram", active: bool = True
) -> int:
    async with session_factory() as session:
        sub = Subscriber(
            location_id=location_id,
            channel=channel,
            contact=contact,
            active=active,
            unsubscribe_token=f"token-{contact}",
        )
        session.add(sub)
        await session.commit()
        return sub.id


async def _history(session_factory) -> list[AlertSent]:
    async with session_factory() as session:
        return list((await session.execute(select(AlertSent).order_by(AlertSent.id))).scalars())


def _mock_flood(mock: respx.MockRouter, discharge: float) -> None:
    """Day 1 is dry; day 2 has `discharge` in all members."""

    def handler(request: httpx.Request) -> httpx.Response:
        values = [10.0, discharge]
        daily = {"time": ["2026-12-17", "2026-12-18"], "river_discharge": values}
        if request.url.params.get("ensemble") == "true":
            daily |= {f"river_discharge_member{i:02d}": values for i in range(1, 51)}
        return httpx.Response(
            200, json={"latitude": RIVER[0], "longitude": RIVER[1], "daily": daily}
        )

    mock.get(url__startswith=settings.flood_api_url).mock(side_effect=handler)


def _mock_send(mock: respx.MockRouter, blocked: tuple[str, ...] = ()) -> respx.Route:
    def handler(request: httpx.Request) -> httpx.Response:
        if json.loads(request.content)["chat_id"] in blocked:
            return httpx.Response(
                403, json={"ok": False, "description": "Forbidden: bot was blocked by the user"}
            )
        return httpx.Response(200, json={"ok": True, "result": {}})

    return mock.post(f"{TELEGRAM}/sendMessage").mock(side_effect=handler)


async def _run(client, discharge: float, blocked: tuple[str, ...] = ()) -> tuple[dict, list[dict]]:
    """Run a check; returns the summary and the messages Telegram received."""
    with respx.mock(assert_all_called=False) as mock:
        _mock_flood(mock, discharge)
        route = _mock_send(mock, blocked)
        resp = await client.post("/admin/alerts/run", headers=ADMIN)
        sent = [json.loads(call.request.content) for call in route.calls]
    assert resp.status_code == 200
    return resp.json(), sent


# --- alert check --------------------------------------------------------------


@pytest.mark.asyncio
async def test_alert_rise_repeat_and_all_clear(client, session_factory, watched):
    await _subscribe(session_factory, watched, "111")

    summary, sent = await _run(client, 150.0)  # all members above the 2 year level
    assert summary["alerts_sent"] == 1
    assert "Level: High" in sent[0]["text"]
    assert "Date: 2026-12-18" in sent[0]["text"]
    assert "DMC" in sent[0]["text"]

    summary, sent = await _run(client, 150.0)
    assert (summary["skipped"], sent) == (1, [])

    _, sent = await _run(client, 400.0)
    assert "Level: Severe" in sent[0]["text"]

    summary, sent = await _run(client, 20.0)
    assert summary["all_clears_sent"] == 1
    assert sent[0]["text"].startswith("\u25cf All clear")

    summary, sent = await _run(client, 20.0)
    assert (summary["skipped"], sent) == (1, [])

    rows = await _history(session_factory)
    assert [(r.kind, r.level, r.status) for r in rows] == [
        ("alert", "High", "sent"),
        ("alert", "Severe", "sent"),
        ("all_clear", "Low", "sent"),
    ]
    assert rows[0].risk_date.isoformat() == "2026-12-18"


@pytest.mark.asyncio
async def test_a_second_severe_after_a_drop_sends_a_second_alert(client, session_factory, watched):
    await _subscribe(session_factory, watched, "111")

    async def half_a_day_passes():
        async with session_factory() as session:
            for row in (await session.execute(select(AlertSent))).scalars():
                row.sent_at -= timedelta(hours=13)
            await session.commit()

    _, sent = await _run(client, 400.0)
    assert "Level: Severe" in sent[0]["text"]
    _, sent = await _run(client, 150.0)  # down to High: no message, but it is remembered
    assert sent == []
    _, sent = await _run(client, 400.0)  # back within 12 hours: wait
    assert sent == []
    async with session_factory() as session:  # resubscribing ignores older messages; keep them in range
        (await session.execute(select(Subscriber))).scalar_one().created_at -= timedelta(days=5)
        await session.commit()
    await half_a_day_passes()
    _, sent = await _run(client, 400.0)
    assert len(sent) == 1 and "Level: Severe" in sent[0]["text"]
    await half_a_day_passes()
    _, sent = await _run(client, 400.0)  # unchanged since: no reminder
    assert sent == []


@pytest.mark.asyncio
async def test_failed_send_is_recorded_and_others_continue(client, session_factory, watched):
    bad = await _subscribe(session_factory, watched, "111")
    good = await _subscribe(session_factory, watched, "222")

    summary, sent = await _run(client, 150.0, blocked=("111",))
    assert (summary["failed"], summary["alerts_sent"]) == (1, 1)
    assert [m["chat_id"] for m in sent] == ["111", "222"]
    rows = await _history(session_factory)
    assert [(r.subscriber_id, r.status) for r in rows] == [(bad, "failed"), (good, "sent")]
    assert "blocked by the user" in rows[0].error
    assert rows[1].error is None

    # The failed alert is tried again; the delivered one is not repeated.
    _, sent = await _run(client, 150.0)
    assert [m["chat_id"] for m in sent] == ["111"]


@pytest.mark.asyncio
async def test_only_active_telegram_subscribers_are_messaged(client, session_factory, watched):
    await _subscribe(session_factory, watched, "111", active=False)
    await _subscribe(session_factory, watched, "a@example.com", channel="email")
    summary, sent = await _run(client, 400.0)
    assert (summary["locations_checked"], sent) == (0, [])


@pytest.mark.asyncio
async def test_unconfirmed_river_is_not_checked(client, session_factory, watched):
    async with session_factory() as session:
        (await session.get(Location, watched)).river_confirmed = False
        await session.commit()
    await _subscribe(session_factory, watched, "111")
    summary, sent = await _run(client, 400.0)
    assert (summary["locations_scored"], summary["locations_checked"], sent) == (1, 0, [])


@pytest.mark.asyncio
async def test_alerts_from_before_resubscribing_do_not_count(client, watched):
    body = {"location_id": watched, "channel": "telegram", "contact": "111"}
    sub = (await client.post("/subscribers", json=body, headers=ADMIN)).json()
    assert "Level: Severe" in (await _run(client, 400.0))[1][0]["text"]
    assert (await _run(client, 150.0))[1] == []  # below the last level sent

    await client.delete(f"/subscribers/unsubscribe/{sub['unsubscribe_token']}")
    assert (await client.post("/subscribers", json=body, headers=ADMIN)).status_code == 201
    assert "Level: High" in (await _run(client, 150.0))[1][0]["text"]


@pytest.mark.asyncio
async def test_forecast_failure_is_reported_and_sends_nothing(client, session_factory, watched):
    await _subscribe(session_factory, watched, "111")
    with respx.mock(assert_all_called=False) as mock:
        mock.get(url__startswith=settings.flood_api_url).respond(500, json={"reason": "down"})
        send = _mock_send(mock)
        resp = await client.post("/admin/alerts/run", headers=ADMIN)
        assert not send.called
    # Not one forecast could be read, so the check failed and says so.
    assert resp.status_code == 500 and "No forecast could be read" in resp.json()["detail"]
    async with session_factory() as session:
        run = (await session.execute(select(JobRun))).scalar_one()
    assert run.status == "failed" and "down" in run.error
    assert run.summary["location_errors"] == 1
    assert "down" in run.summary["locations"][0]["error"]


# --- test message and chat list -------------------------------------------------


@pytest.mark.asyncio
async def test_test_message_is_marked_and_does_not_affect_alerts(client, session_factory, watched):
    sub_id = await _subscribe(session_factory, watched, "111")
    with respx.mock as mock:
        route = _mock_send(mock)
        resp = await client.post("/admin/alerts/test", json={"subscriber_id": sub_id}, headers=ADMIN)
        text = json.loads(route.calls.last.request.content)["text"]
    assert resp.status_code == 200
    assert text.startswith("TEST, not a real warning")
    assert [(r.kind, r.status) for r in await _history(session_factory)] == [("test", "sent")]

    assert (await _run(client, 150.0))[0]["alerts_sent"] == 1


@pytest.mark.asyncio
async def test_failed_test_message_returns_502_and_is_recorded(client, session_factory, watched):
    sub_id = await _subscribe(session_factory, watched, "111")
    with respx.mock as mock:
        _mock_send(mock, blocked=("111",))
        resp = await client.post("/admin/alerts/test", json={"subscriber_id": sub_id}, headers=ADMIN)
    assert resp.status_code == 502
    assert [(r.kind, r.status) for r in await _history(session_factory)] == [("test", "failed")]


@pytest.mark.asyncio
async def test_unknown_subscriber_returns_404(client):
    resp = await client.post("/admin/alerts/test", json={"subscriber_id": 999}, headers=ADMIN)
    assert resp.status_code == 404


@pytest.mark.asyncio
@pytest.mark.parametrize(("headers", "expected"), [({}, 401), ({"X-Admin-Token": "wrong"}, 403)])
@pytest.mark.parametrize(
    ("method", "path"),
    [("GET", "/admin/telegram/chats"), ("POST", "/admin/alerts/run"), ("POST", "/admin/alerts/test")],
)
async def test_admin_endpoints_need_token(client, method, path, headers, expected):
    resp = await client.request(method, path, json={"subscriber_id": 1}, headers=headers)
    assert resp.status_code == expected


# --- token safety -----------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("token", ["", "change-me", "your-telegram-bot-token"])
async def test_missing_token_is_a_clear_error(client, monkeypatch, token):
    monkeypatch.setattr(settings, "telegram_bot_token", SecretStr(token))
    with pytest.raises(TelegramNotConfiguredError, match="TELEGRAM_BOT_TOKEN is not set"):
        await send_message("111", "hi")
    # The check itself still runs, so the map has forecasts (test_us_region.py).
    resp = await client.post("/admin/alerts/run", headers=ADMIN)
    assert resp.status_code == 200 and resp.json()["telegram_ready"] is False


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "outcome",
    [
        {"side_effect": httpx.ConnectError(f"cannot reach {TELEGRAM}")},
        {"return_value": httpx.Response(404, json={"ok": False, "description": f"bad {TOKEN}"})},
        {"return_value": httpx.Response(502, text=f"<html>{TOKEN}</html>")},
    ],
)
async def test_token_never_appears_in_errors_or_logs(caplog, outcome):
    caplog.set_level(logging.DEBUG)
    with respx.mock as mock:
        mock.post(f"{TELEGRAM}/sendMessage").mock(**outcome)
        with pytest.raises(TelegramError) as err:
            await send_message("111", "hi")
    assert TOKEN not in str(err.value)
    assert err.value.__cause__ is None
    assert TOKEN not in caplog.text
    assert TOKEN not in repr(settings)
