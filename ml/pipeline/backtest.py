"""Backtest: would the baseline flood levels have flagged the May 2017 floods in Sri Lanka?

Open-Meteo has no archived ensemble forecasts for 2017, only reanalysis discharge
(GloFAS v4): the river model's best estimate of what happened. So this tests our
2, 5 and 20 year flood levels against that discharge. It does not test how early a
forecast would have warned.

A reanalysis gives one value per day, not 50 ensemble members, so a day's level is:
Watch above the 2 year level, Warning above the 5 year level, Severe above the 20
year level, otherwise Low. (The live ensemble rules would turn any single value above
the 2 year level straight into Warning.)

The flood levels are fitted exactly as the live system fits them: Gumbel on annual
maxima of the whole reanalysis, which includes 2017 itself. Daily rainfall comes from
the Open-Meteo historical weather API (ERA5 based, a grid average over tens of km).

Run inside the API container, from /code:
    python -m ml.pipeline.backtest            # writes docs/results.md and the chart
"""

import argparse
import asyncio
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

import httpx

from app.config import settings
from app.data_sources.openmeteo import fetch_discharge_history
from app.risk.levels import LEVEL_ORDER, LOW, SEVERE, WARNING, WATCH
from app.risk.thresholds import annual_maxima, gumbel_return_levels

START = date(2017, 5, 10)
END = date(2017, 6, 10)
# Torrential rain on 25 and 26 May 2017 caused the floods and landslides.
FLOOD_DAYS = (date(2017, 5, 25), date(2017, 5, 26))
RAIN_START = date(2017, 5, 20)
RAIN_END = date(2017, 5, 31)

WEATHER_ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
CHART_NAME = "backtest_may2017.png"


@dataclass(frozen=True)
class BacktestPoint:
    river: str
    place: str
    lat: float  # centre of the flood model's river cell
    lon: float


# River cells matched near each town, checked against /river-candidates and the
# reanalysis. Kalutara is the same river as Ratnapura, near its mouth.
POINTS = (
    BacktestPoint("Kalu Ganga", "Ratnapura", 6.675003, 80.375),
    BacktestPoint("Kalu Ganga", "Kalutara", 6.575, 79.975),
    BacktestPoint("Gin Ganga", "Baddegama", 6.175003, 80.17502),
    BacktestPoint("Nilwala Ganga", "Akuressa", 6.0750046, 80.475006),
)


@dataclass(frozen=True)
class DayResult:
    day: date
    discharge: float | None
    level: str | None  # None when the day has no data


@dataclass(frozen=True)
class PointResult:
    point: BacktestPoint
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


def backtest_point(
    point: BacktestPoint,
    cell: tuple[float, float],
    dates: list[str],
    values: list[float | None],
    rain_mm: dict[date, float | None] | None = None,
    start: date = START,
    end: date = END,
) -> PointResult:
    """Fit the point's flood levels on its whole history, then score each day in the window.

    Raises InsufficientDataError if the history is too short to fit.
    """
    fit = gumbel_return_levels(annual_maxima(dates, values).values())
    days = []
    for text, value in zip(dates, values):
        day = date.fromisoformat(text)
        if start <= day <= end:
            days.append(DayResult(day, value, level_for(value, fit.levels)))
    return PointResult(point, cell[0], cell[1], fit.levels, fit.years_used, days, rain_mm or {})


# --- output -----------------------------------------------------------------------


def _day(value: date | None) -> str:
    return value.strftime("%d %B %Y").lstrip("0") if value else "not reached"


def _short(value: date) -> str:
    return value.strftime("%d %b").lstrip("0")


def _num(value: float | None, digits: int = 1) -> str:
    return "no data" if value is None else f"{value:.{digits}f}"


def _title(p: BacktestPoint) -> str:
    return f"{p.river} near {p.place}"


def rain_vs_discharge(r: PointResult) -> str:
    """One sentence: what rain and discharge did around the floods."""
    before, after = r.discharge_on(FLOOD_DAYS[0] - timedelta(days=1)), r.discharge_on(
        FLOOD_DAYS[1] + timedelta(days=1)
    )
    flood_rain = [r.rain_mm.get(d) for d in FLOOD_DAYS]
    text = ""
    if all(mm is not None for mm in flood_rain):
        text += f"Rain on 25 and 26 May: {flood_rain[0]:.1f} and {flood_rain[1]:.1f} mm. "
    if r.wettest_day:
        text += f"Wettest day from 20 to 31 May: {_short(r.wettest_day[0])}, {r.wettest_day[1]:.1f} mm. "
    if before is not None and after is not None:
        text += (
            f"Discharge went from {before:.1f} m³/s on 24 May to {after:.1f} m³/s on 27 May "
            f"({(after - before) / before * 100:+.0f}%)."
        )
    return text.strip()


def render_markdown(results: list[PointResult], chart_name: str = CHART_NAME) -> str:
    lines = [
        "# Backtest: the May 2017 floods in Sri Lanka",
        "",
        f"Generated by `ml/pipeline/backtest.py` for {_day(START)} to {_day(END)}.",
        "",
        "**What this tests.** Open-Meteo has no archived ensemble forecasts for 2017, only "
        "reanalysis discharge (GloFAS v4), the river model's estimate of what happened. So "
        "this checks our flood levels against that discharge, not how early a forecast would "
        "have warned. With one value per day, a day is Watch above the 2 year level, Warning "
        "above the 5 year level and Severe above the 20 year level. The flood levels are "
        "fitted on the whole reanalysis, 2017 included, as the live system does. Rainfall is "
        "the Open-Meteo historical weather archive (ERA5 based), a grid average over tens of "
        "kilometres.",
        "",
        "## Summary",
        "",
        "| Point | River cell | 2 year level (m³/s) | Peak (m³/s) | Peak day | Peak as % of 2 year level "
        "| First Watch | First Warning | First Severe |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        peak = r.peak
        lines.append(
            f"| {_title(r.point)} | {r.cell_lat:.3f}, {r.cell_lon:.3f} | {r.levels[2]:.1f} "
            f"| {_num(peak.discharge if peak else None)} | {_short(peak.day) if peak else 'no data'} "
            f"| {_num(r.peak_pct_of_2y)}% | {_day(r.first_day(WATCH))} "
            f"| {_day(r.first_day(WARNING))} | {_day(r.first_day(SEVERE))} |"
        )
    lines.append("")

    for r in results:
        lines += [
            f"## {_title(r.point)}",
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
        if r.rain_mm:
            lines += [
                rain_vs_discharge(r),
                "",
                "| Day | Rain (mm) | Discharge (m³/s) | % of 2 year level | Level |",
                "|---|---|---|---|---|",
            ]
            for d in r.days:
                if RAIN_START <= d.day <= RAIN_END:
                    pct = d.discharge / r.levels[2] * 100 if d.discharge is not None else None
                    lines.append(
                        f"| {_short(d.day)} | {_num(r.rain_mm.get(d.day))} | {_num(d.discharge)} "
                        f"| {_num(pct, 0)}% | {d.level or 'no data'} |"
                    )
            lines.append("")
    lines += [f"![Daily discharge against the flood levels, with rainfall]({chart_name})", ""]
    return "\n".join(lines)


def plot(results: list[PointResult], path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(len(results), 1, figsize=(9, 3.2 * len(results)), sharex=True)
    axes = list(axes) if len(results) > 1 else [axes]
    for ax, r in zip(axes, results):
        span_ax = ax
        if r.rain_mm:
            rain_ax = span_ax = ax.twinx()
            rain_days = [d for d, mm in r.rain_mm.items() if mm is not None]
            rain_ax.bar(rain_days, [r.rain_mm[d] for d in rain_days], width=0.8,
                        color="#7fb3d5", alpha=0.6, label="Daily rain (mm)")
            rain_ax.set_ylabel("rain, mm")
            rain_ax.set_ylim(0, max(max(r.rain_mm[d] for d in rain_days), 1) * 3)
            ax.set_zorder(rain_ax.get_zorder() + 1)
            ax.patch.set_visible(False)
        # Behind the rain bars, so the rain on the flood days stays visible.
        span_ax.axvspan(FLOOD_DAYS[0] - timedelta(hours=12), FLOOD_DAYS[1] + timedelta(hours=12),
                        color="#ffd9d9", zorder=0)
        days = [d.day for d in r.days if d.discharge is not None]
        flows = [d.discharge for d in r.days if d.discharge is not None]
        ax.plot(days, flows, color="#1f4e79", linewidth=2, label="Daily discharge (reanalysis)")
        for period, colour in ((2, "#f2c200"), (5, "#f07c00"), (20, "#d7191c")):
            ax.axhline(r.levels[period], color=colour, linestyle="--", label=f"{period} year level")
        ax.set_title(_title(r.point))
        ax.set_ylabel("discharge, m³/s")
        ax.set_ylim(0, r.levels[20] * 1.1)
        ax.grid(alpha=0.3)
    handles, labels = axes[0].get_legend_handles_labels()
    handles += [
        plt.Rectangle((0, 0), 1, 1, color="#ffd9d9"),
        plt.Rectangle((0, 0), 1, 1, color="#7fb3d5", alpha=0.6),
    ]
    labels += ["Floods, 25–26 May", "Daily rain, 20–31 May (right axis)"]
    axes[0].legend(handles, labels, loc="upper left", fontsize=8, ncol=2)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


# --- live data ----------------------------------------------------------------------


async def fetch_daily_rain(lat: float, lon: float) -> dict[date, float | None]:
    """Daily rainfall (mm, Sri Lanka days) from the historical weather archive."""
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": RAIN_START.isoformat(),
        "end_date": RAIN_END.isoformat(),
        "daily": "precipitation_sum",
        "timezone": "Asia/Colombo",
    }
    async with httpx.AsyncClient(timeout=settings.http_timeout_seconds) as client:
        response = await client.get(WEATHER_ARCHIVE_URL, params=params)
        response.raise_for_status()
    daily = response.json()["daily"]
    return {date.fromisoformat(t): v for t, v in zip(daily["time"], daily["precipitation_sum"])}


async def run(points: tuple[BacktestPoint, ...] = POINTS) -> list[PointResult]:
    histories, rains = await asyncio.gather(
        asyncio.gather(*(fetch_discharge_history(p.lat, p.lon) for p in points)),
        asyncio.gather(*(fetch_daily_rain(p.lat, p.lon) for p in points)),
    )
    return [
        backtest_point(
            p,
            (h["river_point"]["latitude"], h["river_point"]["longitude"]),
            h["dates"],
            h["values"],
            rain,
        )
        for p, h, rain in zip(points, histories, rains)
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, default=Path("docs"), help="output folder")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    results = asyncio.run(run())
    (args.out / "results.md").write_text(render_markdown(results), encoding="utf-8")
    plot(results, args.out / CHART_NAME)
    for r in results:
        print(
            f"{_title(r.point)}: 2y {r.levels[2]:.1f}; peak {_num(r.peak.discharge)} on "
            f"{r.peak.day} = {r.peak_pct_of_2y}% of 2y; first Watch {_day(r.first_day(WATCH))}. "
            + rain_vs_discharge(r)
        )


if __name__ == "__main__":
    main()
