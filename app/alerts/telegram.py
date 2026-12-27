"""Minimal Telegram Bot API client.

The bot token is part of every request URL, so httpx errors and logs can contain it.
Nothing raised or logged from here may include the URL or the token.
"""

import logging
from typing import Any
from urllib.parse import urlsplit

import httpx

from app.config import settings

TELEGRAM_API_URL = "https://api.telegram.org"

# Values that mean "not set yet", as in .env.example.
PLACEHOLDERS = ("", "your-telegram-bot-token")

# At INFO httpx logs the full URL of each request, and httpcore can log it at DEBUG.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)


class TelegramError(Exception):
    """A Telegram API call failed. The message never contains the bot token."""


class TelegramNotConfiguredError(TelegramError):
    """TELEGRAM_BOT_TOKEN is missing."""


def require_token() -> str:
    token = settings.telegram_bot_token.get_secret_value().strip()
    if token in PLACEHOLDERS or token.startswith("change-me"):
        raise TelegramNotConfiguredError("TELEGRAM_BOT_TOKEN is not set; add it to .env")
    return token


def is_configured() -> bool:
    try:
        require_token()
    except TelegramNotConfiguredError:
        return False
    return True


async def _call(method: str, payload: dict[str, Any], timeout: float | None = None) -> Any:
    token = require_token()
    try:
        async with httpx.AsyncClient(timeout=timeout or settings.http_timeout_seconds) as client:
            response = await client.post(f"{TELEGRAM_API_URL}/bot{token}/{method}", json=payload)
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        # Only the error type: the message and the chained exception can hold the URL.
        raise TelegramError(f"Telegram {method} request failed: {type(exc).__name__}") from None

    try:
        data = response.json()
    except ValueError:
        data = None
    if not isinstance(data, dict) or not data.get("ok"):
        reason = data.get("description") if isinstance(data, dict) else None
        reason = str(reason or "unexpected response").replace(token, "***")
        raise TelegramError(f"Telegram {method} returned {response.status_code}: {reason}")
    return data.get("result")


Button = dict[str, str]


async def send_message(chat_id: str, text: str, buttons: list[list[Button]] | None = None) -> None:
    """Send a plain text message, with optional inline buttons (rows of buttons).

    Raises TelegramError if it was not accepted."""
    payload: dict[str, Any] = {"chat_id": chat_id, "text": text}
    if buttons:
        payload["reply_markup"] = {"inline_keyboard": buttons}
    await _call("sendMessage", payload)


async def answer_callback(callback_id: str) -> None:
    """Tell Telegram a button press was handled, so the button stops showing a spinner."""
    await _call("answerCallbackQuery", {"callback_query_id": callback_id})


# --- Inline buttons -------------------------------------------------------------------
# Telegram refuses link buttons to addresses it cannot open, such as localhost, and
# then rejects the whole message. So link buttons appear only for a public https site;
# the other buttons are handled by the bot itself and always work.


def public_link(path: str) -> str | None:
    """A dashboard link Telegram will accept, or None while the site is not public."""
    base = settings.dashboard_url.strip().rstrip("/")
    parts = urlsplit(base)
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or not host or host == "localhost" or host.endswith(".local") or host[0].isdigit():
        return None
    return f"{base}/#/{path.lstrip('/')}"


def _row(*buttons: Button | None) -> list[Button]:
    return [b for b in buttons if b]


def _link(text: str, path: str) -> Button | None:
    url = public_link(path)
    return {"text": text, "url": url} if url else None


def alert_buttons(level: str, *, location_id: int | None = None, explore: tuple[float, float] | None = None) -> list[list[Button]]:
    """Open on map (when the site is public), What to do, Stop alerts."""
    if location_id is not None:
        path = f"locations/{location_id}"
    elif explore is not None:
        path = f"explore?lat={explore[0]:.4f}&lon={explore[1]:.4f}"
    else:
        path = ""
    rows = [_row(_link("Open on map", path))] if path else []
    rows.append(_row({"text": "What to do", "callback_data": f"prepare:{level}"}, {"text": "Stop alerts", "callback_data": "stop"}))
    return [r for r in rows if r]


def welcome_buttons() -> list[list[Button]]:
    """Check a place, My places, Help."""
    check = _link("Check a place", "") or {"text": "Check a place", "callback_data": "check"}
    return [[check], [{"text": "My places", "callback_data": "status"}, {"text": "Help", "callback_data": "help"}]]
