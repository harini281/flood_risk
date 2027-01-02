"""Decide whether a subscriber should get a message (pure function)."""

from datetime import datetime, timedelta
from typing import Literal, Protocol

from app.risk.levels import LEVEL_ORDER, LOW

Decision = Literal["send", "all_clear", "skip"]

REPEAT_INTERVAL = timedelta(hours=12)


def decide(
    previous_level: str | None,
    new_level: str,
    last_sent_at: datetime | None,
    now: datetime,
    lowest_since: str | None = None,
) -> Decision:
    """Compare the new risk level with the last level this subscriber was told about.

    `previous_level` is None if nothing was sent yet, and Low after an all clear.
    `lowest_since` is the lowest level seen after that message (see note_level). A river that
    fell and rises again is a new rise, even if it never got back to Low.
    """
    previous = LEVEL_ORDER.index(previous_level or LOW)
    new = LEVEL_ORDER.index(new_level)

    # Worse than anything they were told: always send, at once.
    if new > previous:
        return "send"
    if new_level == LOW and new < previous:
        return "all_clear"
    # A new rise after a fall, up to a level they already heard about. The wait stops a river
    # hovering around a limit from sending a message at every check. The rise is not lost:
    # lowest_since is kept, so the first check after the wait sends it if it still holds.
    lowest = min(previous, LEVEL_ORDER.index(lowest_since or previous_level or LOW))
    if new > lowest and (last_sent_at is None or now - last_sent_at >= REPEAT_INTERVAL):
        return "send"
    return "skip"


class SentMessage(Protocol):
    """A saved message in any of the three alert tables."""

    level: str | None
    lowest_since: str | None


def note_level(last: SentMessage | None, level: str) -> bool:
    """Remember on the last message that the level has since been lower; True if that is new.

    The next message starts its own record, so nothing needs to be reset.
    """
    if last is None:
        return False
    known = last.lowest_since or last.level or LOW
    if LEVEL_ORDER.index(level) >= LEVEL_ORDER.index(known):
        return False
    last.lowest_since = level
    return True
