"""Production settings: startup checks, hidden docs, Secure cookies. No secrets printed."""

import pytest
from pydantic import SecretStr

from app import production
from app.config import Settings

GOOD = {
    "environment": "production",
    "database_url": "postgresql+asyncpg://flood:" + "p" * 24 + "@db:5432/flood",
    "admin_token": "a" * 64,
    "telegram_bot_token": SecretStr("1234567890:AAFake-secret-telegram-token-abcdefghij"),
    "cors_origins": "https://flood.example.org",
    "dashboard_url": "https://flood.example.org",
}


def settings(**change) -> Settings:
    return Settings(_env_file=None, **{**GOOD, **change})


def test_good_production_settings_pass():
    assert production.problems(settings()) == []
    production.check(settings())  # does not raise


@pytest.mark.parametrize(
    "change, expected",
    [
        ({"admin_token": "change-me"}, "ADMIN_TOKEN"),
        ({"admin_token": "short"}, "ADMIN_TOKEN"),
        ({"telegram_bot_token": SecretStr("")}, "TELEGRAM_BOT_TOKEN"),
        ({"telegram_bot_token": SecretStr("your-telegram-bot-token")}, "TELEGRAM_BOT_TOKEN"),
        ({"database_url": "postgresql+asyncpg://flood:flood@db:5432/flood"}, "POSTGRES_PASSWORD"),
        ({"cors_origins": "http://flood.example.org"}, "CORS_ORIGINS"),
        ({"cors_origins": "https://localhost"}, "CORS_ORIGINS"),
        ({"cors_origins": ""}, "CORS_ORIGINS"),
        ({"dashboard_url": "http://localhost:5173"}, "DASHBOARD_URL"),
        ({"dashboard_url": "https://other.example.org"}, "DASHBOARD_URL"),
    ],
)
def test_missing_or_weak_settings_stop_startup(change, expected, caplog):
    bad = settings(**change)
    found = production.problems(bad)
    assert any(expected in p for p in found), found
    with pytest.raises(production.ProductionConfigError) as stopped:
        production.check(bad)
    message = str(stopped.value)
    assert message.startswith("Refusing to start in production")
    # Never prints the secrets themselves.
    assert "a" * 64 not in message and "p" * 24 not in message and "AAFake" not in message
    assert "AAFake" not in caplog.text


def test_local_test_allows_only_localhost():
    local = settings(cors_origins="https://localhost", dashboard_url="https://localhost", local_test=True)
    assert production.problems(local) == []
    assert production.problems(settings(cors_origins="http://localhost", dashboard_url="http://localhost", local_test=True))


def test_bot_only_needs_its_own_secrets():
    assert production.problems(settings(admin_token="", cors_origins=""), role="bot") == []
    assert production.problems(settings(telegram_bot_token=SecretStr("")), role="bot")


def test_development_is_never_blocked():
    production.check(Settings(_env_file=None, environment="development", admin_token="change-me"))


def test_docs_off_in_production_unless_asked():
    assert settings().docs_enabled is False
    assert settings(api_docs=True).docs_enabled is True
    assert Settings(_env_file=None).docs_enabled is True


@pytest.mark.asyncio
async def test_cookies_are_secure_in_production_even_on_localhost(client, monkeypatch):
    from app.config import settings as live

    monkeypatch.setattr(live, "environment", "production")
    await client.post("/auth/signup", json={"email": "p@example.com", "password": "a long password"})
    r = await client.post("/auth/signin", json={"email": "p@example.com", "password": "a long password"})
    assert "secure" in r.headers["set-cookie"].lower()
