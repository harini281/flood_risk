"""Replies to the commands people send the Telegram bot.

handle_message() takes a chat id and the text the person sent, changes the database
where a command asks for it, and returns the reply. It never calls Telegram itself.
"""

import re
import secrets
import time
from collections import deque

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.alerts.templates import LANGUAGES, OFFICIAL_WARNINGS, is_reviewed
from app.accounts import tokens
from app.alerts import prepare
from app.db_models import Location, LocationRisk, Subscriber, Trip, User, UserPlace, utcnow

LANGUAGE_NAMES = {"en": "English", "ta": "Tamil", "si": "Sinhala"}

HELP = "\n".join([
    "Commands:",
    "/locations - places you can follow, with their ids",
    "/subscribe <id> [en|ta|si] - get flood alerts for a place (default English)",
    "/status - the current flood risk for the places you follow",
    "/stop - stop all alerts to this chat",
    "/help - this list",
])

WELCOME = "\n".join([
    "Welcome to the flood alert bot.",
    "It checks river flood forecasts several times a day and messages you when the risk "
    "for a place you follow rises, and again when it is back to Low.",
    "",
    "To subscribe: send /locations to see the places and their ids, then /subscribe <id>.",
    "",
    f"{OFFICIAL_WARNINGS}. This bot does not replace them.",
    "",
    HELP,
])

UNKNOWN = "Sorry, I did not understand that. Send /help to see what I can do."

# The dashboard's "Get Telegram alerts" button opens t.me/<bot>?start=sub_<location id>,
# which makes Telegram send "/start sub_<id>".
SIGN_UP_PAYLOAD = re.compile(r"^sub_(\d{1,9})$")
# /start link_<code>, from the dashboard's account page.
LINK_PAYLOAD = re.compile(r"^link_([A-Za-z0-9_-]{16,60})$")
LINKED = (
    "This chat is now linked to your account. "
    "Turn on alerts for a trip on the dashboard to get them here."
)
BAD_ACCOUNT_LINK = (
    "This link has expired or was already used. "
    "Open your account page on the dashboard and press 'Link Telegram' again."
)

BAD_SIGN_UP_LINK = (
    "Sorry, that sign-up link is not for a place you can follow. "
    "Send /locations to see the places and their ids, then /subscribe <id>."
)


async def _locations(session: AsyncSession) -> str:
    rows = (
        await session.execute(select(Location).where(Location.river_confirmed.is_(True)).order_by(Location.id))
    ).scalars().all()
    if not rows:
        return "There are no places to follow yet."
    lines = ["Places you can follow:"] + [f"{loc.id} - {' '.join(loc.name.split())}" for loc in rows]
    lines.append("Send /subscribe <id> to follow one.")
    return "\n".join(lines)


async def _subscribe(session: AsyncSession, chat_id: str, args: list[str]) -> str:
    usage = "Usage: /subscribe <id> [en|ta|si], for example /subscribe 1 en. Send /locations to see the ids."
    if not args or len(args) > 2 or not args[0].isdigit():
        return usage
    language = args[1].lower() if len(args) == 2 else "en"
    if language not in LANGUAGES:
        return f"Unknown language {args[1]!r}. Use en, ta or si."
    loc = await session.get(Location, int(args[0]))
    if loc is None or not loc.river_confirmed:
        return f"There is no place with id {args[0]}. Send /locations to see the ids."

    sub = (
        await session.execute(
            select(Subscriber).where(
                Subscriber.location_id == loc.id,
                Subscriber.channel == "telegram",
                Subscriber.contact == chat_id,
            )
        )
    ).scalar_one_or_none()
    name = " ".join(loc.name.split())
    if sub is not None and sub.active and sub.language == language:
        return f"You already get alerts for {name}."
    if sub is None:
        sub = Subscriber(
            location_id=loc.id,
            channel="telegram",
            contact=chat_id,
            language=language,
            active=True,
            unsubscribe_token=secrets.token_urlsafe(32),
        )
        session.add(sub)
    else:
        if not sub.active:
            # A fresh start, as with the API: old alerts must not block new ones.
            sub.created_at = utcnow()
        sub.active = True
        sub.language = language
    await session.commit()

    reply = f"Subscribed: you will get flood alerts for {name} in {LANGUAGE_NAMES[language]}."
    if language != "en" and not is_reviewed(language):
        reply += (
            f" The {LANGUAGE_NAMES[language]} messages are still being checked by a native speaker, "
            "so you will get them in English until then."
        )
    return reply + " Send /stop to stop."


async def _start_with_link(session: AsyncSession, chat_id: str, payload: str) -> str:
    """/start sub_<id>, from the dashboard: subscribe this chat to that place in English.

    An existing active subscription is kept as it is, including its language.
    """
    link = LINK_PAYLOAD.match(payload)
    if link:
        return await _link_account(session, chat_id, link.group(1))
    match = SIGN_UP_PAYLOAD.match(payload)
    if not match:
        return WELCOME
    loc = await session.get(Location, int(match.group(1)))
    if loc is None or not loc.river_confirmed:
        return BAD_SIGN_UP_LINK
    existing = (
        await session.execute(
            select(Subscriber).where(
                Subscriber.location_id == loc.id,
                Subscriber.channel == "telegram",
                Subscriber.contact == chat_id,
                Subscriber.active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return f"You already get alerts for {' '.join(loc.name.split())}. Send /stop to stop."
    reply = await _subscribe(session, chat_id, [str(loc.id), "en"])
    return "\n\n".join([
        "Welcome to the flood alert bot.",
        reply,
        f"{OFFICIAL_WARNINGS}. This bot does not replace them.",
        "Send /help to see the other commands.",
    ])


async def _link_account(session: AsyncSession, chat_id: str, code: str) -> str:
    """Connect this chat to the account that made the one-time code."""
    user = await tokens.consume(session, code, tokens.LINK_TELEGRAM)
    if user is None:
        await session.commit()
        return BAD_ACCOUNT_LINK
    # One account per chat: a chat linked to another account moves to this one.
    await session.execute(
        update(User).where(User.telegram_chat_id == chat_id, User.id != user.id).values(telegram_chat_id=None)
    )
    await session.flush()
    user.telegram_chat_id = chat_id
    await session.commit()
    return f"{LINKED}\n\n{OFFICIAL_WARNINGS}. This bot does not replace them."


async def _stop(session: AsyncSession, chat_id: str) -> str:
    subs = (
        await session.execute(
            select(Subscriber).where(
                Subscriber.channel == "telegram", Subscriber.contact == chat_id, Subscriber.active.is_(True)
            )
        )
    ).scalars().all()
    for sub in subs:
        sub.active = False
    # Trip and saved-place alerts for the account linked to this chat stop too.
    linked_user = select(User.id).where(User.telegram_chat_id == chat_id)
    trips = (
        await session.execute(
            update(Trip)
            .where(Trip.alerts_enabled.is_(True), Trip.user_id.in_(linked_user))
            .values(alerts_enabled=False)
        )
    ).rowcount or 0
    places = (
        await session.execute(
            update(UserPlace)
            .where(UserPlace.alerts_enabled.is_(True), UserPlace.user_id.in_(linked_user))
            .values(alerts_enabled=False)
        )
    ).rowcount or 0
    await session.commit()
    if not (subs or trips or places):
        return "You were not subscribed to any alerts. Nothing to stop."
    parts = []
    if subs:
        parts.append(f"{len(subs)} place{'s' if len(subs) != 1 else ''} you subscribed to")
    if places:
        parts.append(f"{places} saved place{'s' if places != 1 else ''}")
    if trips:
        parts.append(f"{trips} trip{'s' if trips != 1 else ''}")
    return (
        f"Stopped: you will get no more alerts in this chat ({', '.join(parts)}). "
        "Send /subscribe, or turn alerts on again on the dashboard, to start again."
    )


async def _saved_places(session: AsyncSession, chat_id: str) -> list[str]:
    """One line per saved place of the account linked to this chat."""
    from app.services.place_service import PROVIDER_ERRORS, place_highest

    places = (
        await session.execute(
            select(UserPlace).join(User, User.id == UserPlace.user_id).where(User.telegram_chat_id == chat_id).order_by(UserPlace.id)
        )
    ).scalars().all()
    lines = []
    for place in places:
        try:
            best = await place_highest(session, place)
        except PROVIDER_ERRORS:
            lines.append(f"{place.label} (saved place): forecast unavailable right now")
            continue
        lines.append(
            f"{place.label} (saved place): {best['level']} (on {best['date']})" if best
            else f"{place.label} (saved place): no forecast yet"
        )
    return lines


async def _status(session: AsyncSession, chat_id: str) -> str:
    rows = (
        await session.execute(
            select(Location, LocationRisk)
            .join(Subscriber, Subscriber.location_id == Location.id)
            .outerjoin(LocationRisk, LocationRisk.location_id == Location.id)
            .where(Subscriber.channel == "telegram", Subscriber.contact == chat_id, Subscriber.active.is_(True))
            .order_by(Location.id)
        )
    ).all()
    saved = await _saved_places(session, chat_id)
    if not rows and not saved:
        return "You do not follow any places. Send /locations to see them, or save places on the dashboard."
    lines = ["Current flood risk, highest level in the next 7 days:"]
    lines += saved
    for loc, risk in rows:
        name = " ".join(loc.name.split())
        if risk is None:
            lines.append(f"{name}: not scored yet")
        else:
            lines.append(
                f"{name}: {risk.level} (on {risk.risk_date.isoformat()}, checked "
                f"{risk.scored_at.strftime('%Y-%m-%d %H:%M')} UTC)"
            )
    lines += ["", f"{OFFICIAL_WARNINGS}."]
    return "\n".join(lines)


async def handle_message(session: AsyncSession, chat_id: str, text: str | None) -> str:
    """The reply to one message. Commands may end in @botname, as in group chats."""
    parts = (text or "").strip().split()
    if not parts or not parts[0].startswith("/"):
        return UNKNOWN
    command = parts[0].split("@", 1)[0].lower()
    args = parts[1:]
    if command == "/start":
        return await _start_with_link(session, chat_id, args[0]) if args else WELCOME
    if command == "/help":
        return HELP
    if command == "/locations":
        return await _locations(session)
    if command == "/subscribe":
        return await _subscribe(session, chat_id, args)
    if command == "/stop":
        return await _stop(session, chat_id)
    if command == "/status":
        return await _status(session, chat_id)
    return UNKNOWN


CHECK_A_PLACE = "\n".join([
    "To check a place: send /locations to see the places you can follow, then /subscribe <id>.",
    "On the dashboard you can check any point on Earth, save your own places and get alerts for them here.",
])


# Buttons on messages sent before the levels were renamed (migration 0006) carry the old names.
OLD_LEVEL_NAMES = {"Watch": "Elevated", "Warning": "High"}


def what_to_do(level: str) -> str:
    """The fixed checklist for a level, marked as a draft until it has been reviewed."""
    level = OLD_LEVEL_NAMES.get(level, level)
    if level not in ("Low", "Elevated", "High", "Severe"):
        level = "Elevated"
    review = prepare.review_status()
    lines = [f"What to do at {level}:"]
    lines += [f"- {step}" for step in prepare.checklist(level)]
    if not review.get("reviewed_by"):
        lines += ["", "This checklist is a draft and has not yet been reviewed by a disaster-management expert."]
    lines += ["", f"{OFFICIAL_WARNINGS}."]
    return "\n".join(lines)


async def handle_callback(session: AsyncSession, chat_id: str, data: str | None) -> str:
    """The reply to a press on one of the bot's inline buttons."""
    data = (data or "").strip()
    if data.startswith("prepare:"):
        return what_to_do(data.split(":", 1)[1])
    if data == "stop":
        return await _stop(session, chat_id)
    if data == "status":
        return await _status(session, chat_id)
    if data == "check":
        return CHECK_A_PLACE
    if data == "help":
        return HELP
    return UNKNOWN


def buttons_for(text: str | None) -> list | None:
    """Inline buttons to send with the reply to a message: the welcome after a plain /start."""
    from app.alerts.telegram import welcome_buttons

    parts = (text or "").strip().split()
    if parts and parts[0].split("@", 1)[0].lower() in ("/start", "/help") and len(parts) == 1:
        return welcome_buttons()
    return None


class RateLimiter:
    """At most `limit` messages per chat in any `window` seconds.

    allow() returns "ok", "warn" for the first message over the limit (so the person is
    told once), or "drop" for the rest until the window has room again.
    """

    def __init__(self, limit: int = 6, window: float = 60.0, clock=time.monotonic):
        self.limit = limit
        self.window = window
        self.clock = clock
        self._seen: dict[str, deque[float]] = {}
        self._warned: set[str] = set()

    def allow(self, chat_id: str) -> str:
        now = self.clock()
        seen = self._seen.setdefault(chat_id, deque())
        while seen and now - seen[0] >= self.window:
            seen.popleft()
        if len(seen) < self.limit:
            seen.append(now)
            self._warned.discard(chat_id)
            return "ok"
        if chat_id in self._warned:
            return "drop"
        self._warned.add(chat_id)
        return "warn"


SLOW_DOWN = "You are sending messages too quickly. Please wait a minute and try again."
