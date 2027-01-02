"""The explainable 0 to 100 long-term exposure score (pure functions).

It ranks how exposed a property looks from its zone, ground, soil, history and paving. It is
NOT a probability: weights are expert judgement (weights.json) and have not been validated
against losses. Live conditions and forecasts never change it; they are reported separately.
"""

import json
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

HISTORY_YEARS = 20
MANY_EVENTS = 8


@lru_cache
def config() -> dict[str, Any]:
    return json.loads((Path(__file__).parent / "weights.json").read_text(encoding="utf-8"))


def clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def zone_hazard(zone: str | None, subtype: str | None) -> float | None:
    """0 to 1 for a FEMA zone, or None where FEMA has not determined the hazard."""
    z, s = (zone or "").upper().strip(), (subtype or "").upper()
    if z.startswith("V") or (z.startswith("A") and z != "AREA NOT INCLUDED" and "FLOODWAY" in s):
        return 1.0
    if z == "A99":
        return 0.6
    if z == "AREA NOT INCLUDED":
        return None
    if z.startswith("A"):
        return 0.85
    if z in ("X", "B", "C"):
        if z == "C" or (z == "X" and ("MINIMAL" in s or not s)):
            return 0.1
        return 0.45  # 0.2% zone, behind a levee, or future conditions
    return None  # D, open water, not included


ZONE_WORDS = {
    1.0: "High risk zone with moving water or waves", 0.85: "High risk zone", 0.6: "High risk zone, levee under construction",
    0.45: "Moderate risk zone", 0.1: "Minimal risk zone",
}


def zone_meaning(zone: str | None, subtype: str | None) -> str:
    hazard = zone_hazard(zone, subtype)
    return "FEMA has not determined the flood hazard here" if hazard is None else ZONE_WORDS[hazard]


SOIL = {"A": 0.1, "B": 0.35, "C": 0.65, "D": 1.0, "A/D": 0.8, "B/D": 0.85, "C/D": 0.95}


def low_ground(above_ft: float | None) -> float | None:
    """1 when 10 ft or more below the ground around it, 0 when 10 ft or more above."""
    return None if above_ft is None else clamp(0.5 - above_ft / 20)


def recent_events(events: list[dict[str, Any]], today: date) -> int:
    return sum(e["date"] >= f"{today.year - HISTORY_YEARS}{today.isoformat()[4:]}" for e in events)


def zone_limit(value: int, hazard: float, c: dict[str, Any]) -> tuple[int, str | None]:
    """Keep the score in line with FEMA's zone; returns (value, why it was changed).

    Good soil or high ground cannot talk a high risk zone down, and bad ones cannot lift a
    minimal risk zone into the bands that high risk zones use.
    """
    floor, ceiling = c["high_risk_zone_floor"], c["minimal_risk_zone_ceiling"]
    if hazard >= 0.6 and value < floor:
        return floor, f"The factors add up to {value}. It is raised to {floor}, because FEMA maps this as a high risk flood zone."
    if hazard <= 0.1 and value > ceiling:
        return ceiling, f"The factors add up to {value}. It is held at {ceiling}, because FEMA maps this as a minimal risk flood zone. Heavy rain can still flood it."
    return value, None


def factors(layers: dict[str, Any], today: date) -> dict[str, dict[str, Any]]:
    """Each factor's hazard (0 to 1, or None when unknown) and what it rests on."""
    zone, ground, soil = layers.get("fema_zone"), layers.get("elevation"), layers.get("soil")
    paved, history = layers.get("paved"), layers.get("disasters")
    above = ground["above_surroundings_ft"] if ground else None
    n = recent_events(history["events"], today) if history else None
    zname = zone.get("zone") if zone else None
    return {
        "fema_zone": {
            "label": "FEMA flood zone", "hazard": zone_hazard(zname, zone.get("subtype")) if zname else None,
            "because": f"Zone {zname}: {zone_meaning(zname, zone.get('subtype')).lower()}" if zname else "Zone not known",
        },
        "low_ground": {
            "label": "Height next to its surroundings", "hazard": low_ground(above),
            "because": "Not known" if above is None else
            f"{abs(above):g} ft {'higher' if above >= 0 else 'lower'} than the ground 1,000 ft around it",
        },
        "soil": {
            "label": "How well the soil drains", "hazard": SOIL.get(soil["group"]) if soil and soil["group"] else None,
            "because": f"Soil group {soil['group']} (A drains fastest, D slowest)" if soil and soil["group"] else "Not known",
        },
        "history": {
            "label": "Past flood disasters in the county", "hazard": None if n is None else clamp(n / MANY_EVENTS),
            "because": "Not known" if n is None else f"{n} federal disaster{'' if n == 1 else 's'} with flooding in {HISTORY_YEARS} years",
        },
        "paved": {
            "label": "Paved ground", "hazard": clamp(paved["percent"] / 100) if paved else None,
            "because": f"{paved['percent']}% of the ground here is hard surface" if paved else "Not known",
        },
    }


def score(layers: dict[str, Any], today: date) -> dict[str, Any]:
    c = config()
    found = factors(layers, today)
    total = sum(c["weights"].values())
    known = {k: f for k, f in found.items() if f["hazard"] is not None}
    used = sum(c["weights"][k] for k in known)
    coverage = used / total
    rows = [
        {
            "key": k, "label": f["label"], "because": f["because"], "weight": c["weights"][k],
            "points": round(100 * f["hazard"] * c["weights"][k] / used, 1) if k in known else None,
        }
        for k, f in found.items()
    ]
    out: dict[str, Any] = {
        "value": None, "band": None, "coverage": round(coverage, 2), "confidence": None, "why_not": None, "adjusted": None,
        "factors": rows, "weights_version": c["version"], "weights_status": c["status"],
    }
    if any(k not in known for k in c["required"]):
        out["why_not"] = "No score: the FEMA flood zone here is not known, and a score without it would mislead."
        return out
    if coverage < c["minimum_coverage"]:
        out["why_not"] = "No score: too few of the data sources answered. Try again later."
        return out
    value = round(sum(100 * f["hazard"] * c["weights"][k] / used for k, f in known.items()))
    value, out["adjusted"] = zone_limit(value, found["fema_zone"]["hazard"], c)
    official = (layers.get("fema_zone") or {}).get("official")
    out["value"] = value
    out["band"] = [name for start, name in c["bands"] if value >= start][-1]
    out["confidence"] = "High" if coverage >= 0.9 and official else "Medium" if coverage >= 0.7 else "Low"
    return out


def _word(x: float) -> str:
    return "Higher" if x >= 0.6 else "Medium" if x >= 0.35 else "Lower"


def _blend(parts: list[tuple[float, float | None]], minimum: float) -> str | None:
    known = [(w, v) for w, v in parts if v is not None]
    weight = sum(w for w, _ in known)
    return _word(sum(w * v for w, v in known) / weight) if weight >= minimum else None


def estimates(layers: dict[str, Any], today: date) -> list[dict[str, Any]]:
    """Rough screens built from the layers. Words only, because the inputs do not support a number."""
    f = {k: v["hazard"] for k, v in factors(layers, today).items()}
    soil = layers.get("soil")
    depth = soil["water_table_ft"] if soil else None
    wet = None if depth is None else clamp(1 - depth / 6.5)
    return [
        {
            "key": "flash", "label": "Flash flooding from heavy rain",
            "level": _blend([(0.4, f["paved"]), (0.35, f["soil"]), (0.25, f["low_ground"])], 0.6),
            "basis": "Paved ground, soil drainage and height next to the surroundings",
        },
        {
            "key": "basement", "label": "Water getting into a basement",
            # Without the water table there is nothing specific to say about basements.
            "level": None if wet is None else _blend([(0.5, wet), (0.2, f["soil"]), (0.3, f["low_ground"])], 0.7),
            "basis": "Depth to the water table, soil drainage and height next to the surroundings",
        },
        {
            "key": "sewer", "label": "Sewer backing up", "level": None,
            "basis": "There is no national sewer dataset. This needs the city's own records.",
        },
    ]


def depth_estimate(layers: dict[str, Any]) -> dict[str, Any] | None:
    """Water depth above the ground in FEMA's 1% flood, only where FEMA gives what is needed."""
    zone, ground = layers.get("fema_zone"), layers.get("elevation")
    if not zone or not zone.get("special_flood_hazard_area"):
        return None
    if zone.get("depth_ft"):
        return {"feet": zone["depth_ft"], "how": "FEMA's mapped depth for this zone"}
    bfe, datum = zone.get("base_flood_elevation_ft"), (zone.get("datum") or "").upper()
    same_datum = "NAVD88" in datum.replace(" ", "") or "1988" in datum
    if bfe is None or not ground or not same_datum:
        return None
    return {
        "feet": round(max(0.0, bfe - ground["ground_ft"]), 1),
        "how": f"FEMA's flood height of {bfe:g} ft minus the ground at {ground['ground_ft']:g} ft",
    }
