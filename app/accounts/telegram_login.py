"""Check the data Telegram's login widget sends, as Telegram documents it.

https://core.telegram.org/widgets/login#checking-authorization

data_check_string: every field except "hash", as "key=value", sorted by key, joined by
newlines. secret_key: SHA-256 of the bot token. The data is genuine if hash equals the
hex HMAC-SHA-256 of data_check_string with secret_key. auth_date must also be recent,
so old login data cannot be replayed.
"""

import hashlib
import hmac
import time
from typing import Any

MAX_AGE_SECONDS = 3600
FIELDS = {"id", "first_name", "last_name", "username", "photo_url", "auth_date", "hash"}


class TelegramLoginError(Exception):
    pass


def data_check_string(data: dict[str, Any]) -> str:
    return "\n".join(f"{k}={data[k]}" for k in sorted(data) if k != "hash" and data[k] is not None)


def sign(data: dict[str, Any], bot_token: str) -> str:
    """The hash Telegram would send for this data (used by tests and by verify)."""
    secret = hashlib.sha256(bot_token.encode()).digest()
    return hmac.new(secret, data_check_string(data).encode(), hashlib.sha256).hexdigest()


def verify(data: dict[str, Any], bot_token: str, now: float | None = None) -> int:
    """The Telegram user id if the data is genuine and recent; raises TelegramLoginError."""
    if not bot_token:
        raise TelegramLoginError("Telegram login is not configured")
    unknown = set(data) - FIELDS
    if unknown or "hash" not in data or "id" not in data or "auth_date" not in data:
        raise TelegramLoginError("Telegram login data is incomplete")
    if not hmac.compare_digest(sign(data, bot_token), str(data["hash"])):
        raise TelegramLoginError("Telegram login data is not signed by our bot")
    try:
        auth_date = int(data["auth_date"])
        user_id = int(data["id"])
    except (TypeError, ValueError) as exc:
        raise TelegramLoginError("Telegram login data is malformed") from exc
    age = (now if now is not None else time.time()) - auth_date
    if age > MAX_AGE_SECONDS or age < -300:
        raise TelegramLoginError("This Telegram login has expired; please try again")
    return user_id
