"""Property flood intelligence. Every outside service is mocked; no live calls.

The mocked answers copy the shapes of real answers captured on 2026-12-27.
"""

import json
from datetime import date

import httpx
import pytest
import respx
from sqlalchemy import select

from app.db_models import ApiCache
from app.property import score, sources
from app.routes.property import assess_rate_limit, find_rate_limit, monitor_rate_limit

MEMPHIS = {"lat": 35.1495, "lon": -90.049}
TODAY = date(2026, 12, 27)
async_test = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def fresh_limits():
    for limit in (assess_rate_limit, find_rate_limit, monitor_rate_limit):
        limit.reset()


def gauge(lid="MEMT1", lat=35.123, category="no_flooding", height=9.17):
    return {
        "lid": lid, "name": f"River at {lid}", "latitude": lat, "longitude": -90.0775,
        "status": {
            "observed": {"primary": height, "primaryUnit": "ft", "floodCategory": category, "validTime": "2026-12-27T07:00:00Z"},
            "forecast": {"primary": -999, "primaryUnit": "", "floodCategory": "fcst_not_current", "validTime": "0001-01-01T00:00:00Z"},
        },
    }


ZONE_AE = {"FLD_ZONE": "AE", "ZONE_SUBTY": None, "SFHA_TF": "T", "STATIC_BFE": 230, "DEPTH": -9999, "V_DATUM": "NAVD88", "DFIRM_ID": "47157C"}


def mock_all(mock, zone=ZONE_AE, fema_down=False, copy=None, alerts=()):
    mock.get(f"{sources.CENSUS}/coordinates").respond(json={"result": {"geographies": {
        "Counties": [{"NAME": "Shelby County", "COUNTY": "157"}], "States": [{"STUSAB": "TN", "NAME": "Tennessee"}]}}})
    if fema_down:
        mock.get(sources.FEMA_NFHL).mock(side_effect=httpx.ConnectTimeout("no answer"))
    else:
        mock.get(sources.FEMA_NFHL).respond(json={"features": [{"attributes": zone}] if zone else []})
    mock.get(sources.FEMA_COPY).respond(json={"features": [{"attributes": copy}] if copy else []})

    def ground(request):
        here = abs(float(request.url.params["y"]) - 35.1495) < 1e-6 and abs(float(request.url.params["x"]) + 90.049) < 1e-6
        return httpx.Response(200, json={"value": "225.0" if here else "229.0", "attributes": {"AcquisitionDate": "10/6/2021"}})

    mock.get(sources.ELEVATION).mock(side_effect=ground)
    mock.post(sources.SOILS).respond(json={"Table": [
        ["muname", "hydgrpdcd", "drclassdcd", "flodfreqdcd", "wtdepannmin"],
        ["Falaya silt loam", "B/D", "Somewhat poorly drained", "Occasional", "30"]]})
    mock.get(sources.WATERSHED).respond(json={"features": [{"attributes": {"huc12": "080101000703", "name": "Loosahatchie Bar", "areasqkm": 150.76}}]})
    mock.get(sources.PAVED).respond(json={"features": [{"properties": {"PALETTE_INDEX": 90}}]})
    mock.get(sources.NWS_ALERTS).respond(json={"features": [{"properties": {"event": e, "headline": e, "areaDesc": "Shelby"}} for e in alerts]})
    mock.get(f"{sources.NWPS}/MEMT1").respond(json={"flood": {
        "categories": {"minor": {"stage": 34}, "major": {"stage": 46}},
        "crests": {"historic": [
            {"occurredTime": "2011-05-10T00:00:00Z", "stage": 48.03}, {"occurredTime": "1937-02-10T00:00:00Z", "stage": 48.7}]}}})
    mock.get(sources.NWPS).respond(json={"gauges": [gauge("FARX1", 35.4), gauge(), gauge("DEAD1", 35.149, "out_of_service", -999)]})
    mock.get(sources.DISASTERS).respond(json={"DisasterDeclarationsSummaries": [
        {"disasterNumber": 3625, "incidentType": "Severe Storm", "declarationTitle": "SEVERE STORMS AND FLOODING", "declarationDate": "2025-04-02T00:00:00.000Z", "incidentBeginDate": "2025-04-02T00:00:00.000Z"},
        {"disasterNumber": 4878, "incidentType": "Severe Storm", "declarationTitle": "SEVERE STORMS AND FLOODING", "declarationDate": "2025-06-19T00:00:00.000Z", "incidentBeginDate": "2025-04-02T00:00:00.000Z"},
        {"disasterNumber": 4898, "incidentType": "Winter Storm", "declarationTitle": "SEVERE WINTER STORM", "declarationDate": "2026-02-06T00:00:00.000Z", "incidentBeginDate": "2026-01-22T00:00:00.000Z"},
        {"disasterNumber": 3217, "incidentType": "Hurricane", "declarationTitle": "HURRICANE KATRINA EVACUATION", "declarationDate": "2005-09-05T00:00:00.000Z", "incidentBeginDate": "2005-08-29T00:00:00.000Z"},
        {"disasterNumber": 382, "incidentType": "Flood", "declarationTitle": "SEVERE STORMS & FLOODING", "declarationDate": "1973-05-11T00:00:00.000Z", "incidentBeginDate": "1973-05-11T00:00:00.000Z"}]})


@async_test
async def test_full_assessment(client):
    with respx.mock(assert_all_called=False) as mock:
        mock_all(mock, alerts=["Flood Warning", "Wind Advisory"])
        body = (await client.get("/public/property", params=MEMPHIS)).json()
    layers = body["layers"]
    assert {n: l["status"] for n, l in layers.items()} == dict.fromkeys(layers, "ok")
    assert layers["fema_zone"]["data"]["zone"] == "AE" and layers["fema_zone"]["data"]["official"]
    assert layers["elevation"]["data"] == {"ground_ft": 225.0, "survey_date": "10/6/2021", "above_surroundings_ft": -4.0}
    assert [a["event"] for a in layers["alerts"]["data"]["alerts"]] == ["Flood Warning"]
    # The out of service gauge is nearer, but has no reading.
    nearest = layers["gauges"]["data"]["gauges"][0]
    assert nearest["id"] == "MEMT1" and nearest["flood_stage_ft"] == 34 and nearest["forecast"] is None
    assert nearest["record_crests"][0] == {"date": "1937-02-10", "height_ft": 48.7}
    # One storm declared twice counts once; evacuee hosting and winter storms do not count.
    assert [e["date"] for e in layers["disasters"]["data"]["events"]] == ["2025-04-02", "1973-05-11"]
    exposure = body["exposure"]
    assert exposure["confidence"] == "High" and exposure["coverage"] == 1
    assert exposure["value"] == round(sum(f["points"] for f in exposure["factors"]))
    assert body["flood_depth"]["feet"] == 5.0
    assert next(e for e in body["estimates"] if e["key"] == "sewer")["level"] is None
    assert all(l["source"] and l["url"] and l["fetched_at"] for l in layers.values())


@async_test
async def test_answers_are_cached_and_addresses_are_not(client, session_factory):
    with respx.mock(assert_all_called=False) as mock:
        mock_all(mock)
        mock.get(f"{sources.CENSUS}/onelineaddress").respond(json={"result": {"addressMatches": [
            {"matchedAddress": "125 N MAIN ST, MEMPHIS, TN, 38103", "coordinates": {"x": -90.05, "y": 35.149}}]}})
        await client.get("/public/property", params=MEMPHIS)
        calls = mock.calls.call_count
        await client.get("/public/property", params=MEMPHIS)
        assert mock.calls.call_count == calls
        found = await client.post("/public/property/find", json={"address": "125 N Main St, Memphis"})
        assert found.json() == [{"address": "125 N MAIN ST, MEMPHIS, TN, 38103", "lat": 35.149, "lon": -90.05}]
    async with session_factory() as db:
        saved = (await db.scalars(select(ApiCache))).all()
    assert saved and "MAIN ST" not in json.dumps([[r.key, r.value] for r in saved])


@async_test
async def test_one_failed_source_never_hides_the_rest_and_is_retried(client):
    with respx.mock(assert_all_called=False) as mock:
        mock_all(mock)
        mock.post(sources.SOILS).mock(return_value=httpx.Response(503))
        body = (await client.get("/public/property", params=MEMPHIS)).json()
        assert body["layers"]["soil"]["status"] == "unavailable" and body["layers"]["soil"]["data"] is None
        assert body["exposure"]["value"] is not None and body["exposure"]["confidence"] == "Medium"
        assert next(e for e in body["estimates"] if e["key"] == "basement")["level"] is None
        mock.post(sources.SOILS).respond(json={"Table": [["muname", "hydgrpdcd", "drclassdcd", "flodfreqdcd", "wtdepannmin"], ["Loam", "B", None, None, None]]})
        again = (await client.get("/public/property", params=MEMPHIS)).json()
        assert again["layers"]["soil"]["status"] == "ok"


@async_test
async def test_everything_down_gives_no_score_and_no_error(client):
    with respx.mock(assert_all_called=False) as mock:
        mock.route().mock(side_effect=httpx.ConnectError("down"))
        response = await client.get("/public/property", params=MEMPHIS)
    body = response.json()
    assert response.status_code == 200
    assert {l["status"] for l in body["layers"].values()} == {"unavailable"}
    assert body["exposure"]["value"] is None and body["exposure"]["why_not"] in body["summary"]
    assert not any("No National Weather Service flood alerts" in s for s in body["summary"])


@async_test
async def test_backup_copy_of_the_fema_map_is_labelled(client):
    copy = {**ZONE_AE, "STATIC_BFE": None, "V_DATUM": None}
    with respx.mock(assert_all_called=False) as mock:
        mock_all(mock, fema_down=True, copy=copy)
        body = (await client.get("/public/property", params=MEMPHIS)).json()
    zone = body["layers"]["fema_zone"]
    assert "2022" in zone["source"] and "msc.fema.gov" in zone["note"]
    assert body["exposure"]["confidence"] == "Medium" and body["flood_depth"] is None


@async_test
async def test_blank_in_the_backup_copy_is_not_called_safe(client):
    with respx.mock(assert_all_called=False) as mock:
        mock_all(mock, fema_down=True)
        body = (await client.get("/public/property", params=MEMPHIS)).json()
    assert body["layers"]["fema_zone"]["status"] == "none"
    assert body["exposure"]["value"] is None and "FEMA" in body["exposure"]["why_not"]


@async_test
async def test_outside_the_us_and_bad_input(client):
    assert (await client.get("/public/property", params={"lat": 6.9, "lon": 79.9})).status_code == 422
    assert (await client.get("/public/property", params={"lat": 95, "lon": 0})).status_code == 422
    assert (await client.post("/public/property/find", json={"address": "x"})).status_code == 422


@async_test
async def test_monitor(client, session_factory):
    from app.db_models import Location, geog_point
    async with session_factory() as db:
        for name, lat, lon in (("Memphis", 35.12, -90.08), ("Colombo", 6.95, 79.88)):
            db.add(Location(name=name, requested_lat=lat, requested_lon=lon, requested_point=geog_point(lat, lon),
                            river_lat=lat, river_lon=lon, river_point=geog_point(lat, lon)))
        await db.commit()
    with respx.mock(assert_all_called=False) as mock:
        mock_all(mock, alerts=["Flood Watch"])
        body = (await client.get("/public/monitor")).json()
    assert [a["event"] for a in body["alerts"]] == ["Flood Watch"]
    assert [(r["name"], r["gauge"]["id"]) for r in body["rivers"]] == [("Memphis", "MEMT1")]


@pytest.mark.parametrize("zone,subtype,hazard", [
    ("VE", None, 1.0), ("AE", "FLOODWAY", 1.0), ("AE", None, 0.85), ("A99", None, 0.6),
    ("X", "0.2 PCT ANNUAL CHANCE FLOOD HAZARD", 0.45), ("X", "AREA WITH REDUCED FLOOD RISK DUE TO LEVEE", 0.45),
    ("X", "AREA OF MINIMAL FLOOD HAZARD", 0.1), ("D", None, None), ("OPEN WATER", None, None), ("AREA NOT INCLUDED", None, None), (None, None, None),
])
def test_zone_hazard(zone, subtype, hazard):
    assert score.zone_hazard(zone, subtype) == hazard


def test_score_rises_with_each_hazard_and_stays_in_range():
    def layers(zone, above, group, paved, n):
        return {
            "fema_zone": {"zone": zone, "subtype": None, "official": True}, "elevation": {"ground_ft": 10, "above_surroundings_ft": above},
            "soil": {"group": group, "water_table_ft": 1}, "paved": {"percent": paved}, "disasters": {"events": [{"date": "2020-01-01"}] * n},
        }
    low = score.score(layers("X", 12, "A", 0, 0), TODAY)["value"]
    high = score.score(layers("VE", -12, "D", 100, 20), TODAY)["value"]
    assert 0 <= low < 10 and high == 100
    assert sum(score.config()["weights"].values()) == 100


def _home(zone, above, group, paved, n, subtype=None):
    return {
        "fema_zone": {"zone": zone, "subtype": subtype, "official": True}, "elevation": {"ground_ft": 10, "above_surroundings_ft": above},
        "soil": {"group": group, "water_table_ft": 1}, "paved": {"percent": paved}, "disasters": {"events": [{"date": "2020-01-01"}] * n},
    }


@pytest.mark.parametrize("zone", ["A", "AE", "AO", "AH", "A99", "VE"])
def test_a_high_risk_zone_is_never_medium_or_lower(zone):
    best = score.score(_home(zone, 12, "A", 0, 0), TODAY)  # everything else in its favor
    assert best["value"] == 50 and best["band"] == "Large"
    assert "high risk flood zone" in best["adjusted"]


def test_a_minimal_risk_zone_never_outranks_a_high_risk_zone():
    worst = score.score(_home("X", -12, "D", 100, 20, "AREA OF MINIMAL FLOOD HAZARD"), TODAY)
    assert worst["value"] == 49 and worst["band"] == "Medium" and "minimal risk" in worst["adjusted"]


def test_a_score_in_line_with_its_zone_is_left_alone():
    home = score.score(_home("AE", 0, "C", 50, 4), TODAY)
    assert home["adjusted"] is None
    assert home["value"] == round(sum(f["points"] for f in home["factors"]))


def test_no_depth_when_the_height_systems_differ():
    layers = {"fema_zone": {"special_flood_hazard_area": True, "base_flood_elevation_ft": 20, "datum": "NGVD29"}, "elevation": {"ground_ft": 10}}
    assert score.depth_estimate(layers) is None
