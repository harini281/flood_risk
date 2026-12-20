"""Fixed-sample tests for Layer 2 leakage and split rules."""

from datetime import date, timedelta

import pandas as pd

import numpy as np

from ml.layer2.evaluate import choose_holdout, fit_and_score, split_of, task_b_frame_labels
from ml.layer2.pipeline import (
    choose_scale_safe_cell,
    make_features,
    observed_flood_threshold,
    split_frame,
    task_b_label,
    training_correlation,
)


def _days(start: date, count: int):
    return [(start + timedelta(days=i)).isoformat() for i in range(count)]


def test_observed_flood_threshold_uses_training_only():
    # Annual maxima require 300 valid days; add 18 training years plus test years.
    gauge = {}
    for i in range(18):
        for j in range(300):
            d = date(1997 + i, 1, 1) + timedelta(days=j)
            gauge[d.isoformat()] = 100.0 + i
    for i in range(5):
        for j in range(300):
            d = date(2018 + i, 1, 1) + timedelta(days=j)
            gauge[d.isoformat()] = 1000.0
    threshold = observed_flood_threshold(gauge)
    assert threshold < 300
    assert threshold == observed_flood_threshold({d: v for d, v in gauge.items() if d[:4] <= "2014"})


def test_task_b_looks_only_at_lead_days():
    days = _days(date(2020, 1, 1), 6)
    gauge = {d: 1.0 for d in days}
    gauge[days[2]] = 10.0
    labels = task_b_label(gauge, 5.0)
    assert labels[days[0]] is True  # t+1..t+3 contains day 2
    assert labels[days[1]] is True
    assert labels[days[2]] is False
    assert labels[days[3]] is False


def test_features_never_use_future_glofas_or_rain():
    days = _days(date(2020, 1, 1), 15)
    gauge = {d: 1.0 for d in days}
    glofas = {d: float(i) for i, d in enumerate(days)}
    rain = {d: float(i) for i, d in enumerate(days)}
    frame = make_features(gauge, glofas, rain, 1000.0, {2: 10.0, 5: 12.0, 20: 15.0})
    assert not frame.empty
    # The first complete feature row is day t; it must contain t-7 through t only.
    row = frame.loc[days[7]]
    assert row["glofas_t_minus_0"] == 7.0
    assert row["glofas_t_minus_7"] == 0.0
    assert row["rain_1d"] == 7.0


def test_time_splits_do_not_overlap():
    days = _days(date(1997, 1, 1), 100)
    index = pd.to_datetime(days)
    frame = pd.DataFrame({"x": range(len(days))}, index=index)
    # The helper is calendar-based, so make a date-realistic index for this check.
    frame.index = pd.date_range("1997-01-01", periods=100, freq="YS")
    train, valid, test = split_frame(frame)
    assert not set(train.index).intersection(valid.index)
    assert not set(train.index).intersection(test.index)
    assert not set(valid.index).intersection(test.index)


def test_leave_gauges_out_sets_share_no_gauge():
    ids = [f"0{i:07d}" for i in range(28)]
    held_out = choose_holdout(ids, 5)
    assert len(held_out) == 5
    assert set(held_out) <= set(ids)
    assert set(held_out).isdisjoint(set(ids) - set(held_out))
    assert held_out == choose_holdout(list(reversed(ids)), 5)  # fixed, whatever the list order


def test_task_b_labels_never_cross_a_split_boundary():
    days = _days(date(2014, 12, 20), 30)  # spans the end of training into validation
    gauge = {d: 1.0 for d in days}
    gauge["2015-01-01"] = 10.0  # a validation-year flood
    labels = task_b_frame_labels(gauge, 5.0)
    assert labels["2014-12-28"] is False  # t+1..t+3 = 29-31 Dec, all training
    for d in ("2014-12-29", "2014-12-30", "2014-12-31"):
        assert labels[d] is None  # would see 2015: dropped, not labelled
    assert labels["2015-01-01"] is False  # its own flood is not in t+1..t+3
    assert labels[days[-1]] is None  # lead days not observed


def test_split_years():
    assert split_of("2014-12-31") == "train"
    assert split_of("2015-01-01") == split_of("2017-12-31") == "valid"
    assert split_of("2018-01-01") == split_of("2022-12-31") == "test"


def test_cell_match_ignores_years_after_training():
    days = _days(date(2010, 1, 1), 365 * 7)
    gauge = {d: float(i % 50) for i, d in enumerate(days)}
    good = {d: v * 2 for d, v in gauge.items()}  # follows the gauge in every year
    for d in gauge:  # after training, the gauge does something no cell shows
        if d >= "2015-01-01":
            gauge[d] = 1000.0 - gauge[d]
    assert training_correlation(gauge, good) > 0.99


def _frame_for(site: str, flood_years: set[int]) -> pd.DataFrame:
    rng = np.random.default_rng(int(site))
    days = pd.date_range("1997-01-01", "2022-12-31", freq="D")
    x = rng.normal(size=len(days))
    flood = np.array([d.year in flood_years and d.dayofyear % 40 == 0 for d in days])
    frame = pd.DataFrame({"feature": x + flood * 5, "drainage_area_km2": 1000.0}, index=days.strftime("%Y-%m-%d"))
    frame["y_A"] = flood.astype(float)
    frame["y_B"] = flood.astype(float)
    frame["baseline"] = (frame["feature"] > 3).astype(float)
    frame["split"] = [split_of(d) for d in frame.index]
    frame["site_id"] = site
    return frame


def test_held_out_gauges_are_only_scored_never_trained_on():
    every_year = set(range(1997, 2023))
    data = pd.concat([_frame_for("1", every_year), _frame_for("2", every_year), _frame_for("3", every_year)])
    result = fit_and_score("Leave gauges out", "A", data, ["1", "2"], ["3"])
    assert set(result.per_gauge.site_id) == {"3"}
    assert result.test_rows == len(data[(data.site_id == "3") & (data.split == "test")])
    standard = fit_and_score("Standard (time split)", "A", data, ["1", "2", "3"], ["1", "2", "3"])
    assert standard.test_rows == len(data[data.split == "test"])
    assert 0.0 <= standard.brier <= 1.0


def test_cell_matching_keeps_a_plausible_correlation_winner():
    winner = {"cell": [1, 1], "correlation": 0.95, "glofas_2y": 20.0}
    bigger = {"cell": [1, 2], "correlation": 0.94, "glofas_2y": 100.0}
    assert choose_scale_safe_cell([bigger, winner], 100.0) == (winner, "correlation")


def test_cell_matching_replaces_a_side_stream_with_a_near_equal_main_river_cell():
    side = {"cell": [1, 1], "correlation": 0.94, "glofas_2y": 2.0}
    main = {"cell": [1, 2], "correlation": 0.93, "glofas_2y": 900.0}
    closer_size = {"cell": [1, 3], "correlation": 0.92, "glofas_2y": 1100.0}
    weak = {"cell": [1, 4], "correlation": 0.50, "glofas_2y": 1000.0}
    assert choose_scale_safe_cell([side, main, closer_size, weak], 1000.0) == (
        closer_size, "correlation_scale_safe")


def test_cell_matching_keeps_and_flags_a_side_stream_with_no_replacement():
    side = {"cell": [1, 1], "correlation": 0.94, "glofas_2y": 2.0}
    too_weak = {"cell": [1, 2], "correlation": 0.80, "glofas_2y": 900.0}
    unsized = {"cell": [1, 3], "correlation": 0.93, "glofas_2y": None}
    assert choose_scale_safe_cell([side, too_weak, unsized], 1000.0) == (
        side, "correlation_severe_mismatch")


def test_baseline_uses_glofas_on_day_t_only():
    days = _days(date(2020, 1, 1), 15)
    glofas = {d: 1.0 for d in days}
    glofas[days[9]] = 50.0  # day 9 above the 2 year level
    frame = make_features({d: 1.0 for d in days}, glofas, {d: 0.0 for d in days}, 1000.0, {2: 10.0, 5: 12.0, 20: 15.0})
    baseline = frame["glofas_t_minus_0"] > 10.0
    assert list(baseline[baseline].index) == [days[9]]
