"""Get a river point's saved flood levels, or calculate and save them."""

from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.data_sources.openmeteo import fetch_discharge_history, locate_river_point
from app.db_models import FloodThreshold
from app.risk.thresholds import InsufficientDataError, annual_maxima, gumbel_return_levels

CACHE_MAX_AGE = timedelta(days=30)


class NoUsableHistoryError(Exception):
    """The river point has no discharge history good enough to fit flood levels."""

    def __init__(self, river_lat: float, river_lon: float, reason: str):
        self.river_lat = river_lat
        self.river_lon = river_lon
        super().__init__(
            f"No usable discharge history for river point ({river_lat}, {river_lon}): {reason}"
        )


async def _get_saved(session: AsyncSession, river_lat: float, river_lon: float) -> FloodThreshold | None:
    stmt = select(FloodThreshold).where(
        FloodThreshold.river_lat == river_lat,
        FloodThreshold.river_lon == river_lon,
    )
    return (await session.execute(stmt)).scalar_one_or_none()


async def get_or_compute_thresholds(
    session: AsyncSession, lat: float, lon: float
) -> tuple[FloodThreshold, bool]:
    """Return (thresholds row, cached) for the river grid cell nearest to a point.

    Raises OpenMeteoError if the provider fails and NoUsableHistoryError if the
    cell has too little history.
    """
    # Find the grid cell with a cheap call first, so a cache hit skips the
    # 26-year history download.
    async with httpx.AsyncClient(timeout=settings.http_timeout_seconds) as client:
        point = await locate_river_point(client, lat, lon)

    saved = await _get_saved(session, point["latitude"], point["longitude"])
    if saved and datetime.now(UTC) - saved.computed_at < CACHE_MAX_AGE:
        return saved, True

    history = await fetch_discharge_history(lat, lon)
    river = history["river_point"]
    try:
        fit = gumbel_return_levels(annual_maxima(history["dates"], history["values"]).values())
    except InsufficientDataError as exc:
        raise NoUsableHistoryError(river["latitude"], river["longitude"], str(exc)) from exc

    values = {
        "river_lat": river["latitude"],
        "river_lon": river["longitude"],
        "level_2y": fit.levels[2],
        "level_5y": fit.levels[5],
        "level_20y": fit.levels[20],
        "gumbel_loc": fit.loc,
        "gumbel_scale": fit.scale,
        "years_used": fit.years_used,
        "computed_at": datetime.now(UTC),
    }
    stmt = insert(FloodThreshold).values(**values)
    stmt = stmt.on_conflict_do_update(
        constraint="uq_flood_thresholds_point",
        set_={k: stmt.excluded[k] for k in values if k not in ("river_lat", "river_lon")},
    ).returning(FloodThreshold)
    row = (await session.execute(stmt)).scalar_one()
    await session.commit()
    return row, False
