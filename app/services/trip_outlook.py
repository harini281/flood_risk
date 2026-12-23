"""What a trip's dates and stops show: pure functions, no I/O.

- A stop whose dates reach into the next 7 days gets the forecast: the daily risk
  level, rainfall and closest approach for its days in the forecast window.
- A stop further ahead gets no risk level. It gets history instead: in how many past
  years that month's river flow passed its 2 year flood level.
- A stop already over gets neither.
"""

from datetime import date, timedelta
from typing import Any

from app.risk.levels import LEVEL_ORDER

FORECAST_DAYS = 7
HISTORY_NOTE = "History, not a forecast. Check again within 7 days of your trip."
BEYOND_FORECAST = "Beyond the 7 day forecast. Check again nearer the day."


def forecast_end(today: date) -> date:
    """Last day the 7 day forecast covers (today is day 1)."""
    return today + timedelta(days=FORECAST_DAYS - 1)


def stop_mode(arrive: date, leave: date, today: date) -> str:
    """"past", "forecast" (some of its days are in the next 7 days) or "history"."""
    if leave < today:
        return "past"
    if arrive <= forecast_end(today):
        return "forecast"
    return "history"


def _days(start: date, end: date) -> list[date]:
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


def forecast_days(
    arrive: date,
    leave: date,
    today: date,
    risk_days: list[dict[str, Any]],
    rain: dict[str, float | None],
) -> list[dict[str, Any]]:
    """One row per day of the stop from today on; days past the forecast say so."""
    by_date = {d["date"]: d for d in risk_days}
    rows = []
    for day in _days(max(arrive, today), leave):
        key = day.isoformat()
        risk = by_date.get(key)
        if risk is None or day > forecast_end(today):
            rows.append({"date": key, "level": None, "note": BEYOND_FORECAST})
            continue
        rows.append(
            {
                "date": key,
                "level": risk["level"],
                "p2": risk["p2"],
                "p5": risk["p5"],
                "closest_approach_pct": risk["closest_approach_pct"],
                "rain_mm": rain.get(key),
            }
        )
    return rows


def months_between(arrive: date, leave: date) -> list[int]:
    """Calendar months (1-12) the stop touches, in order."""
    months: list[int] = []
    for day in _days(arrive, leave):
        if day.month not in months:
            months.append(day.month)
    return months


def month_history(monthly_max: dict[str, float], level_2y: float, month: int) -> dict[str, Any]:
    """In how many past years this month's highest flow passed the 2 year level."""
    years = sorted(int(k[:4]) for k in monthly_max if int(k[5:7]) == month)
    above = [y for y in years if monthly_max[f"{y}-{month:02d}"] > level_2y]
    return {
        "month": month,
        "years_with_data": len(years),
        "years_above_2y": len(above),
        "first_year": years[0] if years else None,
        "last_year": years[-1] if years else None,
    }


def stop_highest(days: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The most severe forecast day of a stop, earliest on ties."""
    best = None
    for d in days:
        if d.get("level") is None:
            continue
        if best is None or LEVEL_ORDER.index(d["level"]) > LEVEL_ORDER.index(best["level"]):
            best = d
    return best


def trip_summary(stops: list[dict[str, Any]]) -> dict[str, Any]:
    """The highest level across all stops and forecast days, with its stop and day.

    Earliest day wins a tie, then the earlier stop. Stops without a forecast are counted.
    """
    best = None
    for stop in stops:
        for d in stop.get("days") or []:
            if d.get("level") is None:
                continue
            candidate = (LEVEL_ORDER.index(d["level"]), d["date"], stop["position"])
            if best is None or candidate[0] > best[0][0] or (
                candidate[0] == best[0][0] and candidate[1:] < best[0][1:]
            ):
                best = (candidate, stop, d)
    later = sum(1 for s in stops if s["mode"] == "history")
    errors = sum(1 for s in stops if s.get("error"))
    if best is None:
        return {"highest": None, "stops_beyond_forecast": later, "stops_with_errors": errors}
    _, stop, day = best
    return {
        "highest": {
            "level": day["level"],
            "date": day["date"],
            "stop_id": stop["id"],
            "stop_name": stop["name"],
        },
        "stops_beyond_forecast": later,
        "stops_with_errors": errors,
    }
