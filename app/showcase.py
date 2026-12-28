"""Well known rivers shown on the public map as "showcase" places.

Run inside the API container:

    python -m app.showcase            # place every river and save the ones that pass
    python -m app.showcase --dry-run  # only report, save nothing

For each river the script takes the 9 river cells around a point on the main channel
(the usual river-candidates logic), picks the one carrying the most water and saves it
only if its recent mean flow is plausibly large for that river (MIN_FLOW). Rivers that
fail are listed, never guessed. Saved places are confirmed, so the scheduled alert check
keeps them fresh like any other place; showcase places have no subscribers.

The points and minimum flows are deliberately rough: a point near a well known town on
the river, and a minimum far below the river's usual flow, so a pass means "this is the
big river", not "the model is right".
"""

import argparse
import asyncio
import logging
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.data_sources.openmeteo import OpenMeteoError
from app.db import SessionLocal
from app.db_models import BotState, Location, geog_point
from app.services.river_candidates import find_river_candidates
from app.services.thresholds_service import NoUsableHistoryError, get_or_compute_thresholds

logger = logging.getLogger(__name__)

# Seconds between rivers, to stay well inside Open-Meteo's free limits. Each river
# downloads its full discharge history once, which counts as many API calls.
SPACING_SECONDS = 20.0


@dataclass(frozen=True)
class ShowcaseRiver:
    river: str
    place: str
    continent: str
    lat: float
    lon: float
    min_flow_m3s: float  # the 30 day mean must reach this to count as the main channel


SHOWCASE_RIVERS: tuple[ShowcaseRiver, ...] = (
    ShowcaseRiver("Mekong", "Kratie, Cambodia", "Asia", 12.49, 106.02, 2000),
    ShowcaseRiver("Ganges", "Patna, India", "Asia", 25.61, 85.14, 500),
    ShowcaseRiver("Brahmaputra", "Guwahati, India", "Asia", 26.19, 91.75, 2000),
    ShowcaseRiver("Indus", "Sukkur, Pakistan", "Asia", 27.70, 68.87, 100),
    ShowcaseRiver("Yangtze", "Wuhan, China", "Asia", 30.59, 114.30, 5000),
    ShowcaseRiver("Kelani Ganga", "Kaduwela, Sri Lanka", "Asia", 6.935, 79.985, 30),
    ShowcaseRiver("Kalu Ganga", "Kalutara, Sri Lanka", "Asia", 6.58, 79.96, 30),
    ShowcaseRiver("Niger", "Niamey, Niger", "Africa", 13.51, 2.11, 200),
    ShowcaseRiver("Nile", "Dongola, Sudan", "Africa", 19.17, 30.48, 300),
    ShowcaseRiver("Zambezi", "Tete, Mozambique", "Africa", -16.16, 33.59, 1000),
    ShowcaseRiver("Congo", "Kinshasa, DR Congo", "Africa", -4.30, 15.31, 10000),
    ShowcaseRiver("Amazon", "Obidos, Brazil", "South America", -1.92, -55.51, 50000),
    ShowcaseRiver("Parana", "Rosario, Argentina", "South America", -32.95, -60.63, 5000),
    ShowcaseRiver("Orinoco", "Ciudad Bolivar, Venezuela", "South America", 8.14, -63.55, 3000),
    ShowcaseRiver("Mississippi", "Memphis, USA", "North America", 35.15, -90.07, 5000),
    ShowcaseRiver("Columbia", "The Dalles, USA", "North America", 45.61, -121.18, 1000),
    # US rivers with a USGS gauge whose GloFAS cell we checked in Layer 2 (docs/layer2_results.md):
    # correlation 0.76 or more and a 2 year level within about 30% of the gauge's. The points are
    # the gauges, and the minimum flow is about 2% of the GloFAS 2 year level.
    ShowcaseRiver("Potomac", "Washington DC, USA", "North America", 38.950, -77.128, 45),
    ShowcaseRiver("Delaware", "Trenton, USA", "North America", 40.222, -74.778, 45),
    ShowcaseRiver("Susquehanna", "Wilkes-Barre, USA", "North America", 41.251, -75.881, 60),
    ShowcaseRiver("Merrimack", "Lowell, USA", "North America", 42.646, -71.298, 20),
    ShowcaseRiver("Pee Dee", "Peedee, USA", "North America", 34.204, -79.548, 15),
    ShowcaseRiver("Tombigbee", "Demopolis, USA", "North America", 32.520, -87.878, 90),
    ShowcaseRiver("Salmon", "White Bird, USA", "North America", 45.750, -116.324, 35),
    ShowcaseRiver("Allegheny", "Salamanca, USA", "North America", 42.157, -78.716, 9),
    ShowcaseRiver("Mohawk", "Cohoes, USA", "North America", 42.785, -73.708, 23),
    ShowcaseRiver("Oostanaula", "Rome, USA", "North America", 34.299, -85.138, 8),
    ShowcaseRiver("Red River of the North", "Fargo, USA", "North America", 46.861, -96.784, 7),
    ShowcaseRiver("Rio Grande", "Embudo, USA", "North America", 36.206, -105.964, 1),
    ShowcaseRiver("Gallatin", "Logan, USA", "North America", 45.885, -111.438, 2),
    ShowcaseRiver("Willamette", "Salem, USA", "North America", 44.944, -123.043, 55),
    ShowcaseRiver("Danube", "Budapest, Hungary", "Europe", 47.50, 19.05, 1000),
    ShowcaseRiver("Rhine", "Dusseldorf, Germany", "Europe", 51.23, 6.77, 1000),
    ShowcaseRiver("Thames", "Teddington, UK", "Europe", 51.43, -0.33, 20),
    ShowcaseRiver("Volga", "Volgograd, Russia", "Europe", 48.71, 44.51, 2000),
    ShowcaseRiver("Murray", "Mildura, Australia", "Oceania", -34.18, 142.16, 20),
    ShowcaseRiver("Waikato", "Hamilton, New Zealand", "Oceania", -37.79, 175.28, 100),
)


def is_us(river: ShowcaseRiver) -> bool:
    return river.place.endswith(", USA")


def region_rivers() -> list[ShowcaseRiver]:
    """The rivers for MAP_REGION: the US ones, or all of them."""
    return [r for r in SHOWCASE_RIVERS if is_us(r) or not settings.us_only]


def choose_main_channel(candidates: list[dict[str, Any]], min_flow_m3s: float) -> tuple[dict[str, Any] | None, str]:
    """The candidate carrying the most water, if it is plausibly the main river.

    Returns (cell, "") on success or (None, reason). Pure function.
    """
    usable = [c for c in candidates if c.get("mean_discharge_m3s") is not None]
    if not usable:
        return None, "no river data in the 9 nearby cells"
    best = max(usable, key=lambda c: (c["mean_discharge_m3s"], -c["distance_km"]))
    if best["mean_discharge_m3s"] < min_flow_m3s:
        return None, (
            f"largest nearby flow is {best['mean_discharge_m3s']:g} m³/s, "
            f"below the {min_flow_m3s:g} m³/s expected for this river"
        )
    return best, ""


async def _existing(session: AsyncSession, river: ShowcaseRiver) -> Location | None:
    stmt = select(Location).where(Location.kind == "showcase", Location.river_name == river.river)
    return (await session.execute(stmt)).scalars().first()


async def place_river(session: AsyncSession, river: ShowcaseRiver, dry_run: bool) -> dict[str, Any]:
    """Place one river. Returns a report row; never raises for provider problems."""
    row: dict[str, Any] = {"river": river.river, "place": river.place, "continent": river.continent}
    try:
        result = await find_river_candidates(river.lat, river.lon)
    except OpenMeteoError as exc:
        return {**row, "status": "not placed", "reason": f"river data unavailable ({exc})"}
    chosen, reason = choose_main_channel(result["candidates"], river.min_flow_m3s)
    if chosen is None:
        return {**row, "status": "not placed", "reason": reason}
    row.update(
        river_lat=chosen["river_lat"],
        river_lon=chosen["river_lon"],
        mean_flow_m3s=chosen["mean_discharge_m3s"],
        distance_km=chosen["distance_km"],
    )
    if dry_run:
        return {**row, "status": "would place"}
    try:
        await get_or_compute_thresholds(session, chosen["river_lat"], chosen["river_lon"])
    except (OpenMeteoError, NoUsableHistoryError) as exc:
        return {**row, "status": "not placed", "reason": f"no flood levels ({exc})"}

    loc = await _existing(session, river)
    if loc is None:
        loc = Location(kind="showcase", river_name=river.river)
        session.add(loc)
    loc.name = f"{river.river} at {river.place.split(',')[0]}"
    loc.continent = river.continent
    loc.requested_lat, loc.requested_lon = river.lat, river.lon
    loc.requested_point = geog_point(river.lat, river.lon)
    loc.river_lat, loc.river_lon = chosen["river_lat"], chosen["river_lon"]
    loc.river_point = geog_point(chosen["river_lat"], chosen["river_lon"])
    loc.river_confirmed = True
    await session.commit()
    return {**row, "status": "placed", "location_id": loc.id}


async def place_all(
    dry_run: bool = False, spacing: float = SPACING_SECONDS, only: set[str] | None = None
) -> list[dict[str, Any]]:
    rows = []
    rivers = [r for r in SHOWCASE_RIVERS if r.river in only] if only else region_rivers()
    async with SessionLocal() as session:
        for i, river in enumerate(rivers):
            if i and spacing > 0:
                await asyncio.sleep(spacing)
            row = await place_river(session, river, dry_run)
            logger.info("%s: %s", river.river, row["status"])
            rows.append(row)
    return rows


def _removed_key(river_name: str) -> str:
    return f"removed:{river_name}"[:50]


async def keep_off_map(session: AsyncSession, river_name: str) -> None:
    """Remember that an administrator removed this river, so place_missing does not put it back."""
    await session.merge(BotState(name=_removed_key(river_name), value=1))


async def place_missing(session: AsyncSession, spacing: float = SPACING_SECONDS) -> int:
    """Place the region's rivers that are not on the map yet; returns how many were placed.

    Rivers an administrator removed stay off.

    A river that fails its check is tried again before the next scheduled check.
    """
    removed = set((await session.scalars(select(BotState.name).where(BotState.name.startswith("removed:")))).all())
    missing = [
        r for r in region_rivers() if _removed_key(r.river) not in removed and await _existing(session, r) is None
    ]
    placed = 0
    for i, river in enumerate(missing):
        if i and spacing > 0:
            await asyncio.sleep(spacing)
        row = await place_river(session, river, dry_run=False)
        logger.info("%s: %s", river.river, row["status"])
        placed += row["status"] == "placed"
    return placed


def _print(rows: list[dict[str, Any]]) -> None:
    for r in rows:
        if r["status"] in ("placed", "would place"):
            print(
                f"{r['status']:12} {r['river']:12} {r['continent']:14} cell {r['river_lat']:.3f}, {r['river_lon']:.3f}"
                f"  {r['mean_flow_m3s']:>10.1f} m³/s  {r['distance_km']:.2f} km"
            )
        else:
            print(f"{r['status']:12} {r['river']:12} {r['continent']:14} {r['reason']}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--spacing", type=float, default=SPACING_SECONDS)
    parser.add_argument("--only", nargs="*", help="river names to place, for example Rhine Mississippi")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING)
    _print(asyncio.run(place_all(args.dry_run, args.spacing, set(args.only or []))))


if __name__ == "__main__":
    main()
