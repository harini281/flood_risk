"""Backtest logic on fixed sample data. No live API calls."""

from datetime import date, timedelta

import pytest

from app.risk.thresholds import InsufficientDataError, annual_maxima, gumbel_return_levels
from ml.pipeline.backtest import (
    BacktestPoint,
    backtest_point,
    level_for,
    plot,
    rain_vs_discharge,
    render_markdown,
)

LEVELS = {2: 100.0, 5: 150.0, 20: 200.0}
POINT = BacktestPoint("Test Ganga", "Testville", 6.5, 80.5)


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


# --- level_for ----------------------------------------------------------------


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


# --- backtest_point -------------------------------------------------------------


def _levels_for(dates, values) -> dict[int, float]:
    return gumbel_return_levels(annual_maxima(dates, values).values()).levels


def test_uses_the_same_flood_levels_as_the_live_system():
    dates, values = _history({})
    result = backtest_point(POINT, (6.5, 80.5), dates, values)
    assert result.levels == _levels_for(dates, values)
    assert result.years_used == 18


def test_window_is_10_may_to_10_june_inclusive():
    dates, values = _history({})
    result = backtest_point(POINT, (6.5, 80.5), dates, values)
    assert (result.days[0].day, result.days[-1].day) == (date(2017, 5, 10), date(2017, 6, 10))
    assert len(result.days) == 32


def test_first_day_reached_for_each_level():
    dates, values = _history({})
    lv = _levels_for(dates, values)
    flows = [20.0, lv[2] + 1, 20.0, lv[5] + 1, lv[20] + 1, 20.0]
    dates, values = _history(_window(*flows))

    result = backtest_point(POINT, (6.5, 80.5), dates, values)
    assert [d.level for d in result.days[:6]] == ["Low", "Watch", "Low", "Warning", "Severe", "Low"]
    assert result.first_day("Watch") == date(2017, 5, 11)
    assert result.first_day("Warning") == date(2017, 5, 13)
    assert result.first_day("Severe") == date(2017, 5, 14)


def test_a_higher_level_also_counts_as_reaching_the_lower_ones():
    dates, values = _history({})
    lv = _levels_for(dates, values)
    dates, values = _history(_window(20.0, 20.0, lv[20] + 50))
    result = backtest_point(POINT, (6.5, 80.5), dates, values)
    assert result.first_day("Watch") == result.first_day("Warning") == date(2017, 5, 12)


def test_levels_never_reached_and_peak_percentage():
    dates, values = _history({})
    lv = _levels_for(dates, values)
    peak = round(lv[2] * 0.3, 1)
    dates, values = _history(_window(10.0, peak, 12.0))

    result = backtest_point(POINT, (6.5, 80.5), dates, values)
    assert result.first_day("Watch") is None
    assert (result.peak.day, result.peak.discharge) == (date(2017, 5, 11), peak)
    assert result.peak_pct_of_2y == pytest.approx(30.0, abs=0.1)


def test_days_without_data_have_no_level_and_are_skipped():
    dates, values = _history({})
    lv = _levels_for(dates, values)
    dates, values = _history(_window(None, lv[2] + 1))
    result = backtest_point(POINT, (6.5, 80.5), dates, values)
    assert result.days[0].level is None
    assert result.first_day("Watch") == date(2017, 5, 11)


def test_too_little_history_raises():
    dates = [f"2016-{m:02d}-01" for m in range(1, 13)]
    with pytest.raises(InsufficientDataError):
        backtest_point(POINT, (6.5, 80.5), dates, [1.0] * 12)


# --- output -----------------------------------------------------------------------


def _results():
    dates, values = _history({})
    lv = _levels_for(dates, values)
    reached = backtest_point(POINT, (6.5, 80.5), *_history(_window(20.0, lv[5] + 1)))
    missed = backtest_point(
        BacktestPoint("Other Ganga", "Elsewhere", 6.1, 80.1), (6.1, 80.1), *_history(_window(30.0))
    )
    return [reached, missed]


def test_results_markdown_has_a_table_per_point_and_the_limits():
    text = render_markdown(_results())
    assert "## Test Ganga near Testville" in text
    assert "## Other Ganga near Elsewhere" in text
    assert "| Watch (above 2 year level) | 11 May 2017 |" in text
    assert "| Warning (above 5 year level) | 11 May 2017 |" in text
    assert text.count("| Severe (above 20 year level) | not reached |") == 2
    assert "no archived ensemble forecasts" in text
    assert "![Daily discharge against the flood levels, with rainfall](backtest_may2017.png)" in text


def test_chart_is_saved_as_png(tmp_path):
    path = tmp_path / "chart.png"
    plot(_results(), path)
    assert path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


# --- rainfall -----------------------------------------------------------------------

RAIN = {date(2017, 5, 20) + timedelta(days=i): mm for i, mm in enumerate(
    [5.0, 6.0, 4.0, 8.0, 10.0, 120.0, 95.0, 30.0, 12.0, 9.0, 7.0, None]
)}


def _rain_result():
    dates, values = _history({})
    lv = _levels_for(dates, values)
    flows = [40.0] * 15 + [41.0, 44.0, 46.0]  # 10 to 27 May: flat while it pours
    result = backtest_point(POINT, (6.5, 80.5), *_history(_window(*flows)), rain_mm=RAIN)
    return result, lv


def test_rain_vs_discharge_sentence():
    result, _ = _rain_result()
    assert rain_vs_discharge(result) == (
        "Rain on 25 and 26 May: 120.0 and 95.0 mm. Wettest day from 20 to 31 May: 25 May, 120.0 mm. "
        "Discharge went from 40.0 m³/s on 24 May to 46.0 m³/s on 27 May (+15%)."
    )


def test_wettest_day_ignores_missing_rain():
    result, _ = _rain_result()
    assert result.wettest_day == (date(2017, 5, 25), 120.0)


def test_markdown_has_summary_with_peak_percentage_and_a_daily_rain_table():
    result, lv = _rain_result()
    text = render_markdown([result])
    pct = f"{46.0 / lv[2] * 100:.1f}%"
    assert "| Peak as % of 2 year level |" in text
    assert f"| 46.0 | 27 May | {pct} | not reached | not reached | not reached |" in text
    assert "| Day | Rain (mm) | Discharge (m³/s) | % of 2 year level | Level |" in text
    assert "| 25 May | 120.0 | 41.0 |" in text
    assert "| 31 May | no data |" in text  # missing rain is shown, not hidden
    daily = [line for line in text.splitlines() if line.startswith("| ") and " May |" in line[:10]]
    assert len(daily) == 12  # 20 to 31 May


def test_chart_with_rain_is_saved_as_png(tmp_path):
    result, _ = _rain_result()
    path = tmp_path / "chart.png"
    plot([result, _results()[1]], path)
    assert path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
