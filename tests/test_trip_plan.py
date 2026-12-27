"""Trip planner v2: route sampling, river crossings, best day, history beyond 7 days,
trip-wide alerts and share links. No live calls: Open-Meteo and Telegram are mocked."""

import json
from datetime import date, timedelta

import httpx
import pytest
import pytest_asyncio
import respx
from pydantic import SecretStr
from sqlalchemy import select

from app.alerts import trip_checklist
from app.config import settings
from app.db_models import Trip, TripAlertSent, TripStop, User, utcnow
from app.routes import accounts, trips
from app.services import trip_alert_service, trip_data, trip_plan
from app.services.river_candidates import haversine_km
from app.services.trip_route import (
    ROUTE_LABEL,
    alerts_active,
    at_or_above,
    best_day,
    cells_around,
    grid_cell,
    pick_crossings,
    route_cells,
    sample_route,
    travel_window,
    worst_day,
)

TODAY = date(2027, 1, 10)
TOKEN = "12345:FAKE-test-token"
TELEGRAM = f"https://api.telegram.org/bot{TOKEN}"
COLOMBO = (6.9271, 79.8612)
KANDY = (7.2906, 80.6337)


@pytest.fixture(autouse=True)
def setup(monkeypatch):
    for limit in (*accounts.ALL_LIMITS, trips.search_limit, trips.plan_limit, trips.shared_limit, trips.outlook_limit):
        limit.reset()
    monkeypatch.setattr(settings, "telegram_bot_token", SecretStr(TOKEN))
    # No routing key unless a test sets one, so no test ever calls OpenRouteService.
    monkeypatch.setattr(settings, "ors_api_key", SecretStr(""))
    trip_plan._recent_failures.clear()


# --- route sampling -----------------------------------------------------------------


def test_route_is_sampled_at_most_5_km_apart_with_both_ends():
    samples = sample_route([COLOMBO, KANDY])
    assert (samples[0]["lat"], samples[0]["lon"]) == COLOMBO
    assert (samples[-1]["lat"], samples[-1]["lon"]) == pytest.approx(KANDY)
    gaps = [haversine_km(a["lat"], a["lon"], b["lat"], b["lon"]) for a, b in zip(samples, samples[1:])]
    assert max(gaps) <= 5.0 + 1e-6
    assert samples[-1]["km"] == pytest.approx(haversine_km(*COLOMBO, *KANDY), abs=0.2)
    assert [s["km"] for s in samples] == sorted(s["km"] for s in samples)


def test_route_with_a_stop_between_keeps_counting_distance():
    galle = (6.0535, 80.2210)
    samples = sample_route([COLOMBO, galle, KANDY])
    assert {s["leg"] for s in samples} == {0, 1}
    assert samples[-1]["km"] == pytest.approx(haversine_km(*COLOMBO, *galle) + haversine_km(*galle, *KANDY), abs=0.3)


def test_grid_cells_are_the_9_cells_around_a_point():
    assert grid_cell(6.93, 79.86) == (6.925, 79.875)
    assert grid_cell(-32.97, -60.66) == (-32.975, -60.675)
    cells = cells_around(6.93, 79.86)
    assert len(cells) == 9 and len(set(cells)) == 9
    assert (6.925, 79.875) in cells and (6.975, 79.925) in cells and (6.875, 79.825) in cells


def test_route_cells_are_unique_and_in_order():
    samples = sample_route([COLOMBO, KANDY])
    cells = route_cells(samples)
    assert len(cells) == len(set(cells))
    assert cells[:9] == cells_around(*COLOMBO)


# --- river crossings ----------------------------------------------------------------


def _samples(*points):
    return [{"lat": la, "lon": lo, "km": float(i * 5), "leg": 0} for i, (la, lo) in enumerate(points)]


def test_crossing_is_the_largest_river_of_5_m3s_or_more():
    samples = _samples((6.93, 79.86))
    means = {c: 1.0 for c in cells_around(6.93, 79.86)}
    means[(6.975, 79.875)] = 40.0
    means[(6.875, 79.825)] = 8.0  # not next to the 40: a second river
    crossings = pick_crossings(samples, means)
    assert [(c["river_lat"], c["river_lon"]) for c in crossings] == [(6.975, 79.875)]


def test_small_streams_are_not_crossings():
    samples = _samples((6.93, 79.86))
    means = {c: 4.9 for c in cells_around(6.93, 79.86)}
    assert pick_crossings(samples, means) == []


def test_neighbouring_cells_on_one_river_merge_into_the_larger():
    samples = _samples((6.93, 79.86), (6.98, 79.86))
    means = {c: None for s in samples for c in cells_around(s["lat"], s["lon"])}
    means[(6.925, 79.875)] = 30.0
    means[(6.975, 79.875)] = 50.0  # next to the 30
    crossings = pick_crossings(samples, means)
    assert [(c["river_lat"], c["mean_discharge_m3s"]) for c in crossings] == [(6.975, 50.0)]


def test_crossings_are_capped_and_kept_in_route_order():
    points = [(6.0 + i * 0.5, 80.0) for i in range(8)]  # far apart: 8 separate rivers
    samples = _samples(*points)
    means = {c: None for s in samples for c in cells_around(s["lat"], s["lon"])}
    for i, (la, lo) in enumerate(points):
        means[grid_cell(la, lo)] = 10.0 + i
    crossings = pick_crossings(samples, means, max_crossings=3)
    assert [c["mean_discharge_m3s"] for c in crossings] == [15.0, 16.0, 17.0]  # the largest three
    assert [c["km"] for c in crossings] == sorted(c["km"] for c in crossings)


# --- best day and the worst day -----------------------------------------------------


def test_best_day_is_the_lowest_worst_level_earliest_first():
    levels = {"2027-01-10": "Warning", "2027-01-11": "Watch", "2027-01-12": "Watch", "2027-01-13": "Severe"}
    assert best_day(levels) == {"date": "2027-01-11", "level": "Watch"}
    assert worst_day(levels) == {"date": "2027-01-13", "level": "Severe"}


def test_days_without_a_forecast_are_never_the_best_day():
    levels = {"2027-01-10": "Warning", "2027-01-11": None}
    assert best_day(levels) == {"date": "2027-01-10", "level": "Warning"}
    assert best_day({"2027-01-10": None}) is None and worst_day({}) is None


def test_regular_trip_always_looks_at_the_next_7_days():
    assert travel_window(TODAY + timedelta(days=30), TODAY + timedelta(days=31), True, TODAY) == (TODAY, TODAY + timedelta(days=6))
    assert travel_window(TODAY - timedelta(days=2), TODAY + timedelta(days=3), False, TODAY) == (TODAY, TODAY + timedelta(days=3))


# --- the outlook: forecast inside 7 days, history beyond ------------------------------


def _risk_days(start: date, levels: list[str]) -> list[dict]:
    return [
        {"date": (start + timedelta(days=i)).isoformat(), "level": lvl, "p2": 0.5, "p5": 0.1, "p20": 0.0,
         "closest_approach_pct": 80.0}
        for i, lvl in enumerate(levels)
    ]


CROSSINGS = [
    {"river_lat": 7.025, "river_lon": 80.125, "mean_discharge_m3s": 90.0, "km": 30.0},
    {"river_lat": 7.225, "river_lon": 80.525, "mean_discharge_m3s": 40.0, "km": 80.0},
]


@pytest.fixture
def mocked_route(monkeypatch):
    calls = {"risk": 0, "history": 0}

    async def fake_route(db, points, mode=None):
        return {"length_km": 95.0, "cells_checked": 120, "crossings": CROSSINGS, "unchecked": 0, "label": ROUTE_LABEL,
                "source": "straight", "note": "Road routing is not set up.", "attribution": None,
                "path": [list(p) for p in points]}

    async def fake_risk(db, lat, lon):
        calls["risk"] += 1
        levels = ["Low", "Watch", "Low", "Low", "Low", "Low", "Low"] if lat == 7.025 else ["Low", "Low", "Warning", "Low", "Low", "Low", "Low"]
        return {"days": _risk_days(TODAY, levels), "flood_levels": {"2": 100.0, "5": 150.0, "20": 200.0}}

    async def fake_history(db, lat, lon):
        calls["history"] += 1
        return {"monthly_max": {"2020-01": 150.0, "2021-01": 50.0, "2022-01": 120.0}, "level_2y": 100.0}

    monkeypatch.setattr(trip_plan, "route_crossings", fake_route)
    monkeypatch.setattr(trip_data, "cell_risk", fake_risk)
    monkeypatch.setattr(trip_data, "cell_history", fake_history)
    return calls


def _trip(start: date, end: date, **extra) -> tuple[Trip, list[TripStop]]:
    trip = Trip(id=1, user_id=1, name="Hill country", start_date=start, end_date=end, travel_mode="car",
                travelers=["adults"], alert_level="Warning", regular=False, **extra)
    stops = [
        TripStop(id=i, trip_id=1, position=i, name=n, lat=la, lon=lo, arrive=start, leave=end,
                 river_lat=la, river_lon=lo, river_candidates=[])
        for i, (n, (la, lo)) in enumerate([("Colombo", COLOMBO), ("Kandy", KANDY)], start=1)
    ]
    return trip, stops


@pytest.mark.asyncio
async def test_days_in_the_forecast_get_levels_best_day_and_worst_day(mocked_route):
    trip, stops = _trip(TODAY, TODAY + timedelta(days=3))
    out = await trip_plan.plan_outlook(None, trip, stops, TODAY)
    assert out["route"]["label"] == "Approximate route. Rivers on your actual road may differ."
    assert out["complete"] is True and out["unchecked_count"] == 0 and out["failed_count"] == 0
    assert out["forecast_days"] == [(TODAY + timedelta(days=i)).isoformat() for i in range(4)]
    assert out["day_levels"] == {
        "2027-01-10": "Low", "2027-01-11": "Watch", "2027-01-12": "Warning", "2027-01-13": "Low"}
    assert out["worst"] == {"date": "2027-01-12", "level": "Warning"}
    assert out["best_day"] == {"date": "2027-01-10", "level": "Low"}
    assert out["crossings"][0]["name"] == "River at km 30 from Colombo"
    assert out["days_beyond_forecast"] == 0 and out["history_title"] is None
    assert mocked_route["history"] == 0


@pytest.mark.asyncio
async def test_days_beyond_7_days_get_history_not_a_forecast(mocked_route):
    trip, stops = _trip(TODAY + timedelta(days=12), TODAY + timedelta(days=14))
    out = await trip_plan.plan_outlook(None, trip, stops, TODAY)
    assert out["forecast_days"] == [] and out["days_beyond_forecast"] == 3
    assert out["worst"] is None and out["best_day"] is None
    assert out["history_title"] == "How often these rivers flooded in this month"
    assert "not a forecast" in out["history_note"]
    assert out["crossings"][0]["history"] == [
        {"month": 1, "years_with_data": 3, "years_above_2y": 2, "first_year": 2020, "last_year": 2022}]
    assert mocked_route["risk"] == 0  # no forecast asked for days it cannot cover


@pytest.mark.asyncio
async def test_a_trip_across_the_7_day_edge_gets_both(mocked_route):
    trip, stops = _trip(TODAY + timedelta(days=5), TODAY + timedelta(days=8))
    out = await trip_plan.plan_outlook(None, trip, stops, TODAY)
    assert len(out["forecast_days"]) == 2 and out["days_beyond_forecast"] == 2
    assert out["crossings"][0]["history"] is not None and out["crossings"][0]["days"]


@pytest.mark.asyncio
async def test_route_fetch_batches_cells_and_is_cached(session_factory):
    points = [COLOMBO, (7.1, 80.1)]
    with respx.mock(assert_all_called=False) as mock:
        def answer(request):
            n = len(request.url.params["latitude"].split(","))
            flows = [[200.0] * 30 if i == 4 else [1.0] * 30 for i in range(n)]
            rows = [{"latitude": 0, "longitude": 0, "daily": {"river_discharge": f}} for f in flows]
            return httpx.Response(200, json=rows if n > 1 else rows[0])

        route = mock.get(settings.flood_api_url).mock(side_effect=answer)
        async with session_factory() as s:
            first = await trip_plan.route_crossings(s, points)
            calls = route.call_count
            second = await trip_plan.route_crossings(s, points)
    assert first["cells_checked"] > 25 and calls == -(-first["cells_checked"] // trip_plan.BATCH)
    assert route.call_count == calls  # the second look came from the cache
    assert first["crossings"] == second["crossings"] and first["crossings"]


@pytest.mark.asyncio
async def test_long_routes_are_refused_before_any_lookup(session_factory):
    async with session_factory() as s:
        with pytest.raises(trip_plan.RouteTooLongError):
            await trip_plan.route_crossings(s, [(6.0, 80.0), (12.0, 80.0)])


# --- checklist -------------------------------------------------------------------------


def test_checklist_follows_mode_and_people_and_is_marked_draft():
    data = trip_checklist.build("Warning", "walking", ["children", "pets"])
    assert data["reviewed"] is False and data["label"] == "Draft, waiting for expert review"
    titles = [s["title"] for s in data["sections"]]
    assert titles == ["For everyone", "For how you travel", "For children", "For pets"]
    assert trip_checklist.build(None, "car", [])["level"] == "Low"


# --- trip alerts ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("start", "end", "regular", "active"),
    [
        (TODAY + timedelta(days=6), TODAY + timedelta(days=8), False, True),  # day 7 is in the forecast
        (TODAY + timedelta(days=7), TODAY + timedelta(days=8), False, False),  # not yet
        (TODAY - timedelta(days=3), TODAY, False, True),  # last day
        (TODAY - timedelta(days=3), TODAY - timedelta(days=1), False, False),  # over
        (TODAY - timedelta(days=30), TODAY - timedelta(days=29), True, True),  # regular trips keep going
    ],
)
def test_trip_alerts_start_when_the_forecast_reaches_the_trip_and_stop_after_it(start, end, regular, active):
    assert alerts_active(start, end, regular, TODAY) is active


def test_levels_below_the_chosen_warning_level_count_as_low():
    assert at_or_above("Watch", "Warning") == "Low"
    assert at_or_above("Warning", "Warning") == "Warning"
    assert at_or_above("Severe", "Watch") == "Severe"
    assert at_or_above(None, "Watch") == "Low"


def test_route_highest_uses_the_threshold_and_the_earliest_day():
    days = _risk_days(TODAY, ["Watch", "Warning", "Warning"])
    window = [d["date"] for d in days]
    pick = trip_alert_service.route_highest([(CROSSINGS[1], days), (CROSSINGS[0], days)], window, "Warning")
    assert (pick["level"], pick["date"], pick["crossing"]["km"]) == ("Warning", "2027-01-11", 30.0)
    assert trip_alert_service.route_highest([(CROSSINGS[0], days[:1])], window, "Warning")["level"] == "Low"


@pytest_asyncio.fixture
async def plan_alert_trip(session_factory):
    async with session_factory() as s:
        user = User(email="ana@example.com", password_hash="x", telegram_chat_id="555")
        s.add(user)
        await s.flush()
        trip = Trip(user_id=user.id, name="Hill country", alerts_enabled=True, start_date=TODAY,
                    end_date=TODAY + timedelta(days=2), travel_mode="car", travelers=[], alert_level="Warning")
        s.add(trip)
        await s.flush()
        for i, (n, (la, lo)) in enumerate([("Colombo", COLOMBO), ("Kandy", KANDY)], start=1):
            s.add(TripStop(trip_id=trip.id, position=i, name=n, country_code="LK", lat=la, lon=lo, arrive=TODAY,
                           leave=TODAY + timedelta(days=2), river_lat=la, river_lon=lo, river_candidates=[]))
        await s.commit()
        return trip.id


async def _plan_check(session_factory, monkeypatch, levels: list[str], today: date, unchecked: int = 0):
    async def fake_route(db, points, mode=None):
        return {"length_km": 95.0, "cells_checked": 120, "crossings": CROSSINGS[:1], "unchecked": unchecked,
                "label": ROUTE_LABEL}

    async def fake_risk(db, lat, lon):
        return {"days": _risk_days(TODAY, levels)}

    monkeypatch.setattr(trip_alert_service, "route_crossings", fake_route)
    monkeypatch.setattr(trip_data, "cell_risk", fake_risk)
    with respx.mock(assert_all_called=False) as mock:
        sent = mock.post(f"{TELEGRAM}/sendMessage").mock(return_value=httpx.Response(200, json={"ok": True, "result": {}}))
        async with session_factory() as s:
            summary = await trip_alert_service.run_trip_alerts(s, today)
    return summary, [json.loads(c.request.content)["text"] for c in sent.calls]


@pytest.mark.asyncio
async def test_plan_trip_alert_starts_with_the_trip_name_and_follows_the_rules(session_factory, monkeypatch, plan_alert_trip):
    summary, texts = await _plan_check(session_factory, monkeypatch, ["Warning"] * 7, TODAY)
    assert summary["trip_alerts_sent"] == 1
    assert texts[0].startswith("Trip: Hill country\n")
    assert "km 30" in texts[0] and "Disaster Management Centre (DMC)" in texts[0]
    for item in trip_checklist.build("Warning", "car", [])["sections"][0]["items"]:
        assert item not in texts[0]  # the draft checklist is never sent
    _, texts = await _plan_check(session_factory, monkeypatch, ["Warning"] * 7, TODAY)
    assert texts == []  # no repeat
    summary, texts = await _plan_check(session_factory, monkeypatch, ["Watch"] * 7, TODAY)
    assert summary["trip_all_clears_sent"] == 1 and texts[0].startswith("Trip: Hill country")  # below Warning


@pytest.mark.asyncio
async def test_plan_trip_below_its_warning_level_sends_nothing(session_factory, monkeypatch, plan_alert_trip):
    summary, texts = await _plan_check(session_factory, monkeypatch, ["Watch"] * 7, TODAY)
    assert texts == [] and summary["trip_alerts_sent"] == 0


@pytest.mark.asyncio
async def test_plan_trip_alerts_switch_off_after_the_trip(session_factory, monkeypatch, plan_alert_trip):
    summary, texts = await _plan_check(session_factory, monkeypatch, ["Severe"] * 7, TODAY + timedelta(days=3))
    assert texts == [] and summary["trips_checked"] == 0
    async with session_factory() as s:
        trip = await s.get(Trip, plan_alert_trip)
        assert trip.alerts_enabled is False
        assert (await s.execute(select(TripAlertSent))).scalars().all() == []


@pytest.mark.asyncio
async def test_no_all_clear_while_rivers_on_the_route_are_unchecked(session_factory, monkeypatch, plan_alert_trip):
    summary, texts = await _plan_check(session_factory, monkeypatch, ["Warning"] * 7, TODAY)
    assert summary["trip_alerts_sent"] == 1
    summary, texts = await _plan_check(session_factory, monkeypatch, ["Low"] * 7, TODAY, unchecked=2)
    assert texts == [] and summary["trip_all_clears_sent"] == 0
    summary, texts = await _plan_check(session_factory, monkeypatch, ["Low"] * 7, TODAY, unchecked=0)
    assert summary["trip_all_clears_sent"] == 1


# --- road routes (OpenRouteService) ------------------------------------------------------

ORS_KEY = "ors-test-key-123456"
ORS_URL = "https://api.heigit.org/openrouteservice/v2/directions/driving-car/geojson"


def _road_answer(path: list[tuple[float, float]], km: float) -> httpx.Response:
    return httpx.Response(200, json={
        "type": "FeatureCollection",
        "features": [{"geometry": {"type": "LineString", "coordinates": [[lon, lat] for lat, lon in path]},
                      "properties": {"summary": {"distance": km * 1000, "duration": 3600}}}],
    })


def _flood_answer(request):
    n = len(request.url.params["latitude"].split(","))
    rows = [{"latitude": 0, "longitude": 0, "daily": {"river_discharge": [50.0] * 30}} for _ in range(n)]
    return httpx.Response(200, json=rows if n > 1 else rows[0])


@pytest.mark.asyncio
async def test_road_route_is_used_cached_and_attributed(session_factory, monkeypatch, caplog):
    monkeypatch.setattr(settings, "ors_api_key", SecretStr(ORS_KEY))
    bend = (7.25, 80.10)  # the road goes north first, unlike the straight line
    with respx.mock(assert_all_called=False) as mock:
        ors = mock.post(ORS_URL).mock(return_value=_road_answer([COLOMBO, bend, KANDY], 120.0))
        mock.get(settings.flood_api_url).mock(side_effect=_flood_answer)
        async with session_factory() as s:
            first = await trip_plan.route_crossings(s, [COLOMBO, KANDY], "car")
            second = await trip_plan.route_crossings(s, [COLOMBO, KANDY], "car")
    assert ors.call_count == 1  # the second look came from the cache
    assert ors.calls[0].request.headers["Authorization"] == ORS_KEY
    assert json.loads(ors.calls[0].request.content) == {"coordinates": [[COLOMBO[1], COLOMBO[0]], [KANDY[1], KANDY[0]]]}
    assert first["source"] == "road" and first["label"] == "Road route from OpenRouteService" and first["note"] is None
    assert first["length_km"] == 120.0 and [7.25, 80.1] in first["path"]
    assert "openrouteservice.org" in first["attribution"] and "OpenStreetMap" in first["attribution"]
    assert second == first
    assert ORS_KEY not in json.dumps(first) and ORS_KEY not in caplog.text


@pytest.mark.parametrize(
    ("answer", "note"),
    [
        (httpx.ReadTimeout("slow"), "did not answer in time"),
        (httpx.Response(429, json={"error": "Rate limit exceeded"}), "busy"),
        (httpx.Response(500, json={"error": "oops"}), "could not give a route"),
    ],
)
@pytest.mark.asyncio
async def test_routing_failures_fall_back_to_a_labelled_straight_line(session_factory, monkeypatch, caplog, answer, note):
    monkeypatch.setattr(settings, "ors_api_key", SecretStr(ORS_KEY))
    with respx.mock(assert_all_called=False) as mock:
        kwargs = {"side_effect": answer} if isinstance(answer, Exception) else {"return_value": answer}
        ors = mock.post(ORS_URL).mock(**kwargs)
        mock.get(settings.flood_api_url).mock(side_effect=_flood_answer)
        async with session_factory() as s:
            out = await trip_plan.route_crossings(s, [COLOMBO, KANDY], "car")
            again = await trip_plan.route_crossings(s, [COLOMBO, KANDY], "car")
    assert out["source"] == "straight"
    assert out["label"] == "Approximate route. Rivers on your actual road may differ."
    assert note in out["note"] and out["attribution"] is None
    assert out["path"] == [list(COLOMBO), list(KANDY)]
    assert again["source"] == "straight" and ors.call_count == 1  # a failing service is not asked again at once
    assert ORS_KEY not in caplog.text and ORS_KEY not in json.dumps(out)


@pytest.mark.asyncio
async def test_scheduled_trip_checks_ask_openrouteservice_once_per_week(session_factory, monkeypatch, plan_alert_trip):
    """Every 6-hourly alert check reuses the saved road route; only a week-old route is asked for again."""
    from app.db_models import ApiCache

    monkeypatch.setattr(settings, "ors_api_key", SecretStr(ORS_KEY))

    async def fake_risk(db, lat, lon):
        return {"days": _risk_days(TODAY, ["Low"] * 7)}

    monkeypatch.setattr(trip_data, "cell_risk", fake_risk)
    with respx.mock(assert_all_called=False) as mock:
        ors = mock.post(ORS_URL).mock(return_value=_road_answer([COLOMBO, (7.25, 80.10), KANDY], 120.0))
        mock.get(settings.flood_api_url).mock(side_effect=_flood_answer)
        mock.post(f"{TELEGRAM}/sendMessage").mock(return_value=httpx.Response(200, json={"ok": True, "result": {}}))
        for _ in range(4):  # a day of checks, every 6 hours
            async with session_factory() as s:
                await trip_alert_service.run_trip_alerts(s, TODAY)
        assert ors.call_count == 1
        # A week later the saved route is out of date, so it is asked for once more.
        async with session_factory() as s:
            for row in (await s.execute(select(ApiCache).where(ApiCache.key.like("road:%")))).scalars():
                row.fetched_at = utcnow() - timedelta(days=8)
            await s.commit()
        async with session_factory() as s:
            await trip_alert_service.run_trip_alerts(s, TODAY)
        assert ors.call_count == 2


@pytest.mark.asyncio
async def test_without_a_key_the_routing_service_is_never_called(session_factory):
    with respx.mock(assert_all_called=False) as mock:
        ors = mock.post(ORS_URL)
        mock.get(settings.flood_api_url).mock(side_effect=_flood_answer)
        async with session_factory() as s:
            out = await trip_plan.route_crossings(s, [COLOMBO, KANDY], "car")
    assert ors.call_count == 0
    assert out["source"] == "straight" and out["note"] == "Road routing is not set up."


def test_each_travel_mode_uses_its_own_profile():
    from app.services.ors import profile_for

    assert [profile_for(m) for m in ("car", "bus_train", "walking", "bike", None)] == [
        "driving-car", "driving-car", "foot-walking", "cycling-regular", "driving-car"]


def test_a_road_path_is_sampled_every_5_km_with_both_ends():
    from app.services.trip_route import resample_path

    path = [COLOMBO, (7.25, 80.10), KANDY]
    samples = resample_path(path)
    assert (samples[0]["lat"], samples[0]["lon"]) == COLOMBO
    assert (samples[-1]["lat"], samples[-1]["lon"]) == KANDY
    gaps = [haversine_km(a["lat"], a["lon"], b["lat"], b["lon"]) for a, b in zip(samples, samples[1:])]
    assert max(gaps) <= 5.01  # points are interpolated in lat/lon: within metres of 5 km


def test_more_than_6_rivers_are_counted_not_dropped():
    # Ten separate rivers along a line, each well apart from the others.
    samples = [{"lat": 7.025, "lon": 80.025 + i * 0.2, "km": i * 22.0, "leg": 0} for i in range(10)]
    means = {cell: (100.0 + i if cell == grid_cell(s["lat"], s["lon"]) else 0.0)
             for i, s in enumerate(samples) for cell in cells_around(s["lat"], s["lon"])}
    every = pick_crossings(samples, means, None)
    kept = pick_crossings(samples, means)
    assert len(every) == 10 and len(kept) == 6
    assert {c["mean_discharge_m3s"] for c in kept} == {104.0, 105.0, 106.0, 107.0, 108.0, 109.0}  # the largest


@pytest.mark.asyncio
async def test_unchecked_rivers_mean_no_overall_low_and_no_best_day(monkeypatch):
    async def fake_route(db, points, mode=None):
        return {"length_km": 95.0, "cells_checked": 120, "crossings": CROSSINGS, "unchecked": 3, "label": ROUTE_LABEL,
                "source": "road", "note": None, "attribution": "x", "path": [list(p) for p in points]}

    async def fake_risk(db, lat, lon):
        return {"days": _risk_days(TODAY, ["Low"] * 7)}

    monkeypatch.setattr(trip_plan, "route_crossings", fake_route)
    monkeypatch.setattr(trip_data, "cell_risk", fake_risk)
    trip, stops = _trip(TODAY, TODAY + timedelta(days=2))
    out = await trip_plan.plan_outlook(None, trip, stops, TODAY)
    assert out["unchecked_count"] == 3 and out["complete"] is False
    assert out["worst"] is None and out["best_day"] is None
    assert set(out["day_levels"].values()) == {"Low"}  # what the checked rivers say is still shown per river


@pytest.mark.asyncio
async def test_a_river_that_failed_to_load_means_no_overall_low(monkeypatch):
    async def fake_route(db, points, mode=None):
        return {"length_km": 95.0, "cells_checked": 120, "crossings": CROSSINGS, "unchecked": 0, "label": ROUTE_LABEL,
                "source": "road", "note": None, "attribution": "x", "path": [list(p) for p in points]}

    async def fake_risk(db, lat, lon):
        if lat == 7.225:
            from app.data_sources.openmeteo import OpenMeteoBusyError

            raise OpenMeteoBusyError("busy")
        return {"days": _risk_days(TODAY, ["Low"] * 7)}

    monkeypatch.setattr(trip_plan, "route_crossings", fake_route)
    monkeypatch.setattr(trip_data, "cell_risk", fake_risk)
    trip, stops = _trip(TODAY, TODAY + timedelta(days=2))
    out = await trip_plan.plan_outlook(None, trip, stops, TODAY)
    assert out["failed_count"] == 1 and out["complete"] is False and out["worst"] is None


@pytest.mark.asyncio
async def test_a_higher_level_still_shows_when_some_rivers_are_unchecked(monkeypatch):
    async def fake_route(db, points, mode=None):
        return {"length_km": 95.0, "cells_checked": 120, "crossings": CROSSINGS[:1], "unchecked": 2,
                "label": ROUTE_LABEL, "source": "road", "note": None, "attribution": "x", "path": []}

    async def fake_risk(db, lat, lon):
        return {"days": _risk_days(TODAY, ["Low", "Warning", "Low", "Low", "Low", "Low", "Low"])}

    monkeypatch.setattr(trip_plan, "route_crossings", fake_route)
    monkeypatch.setattr(trip_data, "cell_risk", fake_risk)
    trip, stops = _trip(TODAY, TODAY + timedelta(days=2))
    out = await trip_plan.plan_outlook(None, trip, stops, TODAY)
    assert out["worst"] == {"date": "2027-01-11", "level": "Warning"} and out["complete"] is False


# --- API: planner trips and share links -------------------------------------------------


async def _user(client, email: str) -> dict[str, str]:
    await client.post("/auth/signup", json={"email": email, "password": "a long password"})
    r = await client.post("/auth/signin", json={"email": email, "password": "a long password"})
    return {"X-CSRF-Token": r.json()["csrf_token"]}


def _plan_body(**extra) -> dict:
    start = date.today() + timedelta(days=1)
    return {
        "name": "Colombo to Kandy",
        "places": [
            {"name": "Colombo", "region": "Western", "country": "Sri Lanka", "country_code": "LK", "lat": COLOMBO[0], "lon": COLOMBO[1]},
            {"name": "Kandy", "region": "Central", "country": "Sri Lanka", "country_code": "LK", "lat": KANDY[0], "lon": KANDY[1]},
        ],
        "start_date": start.isoformat(),
        "end_date": (start + timedelta(days=2)).isoformat(),
        "travel_mode": "bus_train",
        "travelers": ["adults", "older"],
        "alert_level": "Warning",
        **extra,
    }


@pytest.mark.asyncio
async def test_plan_trip_is_created_and_its_plan_has_no_account_details(client, mocked_route):
    ana = await _user(client, "ana@example.com")
    r = await client.post("/trips/plan", json=_plan_body(), headers=ana)
    assert r.status_code == 201, r.text
    trip = r.json()
    assert trip["version"] == 2 and [s["name"] for s in trip["stops"]] == ["Colombo", "Kandy"]
    plan = (await client.get(f"/trips/{trip['id']}/plan")).json()
    assert plan["plan"]["route"]["label"] == "Approximate route. Rivers on your actual road may differ."
    assert plan["checklist"]["label"] == "Draft, waiting for expert review"
    assert "Disaster Management Centre" in plan["authority_line"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "change",
    [
        {"places": []},
        {"travel_mode": "plane"},
        {"alert_level": "Low"},
        {"travelers": ["aliens"]},
        {"end_date": (date.today() - timedelta(days=1)).isoformat()},
    ],
)
async def test_plan_trip_input_is_checked(client, change):
    ana = await _user(client, "ana@example.com")
    assert (await client.post("/trips/plan", json=_plan_body(**change), headers=ana)).status_code == 422


@pytest.mark.asyncio
async def test_share_link_is_read_only_has_no_account_details_and_expires(client, session_factory, mocked_route):
    ana = await _user(client, "ana@example.com")
    trip_id = (await client.post("/trips/plan", json=_plan_body(), headers=ana)).json()["id"]
    share = (await client.post(f"/trips/{trip_id}/share", headers=ana)).json()
    expires = date.fromisoformat(share["expires_at"][:10])
    assert expires == (utcnow() + timedelta(days=7)).date()

    client.cookies.clear()  # anyone with the link, signed out
    r = await client.get(f"/shared-trips/{share['token']}")
    assert r.status_code == 200
    body = r.text
    assert "ana@example.com" not in body and "telegram" not in body.lower() and '"id"' not in body
    assert r.json()["name"] == "Colombo to Kandy" and r.json()["shared"] is True
    assert (await client.post(f"/trips/{trip_id}/share")).status_code in (401, 403)  # still read-only

    async with session_factory() as s:  # 7 days later
        trip = await s.get(Trip, trip_id)
        trip.share_expires_at = utcnow() - timedelta(seconds=1)
        await s.commit()
    assert (await client.get(f"/shared-trips/{share['token']}")).status_code == 404


@pytest.mark.asyncio
async def test_a_new_share_link_replaces_the_old_and_turning_it_off_works(client, mocked_route):
    ana = await _user(client, "ana@example.com")
    trip_id = (await client.post("/trips/plan", json=_plan_body(), headers=ana)).json()["id"]
    first = (await client.post(f"/trips/{trip_id}/share", headers=ana)).json()["token"]
    second = (await client.post(f"/trips/{trip_id}/share", headers=ana)).json()["token"]
    assert (await client.get(f"/shared-trips/{first}")).status_code == 404
    assert (await client.get(f"/shared-trips/{second}")).status_code == 200
    assert (await client.delete(f"/trips/{trip_id}/share", headers=ana)).status_code == 204
    assert (await client.get(f"/shared-trips/{second}")).status_code == 404
    assert (await client.get("/shared-trips/not-a-real-token")).status_code == 404


@pytest.mark.asyncio
async def test_planner_settings_and_privacy(client, mocked_route):
    ana = await _user(client, "ana@example.com")
    trip_id = (await client.post("/trips/plan", json=_plan_body(), headers=ana)).json()["id"]
    r = await client.patch(f"/trips/{trip_id}", json={"regular": True, "alert_level": "Severe"}, headers=ana)
    assert r.json()["regular"] is True and r.json()["alert_level"] == "Severe"
    client.cookies.clear()
    bob = await _user(client, "bob@example.com")
    assert (await client.get(f"/trips/{trip_id}/plan")).status_code == 404
    assert (await client.post(f"/trips/{trip_id}/share", headers=bob)).status_code == 404
