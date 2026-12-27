"""Naming the right official warning service for a place."""

import re
from pathlib import Path

import pytest

from app.alerts.authorities import DMC_LINE, NWS_LINE, authority_line, country_hint_for
from app.alerts.templates import build_alert_message, build_all_clear_message, build_test_message
from app.showcase import SHOWCASE_RIVERS


@pytest.mark.parametrize(
    ("place", "lat", "lon"),
    [
        ("Memphis", 35.15, -90.05), ("Washington DC", 38.90, -77.04), ("New York", 40.71, -74.01),
        ("New Orleans", 29.95, -90.07), ("Galveston", 29.30, -94.80), ("Key West", 24.556, -81.78),
        ("Seattle", 47.61, -122.33), ("San Francisco", 37.77, -122.42), ("Anchorage", 61.22, -149.90),
        ("Honolulu", 21.31, -157.86), ("San Juan", 18.45, -66.07), ("Houston", 29.76, -95.37),
    ],
)
def test_us_places_get_the_national_weather_service(place, lat, lon):
    assert country_hint_for(lat, lon) == "US", place


@pytest.mark.parametrize(
    ("place", "lat", "lon"),
    [
        ("Toronto", 43.65, -79.38), ("Vancouver", 49.28, -123.12), ("Montreal", 45.50, -73.57),
        ("Winnipeg", 49.90, -97.14), ("Monterrey", 25.67, -100.31), ("Havana", 23.11, -82.37),
        ("Nassau", 25.05, -77.35), ("Windsor", 42.31, -83.04), ("Tijuana", 32.51, -117.04),
        ("Ciudad Juarez", 31.69, -106.42), ("Cologne", 50.94, 6.96), ("Mid Atlantic", 35.0, -50.0),
    ],
)
def test_places_outside_the_us_never_do(place, lat, lon):
    assert country_hint_for(lat, lon) is None, place


def test_on_the_border_only_a_country_code_decides():
    el_paso = (31.759, -106.487)
    assert country_hint_for(*el_paso) is None
    assert country_hint_for(*el_paso, "US") == "US"
    assert country_hint_for(*el_paso, "mx") is None
    assert country_hint_for(18.45, -66.07, "PR") == "US"


def test_every_us_showcase_river_names_the_national_weather_service():
    us = [r for r in SHOWCASE_RIVERS if r.place.endswith(", USA")]
    assert len(us) == 10
    for r in us:
        assert country_hint_for(r.lat, r.lon) == "US", r.river


def test_us_messages_name_the_service_and_deny_being_one_of_its_warnings():
    for message in (
        build_alert_message("Memphis", "Warning", "2026-12-27", 0.64, 0.3, None, "US"),
        build_all_clear_message("Memphis", "US"),
        build_test_message("Memphis", "US"),
    ):
        assert "National Weather Service (weather.gov)" in message
        assert "This is not a National Weather Service watch or warning." in message
        assert "DMC" not in message


def test_a_trip_through_two_countries_names_both():
    assert authority_line(["LK", None, "US", "US"]) == f"{DMC_LINE} {NWS_LINE}"
    assert authority_line([None]) is None


def test_the_dashboard_uses_the_same_lines():
    path = Path(__file__).resolve().parents[1] / "dashboard" / "src" / "risk.ts"
    if not path.is_file():
        pytest.skip("the dashboard is not in the API image")
    source = path.read_text(encoding="utf-8")
    for name, line in (("NWS_LINE", NWS_LINE), ("DMC_LINE", DMC_LINE)):
        assert re.search(rf'{name}\s*=\s*"([^"]+)"', source).group(1) == line
