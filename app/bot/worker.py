"""The Telegram bot worker: reads messages to the bot by long polling and replies.

Run as its own service (docker-compose "bot"): python -m app.bot.worker

Telegram lets only one process read a bot's updates, so this worker is the only code
that calls getUpdates. It records each chat in telegram_chats (for the admin endpoint)
and keeps the next update offset in bot_state, so a restart never answers a message twice.
"""

import asyncio
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.alerts import telegram
from app.bot.commands import SLOW_DOWN, RateLimiter, buttons_for, handle_callback, handle_message
from app.db_models import BotState, TelegramChat, utcnow

logger = logging.getLogger("bot")

LONG_POLL_SECONDS = 50
OFFSET_KEY = "telegram_update_offset"


async def get_updates(offset: int | None) -> list[dict[str, Any]]:
    """Wait up to LONG_POLL_SECONDS for new messages to the bot."""
    payload: dict[str, Any] = {"timeout": LONG_POLL_SECONDS, "allowed_updates": ["message", "callback_query"]}
    if offset is not None:
        payload["offset"] = offset
    return await telegram._call("getUpdates", payload, timeout=LONG_POLL_SECONDS + 15)


async def load_offset(session: AsyncSession) -> int | None:
    state = await session.get(BotState, OFFSET_KEY)
    return state.value if state else None


async def save_offset(session: AsyncSession, offset: int) -> None:
    state = await session.get(BotState, OFFSET_KEY)
    if state is None:
        session.add(BotState(name=OFFSET_KEY, value=offset))
    else:
        state.value = offset
    await session.commit()


async def record_chat(session: AsyncSession, message: dict[str, Any]) -> None:
    chat = message["chat"]
    chat_id = str(chat["id"])
    row = await session.get(TelegramChat, chat_id)
    if row is None:
        row = TelegramChat(chat_id=chat_id)
        session.add(row)
    row.first_name = (chat.get("first_name") or message.get("from", {}).get("first_name") or "")[:100] or None
    row.last_text = (message.get("text") or "")[:200] or None
    row.last_seen_at = utcnow()
    await session.commit()


async def process_update(
    sessions: async_sessionmaker[AsyncSession],
    update: dict[str, Any],
    limiter: RateLimiter,
    send: Callable = telegram.send_message,
    answer: Callable = telegram.answer_callback,
) -> None:
    """Record the chat, then reply, unless the chat is over its rate limit.

    Handles both messages and presses on the bot's inline buttons (callback queries)."""
    callback = update.get("callback_query")
    if callback and callback.get("message", {}).get("chat"):
        message = {**callback["message"], "from": callback.get("from", {}), "text": f"[button] {callback.get('data', '')}"}
        try:
            await answer(callback["id"])
        except telegram.TelegramError as exc:
            logger.warning("Answering a button press failed: %s", exc)
    else:
        message = update.get("message")
        callback = None
    if not message or "chat" not in message:
        return
    chat_id = str(message["chat"]["id"])
    buttons = None
    async with sessions() as session:
        await record_chat(session, message)
        verdict = limiter.allow(chat_id)
        if verdict == "drop":
            return
        if verdict == "warn":
            reply = SLOW_DOWN
        elif callback:
            reply = await handle_callback(session, chat_id, callback.get("data"))
        else:
            reply = await handle_message(session, chat_id, message.get("text"))
            buttons = buttons_for(message.get("text"))
    try:
        if buttons:
            await send(chat_id, reply, buttons=buttons)
        else:
            await send(chat_id, reply)
    except telegram.TelegramError as exc:  # never contains the token
        logger.warning("Reply to a chat failed: %s", exc)


async def poll_once(sessions: async_sessionmaker[AsyncSession], limiter: RateLimiter) -> int:
    """One long poll. Returns how many updates were handled."""
    async with sessions() as session:
        offset = await load_offset(session)
    updates = await get_updates(offset)
    for update in updates:
        try:
            await process_update(sessions, update, limiter)
        except Exception:  # one bad message must not stop the bot
            logger.exception("Could not handle an update")
        async with sessions() as session:
            await save_offset(session, update["update_id"] + 1)
    return len(updates)


HEARTBEAT = Path("/tmp/bot-heartbeat")


def beat() -> None:
    """Touch a file each loop, so the container health check can see the loop is alive."""
    try:
        HEARTBEAT.touch()
    except OSError:
        pass


async def run_forever() -> None:
    from app.db import SessionLocal, engine

    from app import production
    from app.config import settings
    from app.schema import migrate

    production.check(settings, "bot")
    await migrate(engine)  # the API does this too; a lock makes one of them wait

    limiter = RateLimiter()
    delay = 5
    told_missing = False
    logger.info("Bot worker started")
    while True:
        beat()
        try:
            handled = await poll_once(SessionLocal, limiter)
            if handled:
                logger.info("Handled %d message(s)", handled)
            delay = 5
            told_missing = False
        except telegram.TelegramNotConfiguredError as exc:
            if not told_missing:
                logger.warning("%s; checking again every minute", exc)
                told_missing = True
            await asyncio.sleep(60)
        except telegram.TelegramError as exc:
            logger.warning("Polling failed: %s; retrying in %d s", exc, delay)
            await asyncio.sleep(delay)
            delay = min(delay * 2, 300)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    asyncio.run(run_forever())


if __name__ == "__main__":
    main()
