"""Text of the messages sent to subscribers (pure functions).

TODO: add "ta" and "si" once a native speaker has checked the translations. Until then
the builders accept `language` but always return English.
"""

from app.risk.levels import SEVERE, WARNING, WATCH

OFFICIAL_WARNINGS = "Follow official warnings from your national disaster authority"
UNSUBSCRIBE = (
    "To unsubscribe, use the unsubscribe token you got when you subscribed, or block this bot."
)
TEST_PREFIX = "TEST, not a real warning"

SRI_LANKA = "LK"

ADVICE = {
    WATCH: "What to do: check for updates and make sure you know your way to higher ground.",
    WARNING: "What to do: pack essentials, move valuables up and be ready to leave.",
    SEVERE: "What to do: stay away from the river and be ready to move to higher ground at once.",
}


def country_hint_for(lat: float, lon: float) -> str | None:
    """Rough country check, used only to name the right disaster authority."""
    return SRI_LANKA if 5.8 <= lat <= 9.9 and 79.5 <= lon <= 82.0 else None


def _official_line(country_hint: str | None) -> str:
    if country_hint == SRI_LANKA:
        return f"{OFFICIAL_WARNINGS}, the Disaster Management Centre (DMC)."
    return f"{OFFICIAL_WARNINGS}."


def _one_line(name: str) -> str:
    """Location names come from users; keep them from adding lines to a message."""
    return " ".join(name.split())


def _pct(p: float) -> str:
    return f"{round(p * 100)}%"


def build_alert_message(
    location_name: str,
    level: str,
    date: str,
    p2: float,
    p5: float,
    closest_approach_pct: float | None,
    country_hint: str | None,
    language: str = "en",
) -> str:
    forecast = (
        f"{_pct(p2)} of forecasts show the river above its 2 year flood level, "
        f"and {_pct(p5)} above its 5 year flood level."
    )
    if closest_approach_pct is not None:
        forecast += f" The highest forecast reaches {closest_approach_pct:.0f}% of the 2 year level."
    return "\n".join(
        [
            f"Flood alert for {_one_line(location_name)}",
            f"Level: {level}",
            f"Date: {date}",
            "",
            forecast,
            ADVICE[level],
            "",
            _official_line(country_hint),
            UNSUBSCRIBE,
        ]
    )


def build_all_clear_message(
    location_name: str, country_hint: str | None, language: str = "en"
) -> str:
    return "\n".join(
        [
            f"All clear for {_one_line(location_name)}",
            "The flood risk forecast for the next 7 days is back to Low.",
            "Water can stay high for a while, so take care near the river.",
            "",
            _official_line(country_hint),
            UNSUBSCRIBE,
        ]
    )


def build_test_message(location_name: str, country_hint: str | None, language: str = "en") -> str:
    return "\n".join(
        [
            TEST_PREFIX,
            f"Flood alerts for {_one_line(location_name)} will arrive in this chat.",
            "",
            _official_line(country_hint),
            UNSUBSCRIBE,
        ]
    )
