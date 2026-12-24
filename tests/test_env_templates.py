"""The .env templates must never hold a real secret.

Any *_KEY or *_TOKEN line in .env.example or .env.prod.example (commented out or not) may
only be empty or an obvious placeholder such as "change-me" or "your-telegram-bot-token".
A failure names the file, line and variable, never the value, so the test cannot leak it.
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = [".env.example", ".env.prod.example"]

SECRET_LINE = re.compile(r"^\s*#?\s*([A-Z][A-Z0-9_]*(?:_KEY|_TOKEN))\s*=(.*)$")
PLACEHOLDER = re.compile(r"(change-me|your-[a-z0-9-]+|<[a-z0-9 _-]+>)", re.IGNORECASE)


def real_values(text: str) -> list[tuple[int, str]]:
    """(line number, variable name) for every *_KEY or *_TOKEN line with a real-looking value."""
    found = []
    for number, line in enumerate(text.splitlines(), start=1):
        match = SECRET_LINE.match(line)
        if not match:
            continue
        value = match.group(2).split(" #", 1)[0].strip().strip("\"'")
        if value and not PLACEHOLDER.fullmatch(value):
            found.append((number, match.group(1)))
    return found


@pytest.mark.parametrize("name", TEMPLATES)
def test_env_templates_hold_no_real_keys_or_tokens(name):
    path = ROOT / name
    if not path.exists():
        pytest.skip(f"{name} is not in this copy of the project (the Docker image leaves it out)")
    problems = real_values(path.read_text(encoding="utf-8"))
    assert not problems, f"{name} has real values for: " + ", ".join(f"{var} (line {n})" for n, var in problems) + (
        ". Move them to .env and leave the template empty or with a placeholder."
    )


def test_the_check_catches_a_real_value_and_allows_placeholders():
    sample = "\n".join([
        "ADMIN_TOKEN=change-me",
        "TELEGRAM_BOT_TOKEN=your-telegram-bot-token",
        "ORS_API_KEY=",
        "MAP_SATELLITE_KEY=<your key>",
        "SMTP_HOST=smtp.example.com",
        "OTHER_API_KEY=eyJvcmciOiJmYWtlLWZvci10ZXN0cyJ9",
        "# OLD_TOKEN=123:fake-token-for-tests",
    ])
    assert real_values(sample) == [(6, "OTHER_API_KEY"), (7, "OLD_TOKEN")]
