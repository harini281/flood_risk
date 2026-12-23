"""Text of the messages sent to subscribers (pure functions).

The wording lives in translations.json. English is the source; Tamil (ta) and Sinhala (si)
are drafts. A language is used only once it is marked "reviewed": true there. Until then
its subscribers get the English message, and a log line says a translation is waiting.
"""

import json
import logging
from functools import lru_cache
from pathlib import Path

from app.branding import sign_off
from app.risk.levels import SEVERE, WARNING, WATCH

logger = logging.getLogger(__name__)

TRANSLATIONS_FILE = Path(__file__).with_name("translations.json")
LANGUAGES = ("en", "ta", "si")

OFFICIAL_WARNINGS = "Follow official warnings from your national disaster authority"
STOP_LINE = "Send /stop to stop these alerts."
TEST_PREFIX = "TEST, not a real warning"

SRI_LANKA = "LK"
ALERT_LEVELS = (WATCH, WARNING, SEVERE)
# The same shapes as the dashboard, so a level never depends on colour alone.
LEVEL_SYMBOLS = {WATCH: "\u25b2", WARNING: "\u25c6", SEVERE: "\u25a0"}
ALL_CLEAR_SYMBOL = "\u25cf"


@lru_cache(maxsize=1)
def translations() -> dict:
    data = json.loads(TRANSLATIONS_FILE.read_text(encoding="utf-8"))
    return {lang: data[lang] for lang in LANGUAGES}


def is_reviewed(language: str) -> bool:
    entry = translations().get(language)
    return bool(entry and entry.get("reviewed") is True)


def sending_language(language: str) -> str:
    """The language a message is actually sent in: the subscriber's, once reviewed."""
    if language == "en" or language not in LANGUAGES:
        return "en"
    if is_reviewed(language):
        return language
    logger.info("Translation %r is awaiting review by a native speaker; sending English", language)
    return "en"


def _t(language: str, key: str, **values) -> str:
    return translations()[language]["strings"][key].format(**values)


def country_hint_for(lat: float, lon: float) -> str | None:
    """Rough country check, used only to name the right disaster authority."""
    return SRI_LANKA if 5.8 <= lat <= 9.9 and 79.5 <= lon <= 82.0 else None


def _official_line(language: str, country_hint: str | None) -> str:
    return _t(language, "official_lk" if country_hint == SRI_LANKA else "official")


def _one_line(name: str) -> str:
    """Location names come from users; keep them from adding lines to a message."""
    return " ".join(name.split())


def _pct(p: float) -> str:
    return f"{round(p * 100)}%"


# The render_* functions take the language as given; the build_* functions decide which
# language is allowed out. Only the build_* functions are used for sending.


def render_alert(
    language: str, location_name: str, level: str, date: str, p2: float, p5: float,
    closest_approach_pct: float | None, country_hint: str | None,
) -> str:
    forecast = _t(language, "forecast", p2=_pct(p2), p5=_pct(p5))
    if closest_approach_pct is not None:
        forecast += " " + _t(language, "closest", pct=f"{closest_approach_pct:.0f}")
    return "\n".join([
        f"{LEVEL_SYMBOLS.get(level, '')} {_t(language, 'alert_title', name=_one_line(location_name))}".strip(),
        _t(language, "level_line", level=_t(language, f"level_{level}")),
        _t(language, "date_line", date=date),
        "",
        forecast,
        _t(language, f"advice_{level}"),
        "",
        sign_off(),
        _official_line(language, country_hint),
        _t(language, "stop"),
    ])


def render_all_clear(language: str, location_name: str, country_hint: str | None) -> str:
    return "\n".join([
        f"{ALL_CLEAR_SYMBOL} {_t(language, 'all_clear_title', name=_one_line(location_name))}",
        _t(language, "all_clear_1"),
        _t(language, "all_clear_2"),
        "",
        sign_off(),
        _official_line(language, country_hint),
        _t(language, "stop"),
    ])


def render_test(language: str, location_name: str, country_hint: str | None) -> str:
    return "\n".join([
        _t(language, "test_prefix"),
        _t(language, "test_body", name=_one_line(location_name)),
        "",
        sign_off(),
        _official_line(language, country_hint),
        _t(language, "stop"),
    ])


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
    return render_alert(
        sending_language(language), location_name, level, date, p2, p5, closest_approach_pct, country_hint
    )


def build_all_clear_message(location_name: str, country_hint: str | None, language: str = "en") -> str:
    return render_all_clear(sending_language(language), location_name, country_hint)


def build_test_message(location_name: str, country_hint: str | None, language: str = "en") -> str:
    return render_test(sending_language(language), location_name, country_hint)
