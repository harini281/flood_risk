"""Official US data for one point. Every function returns a plain dict, or None when the
source answered but has nothing here. Failures raise SourceError; nothing is ever invented.

Response shapes were checked against live answers on 2026-12-27, except FEMA's own map server
and USDA Soil Data Access, which follow their published field lists.
"""

import asyncio
import math
from typing import Any

import httpx

from app.config import settings

CENSUS = "https://geocoding.geo.census.gov/geocoder/geographies"
FEMA_NFHL = "https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer/28/query"
# Esri's public copy of FEMA's layer. Dated October 2022, and it leaves out minimal hazard areas.
FEMA_COPY = (
    "https://services.arcgis.com/P3ePLMYs2RVChkJx/arcgis/rest/services/"
    "USA_Flood_Hazard_Reduced_Set_gdb/FeatureServer/0/query"
)
ELEVATION = "https://epqs.nationalmap.gov/v1/json"
SOILS = "https://sdmdataaccess.sc.egov.usda.gov/Tabular/post.rest"
WATERSHED = "https://hydro.nationalmap.gov/arcgis/rest/services/wbd/MapServer/6/query"
PAVED = "https://www.mrlc.gov/geoserver/mrlc_display/NLCD_2021_Impervious_L48/wms"
DISASTERS = "https://www.fema.gov/api/open/v2/DisasterDeclarationsSummaries"
NWS_ALERTS = "https://api.weather.gov/alerts/active"
NWPS = "https://api.water.noaa.gov/nwps/v1/gauges"

FLOOD_EVENTS = "Flood Warning,Flash Flood Warning,Flood Advisory,Flood Watch"
FLOOD_STAGES = ("no_flooding", "action", "minor", "moderate", "major")
RING_M = 300.0  # the ground around the property is sampled on a circle this far away


class SourceError(Exception):
    """A source did not answer, or answered with something unusable."""


async def _json(client: httpx.AsyncClient, method: str, url: str, **kwargs: Any) -> Any:
    try:
        response = await client.request(method, url, **kwargs)
        response.raise_for_status()
        data = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise SourceError(f"{httpx.URL(url).host}: {type(exc).__name__}") from exc
    # ArcGIS reports errors with HTTP 200.
    if isinstance(data, dict) and data.get("error"):
        raise SourceError(f"{httpx.URL(url).host}: error in answer")
    return data


def make_client() -> httpx.AsyncClient:
    # The National Weather Service asks every caller to identify itself.
    contact = settings.brand_contact or "flood-risk-app"
    return httpx.AsyncClient(
        timeout=settings.http_timeout_seconds, follow_redirects=True,
        headers={"User-Agent": f"FloodIntelligence ({contact})".encode("ascii", "ignore").decode()},
    )


def _point(lat: float, lon: float, fields: str) -> dict[str, str]:
    return {
        "geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint", "inSR": "4326",
        "spatialRel": "esriSpatialRelIntersects", "outFields": fields, "returnGeometry": "false", "f": "json",
    }


def _number(value: Any) -> float | None:
    """A finite number, or None for blanks and the large negative no-data markers."""
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    return n if math.isfinite(n) and n > -900 else None


def km_between(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    a = math.sin(math.radians(lat2 - lat1) / 2) ** 2
    b = math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(a + b))


async def find_address(client: httpx.AsyncClient, address: str) -> list[dict[str, Any]]:
    data = await _json(
        client, "GET", f"{CENSUS}/onelineaddress",
        params={"address": address, "benchmark": "Public_AR_Current", "vintage": "Current_Current", "format": "json"},
    )
    matches = (data.get("result") or {}).get("addressMatches") or []
    return [
        {"address": m["matchedAddress"], "lat": m["coordinates"]["y"], "lon": m["coordinates"]["x"]}
        for m in matches[:5] if m.get("coordinates")
    ]


async def county(client: httpx.AsyncClient, lat: float, lon: float) -> dict[str, Any] | None:
    data = await _json(
        client, "GET", f"{CENSUS}/coordinates",
        params={"x": lon, "y": lat, "benchmark": "Public_AR_Current", "vintage": "Current_Current", "format": "json"},
    )
    places = (data.get("result") or {}).get("geographies") or {}
    counties, states = places.get("Counties") or [], places.get("States") or []
    if not counties or not states:
        return None
    return {
        "name": counties[0]["NAME"], "state": states[0]["STUSAB"], "state_name": states[0]["NAME"],
        "county_code": counties[0]["COUNTY"],
    }


ZONE_FIELDS = "FLD_ZONE,ZONE_SUBTY,SFHA_TF,STATIC_BFE,DEPTH,V_DATUM,DFIRM_ID"


async def fema_zone(client: httpx.AsyncClient, lat: float, lon: float) -> dict[str, Any] | None:
    """FEMA's effective flood zone; its Esri copy only if FEMA's server does not answer."""
    official = True
    try:
        data = await _json(client, "GET", FEMA_NFHL, params=_point(lat, lon, ZONE_FIELDS), timeout=12)
    except SourceError:
        official = False
        data = await _json(client, "GET", FEMA_COPY, params=_point(lat, lon, ZONE_FIELDS))
    rows = [f["attributes"] for f in data.get("features") or []]
    if not rows:
        # In the copy, "nothing here" can mean minimal hazard or never mapped: we cannot tell.
        return None if official else {"zone": None, "official": False}
    # Overlapping polygons: keep the most hazardous.
    from app.property.score import zone_hazard

    row = max(rows, key=lambda r: zone_hazard(r.get("FLD_ZONE"), r.get("ZONE_SUBTY")) or -1)
    subtype = (row.get("ZONE_SUBTY") or "").strip()
    return {
        "zone": (row.get("FLD_ZONE") or "").strip() or None,
        "subtype": None if subtype.lower() in ("", "<null>") else subtype,
        "special_flood_hazard_area": row.get("SFHA_TF") == "T",
        "base_flood_elevation_ft": _number(row.get("STATIC_BFE")),
        "depth_ft": _number(row.get("DEPTH")),
        "datum": (row.get("V_DATUM") or "").strip() or None,
        "map_id": row.get("DFIRM_ID"),
        "official": official,
    }


async def _ground(client: httpx.AsyncClient, lat: float, lon: float) -> dict[str, Any] | None:
    data = await _json(
        client, "GET", ELEVATION,
        params={"x": lon, "y": lat, "units": "Feet", "wkid": 4326, "includeDate": "True"},
    )
    value = _number(data.get("value"))
    if value is None:
        return None
    return {"ft": value, "date": (data.get("attributes") or data).get("AcquisitionDate")}


async def elevation(client: httpx.AsyncClient, lat: float, lon: float) -> dict[str, Any] | None:
    """Ground height at the point and next to the ground 300 m around it (USGS 3DEP)."""
    gate = asyncio.Semaphore(4)

    async def one(a: float, b: float) -> dict[str, Any] | None:
        async with gate:
            return await _ground(client, a, b)

    step = RING_M / 111_320
    ring = [
        (lat + step * math.cos(t), lon + step * math.sin(t) / math.cos(math.radians(lat)))
        for t in (i * math.pi / 4 for i in range(8))
    ]
    here, *around = await asyncio.gather(one(lat, lon), *(one(*p) for p in ring), return_exceptions=True)
    if isinstance(here, BaseException):
        raise here if isinstance(here, SourceError) else SourceError("elevation failed") from here
    if here is None:
        return None
    heights = [r["ft"] for r in around if isinstance(r, dict)]
    mean = sum(heights) / len(heights) if len(heights) >= 5 else None
    return {
        "ground_ft": round(here["ft"], 1), "survey_date": here["date"],
        "above_surroundings_ft": None if mean is None else round(here["ft"] - mean, 1),
    }


async def soil(client: httpx.AsyncClient, lat: float, lon: float) -> dict[str, Any] | None:
    query = (
        "SELECT mu.muname, ma.hydgrpdcd, ma.drclassdcd, ma.flodfreqdcd, ma.wtdepannmin "
        "FROM mapunit mu INNER JOIN muaggatt ma ON ma.mukey = mu.mukey WHERE mu.mukey IN "
        f"(SELECT mukey FROM SDA_Get_Mukey_from_intersection_with_WktWgs84('point({lon:.6f} {lat:.6f})'))"
    )
    data = await _json(client, "POST", SOILS, json={"query": query, "format": "JSON+COLUMNNAME"})
    table = data.get("Table") or []
    if len(table) < 2:
        return None
    row = dict(zip(table[0], table[1]))
    depth_cm = _number(row.get("wtdepannmin"))
    result = {
        "name": row.get("muname"), "group": row.get("hydgrpdcd") or None,
        "drainage": row.get("drclassdcd") or None, "flooding": row.get("flodfreqdcd") or None,
        "water_table_ft": None if depth_cm is None else round(depth_cm / 30.48, 1),
    }
    return result


async def watershed(client: httpx.AsyncClient, lat: float, lon: float) -> dict[str, Any] | None:
    data = await _json(client, "GET", WATERSHED, params=_point(lat, lon, "huc12,name,areasqkm"))
    rows = data.get("features") or []
    if not rows:
        return None
    a = rows[0]["attributes"]
    return {"code": a["huc12"], "name": a["name"], "area_sq_mi": round(a["areasqkm"] * 0.386102, 1)}


async def paved(client: httpx.AsyncClient, lat: float, lon: float) -> dict[str, Any] | None:
    """Share of the 30 m cell covered by hard surfaces (NLCD 2021, lower 48 states)."""
    d = 0.001
    data = await _json(client, "GET", PAVED, params={
        "service": "WMS", "version": "1.1.1", "request": "GetFeatureInfo",
        "layers": "NLCD_2021_Impervious_L48", "query_layers": "NLCD_2021_Impervious_L48",
        "srs": "EPSG:4326", "bbox": f"{lon - d},{lat - d},{lon + d},{lat + d}",
        "width": 11, "height": 11, "x": 5, "y": 5, "info_format": "application/json",
    })
    rows = data.get("features") or []
    value = _number(rows[0]["properties"].get("PALETTE_INDEX")) if rows else None
    return None if value is None or not 0 <= value <= 100 else {"percent": round(value)}


FLOOD_TYPES = {"Flood", "Coastal Storm", "Hurricane", "Tropical Storm", "Dam/Levee Break"}


async def disasters(client: httpx.AsyncClient, state: str, county_code: str) -> dict[str, Any]:
    """Federal disaster declarations for the county that involved flooding."""
    data = await _json(client, "GET", DISASTERS, params={
        "$filter": f"state eq '{state}' and fipsCountyCode eq '{county_code}'",
        "$select": "disasterNumber,incidentType,declarationTitle,declarationDate,incidentBeginDate",
        "$top": 1000, "$format": "json",
    })
    if "DisasterDeclarationsSummaries" not in data:
        raise SourceError("www.fema.gov: unexpected answer")
    by_start: dict[str, dict[str, Any]] = {}
    for r in data["DisasterDeclarationsSummaries"]:
        title = r.get("declarationTitle") or ""
        if "EVACUATION" in title.upper():  # hosting evacuees is not a local flood
            continue
        if "FLOOD" not in title.upper() and r.get("incidentType") not in FLOOD_TYPES:
            continue
        start = (r.get("incidentBeginDate") or r["declarationDate"])[:10]
        # An emergency and a major disaster for the same event share a start date.
        by_start.setdefault(start, {"date": start, "title": title.capitalize(), "number": r["disasterNumber"]})
    return {"events": sorted(by_start.values(), key=lambda e: e["date"], reverse=True)}


def _alert(feature: dict[str, Any]) -> dict[str, Any]:
    p = feature["properties"]
    return {k: p.get(k) for k in ("event", "headline", "areaDesc", "severity", "sent", "ends", "expires", "senderName")}


async def alerts_here(client: httpx.AsyncClient, lat: float, lon: float) -> dict[str, Any]:
    data = await _json(client, "GET", NWS_ALERTS, params={"point": f"{lat:.4f},{lon:.4f}"})
    found = [_alert(f) for f in data.get("features") or []]
    return {"alerts": [a for a in found if "flood" in (a["event"] or "").lower() or "surge" in (a["event"] or "").lower()]}


async def alerts_national(client: httpx.AsyncClient) -> dict[str, Any]:
    data = await _json(client, "GET", NWS_ALERTS, params={"event": FLOOD_EVENTS})
    return {"alerts": [_alert(f) for f in data.get("features") or []]}


def _gauge(g: dict[str, Any], lat: float, lon: float) -> dict[str, Any]:
    status = g.get("status") or {}
    obs, fc = status.get("observed") or {}, status.get("forecast") or {}
    out = {
        "id": g["lid"], "name": g["name"], "lat": g["latitude"], "lon": g["longitude"],
        "distance_mi": round(km_between(lat, lon, g["latitude"], g["longitude"]) * 0.621371, 1),
        "stage": None, "observed_at": None, "forecast": None,
    }
    if obs.get("floodCategory") in FLOOD_STAGES and obs.get("primaryUnit") == "ft":
        out |= {"stage": obs["floodCategory"], "height_ft": _number(obs.get("primary")), "observed_at": obs.get("validTime")}
    if fc.get("floodCategory") in FLOOD_STAGES and fc.get("primaryUnit") == "ft":
        out["forecast"] = {"stage": fc["floodCategory"], "height_ft": _number(fc.get("primary")), "at": fc.get("validTime")}
    return out


async def gauges(client: httpx.AsyncClient, lat: float, lon: float, reach: float = 0.35, count: int = 3) -> dict[str, Any] | None:
    """The nearest river gauges now, with flood stage and record crests for the nearest."""
    data = await _json(client, "GET", NWPS, params={
        "bbox.xmin": lon - reach, "bbox.ymin": lat - reach, "bbox.xmax": lon + reach, "bbox.ymax": lat + reach,
        "srid": "EPSG_4326",
    })
    near = sorted((_gauge(g, lat, lon) for g in data.get("gauges") or []), key=lambda g: g["distance_mi"])
    near = [g for g in near if g["stage"]][:count]
    if not near:
        return None
    try:
        flood = (await _json(client, "GET", f"{NWPS}/{near[0]['id']}")).get("flood") or {}
    except SourceError:
        flood = {}
    cats = flood.get("categories") or {}
    near[0]["flood_stage_ft"] = _number((cats.get("minor") or {}).get("stage"))
    crests = [
        {"date": c["occurredTime"][:10], "height_ft": h}
        for c in (flood.get("crests") or {}).get("historic") or []
        if (h := _number(c.get("stage"))) is not None and c.get("occurredTime") and not c.get("olddatum")
    ]
    near[0]["record_crests"] = sorted(crests, key=lambda c: -c["height_ft"])[:5]
    return {"gauges": near}
