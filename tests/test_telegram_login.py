"""Log in with Telegram: signed widget data, safe linking, off unless configured.

Sample data is signed here with a fake bot token, the same way Telegram signs it.
"""

import logging
import re
import time

import pytest
from pydantic import SecretStr
from sqlalchemy import select

from app.accounts.telegram_login import TelegramLoginError, data_check_string, sign, verify
from app.config import settings
from app.db_models import User
from app.routes import accounts

TOKEN = "1234567890:AAFake-secret-telegram-token-abcdefghij"
TG_ID = 777000111


def signed(**change) -> dict:
    data = {"id": TG_ID, "first_name": "Ana", "username": "ana_t", "auth_date": int(time.time())} | change
    return data | {"hash": sign(data, TOKEN)}


@pytest.fixture(autouse=True)
def configured(monkeypatch):
    monkeypatch.setattr(settings, "telegram_bot_token", SecretStr(TOKEN))
    monkeypatch.setattr(settings, "telegram_login_domain", "flood.example.org")
    for limit in accounts.ALL_LIMITS:
        limit.reset()


# --- the signature check ---------------------------------------------------------------


def test_data_check_string_is_sorted_and_skips_hash():
    assert data_check_string({"id": 1, "auth_date": 5, "first_name": "A", "hash": "x"}) == "auth_date=5\nfirst_name=A\nid=1"


def test_known_answer():
    # Computed independently: HMAC-SHA256(key=SHA256(token), msg=data_check_string), hex.
    import hashlib
    import hmac

    data = {"id": 1, "first_name": "A", "auth_date": 1700000000}
    expected = hmac.new(hashlib.sha256(TOKEN.encode()).digest(), b"auth_date=1700000000\nfirst_name=A\nid=1", hashlib.sha256).hexdigest()
    assert sign(data, TOKEN) == expected


def test_genuine_data_passes():
    assert verify(signed(), TOKEN) == TG_ID


@pytest.mark.parametrize(
    "data",
    [
        signed() | {"first_name": "Mallory"},  # changed after signing
        signed() | {"hash": "0" * 64},
        {k: v for k, v in signed().items() if k != "hash"},
        signed() | {"extra": "1"},
    ],
)
def test_tampered_or_incomplete_data_fails(data):
    with pytest.raises(TelegramLoginError):
        verify(data, TOKEN)


def test_data_signed_by_another_bot_fails():
    data = {"id": TG_ID, "auth_date": int(time.time())}
    with pytest.raises(TelegramLoginError):
        verify(data | {"hash": sign(data, "999:another-bot-token")}, TOKEN)


def test_old_data_fails():
    with pytest.raises(TelegramLoginError, match="expired"):
        verify(signed(auth_date=int(time.time()) - 3601), TOKEN)


# --- the endpoints ------------------------------------------------------------------------


async def _account(client, caplog, email="ana@example.com", verify_email=True) -> dict:
    caplog.set_level(logging.WARNING)
    await client.post("/auth/signup", json={"email": email, "password": "a long password"})
    if verify_email:
        token = re.findall(r"#/verify\?token=([A-Za-z0-9_-]+)", caplog.text)[-1]
        await client.post("/auth/verify", json={"token": token})
    r = await client.post("/auth/signin", json={"email": email, "password": "a long password"})
    return {"X-CSRF-Token": r.json()["csrf_token"]}


@pytest.mark.asyncio
async def test_off_unless_a_domain_is_set(client, monkeypatch):
    monkeypatch.setattr(settings, "telegram_login_domain", "")
    assert (await client.get("/auth/config")).json() == {"telegram_login": False, "telegram_bot": None}
    assert (await client.post("/auth/telegram", json=signed())).status_code == 404
    monkeypatch.setattr(settings, "telegram_login_domain", "flood.example.org")
    assert (await client.get("/auth/config")).json()["telegram_login"] is True


@pytest.mark.asyncio
async def test_an_unlinked_telegram_account_cannot_log_in_or_create_one(client, session_factory):
    r = await client.post("/auth/telegram", json=signed())
    assert r.status_code == 404 and "Link Telegram" in r.json()["detail"]
    async with session_factory() as s:
        assert (await s.execute(select(User))).first() is None
    assert (await client.get("/auth/me")).json() == {"user": None}


@pytest.mark.asyncio
async def test_link_with_the_widget_then_log_in_with_telegram(client, caplog):
    csrf = await _account(client, caplog)
    linked = await client.post("/me/telegram/widget", json=signed(), headers=csrf)
    assert linked.status_code == 200 and linked.json()["telegram_linked"] is True
    await client.post("/auth/signout", headers=csrf)

    r = await client.post("/auth/telegram", json=signed())
    assert r.status_code == 200 and r.json()["email"] == "ana@example.com"
    assert "httponly" in r.headers["set-cookie"].lower()
    assert (await client.get("/auth/me")).json()["user"]["email"] == "ana@example.com"


@pytest.mark.asyncio
async def test_bad_signature_never_signs_in(client, session_factory, caplog):
    await _account(client, caplog)
    async with session_factory() as s:
        (await s.execute(select(User))).scalar_one().telegram_chat_id = str(TG_ID)
        await s.commit()
    client.cookies.clear()
    r = await client.post("/auth/telegram", json=signed() | {"hash": "f" * 64})
    assert r.status_code == 401
    assert (await client.get("/auth/me")).json() == {"user": None}


@pytest.mark.asyncio
async def test_widget_link_needs_a_confirmed_email_and_csrf(client, caplog):
    csrf = await _account(client, caplog, verify_email=False)
    assert (await client.post("/me/telegram/widget", json=signed())).status_code == 403  # no CSRF token
    assert (await client.post("/me/telegram/widget", json=signed(), headers=csrf)).status_code == 409


@pytest.mark.asyncio
async def test_login_from_another_site_is_refused(client):
    r = await client.post("/auth/telegram", json=signed(), headers={"Origin": "https://evil.example"})
    assert r.status_code == 403
