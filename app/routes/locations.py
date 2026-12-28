from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import showcase
from app.auth import require_admin
from app.data_sources.openmeteo import OpenMeteoError
from app.db import get_session
from app.db_models import Location, geog_point
from app.services.river_candidates import find_river_candidates, match_candidate, small_stream_hint

router = APIRouter(prefix="/locations", tags=["locations"])


class LocationCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    lat: float = Field(..., ge=-90, le=90)
    lon: float = Field(..., ge=-180, le=180)
    river_lat: float | None = Field(None, ge=-90, le=90)
    river_lon: float | None = Field(None, ge=-180, le=180)

    @model_validator(mode="after")
    def river_point_complete(self) -> "LocationCreate":
        if (self.river_lat is None) != (self.river_lon is None):
            raise ValueError("Give both river_lat and river_lon, or neither")
        return self


class LocationAdd(LocationCreate):
    # On the public map, as when an administrator adds it. Otherwise it is watched quietly.
    on_map: bool = False


class RiverUpdate(BaseModel):
    river_lat: float = Field(..., ge=-90, le=90)
    river_lon: float = Field(..., ge=-180, le=180)


def _location_out(loc: Location) -> dict[str, Any]:
    return {
        "id": loc.id,
        "name": loc.name,
        "requested": {"latitude": loc.requested_lat, "longitude": loc.requested_lon},
        "river_point": {"latitude": loc.river_lat, "longitude": loc.river_lon},
        "river_confirmed": loc.river_confirmed,
        "created_at": loc.created_at.isoformat(),
    }


async def _candidates_for(lat: float, lon: float) -> dict[str, Any]:
    try:
        result = await find_river_candidates(lat, lon)
    except OpenMeteoError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    if not result["candidates"]:
        raise HTTPException(status_code=404, detail="No river data found near this point")
    return result


def _pick_river(
    result: dict[str, Any], river_lat: float | None, river_lon: float | None
) -> dict[str, Any]:
    """The chosen candidate: the user's choice if given, otherwise the nearest cell."""
    if river_lat is not None and river_lon is not None:
        chosen = match_candidate(result["candidates"], river_lat, river_lon)
        problem = f"River point ({river_lat}, {river_lon}) is not one of this location's candidates"
    else:
        chosen = next((c for c in result["candidates"] if c["is_nearest"]), None)
        problem = "The nearest grid cell has no river data; choose one of the candidates"
    if chosen is None:
        raise HTTPException(
            status_code=422,
            detail={"message": problem, "candidates": result["candidates"]},
        )
    return chosen


async def _get_location(session: AsyncSession, location_id: int) -> Location:
    loc = await session.get(Location, location_id)
    if loc is None:
        raise HTTPException(status_code=404, detail=f"Location {location_id} not found")
    return loc


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_admin)])
async def create_location(
    body: LocationAdd, session: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    """Add a place to the shared map (admins only). Without a river point, the nearest cell is used;
    the response lists the candidates so the user can choose another.

    river_confirmed is true if the user chose the river, or if the nearest cell was
    used and no much larger river is close by. Otherwise it is false."""
    result = await _candidates_for(body.lat, body.lon)
    chosen = _pick_river(result, body.river_lat, body.river_lon)
    user_chose = body.river_lat is not None

    loc = Location(
        name=body.name.strip(),
        requested_lat=body.lat,
        requested_lon=body.lon,
        requested_point=geog_point(body.lat, body.lon),
        river_lat=chosen["river_lat"],
        river_lon=chosen["river_lon"],
        river_point=geog_point(chosen["river_lat"], chosen["river_lon"]),
        river_confirmed=user_chose or result["warning"] is None,
        kind="showcase" if body.on_map else "pilot",
    )
    session.add(loc)
    await session.commit()
    await session.refresh(loc)
    return {
        **_location_out(loc),
        "candidates": result["candidates"],
        "warning": result["warning"],
        "small_stream": small_stream_hint(result["candidates"], loc.river_lat, loc.river_lon),
    }


@router.get("", dependencies=[Depends(require_admin)])
async def list_locations(session: AsyncSession = Depends(get_session)) -> list[dict[str, Any]]:
    rows = (await session.execute(select(Location).order_by(Location.id))).scalars().all()
    return [_location_out(loc) for loc in rows]


@router.get("/{location_id}", dependencies=[Depends(require_admin)])
async def get_location(location_id: int, session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    return _location_out(await _get_location(session, location_id))


@router.patch("/{location_id}/river", dependencies=[Depends(require_admin)])
async def change_river(
    location_id: int, body: RiverUpdate, session: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    """Change the chosen river point; it must be one of the location's candidates. Confirms the river."""
    loc = await _get_location(session, location_id)
    result = await _candidates_for(loc.requested_lat, loc.requested_lon)
    chosen = _pick_river(result, body.river_lat, body.river_lon)

    loc.river_lat = chosen["river_lat"]
    loc.river_lon = chosen["river_lon"]
    loc.river_point = geog_point(chosen["river_lat"], chosen["river_lon"])
    loc.river_confirmed = True
    await session.commit()
    await session.refresh(loc)
    return {
        **_location_out(loc),
        "candidates": result["candidates"],
        "warning": result["warning"],
        "small_stream": small_stream_hint(result["candidates"], loc.river_lat, loc.river_lon),
    }


@router.delete(
    "/{location_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_admin)],
)
async def delete_location(location_id: int, session: AsyncSession = Depends(get_session)) -> None:
    """Delete a location and, through the foreign key, all its subscribers."""
    loc = await _get_location(session, location_id)
    if loc.kind == "showcase" and loc.river_name:
        await showcase.keep_off_map(session, loc.river_name)
    await session.delete(loc)
    await session.commit()
