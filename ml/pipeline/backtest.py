"""Backtests: does the discharge-only baseline see real floods?

Replays past events from ml/backtest/events.json. Open-Meteo has no archived ensemble
forecasts for these years, only reanalysis discharge (GloFAS v4): the river model's
best estimate of what happened. So this tests our 2, 5 and 20 year flood levels
against that discharge. It does not test how early a forecast would have warned.

A reanalysis gives one value per day, not 50 ensemble members, so a day's level is:
Watch above the 2 year level, Warning above the 5 year level, Severe above the 20
year level, otherwise Low. (The live ensemble rules would turn any single value above
the 2 year level straight into Warning.)

The flood levels are fitted exactly as the live system fits them: Gumbel on annual
maxima of the whole reanalysis, which includes the event years. Daily rainfall, for
events that ask for it, comes from the Open-Meteo historical weather API (ERA5 based,
a grid average over tens of km).

Run inside the API container, from /code:
    python -m ml.pipeline.backtest --out /tmp/backtest
"""

import argparse
import asyncio
import json
import statistics
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import httpx

from app.config import settings
from app.data_sources.openmeteo import OpenMeteoError, fetch_discharge_history
from app.risk.levels import LEVEL_ORDER, LOW, SEVERE, WARNING, WATCH
from app.risk.thresholds import annual_maxima, gumbel_return_levels

EVENTS_FILE = Path(__file__).resolve().parents[1] / "backtest" / "events.json"
WEATHER_ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"

# The reanalysis only has data for these years.
DATA_START = date(1997, 1, 1)
DATA_END = date(2022, 12, 31)

# The highest discharge during the known flood dates must be at least this many
# times the window's median to count as a clear rise.
CLEAR_RISE = 1.5

NEVER = "never reached"


class EventsFileError(ValueError):
    """The events file is missing a field or has an impossible date."""


@dataclass(frozen=True)
class Event:
    id: str
    name: str
    river: str
    place: str
    lat: float  # centre of the flood model's river cell
    lon: float
    start: date
    end: date
    flood_periods: tuple[tuple[date, date], ...] = ()
    control: bool = False  # no flood: the baseline should stay Low
    rain: tuple[date, date] | None = None  # fetch daily rainfall for this range
    group: str | None = None  # events drawn together on one chart

    @property
    def title(self) -> str:
        return f"{self.river} near {self.place}"

    def is_flood_day(self, day: date) -> bool:
        return any(s <= day <= e for s, e in self.flood_periods)


def _date(value: Any, what: str) -> date:
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise EventsFileError(f"{what}: {value!r} is not a YYYY-MM-DD date") from exc


def _range(value: Any, what: str) -> tuple[date, date]:
    if not isinstance(value, list) or len(value) != 2:
        raise EventsFileError(f"{what}: expected [start, end]")
    start, end = _date(value[0], what), _date(value[1], what)
    if start > end:
        raise EventsFileError(f"{what}: starts after it ends")
    return start, end


def parse_events(data: dict[str, Any]) -> list[Event]:
    events: list[Event] = []
    for raw in data.get("events", []):
        try:
            event_id = raw["id"]
            start, end = _range([raw["start"], raw["end"]], f"{event_id} window")
            floods = tuple(
                _range(p, f"{event_id} flood period") for p in raw.get("flood_periods", [])
            )
            rain = _range(raw["rain"], f"{event_id} rain") if raw.get("rain") else None
            event = Event(
                id=event_id,
                name=raw["name"],
                river=raw["river"],
                place=raw["place"],
                lat=float(raw["lat"]),
                lon=float(raw["lon"]),
                start=start,
                end=end,
                flood_periods=floods,
                control=bool(raw.get("control", False)),
                rain=rain,
                group=raw.get("group"),
            )
        except KeyError as exc:
            raise EventsFileError(f"Event {raw.get('id', '?')} has no {exc.args[0]}") from exc

        if not (DATA_START <= start and end <= DATA_END):
            raise EventsFileError(f"{event_id}: the window must be within 1997 to 2022")
        if any(s < start or e > end for s, e in floods):
            raise EventsFileError(f"{event_id}: a flood period is outside the window")
        if event.control and floods:
            raise EventsFileError(f"{event_id}: a control event cannot have flood periods")
        if rain and not (start <= rain[0] and rain[1] <= end):
            raise EventsFileError(f"{event_id}: the rain range is outside the window")
        if any(e.id == event_id for e in events):
            raise EventsFileError(f"Two events have the id {event_id}")
        events.append(event)
    if not events:
        raise EventsFileError("The events file lists no events")
    return events


def load_events(path: Path = EVENTS_FILE) -> list[Event]:
    return parse_events(json.loads(path.read_text(encoding="utf-8")))


@dataclass(frozen=True)
class DayResult:
    day: date
    discharge: float | None
    level: str | None  # None when the day has no data


@dataclass(frozen=True)
class EventResult:
    event: Event
    cell_lat: float
    cell_lon: float
    levels: dict[int, float]  # return period in years -> discharge (m3/s)
    years_used: int
    days: list[DayResult]
    rain_mm: dict[date, float | None] = field(default_factory=dict)

    def first_day(self, level: str) -> date | None:
        """First day at this level or higher."""
        rank = LEVEL_ORDER.index(level)
        return next(
            (d.day for d in self.days if d.level and LEVEL_ORDER.index(d.level) >= rank), None
        )

    @property
    def peak(self) -> DayResult | None:
        with_data = [d for d in self.days if d.discharge is not None]
        return max(with_data, key=lambda d: d.discharge) if with_data else None

    @property
    def peak_pct_of_2y(self) -> float | None:
        peak = self.peak
        return round(peak.discharge / self.levels[2] * 100, 1) if peak else None

    @property
    def rise_ratio(self) -> float | None:
        """Highest discharge on the known flood days divided by the window's median."""
        flows = [d.discharge for d in self.days if d.discharge is not None]
        on_flood_days = [
            d.discharge for d in self.days if d.discharge is not None and self.event.is_flood_day(d.day)
        ]
        if not flows or not on_flood_days:
            return None
        return round(max(on_flood_days) / statistics.median(flows), 2)

    @property
    def clear_rise(self) -> bool | None:
        ratio = self.rise_ratio
        return None if ratio is None else ratio >= CLEAR_RISE

    @property
    def stayed_low(self) -> bool:
        return all(d.level in (LOW, None) for d in self.days)

    @property
    def wettest_day(self) -> tuple[date, float] | None:
        rain = [(d, mm) for d, mm in self.rain_mm.items() if mm is not None]
        return max(rain, key=lambda r: r[1]) if rain else None

    def discharge_on(self, day: date) -> float | None:
        return next((d.discharge for d in self.days if d.day == day), None)


def level_for(discharge: float | None, levels: dict[int, float]) -> str | None:
    """Risk level of one day's discharge. Equal to a level does not count as above it."""
    if discharge is None:
        return None
    if discharge > levels[20]:
        return SEVERE
    if discharge > levels[5]:
        return WARNING
    if discharge > levels[2]:
        return WATCH
    return LOW


def backtest_event(
    event: Event,
    cell: tuple[float, float],
    dates: list[str],
    values: list[float | None],
    rain_mm: dict[date, float | None] | None = None,
) -> EventResult:
    """Fit the cell's flood levels on its whole history, then score each day of the window.

    Raises InsufficientDataError if the history is too short to fit.
    """
    fit = gumbel_return_levels(annual_maxima(dates, values).values())
    days = []
    for text, value in zip(dates, values):
        day = date.fromisoformat(text)
        if event.start <= day <= event.end:
            days.append(DayResult(day, value, level_for(value, fit.levels)))
    return EventResult(event, cell[0], cell[1], fit.levels, fit.years_used, days, rain_mm or {})


# --- output -----------------------------------------------------------------------


def _day(value: date | None) -> str:
    return value.strftime("%d %B %Y").lstrip("0") if value else NEVER


def _short(value: date) -> str:
    return value.strftime("%d %b").lstrip("0")


def _num(value: float | None, digits: int = 1) -> str:
    return "no data" if value is None else f"{value:.{digits}f}"


def _periods(event: Event) -> str:
    def one(s: date, e: date) -> str:
        return _short(s) if s == e else f"{_short(s)} to {_short(e)} {e.year}"

    return " and ".join(one(s, e) for s, e in event.flood_periods)


def _rise(r: EventResult) -> str:
    if r.event.control:
        return "control"
    if r.rise_ratio is None:
        return "no data"
    return f"×{r.rise_ratio:.1f}" + ("" if r.clear_rise else ", no clear rise")


def rain_vs_discharge(r: EventResult) -> str:
    """One sentence: what rain and discharge did around the first flood period."""
    if not r.event.flood_periods:
        return ""
    first, last = r.event.flood_periods[0]
    flood_days = [first + timedelta(days=i) for i in range((last - first).days + 1)]
    before = r.discharge_on(first - timedelta(days=1))
    after = r.discharge_on(last + timedelta(days=1))
    flood_rain = [r.rain_mm.get(d) for d in flood_days]
    text = ""
    if r.rain_mm and all(mm is not None for mm in flood_rain):
        days = " and ".join(str(d.day) for d in flood_days)
        text += (
            f"Rain on {days} {first.strftime('%B')}: "
            + " and ".join(f"{mm:.1f}" for mm in flood_rain)
            + " mm. "
        )
    if r.wettest_day and r.event.rain:
        rs, re_ = r.event.rain
        text += (
            f"Wettest day from {rs.day} to {_short(re_)}: {_short(r.wettest_day[0])}, "
            f"{r.wettest_day[1]:.1f} mm. "
        )
    if before is not None and after is not None:
        text += (
            f"Discharge went from {before:.1f} m³/s on {_short(first - timedelta(days=1))} "
            f"to {after:.1f} m³/s on {_short(last + timedelta(days=1))} "
            f"({(after - before) / before * 100:+.0f}%)."
        )
    return text.strip()


def _event_section(r: EventResult, heading: str = "###") -> list[str]:
    e = r.event
    peak = r.peak
    lines = [
        f"{heading} {e.title}",
        "",
        f"River cell {r.cell_lat:.3f}, {r.cell_lon:.3f}. Flood levels from {r.years_used} "
        f"years: 2 year {r.levels[2]:.1f}, 5 year {r.levels[5]:.1f}, "
        f"20 year {r.levels[20]:.1f} m³/s.",
        "",
        "| Level | First day reached |",
        "|---|---|",
        f"| Watch (above 2 year level) | {_day(r.first_day(WATCH))} |",
        f"| Warning (above 5 year level) | {_day(r.first_day(WARNING))} |",
        f"| Severe (above 20 year level) | {_day(r.first_day(SEVERE))} |",
        "",
    ]
    if peak:
        lines += [
            f"Highest discharge: {peak.discharge:.1f} m³/s on {_day(peak.day)}, "
            f"{r.peak_pct_of_2y}% of the 2 year level.",
            "",
        ]
    if e.control:
        lines += [
            "Negative control: no flood in this window. "
            + ("The baseline stayed Low on every day." if r.stayed_low
               else "**The baseline left Low on at least one day.**"),
            "",
        ]
    elif r.rise_ratio is not None:
        lines += [
            f"Known flood dates {_periods(e)}: the highest discharge on those days was "
            f"{r.rise_ratio:.1f} times the window's median"
            + ("." if r.clear_rise else ", so the river model shows **no clear rise** on those dates."),
            "",
        ]
    if r.rain_mm:
        lines += [
            rain_vs_discharge(r),
            "",
            "| Day | Rain (mm) | Discharge (m³/s) | % of 2 year level | Level |",
            "|---|---|---|---|---|",
        ]
        rs, re_ = e.rain
        for d in r.days:
            if rs <= d.day <= re_:
                pct = d.discharge / r.levels[2] * 100 if d.discharge is not None else None
                lines.append(
                    f"| {_short(d.day)} | {_num(r.rain_mm.get(d.day))} | {_num(d.discharge)} "
                    f"| {_num(pct, 0)}% | {d.level or 'no data'} |"
                )
        lines.append("")
    lines += [f"![{e.name}: {e.title}](backtest/{e.id}.png)", ""]
    return lines


def render_markdown(results: list[EventResult]) -> str:
    lines = [
        "# Backtests: does the discharge-only baseline see real floods?",
        "",
        "Generated by `ml/pipeline/backtest.py` from `ml/backtest/events.json`.",
        "",
        "**What this tests.** Open-Meteo has no archived ensemble forecasts for these "
        "years, only reanalysis discharge (GloFAS v4), the river model's estimate of what "
        "happened. So this checks our flood levels against that discharge, not how early a "
        "forecast would have warned. With one value per day, a day is Watch above the 2 year "
        "level, Warning above the 5 year level and Severe above the 20 year level. The flood "
        "levels are fitted on the whole reanalysis (1997 to 2022, event years included), as "
        "the live system does. Rainfall, where shown, is the Open-Meteo historical weather "
        "archive (ERA5 based), a grid average over tens of kilometres.",
        "",
        "## All events",
        "",
        "| Event | River cell | 2 / 5 / 20 year levels (m³/s) | Peak (m³/s) | Peak day "
        "| Peak as % of 2 year level | Rise on flood dates | First Watch | First Warning | First Severe |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        peak = r.peak
        lines.append(
            f"| {r.event.name}: {r.event.title} | {r.cell_lat:.3f}, {r.cell_lon:.3f} "
            f"| {r.levels[2]:.0f} / {r.levels[5]:.0f} / {r.levels[20]:.0f} "
            f"| {_num(peak.discharge if peak else None)} "
            f"| {_day(peak.day) if peak else 'no data'} | {_num(r.peak_pct_of_2y)}% "
            f"| {_rise(r)} | {_day(r.first_day(WATCH))} | {_day(r.first_day(WARNING))} "
            f"| {_day(r.first_day(SEVERE))} |"
        )
    lines += [
        "",
        f"*Rise on flood dates*: the highest discharge on the known flood dates divided by "
        f"the median over the whole window. Below {CLEAR_RISE} counts as no clear rise: the "
        "river model does not show the flood, whatever the levels.",
        "",
    ]

    no_rise = [r for r in results if r.clear_rise is False]
    controls = [r for r in results if r.event.control]
    if no_rise or controls:
        lines += ["**Checks.**", ""]
        for r in no_rise:
            lines.append(
                f"- {r.event.name}, {r.event.title}: no clear rise on the known flood dates "
                f"(×{r.rise_ratio:.1f})."
            )
        for r in controls:
            lines.append(
                f"- Negative control, {r.event.name}: "
                + ("stayed Low on every day." if r.stayed_low else "**left Low on some days.**")
            )
        lines.append("")

    groups: dict[str, list[EventResult]] = {}
    for r in results:
        groups.setdefault(r.event.group or r.event.id, []).append(r)
    for key, members in groups.items():
        lines += [f"## {members[0].event.name}", ""]
        if len(members) > 1:
            lines += [f"![{members[0].event.name}, all points](backtest_{key}.png)", ""]
        for r in members:
            lines += _event_section(r)
    return "\n".join(lines)


def _draw(ax, r: EventResult, plt) -> None:
    span_ax = ax
    if r.rain_mm:
        rain_ax = span_ax = ax.twinx()
        rain_days = [d for d, mm in r.rain_mm.items() if mm is not None]
        rain_ax.bar(rain_days, [r.rain_mm[d] for d in rain_days], width=0.8,
                    color="#7fb3d5", alpha=0.6)
        rain_ax.set_ylabel("rain, mm")
        rain_ax.set_ylim(0, max(max(r.rain_mm[d] for d in rain_days), 1) * 3)
        ax.set_zorder(rain_ax.get_zorder() + 1)
        ax.patch.set_visible(False)
    # Behind the rain bars, so rain on the flood days stays visible.
    for s, e in r.event.flood_periods:
        span_ax.axvspan(s - timedelta(hours=12), e + timedelta(hours=12), color="#ffd9d9", zorder=0)
    days = [d.day for d in r.days if d.discharge is not None]
    flows = [d.discharge for d in r.days if d.discharge is not None]
    ax.plot(days, flows, color="#1f4e79", linewidth=2, label="Daily discharge (reanalysis)")
    for period, colour in ((2, "#f2c200"), (5, "#f07c00"), (20, "#d7191c")):
        ax.axhline(r.levels[period], color=colour, linestyle="--", label=f"{period} year level")
    ax.set_title(r.event.title if r.event.group else f"{r.event.name}: {r.event.title}")
    ax.set_ylabel("discharge, m³/s")
    # Headroom above the data so the legend never covers the peak.
    ax.set_ylim(0, max(r.levels[20], max(flows, default=0)) * 1.45)
    ax.grid(alpha=0.3)


def _legend(ax, results: list[EventResult], plt) -> None:
    handles, labels = ax.get_legend_handles_labels()
    if any(r.event.flood_periods for r in results):
        handles.append(plt.Rectangle((0, 0), 1, 1, color="#ffd9d9"))
        labels.append("Known flood dates")
    if any(r.rain_mm for r in results):
        handles.append(plt.Rectangle((0, 0), 1, 1, color="#7fb3d5", alpha=0.6))
        labels.append("Daily rain (right axis)")
    ax.legend(handles, labels, loc="upper left", fontsize=8, ncol=2)


def plot(results: list[EventResult], path: Path) -> None:
    """One chart, with one panel per result."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(len(results), 1, figsize=(9, 3.2 * len(results)), sharex=True)
    axes = list(axes) if len(results) > 1 else [axes]
    for ax, r in zip(axes, results):
        _draw(ax, r, plt)
    _legend(axes[0], results, plt)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


# --- live data ----------------------------------------------------------------------


async def fetch_daily_rain(lat: float, lon: float, start: date, end: date) -> dict[date, float | None]:
    """Daily rainfall (mm) from the historical weather archive, in local days."""
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "daily": "precipitation_sum",
        "timezone": "auto",
    }
    async with httpx.AsyncClient(timeout=settings.http_timeout_seconds) as client:
        response = await client.get(WEATHER_ARCHIVE_URL, params=params)
        response.raise_for_status()
    daily = response.json()["daily"]
    return {date.fromisoformat(t): v for t, v in zip(daily["time"], daily["precipitation_sum"])}


async def _with_retry(fetch, *args, attempts: int = 4, wait_seconds: float = 65):
    """Open-Meteo allows only so many requests a minute: wait and try again on a 429."""
    for attempt in range(attempts):
        try:
            return await fetch(*args)
        except OpenMeteoError as exc:
            if " returned 429" not in str(exc) or attempt == attempts - 1:
                raise
            print(f"Rate limited by Open-Meteo, waiting {wait_seconds:.0f} s")
            await asyncio.sleep(wait_seconds)


async def run(events: list[Event]) -> list[EventResult]:
    # One history download per river cell, however many events use it. One at a
    # time: each is 26 years of data and counts heavily against the rate limit.
    cells = sorted({(e.lat, e.lon) for e in events})
    histories = {}
    for lat, lon in cells:
        histories[(lat, lon)] = await _with_retry(fetch_discharge_history, lat, lon)
    rain_events = [e for e in events if e.rain]
    rains = dict(
        zip(
            [e.id for e in rain_events],
            await asyncio.gather(*(fetch_daily_rain(e.lat, e.lon, *e.rain) for e in rain_events)),
        )
    )
    results = []
    for e in events:
        h = histories[(e.lat, e.lon)]
        cell = (h["river_point"]["latitude"], h["river_point"]["longitude"])
        results.append(backtest_event(e, cell, h["dates"], h["values"], rains.get(e.id)))
    return results


def write_outputs(results: list[EventResult], out: Path) -> None:
    (out / "backtest").mkdir(parents=True, exist_ok=True)
    (out / "results.md").write_text(render_markdown(results), encoding="utf-8")
    groups: dict[str, list[EventResult]] = {}
    for r in results:
        plot([r], out / "backtest" / f"{r.event.id}.png")
        if r.event.group:
            groups.setdefault(r.event.group, []).append(r)
    for key, members in groups.items():
        plot(members, out / f"backtest_{key}.png")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, default=Path("docs"), help="output folder")
    parser.add_argument("--events", type=Path, default=EVENTS_FILE, help="events file")
    args = parser.parse_args()

    results = asyncio.run(run(load_events(args.events)))
    write_outputs(results, args.out)
    for r in results:
        peak = r.peak
        print(
            f"{r.event.id}: levels {r.levels[2]:.0f}/{r.levels[5]:.0f}/{r.levels[20]:.0f}; "
            f"peak {_num(peak.discharge)} on {peak.day} = {r.peak_pct_of_2y}% of 2y; "
            f"rise {_rise(r)}; Watch {_day(r.first_day(WATCH))}, Warning "
            f"{_day(r.first_day(WARNING))}, Severe {_day(r.first_day(SEVERE))}"
        )


if __name__ == "__main__":
    main()
