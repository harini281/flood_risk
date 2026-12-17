import pytest

from app.risk.levels import (
    LOW,
    SEVERE,
    WARNING,
    WATCH,
    classify,
    closest_approach_pct,
    exceedance_probabilities,
    explain,
)

LEVELS = {2: 100.0, 5: 200.0, 20: 300.0}


# --- exceedance_probabilities ---------------------------------------------


def test_exceedance_counts_share_of_members_above_each_level():
    members = [50, 150, 250, 350, 99]  # 3 > 100, 2 > 200, 1 > 300
    p = exceedance_probabilities(members, LEVELS)
    assert p == {2: pytest.approx(0.6), 5: pytest.approx(0.4), 20: pytest.approx(0.2)}


def test_value_equal_to_level_does_not_count_as_exceeding():
    p = exceedance_probabilities([100.0, 200.0, 300.0], LEVELS)
    assert p == {2: pytest.approx(2 / 3), 5: pytest.approx(1 / 3), 20: 0.0}


def test_fifty_members_give_two_percent_steps():
    members = [500.0] * 15 + [0.0] * 35
    p = exceedance_probabilities(members, LEVELS)
    assert p[2] == pytest.approx(0.30)


def test_empty_member_list_raises():
    with pytest.raises(ValueError, match="No ensemble members"):
        exceedance_probabilities([], LEVELS)


# --- classify: rule boundaries ---------------------------------------------


def test_severe_at_exactly_030_p20():
    assert classify(1.0, 1.0, 0.30) == SEVERE


def test_just_below_severe_falls_to_warning():
    assert classify(1.0, 1.0, 0.29) == WARNING


def test_warning_at_exactly_060_p2():
    assert classify(0.60, 0.0, 0.0) == WARNING


def test_just_below_060_p2_is_watch():
    assert classify(0.59, 0.0, 0.0) == WATCH


def test_warning_at_exactly_030_p5():
    assert classify(0.30, 0.30, 0.0) == WARNING


def test_just_below_030_p5_is_watch():
    assert classify(0.30, 0.29, 0.0) == WATCH


def test_watch_at_exactly_030_p2():
    assert classify(0.30, 0.0, 0.0) == WATCH


def test_just_below_030_p2_is_low():
    assert classify(0.29, 0.0, 0.0) == LOW


def test_all_zero_is_low():
    assert classify(0.0, 0.0, 0.0) == LOW


# --- classify: order of checks ---------------------------------------------


def test_severe_wins_over_warning():
    # Warning conditions are also met, but Severe is checked first.
    assert classify(0.90, 0.80, 0.30) == SEVERE


def test_warning_wins_over_watch():
    assert classify(0.70, 0.0, 0.0) == WARNING


# --- explain ----------------------------------------------------------------


def test_explain_example_from_spec():
    assert explain(WARNING, 0.64, 0.10, 0.0) == "Warning: 64% of forecasts exceed the 2 year flood level"


def test_explain_warning_triggered_by_5_year_level():
    assert explain(WARNING, 0.40, 0.34, 0.0) == "Warning: 34% of forecasts exceed the 5 year flood level"


def test_explain_severe_mentions_20_year_level():
    assert explain(SEVERE, 1.0, 0.9, 0.42) == "Severe: 42% of forecasts exceed the 20 year flood level"


def test_explain_watch_and_low():
    assert explain(WATCH, 0.36, 0.0, 0.0) == "Watch: 36% of forecasts exceed the 2 year flood level"
    assert explain(LOW, 0.0, 0.0, 0.0) == "Low: 0% of forecasts exceed the 2 year flood level"


def test_explain_unknown_level_raises():
    with pytest.raises(ValueError):
        explain("Extreme", 0.0, 0.0, 0.0)


# --- closest_approach_pct ----------------------------------------------------


def test_closest_approach_is_wettest_member_as_percent_of_2y_level():
    assert closest_approach_pct([100.0, 400.8, 250.0], 425.02) == 94.3


def test_closest_approach_can_exceed_100():
    assert closest_approach_pct([850.04], 425.02) == 200.0


def test_closest_approach_does_not_change_level():
    # 94% of the 2 year level in one member is still Low.
    members = [400.8] + [170.0] * 49
    p = exceedance_probabilities(members, {2: 425.02, 5: 550.2, 20: 712.58})
    assert classify(p[2], p[5], p[20]) == LOW
    assert closest_approach_pct(members, 425.02) == 94.3


def test_closest_approach_empty_or_bad_level_is_none():
    assert closest_approach_pct([], 425.02) is None
    assert closest_approach_pct([10.0], 0.0) is None
