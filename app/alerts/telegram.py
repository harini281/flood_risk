"""Minimal Telegram Bot API client.

The bot token is part of every request URL, so httpx errors and logs can contain it.
Nothing raised or logged from here may include the URL or the token.
"""

import logging
from typing import Any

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


async def _call(method: str, payload: dict[str, Any]) -> Any:
    token = require_token()
    try:
        async with httpx.AsyncClient(timeout=settings.http_timeout_seconds) as client:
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


async def send_message(chat_id: str, text: str) -> None:
    """Send a plain text message. Raises TelegramError if it was not accepted."""
    await _call("sendMessage", {"chat_id": chat_id, "text": text})


async def fetch_recent_chats() -> list[dict[str, Any]]:
    """Messages recently sent to the bot, newest first (Telegram keeps them for 24 hours)."""
    updates = await _call("getUpdates", {})
    messages = [m for u in updates if (m := u.get("message") or u.get("edited_message"))]
    return [
        {
            "chat_id": m["chat"]["id"],
            "first_name": m["chat"].get("first_name") or m.get("from", {}).get("first_name"),
            "text": m.get("text"),
        }
        for m in reversed(messages)
    ]
