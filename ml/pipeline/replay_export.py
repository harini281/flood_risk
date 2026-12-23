"""Export one backtest event as a day-by-day replay file for the dashboard.

The replay shows what the discharge-only baseline would have said on each day of a
past flood. It is GloFAS reanalysis (a model's best estimate of the past), not river
gauge readings, and not the forecasts people received at the time.

Usage (inside the api container):
    python -m ml.pipeline.replay_export [--event may2016_kelani_hanwella_6925_80025]
"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
from typing import Any

from app.data_sources.openmeteo import fetch_discharge_history
from ml.pipeline.backtest import (
    EventResult,
    _with_retry,
    backtest_event,
    fetch_daily_rain,
    load_events,
)

DEFAULT_EVENT = "may2016_kelani_hanwella_6925_80025"
DEFAULT_OUT = Path("dashboard/public/replay/may2016_kelani.json")
LABEL = "REPLAY: historical model data"


def replay_payload(r: EventResult) -> dict[str, Any]:
    """The replay file's content: the event, its flood levels and one row per day."""
    e = r.event
    return {
        "id": e.id,
        "label": LABEL,
        "name": e.name,
        "river": e.river,
        "place": e.place,
        "cell": {"lat": r.cell_lat, "lon": r.cell_lon},
        "flood_levels": {"level_2y": round(r.levels[2], 1), "level_5y": round(r.levels[5], 1), "level_20y": round(r.levels[20], 1)},
        "years_used": r.years_used,
        "known_flood_periods": [[s.isoformat(), t.isoformat()] for s, t in e.flood_periods],
        "source": (
            "GloFAS v4 river discharge reanalysis and Open-Meteo historical weather (daily rain), "
            "through Open-Meteo. Model estimates of the past, not gauge readings and not the "
            "forecasts issued at the time. Levels use the backtest's single-value rule."
        ),
        "days": [
            {
                "date": d.day.isoformat(),
                "discharge": None if d.discharge is None else round(d.discharge, 1),
                "pct_2y": None if d.discharge is None else round(d.discharge / r.levels[2] * 100, 1),
                "level": d.level,
                "rain_mm": r.rain_mm.get(d.day),
            }
            for d in r.days
        ],
    }


async def export(event_id: str) -> dict[str, Any]:
    event = next(e for e in load_events() if e.id == event_id)
    history = await _with_retry(fetch_discharge_history, event.lat, event.lon)
    rain = await fetch_daily_rain(event.lat, event.lon, event.start, event.end)
    cell = (history["river_point"]["latitude"], history["river_point"]["longitude"])
    return replay_payload(backtest_event(event, cell, history["dates"], history["values"], rain))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--event", default=DEFAULT_EVENT)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    payload = asyncio.run(export(args.event))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=1) + "\n", encoding="utf-8")
    peak = max((d for d in payload["days"] if d["discharge"] is not None), key=lambda d: d["discharge"])
    print(f"{args.out}: {len(payload['days'])} days, peak {peak['discharge']} m3/s on {peak['date']} ({peak['level']})")


if __name__ == "__main__":
    main()
