"""Backtest logic on fixed sample data. No live API calls."""

from dataclasses import replace
from datetime import date, timedelta

import pytest

from app.risk.thresholds import InsufficientDataError, annual_maxima, gumbel_return_levels
from ml.pipeline.backtest import (
    EventsFileError,
    DayResult,
    Event,
    EventResult,
    backtest_event,
    level_for,
    load_events,
    parse_events,
    plot,
    rain_vs_discharge,
    render_markdown,
    write_outputs,
)

LEVELS = {2: 100.0, 5: 150.0, 20: 200.0}
EVENT = Event(
    id="test_may2017",
    name="Test floods",
    river="Test Ganga",
    place="Testville",
    lat=6.5,
    lon=80.5,
    start=date(2017, 5, 10),
    end=date(2017, 6, 10),
    flood_periods=((date(2017, 5, 25), date(2017, 5, 26)),),
)
CONTROL = replace(EVENT, id="test_control", name="Test low flow", flood_periods=(), control=True)


def _peak(year: int) -> float:
    # 2017 peaks in July far above anything a test puts in May to June, so the
    # window values never change the 2017 annual maximum, and so never the levels.
    return 1000.0 if year == 2017 else 80.0 + (year - 2000) * 10


def _history(window: dict[str, float | None]) -> tuple[list[str], list[float | None]]:
    """Daily data 2000 to 2017: a different peak each 1 July, plus `window` values in 2017."""
    dates, values = [], []
    day = date(2000, 1, 1)
    while day <= date(2017, 12, 31):
        text = day.isoformat()
        is_peak = day.month == 7 and day.day == 1
        dates.append(text)
        values.append(window[text] if text in window else (_peak(day.year) if is_peak else 20.0))
        day += timedelta(days=1)
    return dates, values


def _window(*flows: float | None, start: date = date(2017, 5, 10)) -> dict[str, float | None]:
    return {(start + timedelta(days=i)).isoformat(): f for i, f in enumerate(flows)}


def _levels_for(dates, values) -> dict[int, float]:
    return gumbel_return_levels(annual_maxima(dates, values).values()).levels


LV = _levels_for(*_history({}))


# --- the events file ----------------------------------------------------------------


def test_events_file_loads():
    events = load_events()
    ids = [e.id for e in events]
    assert len(ids) == len(set(ids)) == 10
    for e in events:
        assert date(1997, 1, 1) <= e.start < e.end <= date(2022, 12, 31)
        assert all(e.start <= s <= x <= e.end for s, x in e.flood_periods)
    assert {e.river for e in events} == {"Kalu Ganga", "Gin Ganga", "Nilwala Ganga", "Kelani Ganga", "Rhine"}
    assert [e.id for e in events if e.control] == ["nov2011_rhine_cologne_low_flow"]


def test_may2017_events_are_unchanged():
    may = [e for e in load_events() if e.group == "may2017"]
    assert [(e.river, e.place, e.lat, e.lon) for e in may] == [
        ("Kalu Ganga", "Ratnapura", 6.675003, 80.375),
        ("Kalu Ganga", "Kalutara", 6.575, 79.975),
        ("Gin Ganga", "Baddegama", 6.175003, 80.17502),
        ("Nilwala Ganga", "Akuressa", 6.0750046, 80.475006),
    ]
    for e in may:
        assert (e.start, e.end) == (date(2017, 5, 10), date(2017, 6, 10))
        assert e.flood_periods == ((date(2017, 5, 25), date(2017, 5, 26)),)
        assert e.rain == (date(2017, 5, 20), date(2017, 5, 31))


def test_both_hanwella_cells_are_run_for_may_2016():
    cells = {(e.lat, e.lon) for e in load_events() if e.id.startswith("may2016_kelani")}
    assert cells == {(6.925, 80.025), (6.975, 80.075)}


def _raw(**changes):
    event = {"id": "x", "name": "n", "river": "r", "place": "p", "lat": 1, "lon": 2,
             "start": "2010-01-01", "end": "2010-01-31", "flood_periods": [["2010-01-05", "2010-01-06"]]}
    return {"events": [{**event, **changes}]}


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"start": "1996-12-01"}, "within 1997 to 2022"),
        ({"end": "2023-01-01"}, "within 1997 to 2022"),
        ({"start": "2010-02-01"}, "starts after it ends"),
        ({"flood_periods": [["2010-02-05", "2010-02-06"]]}, "outside the window"),
        ({"control": True}, "control event cannot have flood periods"),
        ({"start": "1 May"}, "not a YYYY-MM-DD date"),
        ({"lat": None}, ""),
    ],
)
def test_bad_events_are_refused(changes, message):
    with pytest.raises((EventsFileError, TypeError), match=message):
        parse_events(_raw(**changes))


def test_missing_field_and_duplicate_ids_are_refused():
    raw = _raw()
    del raw["events"][0]["river"]
    with pytest.raises(EventsFileError, match="has no river"):
        parse_events(raw)
    raw = _raw()
    raw["events"].append(raw["events"][0])
    with pytest.raises(EventsFileError, match="Two events"):
        parse_events(raw)


# --- level_for -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("discharge", "expected"),
    [
        (0.0, "Low"),
        (100.0, "Low"),  # equal to the 2 year level is not above it
        (100.1, "Watch"),
        (150.0, "Watch"),
        (150.1, "Warning"),
        (200.0, "Warning"),
        (200.1, "Severe"),
        (None, None),
    ],
)
def test_level_for(discharge, expected):
    assert level_for(discharge, LEVELS) == expected


# --- backtest_event ----------------------------------------------------------------


def test_uses_the_same_flood_levels_as_the_live_system():
    result = backtest_event(EVENT, (6.5, 80.5), *_history({}))
    assert result.levels == LV
    assert result.years_used == 18


def test_window_is_the_events_start_to_end_inclusive():
    result = backtest_event(EVENT, (6.5, 80.5), *_history({}))
    assert (result.days[0].day, result.days[-1].day) == (date(2017, 5, 10), date(2017, 6, 10))
    assert len(result.days) == 32


def test_flood_above_the_2_year_level_is_detected_on_the_right_day():
    flows = [20.0, LV[2] + 1, 20.0, LV[5] + 1, LV[20] + 1, 20.0]
    result = backtest_event(EVENT, (6.5, 80.5), *_history(_window(*flows)))
    assert [d.level for d in result.days[:6]] == ["Low", "Watch", "Low", "Warning", "Severe", "Low"]
    assert result.first_day("Watch") == date(2017, 5, 11)
    assert result.first_day("Warning") == date(2017, 5, 13)
    assert result.first_day("Severe") == date(2017, 5, 14)


def test_a_higher_level_also_counts_as_reaching_the_lower_ones():
    result = backtest_event(EVENT, (6.5, 80.5), *_history(_window(20.0, 20.0, LV[20] + 50)))
    assert result.first_day("Watch") == result.first_day("Warning") == date(2017, 5, 12)


def test_levels_never_reached_and_peak_percentage():
    peak = round(LV[2] * 0.3, 1)
    result = backtest_event(EVENT, (6.5, 80.5), *_history(_window(10.0, peak, 12.0)))
    assert result.first_day("Watch") is None
    assert (result.peak.day, result.peak.discharge) == (date(2017, 5, 11), peak)
    assert result.peak_pct_of_2y == pytest.approx(30.0, abs=0.1)


def test_days_without_data_have_no_level_and_are_skipped():
    result = backtest_event(EVENT, (6.5, 80.5), *_history(_window(None, LV[2] + 1)))
    assert result.days[0].level is None
    assert result.first_day("Watch") == date(2017, 5, 11)


def test_too_little_history_raises():
    dates = [f"2016-{m:02d}-01" for m in range(1, 13)]
    with pytest.raises(InsufficientDataError):
        backtest_event(EVENT, (6.5, 80.5), dates, [1.0] * 12)


def test_negative_control_stays_low():
    # A dry month: steady low flow with small wiggles, far under the 2 year level.
    flows = [15.0 + (i % 4) for i in range(32)]
    result = backtest_event(CONTROL, (6.5, 80.5), *_history(_window(*flows)))
    assert result.stayed_low
    assert all(d.level == "Low" for d in result.days)
    assert result.first_day("Watch") is None
    assert result.rise_ratio is None  # no flood dates to check
    assert "Negative control" in render_markdown([result])
    assert "stayed Low on every day" in render_markdown([result])


def test_a_control_that_floods_is_flagged():
    result = backtest_event(CONTROL, (6.5, 80.5), *_history(_window(20.0, LV[2] + 1)))
    assert not result.stayed_low
    assert "left Low on some days" in render_markdown([result])


def test_rise_on_the_flood_dates_is_measured_against_the_window_median():
    flows = [20.0] * 15 + [80.0, 60.0]  # 25 May is 4 times the usual 20
    result = backtest_event(EVENT, (6.5, 80.5), *_history(_window(*flows)))
    assert result.rise_ratio == 4.0
    assert result.clear_rise is True


def test_flat_discharge_on_the_flood_dates_is_reported_as_no_clear_rise():
    result = backtest_event(EVENT, (6.5, 80.5), *_history({}))  # 20 every day
    assert result.rise_ratio == 1.0
    assert result.clear_rise is False
    text = render_markdown([result])
    assert "no clear rise" in text
    assert "| ×1.0, no clear rise |" in text


# --- output ------------------------------------------------------------------------


def _results():
    reached = backtest_event(EVENT, (6.5, 80.5), *_history(_window(20.0, LV[5] + 1)))
    missed = backtest_event(
        replace(EVENT, id="other", river="Other Ganga", place="Elsewhere"),
        (6.1, 80.1), *_history(_window(30.0)),
    )
    return [reached, missed]


def test_results_markdown_has_one_summary_table_and_a_section_per_event():
    text = render_markdown(_results())
    assert text.count("## All events") == 1
    assert "| Event | River cell | 2 / 5 / 20 year levels (m³/s) |" in text
    assert "### Test Ganga near Testville" in text
    assert "### Other Ganga near Elsewhere" in text
    assert "| Watch (above 2 year level) | 11 May 2017 |" in text
    assert "| Warning (above 5 year level) | 11 May 2017 |" in text
    assert text.count("| Severe (above 20 year level) | never reached |") == 2
    assert "no archived ensemble forecasts" in text
    assert "![Test floods: Test Ganga near Testville](backtest/test_may2017.png)" in text


def test_each_event_gets_its_own_plot_and_a_group_gets_a_combined_one(tmp_path):
    results = _results()
    grouped = [replace(r, event=replace(r.event, group="g")) for r in results]
    write_outputs(grouped + [backtest_event(CONTROL, (6.5, 80.5), *_history({}))], tmp_path)
    for name in ("test_may2017", "other", "test_control"):
        assert (tmp_path / "backtest" / f"{name}.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert (tmp_path / "backtest_g.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert "## All events" in (tmp_path / "results.md").read_text(encoding="utf-8")


# --- rainfall (May 2017 style) --------------------------------------------------------

RAIN = {date(2017, 5, 20) + timedelta(days=i): mm for i, mm in enumerate(
    [5.0, 6.0, 4.0, 8.0, 10.0, 120.0, 95.0, 30.0, 12.0, 9.0, 7.0, None]
)}
RAIN_EVENT = replace(EVENT, rain=(date(2017, 5, 20), date(2017, 5, 31)))


def _rain_result():
    flows = [40.0] * 15 + [41.0, 44.0, 46.0]  # 10 to 27 May: flat while it pours
    return backtest_event(RAIN_EVENT, (6.5, 80.5), *_history(_window(*flows)), rain_mm=RAIN)


def test_rain_vs_discharge_sentence_is_unchanged_for_may_2017():
    assert rain_vs_discharge(_rain_result()) == (
        "Rain on 25 and 26 May: 120.0 and 95.0 mm. Wettest day from 20 to 31 May: 25 May, 120.0 mm. "
        "Discharge went from 40.0 m³/s on 24 May to 46.0 m³/s on 27 May (+15%)."
    )


def test_wettest_day_ignores_missing_rain():
    assert _rain_result().wettest_day == (date(2017, 5, 25), 120.0)


def test_markdown_has_the_peak_percentage_and_a_daily_rain_table():
    text = render_markdown([_rain_result()])
    pct = f"{46.0 / LV[2] * 100:.1f}%"
    assert "| Peak as % of 2 year level |" in text
    assert f"| 46.0 | 27 May 2017 | {pct} |" in text
    assert "| Day | Rain (mm) | Discharge (m³/s) | % of 2 year level | Level |" in text
    assert "| 25 May | 120.0 | 41.0 |" in text
    assert "| 31 May | no data |" in text  # missing rain is shown, not hidden
    daily = [line for line in text.splitlines() if line.startswith("| ") and " May |" in line[:10]]
    assert len(daily) == 12  # 20 to 31 May


def test_chart_with_rain_is_saved_as_png(tmp_path):
    path = tmp_path / "chart.png"
    plot([_rain_result(), _results()[1]], path)
    assert path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_replay_export_rows_follow_the_backtest_levels():
    from ml.pipeline.replay_export import LABEL, replay_payload

    event = Event(
        id="t", name="Test flood", river="Test river", place="Test town", lat=1.0, lon=2.0,
        start=date(2020, 5, 1), end=date(2020, 5, 3), flood_periods=((date(2020, 5, 2), date(2020, 5, 2)),),
    )
    levels = {2: 100.0, 5: 200.0, 20: 300.0}
    days = [DayResult(date(2020, 5, 1), 50.0, "Low"), DayResult(date(2020, 5, 2), 250.0, "Warning"), DayResult(date(2020, 5, 3), None, None)]
    r = EventResult(event, 1.0, 2.0, levels, 26, days, {date(2020, 5, 2): 80.0})
    p = replay_payload(r)
    assert p["label"] == LABEL == "REPLAY: historical model data"
    assert [d["level"] for d in p["days"]] == ["Low", "Warning", None]
    assert p["days"][1] == {"date": "2020-05-02", "discharge": 250.0, "pct_2y": 250.0, "level": "Warning", "rain_mm": 80.0}
    assert p["days"][2]["pct_2y"] is None
    assert p["known_flood_periods"] == [["2020-05-02", "2020-05-02"]]
    assert "not gauge readings" in p["source"]
