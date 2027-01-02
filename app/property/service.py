"""Puts one property's layers together: cached, fetched side by side, each allowed to fail alone."""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db_models import ApiCache, utcnow
from app.property import score, sources

log = logging.getLogger(__name__)
LAYER_SECONDS = 40

# kind: official (a government map or record), observed (measured now) or estimated (modelled).
LAYERS: dict[str, dict[str, Any]] = {
    "county": {"label": "County", "kind": "official", "source": "US Census Bureau", "url": "https://geocoding.geo.census.gov", "age": timedelta(days=90)},
    "fema_zone": {"label": "Flood zone", "kind": "official", "source": "FEMA National Flood Hazard Layer", "url": "https://msc.fema.gov", "age": timedelta(days=7)},
    "elevation": {"label": "Ground height", "kind": "observed", "source": "USGS 3D Elevation Program", "url": "https://apps.nationalmap.gov/epqs/", "age": timedelta(days=365)},
    "soil": {"label": "Soil", "kind": "official", "source": "USDA NRCS soil survey (SSURGO)", "url": "https://websoilsurvey.nrcs.usda.gov", "age": timedelta(days=90)},
    "watershed": {"label": "Watershed", "kind": "official", "source": "USGS Watershed Boundary Dataset", "url": "https://www.usgs.gov/national-hydrography", "age": timedelta(days=365)},
    "paved": {"label": "Paved ground", "kind": "estimated", "source": "National Land Cover Database 2021", "url": "https://www.mrlc.gov", "age": timedelta(days=365)},
    "alerts": {"label": "Active flood alerts", "kind": "official", "source": "National Weather Service", "url": "https://www.weather.gov", "age": timedelta(minutes=2)},
    "gauges": {"label": "River gauges", "kind": "observed", "source": "NOAA National Water Prediction Service", "url": "https://water.noaa.gov", "age": timedelta(minutes=10)},
    "disasters": {"label": "Past flood disasters", "kind": "official", "source": "OpenFEMA disaster declarations", "url": "https://www.fema.gov/openfema", "age": timedelta(days=1)},
}

Fetch = Callable[[], Awaitable[Any]]


async def _collect(db: AsyncSession, wanted: dict[str, tuple[str, timedelta, Fetch]]) -> dict[str, dict[str, Any]]:
    """name -> {value, at, failed}. One database session cannot be shared by parallel tasks,
    so the cache is read first, then only the outside calls run side by side."""
    keys = [k for k, _, _ in wanted.values()]
    rows = {r.key: r for r in (await db.scalars(select(ApiCache).where(ApiCache.key.in_(keys)))).all()}
    now = utcnow()
    out: dict[str, dict[str, Any]] = {}
    missing: dict[str, Fetch] = {}
    for name, (key, age, fetch) in wanted.items():
        row = rows.get(key)
        if row is not None and now - row.fetched_at < age:
            out[name] = {"value": row.value["value"], "at": row.fetched_at, "failed": False}
        else:
            missing[name] = fetch
    await db.commit()  # hold no connection open while the outside services answer
    answers = await asyncio.gather(
        *(asyncio.wait_for(f(), LAYER_SECONDS) for f in missing.values()), return_exceptions=True
    )
    for name, answer in zip(missing, answers):
        key = wanted[name][0]
        if isinstance(answer, asyncio.CancelledError):
            raise answer
        if isinstance(answer, BaseException):
            # The key holds a position, so only the layer is logged.
            log.warning("Property layer %s failed: %s", name, type(answer).__name__)
            out[name] = {"value": None, "at": None, "failed": True}
            continue
        value = {"value": answer}
        await db.execute(
            insert(ApiCache).values(key=key, value=value, fetched_at=now)
            .on_conflict_do_update(index_elements=[ApiCache.key], set_={"value": value, "fetched_at": now})
        )
        out[name] = {"value": answer, "at": now, "failed": False}
    await db.commit()
    return out


def _describe(name: str, got: dict[str, Any]) -> dict[str, Any]:
    info = LAYERS[name]
    value, source, note = got["value"], info["source"], None
    status = "unavailable" if got["failed"] else "none" if value is None else "ok"
    if name == "fema_zone" and value and not value["official"]:
        source = "Esri copy of the FEMA flood map (October 2022)"
        note = "FEMA's own server did not answer. Check the current map at msc.fema.gov."
        if value["zone"] is None:
            status, value = "none", None
            note = "Not in a mapped high or moderate risk area in the 2022 copy, or never mapped. " + note
    elif status == "unavailable":
        note = "This source did not answer. Nothing has been guessed in its place."
    elif status == "none":
        note = "This source has no data for this point."
    return {
        "label": info["label"], "kind": info["kind"], "source": source, "url": info["url"],
        "status": status, "note": note, "fetched_at": got["at"], "data": value,
    }


def summary(layers: dict[str, Any], scored: dict[str, Any], depth: dict[str, Any] | None) -> list[str]:
    """Plain sentences built only from the data above them."""
    lines = []
    if scored["value"] is not None:
        top = sorted((f for f in scored["factors"] if f["points"]), key=lambda f: -f["points"])[:2]
        lines.append(
            f"{scored['band']} long-term exposure: {scored['value']} out of 100. "
            f"The biggest reasons: {'; '.join(f['because'][0].lower() + f['because'][1:] if not f['because'].startswith('Zone') else f['because'] for f in top)}."
        )
        if scored["adjusted"]:
            lines.append(scored["adjusted"])
    else:
        lines.append(scored["why_not"])
    zone = layers.get("fema_zone")
    if zone and zone.get("special_flood_hazard_area"):
        lines.append("This is a FEMA Special Flood Hazard Area: at least a 1% chance of flooding in any year. "
                     "Lenders usually require flood insurance here.")
    if depth and depth["feet"] > 0:
        lines.append(f"In that flood, water could stand about {depth['feet']:g} ft above the ground.")
    alerts = layers.get("alerts")
    if alerts is not None:
        found = alerts["alerts"]
        lines.append(f"Active now: {', '.join(sorted({a['event'] for a in found}))}." if found else "No National Weather Service flood alerts here right now.")
    return lines


async def assess(db: AsyncSession, lat: float, lon: float) -> dict[str, Any]:
    lat, lon = round(lat, 5), round(lon, 5)
    at = f"{lat:.5f},{lon:.5f}"
    async with sources.make_client() as client:
        def layer(name: str, fetch: Callable[..., Awaitable[Any]]) -> tuple[str, timedelta, Fetch]:
            return f"prop:{name}:{at}", LAYERS[name]["age"], lambda: fetch(client, lat, lon)

        got = await _collect(db, {
            "county": layer("county", sources.county), "fema_zone": layer("fema_zone", sources.fema_zone),
            "elevation": layer("elevation", sources.elevation), "soil": layer("soil", sources.soil),
            "watershed": layer("watershed", sources.watershed), "paved": layer("paved", sources.paved),
            "alerts": layer("alerts", sources.alerts_here), "gauges": layer("gauges", sources.gauges),
        })
        county = got["county"]["value"]
        if county:
            code = (county["state"], county["county_code"])
            got |= await _collect(db, {"disasters": (
                f"prop:disasters:{code[0]}:{code[1]}", LAYERS["disasters"]["age"], lambda: sources.disasters(client, *code)
            )})
        else:
            got["disasters"] = {"value": None, "at": None, "failed": True}

    described = {name: _describe(name, got[name]) for name in LAYERS}
    data = {name: d["data"] for name, d in described.items()}
    today = utcnow().date()
    scored = score.score(data, today)
    depth = score.depth_estimate(data)
    zone = data["fema_zone"]
    return {
        "lat": lat, "lon": lon, "computed_at": utcnow(), "layers": described, "exposure": scored,
        "zone_meaning": score.zone_meaning(zone["zone"], zone.get("subtype")) if zone else None,
        "flood_depth": depth, "estimates": score.estimates(data, today), "summary": summary(data, scored, depth),
    }


async def monitor(db: AsyncSession, rivers: list[tuple[str, float, float]]) -> dict[str, Any]:
    """National flood alerts and the gauge nearest each river we watch."""
    gate = asyncio.Semaphore(4)
    async with sources.make_client() as client:
        async def nearest(lat: float, lon: float) -> Any:
            async with gate:
                return await sources.gauges(client, lat, lon, reach=0.25, count=1)

        wanted: dict[str, tuple[str, timedelta, Fetch]] = {
            "alerts": ("prop:alerts:us", timedelta(minutes=2), lambda: sources.alerts_national(client))
        }
        for i, (_, lat, lon) in enumerate(rivers):
            wanted[f"g:{i}"] = (
                f"prop:gauge1:{lat:.3f},{lon:.3f}", timedelta(minutes=10), lambda a=lat, b=lon: nearest(a, b)
            )
        got = await _collect(db, wanted)
    alerts = got["alerts"]
    return {
        "computed_at": utcnow(),
        "alerts": None if alerts["failed"] else alerts["value"]["alerts"], "alerts_at": alerts["at"],
        "rivers": [
            {"name": name, "gauge": (got[f"g:{i}"]["value"] or {"gauges": [None]})["gauges"][0],
             "failed": got[f"g:{i}"]["failed"]}
            for i, (name, _, _) in enumerate(rivers)
        ],
    }


async def find(address: str) -> list[dict[str, Any]]:
    """Addresses are looked up and forgotten: never cached or logged by this app."""
    async with sources.make_client() as client:
        return await sources.find_address(client, address)
