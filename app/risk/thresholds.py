"""Per-location flood return levels from annual maximum discharge (pure functions)."""

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from scipy.stats import gumbel_r

MIN_VALID_DAYS_PER_YEAR = 300
MIN_YEARS = 10
DEFAULT_PERIODS = (2, 5, 20)


class InsufficientDataError(ValueError):
    """Raised when there is not enough usable discharge history to fit a distribution."""


@dataclass(frozen=True)
class GumbelFit:
    levels: dict[int, float]  # return period in years -> discharge (m3/s)
    loc: float
    scale: float
    years_used: int


def _is_valid(value: float | None) -> bool:
    return value is not None and not math.isnan(value)


def annual_maxima(
    dates: Sequence[str], values: Sequence[float | None]
) -> dict[int, float]:
    """Maximum discharge per calendar year, skipping years with too few valid days.

    `dates` are ISO strings ("YYYY-MM-DD"); `values` may contain None or NaN.
    """
    if len(dates) != len(values):
        raise ValueError("dates and values must have the same length")

    maxima: dict[int, float] = {}
    counts: dict[int, int] = {}
    for date, value in zip(dates, values):
        if not _is_valid(value):
            continue
        year = int(date[:4])
        counts[year] = counts.get(year, 0) + 1
        maxima[year] = max(maxima.get(year, value), value)

    return {
        year: maxima[year]
        for year in sorted(maxima)
        if counts[year] >= MIN_VALID_DAYS_PER_YEAR
    }


def gumbel_return_levels(
    maxima: Iterable[float], periods: Sequence[int] = DEFAULT_PERIODS
) -> GumbelFit:
    """Fit a Gumbel distribution to annual maxima and return the T-year levels.

    The T-year level is the discharge exceeded on average once every T years:
    gumbel_r.ppf(1 - 1/T).
    """
    sample = [float(m) for m in maxima]
    if len(sample) < MIN_YEARS:
        raise InsufficientDataError(
            f"Need at least {MIN_YEARS} years of annual maxima, got {len(sample)}"
        )
    if max(sample) == min(sample):
        raise InsufficientDataError("Annual maxima are constant; cannot fit a distribution")
    if any(p <= 1 for p in periods):
        raise ValueError("Return periods must be greater than 1 year")

    loc, scale = gumbel_r.fit(sample)
    levels = {int(t): round(float(gumbel_r.ppf(1 - 1 / t, loc=loc, scale=scale)), 2) for t in periods}
    return GumbelFit(
        levels=levels,
        loc=round(float(loc), 2),
        scale=round(float(scale), 2),
        years_used=len(sample),
    )
