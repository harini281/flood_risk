from datetime import date, timedelta

import numpy as np
import pytest
from scipy.stats import gumbel_r

from app.risk.thresholds import (
    InsufficientDataError,
    annual_maxima,
    gumbel_return_levels,
)

TRUE_LOC = 100.0
TRUE_SCALE = 25.0


def _daily_series(years: range, seed: int = 42) -> tuple[list[str], list[float]]:
    """Daily values whose yearly maximum is drawn from a known Gumbel distribution."""
    rng = np.random.default_rng(seed)
    dates: list[str] = []
    values: list[float] = []
    for year in years:
        peak = float(gumbel_r.rvs(loc=TRUE_LOC, scale=TRUE_SCALE, random_state=rng))
        day = date(year, 1, 1)
        days_in_year = (date(year + 1, 1, 1) - day).days
        peak_day = int(rng.integers(days_in_year))
        for i in range(days_in_year):
            dates.append((day + timedelta(days=i)).isoformat())
            # Background flow stays well below the annual peak.
            values.append(peak if i == peak_day else peak * 0.3)
    return dates, values


def test_annual_maxima_returns_one_value_per_year():
    dates, values = _daily_series(range(2000, 2005))
    maxima = annual_maxima(dates, values)
    assert list(maxima) == [2000, 2001, 2002, 2003, 2004]
    assert all(m > 0 for m in maxima.values())


def test_years_with_too_few_valid_days_are_skipped():
    dates, values = _daily_series(range(2000, 2003))
    # Blank out 100 days of 2001 -> 265 valid days, below the 300-day minimum.
    for i, d in enumerate(dates):
        if d.startswith("2001") and d < "2001-04-11":
            values[i] = None
    # NaN should count as missing too.
    values[dates.index("2002-06-01")] = float("nan")

    maxima = annual_maxima(dates, values)
    assert 2001 not in maxima
    assert set(maxima) == {2000, 2002}


def test_levels_increase_with_return_period():
    dates, values = _daily_series(range(1980, 2020))
    fit = gumbel_return_levels(annual_maxima(dates, values).values())
    assert fit.levels[2] < fit.levels[5] < fit.levels[20]
    assert fit.years_used == 40


def test_fitted_levels_close_to_true_levels():
    # Long synthetic record so sampling error is small.
    rng = np.random.default_rng(7)
    maxima = gumbel_r.rvs(loc=TRUE_LOC, scale=TRUE_SCALE, size=500, random_state=rng)
    fit = gumbel_return_levels(maxima)

    for t in (2, 5, 20):
        true_level = gumbel_r.ppf(1 - 1 / t, loc=TRUE_LOC, scale=TRUE_SCALE)
        assert fit.levels[t] == pytest.approx(true_level, rel=0.05)
    assert fit.loc == pytest.approx(TRUE_LOC, rel=0.05)
    assert fit.scale == pytest.approx(TRUE_SCALE, rel=0.10)


def test_levels_are_rounded_to_two_decimals():
    rng = np.random.default_rng(1)
    fit = gumbel_return_levels(gumbel_r.rvs(loc=50, scale=10, size=30, random_state=rng))
    for level in fit.levels.values():
        assert round(level, 2) == level


def test_fewer_than_ten_years_raises():
    with pytest.raises(InsufficientDataError, match="at least 10 years"):
        gumbel_return_levels([100.0, 120.0, 90.0, 150.0, 110.0, 95.0, 130.0, 105.0, 140.0])


def test_constant_maxima_raises():
    with pytest.raises(InsufficientDataError):
        gumbel_return_levels([0.0] * 20)
