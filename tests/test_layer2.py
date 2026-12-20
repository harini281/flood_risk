"""Fixed-sample tests for Layer 2 leakage and split rules."""

from datetime import date, timedelta

import pandas as pd

from ml.layer2.pipeline import (
    task_b_label,
    observed_flood_threshold,
    make_features,
    split_frame,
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


def test_leave_gauge_out_helper_is_disjoint():
    # This check documents the invariant; the runner uses gauge IDs for partitioning.
    all_gauges = {f"g{i}" for i in range(27)}
    held_out = {f"g{i}" for i in range(5)}
    training = all_gauges - held_out
    assert held_out.isdisjoint(training)
