"""The fixed 'What to prepare' checklist (app/alerts/prepare.json)."""

import json
from functools import cache
from pathlib import Path
from typing import Any

from app.risk.levels import LEVEL_ORDER

PATH = Path(__file__).with_name("prepare.json")


@cache
def load() -> dict[str, Any]:
    data = json.loads(PATH.read_text(encoding="utf-8"))
    missing = [lvl for lvl in LEVEL_ORDER if not data["levels"].get(lvl)]
    if missing:
        raise ValueError(f"prepare.json has no checklist for {missing}")
    return data


def checklist(level: str) -> list[str]:
    return list(load()["levels"][level])


def review_status() -> dict[str, Any]:
    data = load()
    return {"reviewed_by": data.get("reviewed_by"), "reviewed_on": data.get("reviewed_on")}
