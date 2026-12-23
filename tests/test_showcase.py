"""Showcase rivers: picking the main channel, the continent lookup and the river list."""

from app.services.continents import CONTINENTS, continent_for
from app.showcase import SHOWCASE_RIVERS, choose_main_channel


def _cell(flow, km, lat=1.0, lon=1.0):
    return {"river_lat": lat, "river_lon": lon, "mean_discharge_m3s": flow, "distance_km": km}


def test_main_channel_is_the_largest_flow_not_the_nearest():
    cells = [_cell(2.0, 1.0), _cell(9000.0, 6.0, lat=2.0), _cell(300.0, 3.0)]
    chosen, reason = choose_main_channel(cells, 5000)
    assert chosen["mean_discharge_m3s"] == 9000.0 and reason == ""


def test_too_small_a_river_is_not_placed_and_says_why():
    chosen, reason = choose_main_channel([_cell(267.68, 2.0)], 5000)
    assert chosen is None
    assert "267.68" in reason and "5000" in reason


def test_no_river_data_is_not_placed():
    chosen, reason = choose_main_channel([_cell(None, 1.0)], 10)
    assert chosen is None and "no river data" in reason
    assert choose_main_channel([], 10)[0] is None


def test_equal_flows_prefer_the_nearer_cell():
    chosen, _ = choose_main_channel([_cell(500.0, 7.0, lat=3.0), _cell(500.0, 2.0, lat=4.0)], 100)
    assert chosen["river_lat"] == 4.0


def test_every_inhabited_continent_has_a_showcase_river():
    assert {r.continent for r in SHOWCASE_RIVERS} == set(CONTINENTS) - {"Antarctica"}
    assert len({r.river for r in SHOWCASE_RIVERS}) == len(SHOWCASE_RIVERS) >= 20


def test_each_showcase_point_falls_in_its_own_continent():
    for r in SHOWCASE_RIVERS:
        assert continent_for(r.lat, r.lon) == r.continent, r.river


def test_continent_lookup_on_known_cities():
    cases = {
        (6.91, 80.08): "Asia", (50.94, 6.96): "Europe", (30.04, 31.24): "Africa",
        (8.98, -79.52): "North America", (4.71, -74.07): "South America",
        (55.75, 37.62): "Europe", (24.7, 46.7): "Asia", (-12.46, 130.84): "Oceania",
        (-18.1, 178.4): "Oceania", (-18.9, 47.5): "Africa", (-75.0, 0.0): "Antarctica",
        (40.98, 29.1): "Asia", (64.1, -21.9): "Europe",
    }
    for (lat, lon), want in cases.items():
        assert continent_for(lat, lon) == want, (lat, lon)


def test_continent_lookup_wraps_longitude():
    assert continent_for(-18.1, 178.4 - 360) == "Oceania"
