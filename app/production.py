"""Startup checks for production (ENVIRONMENT=production).

The API and the bot refuse to start, with a list of what is wrong, if a required
secret is missing, still a placeholder, or too weak. Values are never printed.
"""

import logging
from urllib.parse import urlparse

from sqlalchemy.engine import make_url

from app.alerts.telegram import PLACEHOLDERS
from app.config import Settings

logger = logging.getLogger(__name__)

MIN_ADMIN_TOKEN = 32
MIN_DB_PASSWORD = 16
WEAK_DB_PASSWORDS = {"flood", "postgres", "password", "change-me"}
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class ProductionConfigError(SystemExit):
    pass


def problems(settings: Settings, role: str = "api") -> list[str]:
    """Plain descriptions of what must be fixed; empty when the settings are fine."""
    found: list[str] = []
    token = settings.telegram_bot_token.get_secret_value().strip()
    if token in PLACEHOLDERS:
        found.append("TELEGRAM_BOT_TOKEN is not set (get it from @BotFather).")

    try:
        password = make_url(settings.database_url).password or ""
    except Exception:
        password = ""
        found.append("DATABASE_URL is not a valid database address.")
    if len(password) < MIN_DB_PASSWORD or password.lower() in WEAK_DB_PASSWORDS:
        found.append(
            f"The database password (POSTGRES_PASSWORD) must be at least {MIN_DB_PASSWORD} random characters."
        )

    local = settings.local_test
    if role == "api":
        admin = settings.admin_token.strip()
        if not admin or admin.startswith("change-me") or len(admin) < MIN_ADMIN_TOKEN:
            found.append(
                f"ADMIN_TOKEN must be at least {MIN_ADMIN_TOKEN} random characters "
                "(for example: openssl rand -hex 32)."
            )
        origins = settings.allowed_origins
        if not origins:
            found.append("CORS_ORIGINS is empty: set it to https://<your domain>.")
        for origin in origins:
            url = urlparse(origin)
            if url.scheme != "https" or ((url.hostname or "") in LOCAL_HOSTS and not local):
                found.append(f"CORS_ORIGINS must list only https addresses of the real domain, not {origin!r}.")
        dash = urlparse(settings.dashboard_url)
        if dash.scheme != "https" or ((dash.hostname or "") in LOCAL_HOSTS and not local):
            found.append("DASHBOARD_URL must be https://<your domain>, used in emailed links.")
        elif settings.dashboard_url.rstrip("/") not in [o.rstrip("/") for o in origins]:
            found.append("DASHBOARD_URL must also be listed in CORS_ORIGINS.")
    return found


def check(settings: Settings, role: str = "api") -> None:
    """In production, stop with a clear message if anything required is wrong."""
    if not settings.is_production:
        return
    found = problems(settings, role)
    if settings.local_test:
        logger.warning("LOCAL_TEST is on: localhost is allowed as the domain. Never use this on a server.")
    if found:
        message = "Refusing to start in production. Fix these settings in .env.prod:\n" + "\n".join(
            f"  - {p}" for p in found
        )
        logger.error(message)
        raise ProductionConfigError(message)
