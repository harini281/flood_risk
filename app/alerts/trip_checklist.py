"""The draft trip checklist (app/alerts/trip_checklist.json), built from the trip's
travel mode, who is going and its worst level. Never part of a Telegram message."""

import json
from functools import cache
from pathlib import Path
from typing import Any

from app.risk.levels import LEVEL_ORDER

PATH = Path(__file__).with_name("trip_checklist.json")
TRAVEL_MODES = ("car", "bus_train", "walking", "bike")
TRAVELERS = ("adults", "children", "older", "pets")


@cache
def load() -> dict[str, Any]:
    data = json.loads(PATH.read_text(encoding="utf-8"))
    missing = [lvl for lvl in LEVEL_ORDER if not data["general"].get(lvl)]
    missing += [m for m in TRAVEL_MODES if m not in data["modes"]]
    missing += [t for t in TRAVELERS if t not in data["travelers"]]
    if missing:
        raise ValueError(f"trip_checklist.json is missing {missing}")
    return data


def build(level: str | None, mode: str | None, travelers: list[str] | None) -> dict[str, Any]:
    """The checklist sections for this trip, with its review status."""
    data = load()
    sections = [{"title": "For everyone", "items": list(data["general"][level or "Low"])}]
    if mode in data["modes"]:
        sections.append({"title": "For how you travel", "items": list(data["modes"][mode])})
    for who in travelers or []:
        items = data["travelers"].get(who) or []
        if items:
            sections.append({"title": f"For {who.replace('older', 'older people')}", "items": list(items)})
    return {
        "reviewed": bool(data.get("reviewed")),
        "label": None if data.get("reviewed") else data["label"],
        "level": level or "Low",
        "sections": sections,
    }
