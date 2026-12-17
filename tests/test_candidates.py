import httpx
import pytest
import respx

from app.config import settings
from app.services.river_candidates import haversine_km, match_candidate, rank_candidates

REQ = (6.91, 80.08)
NEAREST = (6.925003, 80.07501)


def _cell(lat: float, lon: float, mean: float | None) -> dict:
    return {"latitude": lat, "longitude": lon, "mean": mean}


# --- pure ranking -----------------------------------------------------------


def test_candidates_sorted_by_mean_discharge_highest_first():
    cells = [
        _cell(*NEAREST, 8.0),
        _cell(6.975006, 80.07501, 140.0),
        _cell(6.875, 80.025, 7.0),
        _cell(6.925003, 80.025, 158.0),
    ]
    result = rank_candidates(*REQ, cells, NEAREST)
    means = [c["mean_discharge_m3s"] for c in result["candidates"]]
    assert means == [158.0, 140.0, 8.0, 7.0]


def test_equal_discharge_ties_are_broken_by_distance():
    # Two cells on the Rhine main channel with the same discharge.
    req = (50.94, 6.96)
    cells = [
        _cell(50.875, 6.975006, 1477.38),  # ~7.3 km away
        _cell(50.925003, 6.925003, 1477.38),  # ~3.0 km away
        _cell(50.925003, 6.975006, 1.52),
    ]
    result = rank_candidates(*req, cells, (50.925003, 6.975006))
    top = result["candidates"][0]
    assert (top["river_lat"], top["river_lon"]) == (50.925003, 6.925003)
    assert "50.925003, 6.925003" in result["warning"]


def test_exactly_one_candidate_is_nearest():
    cells = [_cell(*NEAREST, 8.0), _cell(6.975006, 80.07501, 140.0), _cell(6.875, 80.025, 7.0)]
    result = rank_candidates(*REQ, cells, NEAREST)
    nearest = [c for c in result["candidates"] if c["is_nearest"]]
    assert len(nearest) == 1
    assert (nearest[0]["river_lat"], nearest[0]["river_lon"]) == NEAREST


def test_warning_when_other_cell_has_more_than_10x_discharge():
    cells = [_cell(*NEAREST, 8.0), _cell(6.975006, 80.07501, 140.0)]
    result = rank_candidates(*REQ, cells, NEAREST)
    assert result["warning"] is not None
    assert "larger river" in result["warning"]
    assert "6.975006" in result["warning"]


def test_no_warning_at_exactly_10x():
    cells = [_cell(*NEAREST, 10.0), _cell(6.975006, 80.07501, 100.0)]
    assert rank_candidates(*REQ, cells, NEAREST)["warning"] is None


def test_no_warning_when_nearest_is_the_largest():
    cells = [_cell(*NEAREST, 500.0), _cell(6.975006, 80.07501, 5.0)]
    assert rank_candidates(*REQ, cells, NEAREST)["warning"] is None


def test_cells_without_data_are_dropped_and_flagged():
    cells = [_cell(*NEAREST, None), _cell(6.975006, 80.07501, 140.0)]
    result = rank_candidates(*REQ, cells, NEAREST)
    assert len(result["candidates"]) == 1
    assert not result["candidates"][0]["is_nearest"]
    assert "no river data" in result["warning"]


def test_distance_is_in_km():
    # 0.05 degrees of latitude is about 5.56 km.
    assert haversine_km(6.925, 80.075, 6.975, 80.075) == pytest.approx(5.56, abs=0.01)


def test_match_candidate_tolerates_rounded_input():
    cands = rank_candidates(*REQ, [_cell(6.975006, 80.07501, 140.0)], NEAREST)["candidates"]
    assert match_candidate(cands, 6.975, 80.075) is not None
    assert match_candidate(cands, 7.025, 80.075) is None


# --- endpoint with a mocked flood API -----------------------------------------


def _snap(x: float) -> float:
    """Centre of the 0.05 degree grid cell containing x (cells centred on .025/.075)."""
    return round(round((x - 0.025) / 0.05) * 0.05 + 0.025, 6)


# Mean discharge for the cells around the Kelani test point.
KELANI_MEANS = {(6.975, 80.075): 140.0, (6.925, 80.025): 158.0}


def _recent_mean_handler(request: httpx.Request) -> httpx.Response:
    lat = _snap(float(request.url.params["latitude"]))
    lon = _snap(float(request.url.params["longitude"]))
    mean = KELANI_MEANS.get((lat, lon), 8.0)
    return httpx.Response(
        200,
        json={
            "latitude": lat,
            "longitude": lon,
            "daily": {"time": ["2026-12-15", "2026-12-16"], "river_discharge": [mean, mean]},
        },
    )


@pytest.mark.asyncio
async def test_river_candidates_endpoint_suggests_main_channel(client):
    with respx.mock(assert_all_called=False) as mock:
        route = mock.get(url__startswith=settings.flood_api_url).mock(side_effect=_recent_mean_handler)
        resp = await client.get("/river-candidates", params={"lat": 6.91, "lon": 80.08})

    assert resp.status_code == 200
    body = resp.json()
    assert route.call_count == 9  # nearest cell + 8 neighbours
    assert len(body["candidates"]) == 9
    top = body["candidates"][0]
    assert (top["river_lat"], top["river_lon"]) == (6.925, 80.025)
    assert [c["is_nearest"] for c in body["candidates"]].count(True) == 1
    assert body["warning"] is not None
