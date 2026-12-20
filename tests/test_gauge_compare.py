"""Gauge comparison on fixed sample data. No live API calls."""

from datetime import date, timedelta

import pytest

from ml.pipeline.gauge_compare import (
    GaugeFileError,
    flood_agreement,
    gauge_peaks,
    plot,
    rank_cells,
    read_gauge_csv,
    render_markdown,
    score_cell,
)

START = date(2016, 4, 1)
DAYS = 90


def _series(peaks: dict[int, float], base: float = 1.0, shift: int = 0) -> dict[date, float]:
    """A daily series with triangular floods: day offset -> height, moved by `shift` days."""
    out = {}
    for i in range(DAYS):
        value = base
        for day, height in peaks.items():
            value += max(0.0, height - abs(i - (day + shift)) * height / 4)
        out[START + timedelta(days=i)] = round(value, 3)
    return out


GAUGE = _series({20: 5.0, 45: 3.0, 70: 8.0}, base=2.0)  # water level, metres


def _flow(shift: int = 0, scale: float = 100.0) -> dict[date, float]:
    """Discharge that follows the gauge, `shift` days later, in m³/s."""
    return {d: v * scale for d, v in _series({20: 5.0, 45: 3.0, 70: 8.0}, base=2.0, shift=shift).items()}


# --- reading the CSV -------------------------------------------------------------------


def test_reads_dates_and_readings_and_skips_blanks(tmp_path):
    path = tmp_path / "g.csv"
    path.write_text("date,level_m\n2016-05-14,7.5\n2016-05-15,\n\n2016-05-16,9.25\n", encoding="utf-8")
    assert read_gauge_csv(path) == {date(2016, 5, 14): 7.5, date(2016, 5, 16): 9.25}


def test_column_order_and_spreadsheet_bom_do_not_matter(tmp_path):
    path = tmp_path / "g.csv"
    path.write_text("\ufeffLevel,Date\n3.5,2016-05-14\n", encoding="utf-8")
    assert read_gauge_csv(path) == {date(2016, 5, 14): 3.5}


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("day,level\n2016-05-14,1\n", "'date' column"),
        ("date\n2016-05-14\n", "'date' column"),
        ("date,level\n14/05/2016,1\n", "Line 2: the date must be YYYY-MM-DD"),
        ("date,level\n2016-05-14,high\n", "Line 2: 'high' is not a number"),
        ("date,level\n2016-05-14,1\n2016-05-14,2\n", "Line 3: 2016-05-14 appears twice"),
        ("date,level\n2016-05-14,\n", "has no readings"),
    ],
)
def test_bad_csv_is_refused_with_the_line(tmp_path, text, message):
    path = tmp_path / "g.csv"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(GaugeFileError, match=message):
        read_gauge_csv(path)


def test_missing_file_is_refused(tmp_path):
    with pytest.raises(GaugeFileError, match="does not exist"):
        read_gauge_csv(tmp_path / "nope.csv")


# --- scoring ---------------------------------------------------------------------------


def test_gauge_peaks_are_the_highest_separate_floods():
    assert gauge_peaks(GAUGE) == [START + timedelta(days=d) for d in (20, 45, 70)]


def test_a_flat_record_has_no_peaks():
    assert gauge_peaks({START + timedelta(days=i): 2.0 for i in range(DAYS)}) == []


def test_the_falling_side_of_a_flood_is_not_a_peak():
    # One long flood that rises to day 20 and falls slowly for 30 days.
    gauge = {START + timedelta(days=i): (2.0 + i if i <= 20 else max(2.0, 22.0 - (i - 20) * 0.5))
             for i in range(DAYS)}
    assert gauge_peaks(gauge) == [START + timedelta(days=20)]


def test_a_cell_that_follows_the_gauge_scores_1_on_the_same_day():
    score = score_cell((6.925, 80.025), GAUGE, _flow())
    assert score.overlap_days == DAYS
    assert score.correlation == pytest.approx(1.0)
    assert score.best_lag == 0
    assert [p.lag_days for p in score.peaks] == [0, 0, 0]
    assert score.median_abs_peak_lag == 0


def test_units_do_not_matter_only_the_ups_and_downs():
    metres = score_cell((1, 1), GAUGE, _flow(scale=1.0))
    m3s = score_cell((1, 1), GAUGE, _flow(scale=250.0))
    assert metres.correlation == m3s.correlation


def test_a_cell_that_peaks_two_days_late_has_lag_plus_2():
    score = score_cell((6.975, 80.075), GAUGE, _flow(shift=2))
    assert score.best_lag == 2
    assert score.best_lag_correlation == pytest.approx(1.0)
    assert score.correlation < score.best_lag_correlation
    assert [p.lag_days for p in score.peaks] == [2, 2, 2]


def test_missing_model_days_are_skipped():
    flow = _flow()
    for i in range(0, DAYS, 3):
        flow[START + timedelta(days=i)] = None
    score = score_cell((1, 1), GAUGE, flow)
    assert score.overlap_days == DAYS - 30
    assert score.correlation == pytest.approx(1.0)


def test_too_little_overlap_gives_no_score():
    flow = {d: v for d, v in _flow().items() if d < START + timedelta(days=20)}
    score = score_cell((1, 1), GAUGE, flow)
    assert score.correlation is None
    assert "No result" in render_markdown("Test", GAUGE, [score])


def test_ranking_prefers_correlation_then_peak_timing():
    unrelated = {d: float(i % 7) for i, d in enumerate(sorted(GAUGE))}
    good = score_cell((6.925, 80.025), GAUGE, _flow())
    late = score_cell((6.975, 80.075), GAUGE, _flow(shift=2))
    poor = score_cell((6.975, 80.125), GAUGE, unrelated)
    assert [s.cell for s in rank_cells([poor, late, good])] == [
        (6.925, 80.025), (6.975, 80.075), (6.975, 80.125)
    ]


# --- output ----------------------------------------------------------------------------


def test_report_names_the_best_cell_and_warns_when_too_close_to_call():
    good = score_cell((6.925, 80.025), GAUGE, _flow())
    twin = score_cell((6.975, 80.075), GAUGE, _flow(scale=50.0))
    text = render_markdown("Kelani Ganga at Hanwella", GAUGE, [twin, good])
    assert "# Gauge comparison: Kelani Ganga at Hanwella" in text
    assert "**Best match:" in text
    assert "too close to call" in text
    assert "| Gauge peak | Gauge reading |" in text


def test_report_shows_lags_in_words():
    late = score_cell((6.975, 80.075), GAUGE, _flow(shift=2))
    text = render_markdown("Test", GAUGE, [late])
    assert "| +2 days |" in text
    assert "too close to call" not in text


def test_chart_is_saved_as_png(tmp_path):
    path = tmp_path / "g.png"
    plot("Test", GAUGE, {(6.925, 80.025): _flow(), (6.975, 80.075): _flow(shift=2)}, path)
    assert path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


# --- flood agreement -----------------------------------------------------------------

FLOOD_LEVEL = 6.0  # GAUGE is above 6 m around its day 20 and day 70 floods only


def test_flood_agreement_counts_hits_misses_and_false_alarms():
    flow = _flow()  # m³/s, 100 times the gauge
    a = flood_agreement(GAUGE, flow, FLOOD_LEVEL, cell_2y_level=600.0)  # same days as the gauge
    gauge_days = sum(v > FLOOD_LEVEL for v in GAUGE.values())
    assert (a.gauge_flood_days, a.hits, a.misses, a.false_alarm_days) == (gauge_days, gauge_days, 0, 0)
    assert a.score == 1.0


def test_a_cell_with_a_low_2_year_level_raises_false_alarms():
    a = flood_agreement(GAUGE, _flow(), FLOOD_LEVEL, cell_2y_level=400.0)  # the day 45 flood too
    assert a.misses == 0
    assert a.false_alarm_days > 0
    assert a.score < 1.0


def test_a_cell_with_a_high_2_year_level_misses_floods():
    a = flood_agreement(GAUGE, _flow(), FLOOD_LEVEL, cell_2y_level=900.0)  # only the day 70 flood
    assert 0 < a.hits < a.gauge_flood_days
    assert a.false_alarm_days == 0


def test_one_day_offset_still_counts_as_caught():
    a = flood_agreement(GAUGE, _flow(shift=1), FLOOD_LEVEL, cell_2y_level=600.0)
    assert a.misses == 0 and a.false_alarm_days == 0


def test_flood_agreement_decides_the_ranking_before_correlation():
    exact = score_cell((6.925, 80.025), GAUGE, _flow(), FLOOD_LEVEL, 400.0)  # false alarms
    good = score_cell((6.975, 80.075), GAUGE, _flow(), FLOOD_LEVEL, 600.0)
    assert exact.correlation == good.correlation
    assert [s.cell for s in rank_cells([exact, good])] == [(6.975, 80.075), (6.925, 80.025)]
    text = render_markdown("Test", GAUGE, [exact, good], FLOOD_LEVEL)
    assert "## Flood agreement (gauge flood level 6)" in text
    assert "**Best match: 6.975, 80.075**, with a flood agreement score of 1.000." in text


def test_without_a_flood_level_there_is_no_agreement_table():
    text = render_markdown("Test", GAUGE, [score_cell((1, 1), GAUGE, _flow())])
    assert "Flood agreement" not in text
    assert "with a rank correlation of 1.000" in text
