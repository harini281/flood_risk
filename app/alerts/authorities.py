"""Which official warning service to name for a place.

A country code (from place search) decides when there is one. Otherwise the position does:
a box for Sri Lanka, and the real outline for the US. Close to the US land border the
position alone is not proof, so no country is named and the general line is used.
"""

import json
import math
from functools import lru_cache
from pathlib import Path

SRI_LANKA = "LK"
UNITED_STATES = "US"
# The National Weather Service also covers these territories.
US_CODES = frozenset({"US", "PR", "VI", "GU", "AS", "MP"})

OUTLINE_FILE = Path(__file__).with_name("us_outline.json")
KM_PER_DEG = 111.2
BORDER_MARGIN_KM = 5.0  # inside the outline, but this close to Canada or Mexico: not sure
COAST_MARGIN_KM = 10.0  # just outside the outline: a simplified coast, harbours, small islands
COAST_BORDER_KM = 40.0  # the coast margin is not used this close to a land border

DMC_LINE = "In Sri Lanka, follow the Disaster Management Centre (DMC)."
NWS_LINE = (
    "In the US, follow the National Weather Service (weather.gov) and your local emergency officials. "
    "The levels here are not National Weather Service watches or warnings."
)
_LINES = {SRI_LANKA: DMC_LINE, UNITED_STATES: NWS_LINE}


@lru_cache(maxsize=1)
def _outline() -> dict:
    data = json.loads(OUTLINE_FILE.read_text(encoding="utf-8"))
    rings = []
    for ring in data["rings"]:
        lons, lats = [p[0] for p in ring], [p[1] for p in ring]
        rings.append(((min(lons), min(lats), max(lons), max(lats)), ring))
    return {"rings": rings, "borders": data["borders"]}


def _inside(ring: list, lat: float, lon: float) -> bool:
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:], strict=False):
        if (y1 > lat) != (y2 > lat) and lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def _within_km(line: list, lat: float, lon: float, km: float) -> bool:
    """True if the point is within km of any segment (flat approximation, fine at this scale)."""
    kx = KM_PER_DEG * math.cos(math.radians(lat))
    pts = [((x - lon) * kx, (y - lat) * KM_PER_DEG) for x, y in line]
    for (x1, y1), (x2, y2) in zip(pts, pts[1:], strict=False):
        dx, dy = x2 - x1, y2 - y1
        length2 = dx * dx + dy * dy
        t = 0.0 if length2 == 0 else max(0.0, min(1.0, -(x1 * dx + y1 * dy) / length2))
        if math.hypot(x1 + t * dx, y1 + t * dy) <= km:
            return True
    return False


@lru_cache(maxsize=4096)
def _in_us(lat: float, lon: float) -> bool:
    shape = _outline()
    pad = 0.5  # degrees; wider than COAST_MARGIN_KM up to 78 N
    near = [ring for (w, s, e, n), ring in shape["rings"] if w - pad <= lon <= e + pad and s - pad <= lat <= n + pad]
    if not near:
        return False
    inside = any(_inside(ring, lat, lon) for ring in near)
    margin = BORDER_MARGIN_KM if inside else COAST_BORDER_KM
    if any(_within_km(line, lat, lon, margin) for line in shape["borders"]):
        return False
    return inside or any(_within_km(ring, lat, lon, COAST_MARGIN_KM) for ring in near)


def country_hint_for(lat: float, lon: float, country_code: str | None = None) -> str | None:
    """LK, US or None (use the general line). Only used to name the right official service."""
    if country_code:
        code = country_code.upper()
        return UNITED_STATES if code in US_CODES else SRI_LANKA if code == SRI_LANKA else None
    if 5.8 <= lat <= 9.9 and 79.5 <= lon <= 82.0:
        return SRI_LANKA
    return UNITED_STATES if _in_us(round(lat, 4), round(lon, 4)) else None


def official_line(hints: list[str | None]) -> str:
    """The safety line for these places: in the US alone, the National Weather Service."""
    if hints and set(hints) == {UNITED_STATES}:
        return "Follow official warnings from the National Weather Service (weather.gov) and your local emergency officials."
    return "Follow official warnings from your national disaster authority."


def authority_line(hints: list[str | None]) -> str | None:
    """The extra line naming the official service of each country in the list."""
    return " ".join(line for code, line in _LINES.items() if code in hints) or None
