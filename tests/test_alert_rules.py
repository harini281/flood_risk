from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.alerts.rules import decide, note_level
from app.alerts.templates import (
    OFFICIAL_WARNINGS,
    TEST_PREFIX,
    build_alert_message,
    build_all_clear_message,
    build_test_message,
    country_hint_for,
)
from app.risk.levels import LOW, SEVERE, HIGH, ELEVATED

NOW = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)

# --- decide -------------------------------------------------------------------


@pytest.mark.parametrize("hours", [1, 13])
@pytest.mark.parametrize(
    ("previous", "new", "expected"),
    [
        (LOW, LOW, "skip"),
        (LOW, ELEVATED, "send"),
        (LOW, HIGH, "send"),
        (LOW, SEVERE, "send"),
        (ELEVATED, LOW, "all_clear"),
        (ELEVATED, ELEVATED, "skip"),
        (ELEVATED, HIGH, "send"),
        (ELEVATED, SEVERE, "send"),
        (HIGH, LOW, "all_clear"),
        (HIGH, ELEVATED, "skip"),
        (HIGH, HIGH, "skip"),
        (HIGH, SEVERE, "send"),
        (SEVERE, LOW, "all_clear"),
        (SEVERE, ELEVATED, "skip"),
        (SEVERE, HIGH, "skip"),
        (SEVERE, SEVERE, "skip"),
    ],
)
def test_decide_every_level_change(previous, new, expected, hours):
    assert decide(previous, new, NOW - timedelta(hours=hours), NOW) == expected


@pytest.mark.parametrize(
    ("new", "expected"), [(LOW, "skip"), (ELEVATED, "send"), (HIGH, "send"), (SEVERE, "send")]
)
def test_decide_first_message(new, expected):
    assert decide(None, new, None, NOW) == expected


@pytest.mark.parametrize(
    ("told", "lowest", "new", "hours", "expected"),
    [
        (SEVERE, ELEVATED, SEVERE, 13, "send"),  # Severe, a drop, Severe again
        (SEVERE, HIGH, SEVERE, 13, "send"),
        (SEVERE, ELEVATED, HIGH, 13, "send"),  # rising again, not yet back to Severe
        (SEVERE, ELEVATED, SEVERE, 12, "send"),
        (SEVERE, ELEVATED, SEVERE, 11, "skip"),  # hovering: wait, then the next check sends
        (SEVERE, ELEVATED, ELEVATED, 13, "skip"),  # still down
        (HIGH, ELEVATED, SEVERE, 1, "send"),  # worse than they were told: never waits
        (SEVERE, ELEVATED, LOW, 1, "all_clear"),
        (SEVERE, LOW, SEVERE, 13, "send"),  # the all clear could not be delivered
    ],
)
def test_decide_a_new_rise_after_a_fall(told, lowest, new, hours, expected):
    assert decide(told, new, NOW - timedelta(hours=hours), NOW, lowest) == expected


def test_note_level_keeps_the_lowest_level_since_the_message():
    last = SimpleNamespace(level=SEVERE, lowest_since=None)
    assert not note_level(None, LOW) and not note_level(last, SEVERE)
    assert note_level(last, ELEVATED) and last.lowest_since == ELEVATED
    assert not note_level(last, HIGH) and last.lowest_since == ELEVATED


def test_decide_unknown_level_raises():
    with pytest.raises(ValueError):
        decide(LOW, "Extreme", None, NOW)


# --- templates ----------------------------------------------------------------


def _messages(hint: str | None, language: str = "en") -> list[str]:
    alerts = [
        build_alert_message("Town", level, "2026-12-19", 0.64, 0.3, 131.4, hint, language)
        for level in (ELEVATED, HIGH, SEVERE)
    ]
    return [
        *alerts,
        build_all_clear_message("Town", hint, language),
        build_test_message("Town", hint, language),
    ]


@pytest.mark.parametrize("hint", ["LK", None])
@pytest.mark.parametrize("language", ["en", "ta", "si"])
def test_messages_always_have_official_warnings_and_end_with_stop(hint, language):
    for message in _messages(hint, language):
        assert OFFICIAL_WARNINGS in message
        assert message.splitlines()[-1] == "Send /stop to stop these alerts."
        assert "unsubscribe token" not in message


def test_dmc_is_named_only_for_sri_lanka():
    for message in _messages(country_hint_for(6.91, 80.08)):
        assert "Disaster Management Centre (DMC)" in message
    for message in _messages(country_hint_for(50.94, 6.96)):
        assert "DMC" not in message


@pytest.mark.parametrize(
    ("lat", "lon", "expected"),
    [(5.8, 79.5, "LK"), (9.9, 82.0, "LK"), (5.7, 80.0, None), (10.0, 80.0, None), (7.0, 79.4, None)],
)
def test_country_hint_box(lat, lon, expected):
    assert country_hint_for(lat, lon) == expected


def test_alert_message_has_level_date_and_forecast():
    message = _messages("LK")[1]
    assert "Level: High" in message
    assert "Date: 2026-12-19" in message
    assert "64% of forecasts" in message
    assert "131% of the 2 year level" in message


def test_only_test_messages_start_with_the_test_prefix():
    *real, test = _messages(None)
    assert test.startswith("TEST, not a real warning")
    assert not any(TEST_PREFIX in m for m in real)


def test_tamil_and_sinhala_fall_back_to_english():
    assert _messages("LK", "ta") == _messages("LK", "si") == _messages("LK", "en")


def test_location_name_cannot_add_lines():
    line = build_test_message("Town\n\nSend money", None).splitlines()[1]
    assert line.startswith("Flood alerts for Town Send money")
