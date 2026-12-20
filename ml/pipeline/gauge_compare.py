"""Which river model cell behaves most like a real river gauge?

Reads daily gauge readings from a CSV, fetches the flood model's daily discharge for
each candidate cell over the same dates, and scores how well each cell follows the
gauge. Gauges usually report water level (metres) while the model gives discharge
(m³/s), so the scores compare the ups and downs, not the numbers:

- rank correlation (Spearman): does the cell's flow go up and down with the gauge?
  Water level rises with flow, so this needs no conversion between the two.
- best lag: the shift, in days, at which the correlation is highest. A cell whose
  flow peaks a day after the gauge has lag +1.
- peak timing: for the gauge's highest peaks, how many days away the cell's own
  highest flow nearby was.
- flood agreement (with --flood-level): on the days the gauge was above its official
  flood level, was the cell above its own 2 year level (within a day), and how often
  was the cell above that level when the gauge was not? Neighbouring cells on one river
  rise and fall almost identically, so this is often the score that separates them.

CSV format: a header row, a `date` column (YYYY-MM-DD) and one numeric column with the
reading, for example `date,level_m`. Empty readings are skipped.

Run inside the API container, from /code:
    python -m ml.pipeline.gauge_compare data/hanwella_gauge.csv --flood-level 7.0 --out /tmp/gauge

(7.0 is only an example: use the gauge's official flood level, in the CSV's units.)
"""

import argparse
import asyncio
import csv
import statistics
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import httpx
from scipy.stats import spearmanr

from app.config import settings
from app.data_sources.openmeteo import OpenMeteoError, _get_json, fetch_discharge_history
from app.risk.thresholds import annual_maxima, gumbel_return_levels

# Hanwella's three main-river candidate cells. 6.925, 80.025 is the current, provisional one.
HANWELLA_CELLS = [(6.925, 80.025), (6.975, 80.075), (6.975, 80.125)]

MAX_LAG_DAYS = 3  # lags tried for the correlation, each way
PEAK_SEARCH_DAYS = 5  # how far from a gauge peak to look for the cell's peak
PEAK_SEPARATION_DAYS = 10  # gauge peaks closer than this count as one event
TOP_PEAKS = 5
MIN_OVERLAP_DAYS = 30  # fewer days than this gives no meaningful score
FLOOD_TOLERANCE_DAYS = 1  # model and gauge days may be offset (UTC against local days)


class GaugeFileError(ValueError):
    """The gauge CSV is missing, empty or not in the expected format."""


def read_gauge_csv(path: Path) -> dict[date, float]:
    """Daily readings by date. Raises GaugeFileError on anything it cannot read."""
    if not path.is_file():
        raise GaugeFileError(f"{path} does not exist")
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        header = [h.strip().lower() for h in next(reader, [])]
        if "date" not in header or len(header) < 2:
            raise GaugeFileError("The first row must name a 'date' column and a reading column")
        date_col = header.index("date")
        value_col = next(i for i in range(len(header)) if i != date_col)
        readings: dict[date, float] = {}
        for line_no, row in enumerate(reader, start=2):
            if not row or not any(cell.strip() for cell in row):
                continue
            try:
                day = date.fromisoformat(row[date_col].strip())
            except (ValueError, IndexError) as exc:
                raise GaugeFileError(f"Line {line_no}: the date must be YYYY-MM-DD") from exc
            text = row[value_col].strip() if value_col < len(row) else ""
            if not text:
                continue
            try:
                value = float(text)
            except ValueError as exc:
                raise GaugeFileError(f"Line {line_no}: {text!r} is not a number") from exc
            if day in readings:
                raise GaugeFileError(f"Line {line_no}: {day} appears twice")
            readings[day] = value
    if not readings:
        raise GaugeFileError(f"{path} has no readings")
    return readings


@dataclass(frozen=True)
class PeakMatch:
    gauge_day: date
    gauge_value: float
    cell_day: date | None  # None when the cell has no data near the peak

    @property
    def lag_days(self) -> int | None:
        return None if self.cell_day is None else (self.cell_day - self.gauge_day).days


@dataclass(frozen=True)
class FloodAgreement:
    cell_2y_level: float
    gauge_flood_days: int  # days the gauge was above its flood level
    hits: int  # of those, days the cell was above its 2 year level within a day
    false_alarm_days: int  # cell above its 2 year level, gauge not above within a day

    @property
    def misses(self) -> int:
        return self.gauge_flood_days - self.hits

    @property
    def score(self) -> float | None:
        """Hits over hits, misses and false alarms: 1 is perfect, 0 is no overlap."""
        total = self.hits + self.misses + self.false_alarm_days
        return round(self.hits / total, 3) if total else None


@dataclass(frozen=True)
class CellScore:
    cell: tuple[float, float]
    overlap_days: int
    correlation: float | None  # Spearman at lag 0
    best_lag: int | None
    best_lag_correlation: float | None
    peaks: list[PeakMatch]
    agreement: FloodAgreement | None = None

    @property
    def median_abs_peak_lag(self) -> float | None:
        lags = sorted(abs(p.lag_days) for p in self.peaks if p.lag_days is not None)
        if not lags:
            return None
        mid = len(lags) // 2
        return float(lags[mid]) if len(lags) % 2 else (lags[mid - 1] + lags[mid]) / 2


def _spearman(pairs: list[tuple[float, float]]) -> float | None:
    if len(pairs) < MIN_OVERLAP_DAYS:
        return None
    rho = spearmanr([a for a, _ in pairs], [b for _, b in pairs]).statistic
    return None if rho != rho else round(float(rho), 3)  # NaN when a series is constant


def gauge_peaks(gauge: dict[date, float], top: int = TOP_PEAKS) -> list[date]:
    """The days of the gauge's highest readings, at most one per PEAK_SEPARATION_DAYS.

    A peak must be above the gauge's median, so a quiet stretch never supplies ordinary
    days, and the highest reading within PEAK_SEARCH_DAYS either side, so the falling
    side of a flood never counts as a flood of its own.
    """
    typical = statistics.median(gauge.values())

    def is_local_max(day: date, value: float) -> bool:
        around = (gauge.get(day + timedelta(days=d)) for d in range(-PEAK_SEARCH_DAYS, PEAK_SEARCH_DAYS + 1))
        return all(v is None or v <= value for v in around)

    peaks: list[date] = []
    for day, value in sorted(gauge.items(), key=lambda kv: (-kv[1], kv[0])):
        if value <= typical:
            break
        if not is_local_max(day, value):
            continue
        if all(abs((day - p).days) >= PEAK_SEPARATION_DAYS for p in peaks):
            peaks.append(day)
            if len(peaks) == top:
                break
    return sorted(peaks)


def flood_agreement(
    gauge: dict[date, float],
    flow: dict[date, float | None],
    gauge_flood_level: float,
    cell_2y_level: float,
) -> FloodAgreement:
    """Do the cell's days above its 2 year level line up with the gauge's flood days?"""
    window = range(-FLOOD_TOLERANCE_DAYS, FLOOD_TOLERANCE_DAYS + 1)

    def cell_high(day: date) -> bool:
        return any((flow.get(day + timedelta(days=d)) or 0) > cell_2y_level for d in window)

    def gauge_high(day: date) -> bool:
        return any(gauge.get(day + timedelta(days=d), float("-inf")) > gauge_flood_level for d in window)

    compared = [d for d in gauge if flow.get(d) is not None]
    flood_days = [d for d in compared if gauge[d] > gauge_flood_level]
    return FloodAgreement(
        cell_2y_level=round(cell_2y_level, 1),
        gauge_flood_days=len(flood_days),
        hits=sum(cell_high(d) for d in flood_days),
        false_alarm_days=sum(flow[d] > cell_2y_level and not gauge_high(d) for d in compared),
    )


def score_cell(
    cell: tuple[float, float],
    gauge: dict[date, float],
    flow: dict[date, float | None],
    gauge_flood_level: float | None = None,
    cell_2y_level: float | None = None,
) -> CellScore:
    """How closely one cell's discharge follows the gauge."""
    def pairs(lag: int) -> list[tuple[float, float]]:
        out = []
        for day, level in gauge.items():
            q = flow.get(day + timedelta(days=lag))
            if q is not None:
                out.append((level, q))
        return out

    overlap = len(pairs(0))
    by_lag = {lag: _spearman(pairs(lag)) for lag in range(-MAX_LAG_DAYS, MAX_LAG_DAYS + 1)}
    scored = {lag: rho for lag, rho in by_lag.items() if rho is not None}
    # Highest correlation; on a tie, the smaller shift.
    best_lag = max(scored, key=lambda lag: (scored[lag], -abs(lag))) if scored else None

    peaks = []
    for day in gauge_peaks(gauge):
        nearby = [
            (day + timedelta(days=d), flow.get(day + timedelta(days=d)))
            for d in range(-PEAK_SEARCH_DAYS, PEAK_SEARCH_DAYS + 1)
        ]
        nearby = [(d, q) for d, q in nearby if q is not None]
        # Highest flow; on a tie, the day closest to the gauge peak.
        cell_day = max(nearby, key=lambda dq: (dq[1], -abs((dq[0] - day).days)))[0] if nearby else None
        peaks.append(PeakMatch(day, gauge[day], cell_day))

    return CellScore(
        cell=cell,
        overlap_days=overlap,
        correlation=by_lag[0],
        best_lag=best_lag,
        best_lag_correlation=scored.get(best_lag) if best_lag is not None else None,
        peaks=peaks,
        agreement=(
            flood_agreement(gauge, flow, gauge_flood_level, cell_2y_level)
            if gauge_flood_level is not None and cell_2y_level is not None
            else None
        ),
    )


def rank_cells(scores: list[CellScore]) -> list[CellScore]:
    """Best match first: flood agreement when there is one, then correlation, then peak timing."""
    def key(s: CellScore):
        agree = s.agreement.score if s.agreement and s.agreement.score is not None else -1.0
        rho = s.correlation if s.correlation is not None else -2.0
        lag = s.median_abs_peak_lag if s.median_abs_peak_lag is not None else 99.0
        return (-agree, -rho, lag)

    return sorted(scores, key=key)


# --- output -----------------------------------------------------------------------


def _cell(c: tuple[float, float]) -> str:
    return f"{c[0]:.3f}, {c[1]:.3f}"


def _num(value: float | None, fmt: str = ".3f") -> str:
    return "not enough data" if value is None else format(value, fmt)


def _lag(value: int | None) -> str:
    if value is None:
        return "no data"
    return "same day" if value == 0 else f"{value:+d} day" + ("" if abs(value) == 1 else "s")


def render_markdown(
    name: str, gauge: dict[date, float], scores: list[CellScore], gauge_flood_level: float | None = None
) -> str:
    ranked = rank_cells(scores)
    first, last = min(gauge), max(gauge)
    lines = [
        f"# Gauge comparison: {name}",
        "",
        "Generated by `ml/pipeline/gauge_compare.py`.",
        "",
        f"Gauge readings: {len(gauge)} days from {first} to {last}. Each candidate cell's "
        "daily discharge comes from the Open-Meteo flood model for the same days. The "
        "gauge gives water level and the model gives discharge, so these scores compare "
        "when each one rises and falls, not the numbers themselves.",
        "",
        "| Rank | River cell | Days compared | Rank correlation | Best lag | Correlation at best lag | Median peak timing gap |",
        "|---|---|---|---|---|---|---|",
    ]
    for i, s in enumerate(ranked, start=1):
        gap = s.median_abs_peak_lag
        lines.append(
            f"| {i} | {_cell(s.cell)} | {s.overlap_days} | {_num(s.correlation)} "
            f"| {_lag(s.best_lag)} | {_num(s.best_lag_correlation)} "
            f"| {'no data' if gap is None else f'{gap:g} days'} |"
        )
    lines += [
        "",
        "*Rank correlation*: 1 means the cell's flow always rises and falls with the "
        "gauge, 0 means no relation. *Best lag*: +1 means the cell peaks a day after the "
        "gauge. *Peak timing gap*: days between each of the gauge's highest peaks and the "
        f"cell's highest flow within {PEAK_SEARCH_DAYS} days of it.",
        "",
    ]
    with_agreement = [s for s in ranked if s.agreement]
    if with_agreement:
        lines += [
            f"## Flood agreement (gauge flood level {gauge_flood_level:g})",
            "",
            "| River cell | Its 2 year level (m³/s) | Gauge flood days | Caught by the cell "
            "| Missed | False alarm days | Agreement score |",
            "|---|---|---|---|---|---|---|",
        ]
        for s in with_agreement:
            a = s.agreement
            lines.append(
                f"| {_cell(s.cell)} | {a.cell_2y_level:.1f} | {a.gauge_flood_days} | {a.hits} "
                f"| {a.misses} | {a.false_alarm_days} | {_num(a.score)} |"
            )
        lines += [
            "",
            f"A gauge flood day is *caught* when the cell is above its own 2 year level within "
            f"{FLOOD_TOLERANCE_DAYS} day of it. A *false alarm day* is a day the cell is above "
            "that level while the gauge is not above its flood level within a day. *Agreement "
            "score*: caught days over caught, missed and false alarm days together (1 is perfect).",
            "",
        ]
        if not with_agreement[0].agreement.gauge_flood_days:
            lines += ["The gauge never went above its flood level in these readings, so this "
                      "only counts false alarms.", ""]
    best = ranked[0]
    if best.correlation is None:
        lines.append(
            f"**No result.** Fewer than {MIN_OVERLAP_DAYS} days overlap between the gauge "
            "and the model, so no cell can be scored."
        )
    else:
        runner_up = ranked[1] if len(ranked) > 1 else None
        by_agreement = best.agreement is not None and best.agreement.score is not None

        def measure(s: CellScore) -> float | None:
            if by_agreement:
                return s.agreement.score if s.agreement else None
            return s.correlation

        close = (
            runner_up is not None
            and measure(runner_up) is not None
            and measure(best) - measure(runner_up) < 0.05
        )
        what = "flood agreement score" if by_agreement else "rank correlation"
        lines.append(
            f"**Best match: {_cell(best.cell)}**, with a {what} of {measure(best):.3f}."
            + (
                f" The next cell, {_cell(runner_up.cell)}, is within 0.05 of it, so the "
                f"two are too close to call on {what} alone."
                if close else ""
            )
        )
    lines += ["", "## Peaks", "", "| Gauge peak | Gauge reading | " + " | ".join(
        f"{_cell(s.cell)} peak gap" for s in ranked) + " |", "|---|---|" + "---|" * len(ranked)]
    for i, peak in enumerate(ranked[0].peaks):
        row = [str(peak.gauge_day), f"{peak.gauge_value:g}"]
        for s in ranked:
            row.append(_lag(s.peaks[i].lag_days))
        lines.append("| " + " | ".join(row) + " |")
    lines += ["", "![Gauge readings against each cell's discharge](gauge_comparison.png)", ""]
    return "\n".join(lines)


def plot(name: str, gauge: dict[date, float], flows: dict[tuple[float, float], dict[date, float | None]], path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(10, 4))
    days = sorted(gauge)
    ax.plot(days, [gauge[d] for d in days], color="black", linewidth=2, label="Gauge reading (left axis)")
    ax.set_ylabel("gauge reading")
    flow_ax = ax.twinx()
    for (cell, flow), colour in zip(flows.items(), ("#1f78b4", "#33a02c", "#e66101", "#7b3294")):
        fdays = [d for d in days if flow.get(d) is not None]
        flow_ax.plot(fdays, [flow[d] for d in fdays], color=colour, linewidth=1.3, alpha=0.85,
                     label=f"Cell {_cell(cell)} (right axis)")
    flow_ax.set_ylabel("discharge, m³/s")
    handles = ax.get_legend_handles_labels()[0] + flow_ax.get_legend_handles_labels()[0]
    ax.legend(handles, [h.get_label() for h in handles], loc="upper left", fontsize=8)
    ax.set_title(f"Gauge comparison: {name}")
    ax.grid(alpha=0.3)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


# --- live data ----------------------------------------------------------------------


async def fetch_flow(lat: float, lon: float, start: date, end: date) -> dict[date, float | None]:
    """Daily discharge for one cell over a date range, past or recent.

    Uses the default model, which gives the reanalysis for older dates and the model's
    own record for recent ones, so gauge readings after 2022 can be compared too.
    """
    params = {
        "latitude": lat,
        "longitude": lon,
        "daily": "river_discharge",
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
    }
    async with httpx.AsyncClient(timeout=settings.http_timeout_seconds) as client:
        data = await _get_json(client, settings.flood_api_url, params)
    daily = data["daily"]
    return {date.fromisoformat(t): v for t, v in zip(daily["time"], daily["river_discharge"])}


async def _retry(fetch, *args):
    for attempt in range(4):
        try:
            return await fetch(*args)
        except OpenMeteoError as exc:
            if " returned 429" not in str(exc) or attempt == 3:
                raise
            print("Rate limited by Open-Meteo, waiting 65 s")
            await asyncio.sleep(65)


async def cell_2y_level(lat: float, lon: float) -> float:
    """The cell's 2 year flood level, fitted exactly as the live system fits it."""
    history = await _retry(fetch_discharge_history, lat, lon)
    return gumbel_return_levels(annual_maxima(history["dates"], history["values"]).values()).levels[2]


async def run(gauge: dict[date, float], cells: list[tuple[float, float]], gauge_flood_level: float | None = None):
    start, end = min(gauge), max(gauge)
    flows, scores = {}, []
    for cell in cells:  # one at a time, to stay inside the rate limit
        flows[cell] = await _retry(fetch_flow, *cell, start, end)
        level = await cell_2y_level(*cell) if gauge_flood_level is not None else None
        scores.append(score_cell(cell, gauge, flows[cell], gauge_flood_level, level))
    return flows, scores


def _parse_cell(text: str) -> tuple[float, float]:
    lat, lon = (float(x) for x in text.split(","))
    return lat, lon


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("csv", type=Path, help="gauge readings: date,reading")
    parser.add_argument("--name", default="Kelani Ganga at Hanwella", help="gauge name for the report")
    parser.add_argument("--cell", action="append", type=_parse_cell, metavar="LAT,LON",
                        help="candidate cell; repeat for each (default: the three Hanwella cells)")
    parser.add_argument("--flood-level", type=float, metavar="READING",
                        help="the gauge's official flood level, in the CSV's units; adds flood agreement")
    parser.add_argument("--out", type=Path, default=Path("docs"), help="output folder")
    args = parser.parse_args()

    gauge = read_gauge_csv(args.csv)
    cells = args.cell or HANWELLA_CELLS
    flows, scores = asyncio.run(run(gauge, cells, args.flood_level))
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "gauge_comparison.md").write_text(
        render_markdown(args.name, gauge, scores, args.flood_level), encoding="utf-8"
    )
    plot(args.name, gauge, flows, args.out / "gauge_comparison.png")
    for s in rank_cells(scores):
        print(f"{_cell(s.cell)}: {s.overlap_days} days, correlation {_num(s.correlation)}, "
              f"best lag {_lag(s.best_lag)}, median peak gap {s.median_abs_peak_lag}, "
              f"flood agreement {_num(s.agreement.score) if s.agreement else 'not run'}")


if __name__ == "__main__":
    main()
