"""Turn ensemble exceedance probabilities into a risk level (pure functions)."""

from collections.abc import Mapping, Sequence

LOW = "Low"
WATCH = "Watch"
WARNING = "Warning"
SEVERE = "Severe"

# Ordered from least to most severe; used to find the highest level across days.
LEVEL_ORDER = (LOW, WATCH, WARNING, SEVERE)

# Share of ensemble members (0 to 1) that must exceed a return level to trigger
# a risk level. Rules are checked from the top: Severe, Warning, Watch, Low.
RULE_THRESHOLDS = {
    "severe_p20": 0.30,
    "warning_p2": 0.60,
    "warning_p5": 0.30,
    "watch_p2": 0.30,
}


def exceedance_probabilities(
    member_values: Sequence[float], levels: Mapping[int, float]
) -> dict[int, float]:
    """Share of ensemble members strictly above each return level.

    `levels` maps return period in years to discharge, e.g. {2: 425.0, 5: 550.2, 20: 712.6}.
    Raises ValueError for an empty member list, because 0% of nothing is not "Low risk".
    """
    if not member_values:
        raise ValueError("No ensemble members to compare against flood levels")
    n = len(member_values)
    return {period: sum(v > level for v in member_values) / n for period, level in levels.items()}


def classify(p2: float, p5: float, p20: float) -> str:
    """Risk level from the share of members above the 2, 5 and 20 year levels."""
    t = RULE_THRESHOLDS
    if p20 >= t["severe_p20"]:
        return SEVERE
    if p2 >= t["warning_p2"] or p5 >= t["warning_p5"]:
        return WARNING
    if p2 >= t["watch_p2"]:
        return WATCH
    return LOW


def closest_approach_pct(member_values: Sequence[float], level_2y: float) -> float | None:
    """The wettest member as a percentage of the 2 year level (information only)."""
    if not member_values or level_2y <= 0:
        return None
    return round(max(member_values) / level_2y * 100, 1)


def discharge_summary(member_values: Sequence[float]) -> dict[str, float]:
    """Mean, max and the 25th and 75th percentiles of the members' discharge (m³/s).

    Percentiles interpolate linearly between the sorted members.
    Raises ValueError for an empty member list.
    """
    if not member_values:
        raise ValueError("No ensemble members to summarise")
    values = sorted(member_values)

    def percentile(q: float) -> float:
        position = (len(values) - 1) * q
        low = int(position)
        high = min(low + 1, len(values) - 1)
        return values[low] + (values[high] - values[low]) * (position - low)

    return {
        "mean": round(sum(values) / len(values), 2),
        "max": round(values[-1], 2),
        "p25": round(percentile(0.25), 2),
        "p75": round(percentile(0.75), 2),
    }


def _pct(p: float) -> str:
    return f"{round(p * 100)}%"


def explain(level: str, p2: float, p5: float, p20: float) -> str:
    """One short plain English sentence describing why a level was given."""
    if level == SEVERE:
        return f"Severe: {_pct(p20)} of forecasts exceed the 20 year flood level"
    if level == WARNING:
        # Name the rarer flood level when that is what triggered the warning.
        if p5 >= RULE_THRESHOLDS["warning_p5"]:
            return f"Warning: {_pct(p5)} of forecasts exceed the 5 year flood level"
        return f"Warning: {_pct(p2)} of forecasts exceed the 2 year flood level"
    if level == WATCH:
        return f"Watch: {_pct(p2)} of forecasts exceed the 2 year flood level"
    if level == LOW:
        return f"Low: {_pct(p2)} of forecasts exceed the 2 year flood level"
    raise ValueError(f"Unknown risk level: {level}")
