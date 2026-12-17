"""Decide whether a subscriber should get a message (pure function)."""

from datetime import datetime, timedelta
from typing import Literal

from app.risk.levels import LEVEL_ORDER, LOW

Decision = Literal["send", "all_clear", "skip"]

REPEAT_INTERVAL = timedelta(hours=12)


def decide(
    previous_level: str | None,
    new_level: str,
    last_sent_at: datetime | None,
    now: datetime,
) -> Decision:
    """Compare the new risk level with the last level this subscriber was told about.

    `previous_level` is None if nothing was sent yet, and Low after an all clear.
    """
    previous = LEVEL_ORDER.index(previous_level or LOW)
    new = LEVEL_ORDER.index(new_level)

    # The rise rule below already skips an unchanged level at any age. This keeps the
    # 12 hour limit in force even if that rule is later relaxed to allow reminders.
    if new == previous and last_sent_at is not None and now - last_sent_at < REPEAT_INTERVAL:
        return "skip"
    if new > previous:
        return "send"
    if new_level == LOW and new < previous:
        return "all_clear"
    return "skip"
