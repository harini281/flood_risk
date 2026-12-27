"""Accounts: passwords, sessions, CSRF, rate limits, emailed links, Telegram link, deletion."""

import logging
import re
from datetime import timedelta

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import func, select

from app.accounts.security import hash_password, verify_password
from app.bot.commands import handle_message
from app.db_models import (
    Subscriber,
    TelegramChat,
    Trip,
    TripAlertSent,
    TripStop,
    User,
    UserSession,
    UserToken,
    utcnow,
)
from app.main import app
from app.routes import accounts, trips

PASSWORD = "correct horse battery"
EMAIL = "Ana.Tester@Example.com"


@pytest.fixture(autouse=True)
def reset_limits():
    for limit in (*accounts.ALL_LIMITS, trips.search_limit, trips.outlook_limit, trips.stop_limit):
        limit.reset()


async def _signup(client, email=EMAIL, password=PASSWORD):
    return await client.post("/auth/signup", json={"email": email, "password": password})


async def _signin(client, email=EMAIL, password=PASSWORD):
    return await client.post("/auth/signin", json={"email": email, "password": password})


def _links(caplog, kind: str) -> list[str]:
    return re.findall(rf"#/{kind}\?token=([A-Za-z0-9_-]+)", caplog.text)


@pytest_asyncio.fixture
async def signed_in(client, caplog) -> dict[str, str]:
    """Sign up, confirm the email, sign in; returns the CSRF header."""
    caplog.set_level(logging.WARNING)
    await _signup(client)
    await client.post("/auth/verify", json={"token": _links(caplog, "verify")[-1]})
    r = await _signin(client)
    assert r.status_code == 200
    return {"X-CSRF-Token": r.json()["csrf_token"]}


def test_passwords_are_hashed_with_argon2id():
    h = hash_password(PASSWORD)
    assert h.startswith("$argon2id$") and PASSWORD not in h
    assert verify_password(h, PASSWORD)
    assert not verify_password(h, PASSWORD + "x")
    assert not verify_password(None, PASSWORD)


@pytest.mark.asyncio
async def test_signup_stores_only_a_hash_and_logs_no_password(client, session_factory, caplog):
    caplog.set_level(logging.DEBUG)
    r = await _signup(client)
    assert r.status_code == 202
    async with session_factory() as s:
        user = (await s.execute(select(User))).scalar_one()
    assert user.email == EMAIL.lower()
    assert user.password_hash.startswith("$argon2id$") and PASSWORD not in user.password_hash
    assert user.email_verified_at is None
    assert PASSWORD not in caplog.text
    assert EMAIL.lower() not in caplog.text  # the log masks the address
    assert len(_links(caplog, "verify")) == 1


@pytest.mark.asyncio
async def test_signup_answers_the_same_for_a_taken_email(client):
    first = await _signup(client)
    again = await _signup(client, email=EMAIL.upper(), password="another password 123")
    assert (first.status_code, first.json()) == (again.status_code, again.json())


@pytest.mark.asyncio
@pytest.mark.parametrize("password", ["short", "x" * 129])
async def test_signup_rejects_bad_passwords(client, password):
    r = await _signup(client, password=password)
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_wrong_password_and_unknown_email_give_the_same_error(client):
    await _signup(client)
    wrong = await _signin(client, password="wrong password!!")
    unknown = await _signin(client, email="nobody@example.com")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json() == {"detail": accounts.BAD_LOGIN}


@pytest.mark.asyncio
async def test_signin_sets_a_safe_cookie_and_me_returns_the_user(client):
    await _signup(client)
    r = await _signin(client)
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie and "secure" not in cookie
    me = (await client.get("/auth/me")).json()["user"]
    assert me["email"] == EMAIL.lower() and me["csrf_token"] == r.json()["csrf_token"]
    assert "password_hash" not in me


@pytest.mark.asyncio
async def test_cookie_is_secure_away_from_localhost(session_factory, client):
    await _signup(client)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="https://flood.example") as remote:
        r = await _signin(remote)
    assert "secure" in r.headers["set-cookie"].lower()


@pytest.mark.asyncio
async def test_signout_ends_the_session(client, signed_in):
    assert (await client.post("/auth/signout", headers=signed_in)).status_code == 200
    assert (await client.get("/auth/me")).json() == {"user": None}


@pytest.mark.asyncio
async def test_changes_need_the_csrf_token(client, signed_in):
    assert (await client.post("/trips", json={"name": "A"})).status_code == 403
    bad = {"X-CSRF-Token": "not-the-token"}
    assert (await client.post("/trips", json={"name": "A"}, headers=bad)).status_code == 403
    assert (await client.post("/trips", json={"name": "A"}, headers=signed_in)).status_code == 201


@pytest.mark.asyncio
async def test_changes_from_other_sites_are_refused(client, signed_in):
    evil = {**signed_in, "Origin": "https://evil.example"}
    assert (await client.post("/trips", json={"name": "A"}, headers=evil)).status_code == 403
    r = await client.post("/auth/signin", json={"email": EMAIL, "password": PASSWORD}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403


@pytest.mark.asyncio
async def test_signed_out_users_cannot_use_trips(client):
    assert (await client.get("/trips")).status_code == 401
    assert (await client.get("/places/search", params={"q": "Colombo"})).status_code == 401


@pytest.mark.asyncio
async def test_signin_is_rate_limited_per_email(client):
    await _signup(client)
    for _ in range(5):
        assert (await _signin(client, password="wrong password!!")).status_code == 401
    r = await _signin(client)  # even the right password waits now
    assert r.status_code == 429 and r.json()["detail"] == accounts.TOO_MANY
    assert "retry-after" in r.headers


@pytest.mark.asyncio
async def test_signin_is_rate_limited_per_address(client):
    for i in range(10):
        await _signin(client, email=f"user{i}@example.com")
    assert (await _signin(client, email="other@example.com")).status_code == 429


@pytest.mark.asyncio
async def test_signup_is_rate_limited(client):
    for i in range(5):
        assert (await _signup(client, email=f"user{i}@example.com")).status_code == 202
    assert (await _signup(client, email="more@example.com")).status_code == 429


@pytest.mark.asyncio
async def test_sessions_expire(client, session_factory, signed_in):
    async with session_factory() as s:
        row = (await s.execute(select(UserSession))).scalar_one()
        row.expires_at = utcnow() - timedelta(seconds=1)
        await s.commit()
    assert (await client.get("/auth/me")).json() == {"user": None}
    assert (await client.get("/trips")).status_code == 401
    async with session_factory() as s:
        assert (await s.execute(select(func.count()).select_from(UserSession))).scalar_one() == 0


@pytest.mark.asyncio
async def test_email_link_works_once(client, session_factory, caplog):
    caplog.set_level(logging.WARNING)
    await _signup(client)
    token = _links(caplog, "verify")[-1]
    assert (await client.post("/auth/verify", json={"token": token})).status_code == 200
    assert (await client.post("/auth/verify", json={"token": token})).status_code == 400
    async with session_factory() as s:
        assert (await s.execute(select(User))).scalar_one().email_verified_at is not None


@pytest.mark.asyncio
async def test_email_link_expires_after_30_minutes(client, session_factory, caplog):
    caplog.set_level(logging.WARNING)
    await _signup(client)
    async with session_factory() as s:
        row = (await s.execute(select(UserToken))).scalar_one()
        assert timedelta(minutes=29) < row.expires_at - utcnow() <= timedelta(minutes=30)
        row.expires_at = utcnow() - timedelta(seconds=1)
        await s.commit()
    r = await client.post("/auth/verify", json={"token": _links(caplog, "verify")[-1]})
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_password_reset(client, session_factory, signed_in, caplog):
    unknown = await client.post("/auth/password/forgot", json={"email": "nobody@example.com"})
    known = await client.post("/auth/password/forgot", json={"email": EMAIL})
    assert (unknown.status_code, unknown.json()) == (known.status_code, known.json())
    token = _links(caplog, "reset")[-1]
    new = "a brand new password"
    assert (await client.post("/auth/password/reset", json={"token": token, "password": new})).status_code == 200
    assert (await client.get("/auth/me")).json() == {"user": None}  # every session ended
    assert (await client.post("/auth/password/reset", json={"token": token, "password": new})).status_code == 400
    assert (await _signin(client)).status_code == 401
    assert (await _signin(client, password=new)).status_code == 200


@pytest.mark.asyncio
async def test_change_password_needs_the_current_one(client, signed_in):
    r = await client.post("/me/password", json={"current_password": "wrong one!!", "new_password": "another password"}, headers=signed_in)
    assert r.status_code == 400
    r = await client.post("/me/password", json={"current_password": PASSWORD, "new_password": "another password"}, headers=signed_in)
    assert r.status_code == 200
    assert (await client.get("/auth/me")).json()["user"] is not None  # this browser stays in
    assert (await _signin(client, password="another password")).status_code == 200


@pytest.mark.asyncio
async def test_telegram_link_needs_a_confirmed_email(client):
    await _signup(client)
    r = await _signin(client)
    headers = {"X-CSRF-Token": r.json()["csrf_token"]}
    assert (await client.post("/me/telegram/link", headers=headers)).status_code == 409


@pytest.mark.asyncio
async def test_telegram_link_through_the_bot(client, session_factory, signed_in):
    r = await client.post("/me/telegram/link", headers=signed_in)
    url = r.json()["url"]
    assert url.startswith("https://t.me/nexor_flood_alert_bot?start=link_")
    payload = url.split("start=", 1)[1]
    assert len(payload) <= 64  # Telegram's limit for /start payloads
    async with session_factory() as s:
        reply = await handle_message(s, "555", f"/start {payload}")
    assert "linked" in reply
    assert (await client.get("/auth/me")).json()["user"]["telegram_linked"] is True
    async with session_factory() as s:
        again = await handle_message(s, "777", f"/start {payload}")
        assert "expired" in again
        assert (await s.execute(select(User))).scalar_one().telegram_chat_id == "555"


@pytest.mark.asyncio
async def test_alerts_need_telegram_linked(client, signed_in):
    trip = (await client.post("/trips", json={"name": "A"}, headers=signed_in)).json()
    r = await client.patch(f"/trips/{trip['id']}", json={"alerts_enabled": True}, headers=signed_in)
    assert r.status_code == 409


@pytest.mark.asyncio
async def test_delete_account_removes_everything(client, session_factory, signed_in, location_id):
    trip = (await client.post("/trips", json={"name": "Coast"}, headers=signed_in)).json()
    async with session_factory() as s:
        user = (await s.execute(select(User))).scalar_one()
        user.telegram_chat_id = "555"
        stop = TripStop(
            trip_id=trip["id"], position=1, name="Galle", lat=6.03, lon=80.22,
            arrive=utcnow().date(), leave=utcnow().date(), river_lat=6.0, river_lon=80.2,
            river_candidates=[], river_warning=None,
        )
        s.add(stop)
        await s.flush()
        s.add(TripAlertSent(trip_id=trip["id"], stop_id=stop.id, level="Elevated", risk_date=utcnow().date(), kind="alert", status="sent"))
        s.add(Subscriber(location_id=location_id, channel="telegram", contact="555", language="en", unsubscribe_token="t1"))
        s.add(Subscriber(location_id=location_id, channel="telegram", contact="999", language="en", unsubscribe_token="t2"))
        s.add(TelegramChat(chat_id="555", first_name="Ana", last_seen_at=utcnow()))
        await s.commit()

    wrong = await client.post("/me/delete", json={"password": "wrong password!"}, headers=signed_in)
    assert wrong.status_code == 400
    assert (await client.post("/me/delete", json={"password": PASSWORD}, headers=signed_in)).status_code == 200

    async with session_factory() as s:
        for model in (User, UserSession, UserToken, Trip, TripStop, TripAlertSent, TelegramChat):
            assert (await s.execute(select(func.count()).select_from(model))).scalar_one() == 0, model
        left = (await s.execute(select(Subscriber.contact))).scalars().all()
    assert left == ["999"]  # someone else's subscription stays
    assert (await client.get("/auth/me")).json() == {"user": None}


@pytest.mark.asyncio
async def test_admin_usage_is_counts_only(client, signed_in):
    await client.post("/trips", json={"name": "A"}, headers=signed_in)
    from app.config import settings

    settings_token = "test-admin-token"
    original = settings.admin_token
    settings.admin_token = settings_token
    try:
        r = await client.get("/admin/usage", headers={"X-Admin-Token": settings_token})
    finally:
        settings.admin_token = original
    assert r.status_code == 200
    body = r.json()
    assert body["users"] == 1 and body["trips"] == 1 and body["users_verified"] == 1
    assert all(isinstance(v, int) for v in body.values())
    assert "example" not in r.text.lower()
