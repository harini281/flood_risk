"""Write docs/translation_review.md: every English sentence next to its Tamil and Sinhala draft.

    python -m app.alerts.translation_review

Run it again after changing translations.json; a test checks the page is up to date.
"""

from pathlib import Path

from app.alerts.templates import render_alert, render_all_clear, render_test, translations

DOC = Path(__file__).resolve().parents[2] / "docs" / "translation_review.md"

WHERE = {
    "alert_title": "Alert, first line",
    "level_line": "Alert, level line",
    "date_line": "Alert, date line",
    "level_Watch": "Level name",
    "level_Warning": "Level name",
    "level_Severe": "Level name",
    "forecast": "Alert, forecast",
    "closest": "Alert, forecast (second sentence)",
    "advice_Watch": "Alert, what to do (Watch)",
    "advice_Warning": "Alert, what to do (Warning)",
    "advice_Severe": "Alert, what to do (Severe)",
    "official": "Safety line, other countries",
    "official_lk": "Safety line, Sri Lanka",
    "official_us": "Safety line, United States",
    "stop": "Every message, last line",
    "all_clear_title": "All clear, first line",
    "all_clear_1": "All clear",
    "all_clear_2": "All clear",
    "test_prefix": "Test message, first line",
    "test_body": "Test message",
}


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def render_doc() -> str:
    t = translations()
    en, ta, si = (t[lang]["strings"] for lang in ("en", "ta", "si"))
    status = {lang: "reviewed" if t[lang]["reviewed"] else "**not reviewed** (English is sent instead)"
              for lang in ("ta", "si")}
    lines = [
        "# Translation review: Tamil and Sinhala alert messages",
        "",
        "Generated from `app/alerts/translations.json` by `python -m app.alerts.translation_review`.",
        "",
        f"Status: Tamil {status['ta']}; Sinhala {status['si']}.",
        "",
        "**For the reviewer.** These are machine-assisted drafts. Please check each one for "
        "meaning, tone and safety: a flood alert must be clear to anyone in a hurry, and the "
        "safety line must name the national disaster authority and the Disaster Management "
        "Centre (DMC) correctly. Keep every `{placeholder}` exactly as it is; the system fills "
        "it in (`{name}` is the place, `{level}` the risk level, `{date}` the date, `{p2}`, "
        "`{p5}` and `{pct}` are percentages). The test message keeps its English first words "
        "\"TEST, not a real warning\" on purpose, so it can never be mistaken for a real alert.",
        "",
        "When a language is correct, set its `\"reviewed\"` to `true` in `translations.json`; "
        "only then will subscribers who chose it receive it.",
        "",
        "## Every sentence",
        "",
        "| # | Where it appears | English | Tamil draft | Sinhala draft | OK? |",
        "|---|---|---|---|---|---|",
    ]
    for n, key in enumerate(en, start=1):
        lines.append(
            f"| {n} | {WHERE.get(key, key)} (`{key}`) | {_cell(en[key])} | {_cell(ta[key])} | {_cell(si[key])} | |"
        )
    lines += ["", "## Whole messages, as subscribers would see them", ""]
    for lang, title in (("en", "English"), ("ta", "Tamil draft"), ("si", "Sinhala draft")):
        lines += [
            f"### {title}",
            "",
            "Warning alert for a place in Sri Lanka:",
            "",
            "```text",
            render_alert(lang, "Hanwella", "Warning", "2026-12-21", 0.64, 0.30, 131, "LK"),
            "```",
            "",
            "All clear:",
            "",
            "```text",
            render_all_clear(lang, "Hanwella", "LK"),
            "```",
            "",
            "Test message:",
            "",
            "```text",
            render_test(lang, "Hanwella", "LK"),
            "```",
            "",
        ]
    return "\n".join(lines)


def main() -> None:
    DOC.write_text(render_doc(), encoding="utf-8", newline="\n")
    print(f"Wrote {DOC}")


if __name__ == "__main__":
    main()
