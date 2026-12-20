"""Layer 2 runner: download, match, train and report.

Run inside the API container with ml/ mounted, so the caches land in ml/data/ on the host:

    python -m ml.layer2.run verify               # check ml/usgs/gauges.json against USGS
    python -m ml.layer2.run download --limit 3   # cache USGS, GloFAS and rain for 3 gauges
    python -m ml.layer2.run evaluate --limit 3 --label "3 gauge trial"

Only `download` calls the APIs; `evaluate` reads the caches and fails if one is missing.
"""

import argparse
import asyncio
import json
import math
from datetime import date
from pathlib import Path

from app.services.river_candidates import haversine_km
from ml.layer2 import sources
from ml.layer2.pipeline import (
    SCALE_MIN_CORRELATION,
    SCALE_MIN_RATIO,
    choose_scale_safe_cell,
    gumbel_flood_levels,
    observed_flood_threshold,
    training_correlation,
)

GAUGES_FILE = Path(__file__).resolve().parents[1] / "usgs" / "gauges.json"

MIN_AREA_KM2 = 500
MAX_AREA_KM2 = 50_000
MIN_COVERAGE = 0.95  # share of 1997-2022 days with an observed daily mean
TOTAL_DAYS = (sources.END - sources.START).days + 1


def load_gauges(limit: int | None = None, only: list[str] | None = None) -> list[dict]:
    gauges = json.loads(GAUGES_FILE.read_text(encoding="utf-8"))
    if only:
        gauges = [g for g in gauges if g["site_id"] in only]
    return gauges[:limit] if limit else gauges


async def verify(gauges: list[dict]) -> list[dict]:
    """Compare each listed gauge with USGS's own record, and measure its daily coverage."""
    report = []
    for g in gauges:
        row = {"site_id": g["site_id"], "listed_name": g.get("name")}
        try:
            site = await sources.usgs_site(g["site_id"])
        except sources.SourceError as exc:
            row["problem"] = f"site lookup failed: {exc}"
            report.append(row)
            continue
        flow = await sources.usgs_daily_flow(g["site_id"])
        area = site["drainage_area_km2"]
        row.update(
            usgs_name=site["name"],
            state=site["state"],
            lat=site["lat"],
            lon=site["lon"],
            usgs_area_km2=area,
            listed_area_km2=g.get("drainage_area_km2"),
            position_error_km=(
                round(haversine_km(g["lat"], g["lon"], site["lat"], site["lon"]), 2)
                if g.get("lat") is not None else 0.0
            ),
            coverage=round(len(flow) / TOTAL_DAYS, 4),
            first_day=min(flow) if flow else None,
            last_day=max(flow) if flow else None,
        )
        problems = []
        if area is None:
            problems.append("no drainage area")
        elif not MIN_AREA_KM2 <= area <= MAX_AREA_KM2:
            problems.append(f"area {area:.0f} km² outside {MIN_AREA_KM2}-{MAX_AREA_KM2}")
        if g.get("drainage_area_km2") and area and abs(g["drainage_area_km2"] - area) / area > 0.05:
            problems.append(f"listed area {g['drainage_area_km2']:.0f} km² is wrong")
        if row["position_error_km"] > 2:
            problems.append(f"listed position {row['position_error_km']} km off")
        if row["coverage"] < MIN_COVERAGE:
            problems.append(f"only {row['coverage']:.0%} of days have data")
        row["problem"] = "; ".join(problems)
        report.append(row)
        print(
            f"{g['site_id']} {site['name'][:45]:45} {site['state'] or '':14} "
            f"area {area if area is None else round(area)} km², coverage {row['coverage']:.1%}"
            + (f"  <- {row['problem']}" if row["problem"] else ""),
            flush=True,
        )
    return report


MATCH_METHOD = "correlation_scale_safe_v1"


async def _training_two_year(cell: list[float]) -> float | None:
    """A cell's GloFAS 2 year flow, fitted on training years only (full history download)."""
    history = await sources.glofas_history(tuple(cell), sources.START, sources.END)
    series = {d: v for d, v in history.items() if not d.startswith("_") and v is not None}
    try:
        return round(gumbel_flood_levels(series)[2], 2)
    except ValueError:
        return None


async def match_cell(g: dict, flow: dict[str, float]) -> dict:
    """Pick the gauge's GloFAS cell among the nearest cell and its 8 neighbours.

    The cell whose flow correlates best with the gauge over MATCH_START-MATCH_END (training
    years only) wins, unless its 2 year flow is under 10% of the gauge's: then a cell with at
    least 95% of that correlation and a plausible size replaces it (choose_scale_safe_cell).
    Full histories, needed to size a cell, are fetched only for the winner and, when it looks
    too small, for the cells close enough in correlation to replace it."""
    cached = sources._read_cache("match", g["site_id"])
    if cached is not None and cached.get("method") == MATCH_METHOD:
        return cached
    centre = await sources.nearest_cell(g["lat"], g["lon"])
    scores = []
    for cell in sources.neighbour_cells(centre):
        history = await sources.glofas_history(cell, sources.MATCH_START, sources.MATCH_END)
        rho = training_correlation(flow, history)
        actual = history.get("_cell", list(cell))
        scores.append({"cell": [round(actual[0], 4), round(actual[1], 4)],
                       "correlation": None if math.isnan(rho) else round(rho, 4),
                       "glofas_2y": None})
        print(f"  GloFAS cell {cell[0]:.3f}, {cell[1]:.3f}: r = {scores[-1]['correlation']}", flush=True)
    valid = [s for s in scores if s["correlation"] is not None]
    if not valid:
        raise sources.SourceError(f"{g['site_id']}: no GloFAS cell with data near the gauge")
    gauge_2y = round(observed_flood_threshold(flow), 2)
    winner = max(valid, key=lambda s: s["correlation"])
    winner["glofas_2y"] = await _training_two_year(winner["cell"])
    if winner["glofas_2y"] is not None and winner["glofas_2y"] < SCALE_MIN_RATIO * gauge_2y:
        for s in valid:
            if s is not winner and s["correlation"] >= SCALE_MIN_CORRELATION * winner["correlation"]:
                s["glofas_2y"] = await _training_two_year(s["cell"])
    best, method = choose_scale_safe_cell(valid, gauge_2y)
    print(f"  chosen {best['cell']} ({method}): GloFAS 2 year {best['glofas_2y']} m³/s, "
          f"gauge 2 year {gauge_2y} m³/s", flush=True)
    match = {"site_id": g["site_id"], "nearest": list(centre), "cell": best["cell"],
             "correlation": best["correlation"], "candidates": scores,
             "match_years": f"{sources.MATCH_START.year}-{sources.MATCH_END.year}",
             "method": MATCH_METHOD, "selection": method, "gauge_2y": gauge_2y}
    sources._write_cache("match", g["site_id"], match)
    return match


async def download(gauges: list[dict]) -> None:
    """Cache everything the evaluation needs: gauge flow, the matched cell's history, rainfall."""
    import time

    for n, g in enumerate(gauges, start=1):
        started = time.monotonic()
        print(f"[{n}/{len(gauges)}] {g['site_id']} {g['name']}", flush=True)
        flow = await sources.usgs_daily_flow(g["site_id"])
        print(f"  USGS: {len(flow)} days", flush=True)
        match = await match_cell(g, flow)
        history = await sources.glofas_history(tuple(match["cell"]))
        print(f"  matched cell {match['cell']} (r = {match['correlation']}), full history "
              f"{len(history) - 1} days", flush=True)
        rain = await sources.daily_rain(g["lat"], g["lon"])
        print(f"  rain: {len(rain)} days  ({time.monotonic() - started:.0f} s)", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("step", choices=["verify", "download", "evaluate"])
    parser.add_argument("--limit", type=int, help="use only the first N gauges in the list")
    parser.add_argument("--only", help="comma-separated site ids")
    parser.add_argument("--extra", help="verify: comma-separated extra site ids to try")
    parser.add_argument("--write", action="store_true",
                        help="verify: rewrite gauges.json with USGS's own records for the gauges that pass")
    parser.add_argument("--label", default="trial", help="evaluate: name for the results")
    parser.add_argument("--publish", action="store_true",
                        help="evaluate: write to docs/ (otherwise to ml/data/layer2/trial/)")
    args = parser.parse_args()
    gauges = load_gauges(args.limit, args.only.split(",") if args.only else None)

    if args.step == "verify":
        if args.extra:
            # Extra candidates have no listed metadata; USGS's own record is what gets checked.
            gauges += [{"site_id": s, "lat": None, "lon": None} for s in args.extra.split(",")]
        report = asyncio.run(verify(gauges))
        out = sources.CACHE.parent / "verify_report.json"
        out.write_text(json.dumps(report, indent=1), encoding="utf-8")
        usable = [r for r in report if r.get("coverage", 0) >= MIN_COVERAGE and r.get("usgs_area_km2")
                  and MIN_AREA_KM2 <= r["usgs_area_km2"] <= MAX_AREA_KM2]
        print(f"\n{len(usable)} of {len(report)} gauges meet the rules (area, coverage); report in {out}")
        if args.write:
            listed = [
                {"site_id": r["site_id"], "name": r["usgs_name"], "state": r["state"], "lat": r["lat"],
                 "lon": r["lon"], "drainage_area_km2": r["usgs_area_km2"]}
                for r in usable
            ]
            GAUGES_FILE.write_text(
                "[\n" + ",\n".join("  " + json.dumps(g, ensure_ascii=False) for g in listed) + "\n]\n",
                encoding="utf-8",
            )
            print(f"Wrote {len(listed)} gauges to {GAUGES_FILE.name}, all values from USGS")
    elif args.step == "download":
        asyncio.run(download(gauges))
    else:
        from ml.layer2.evaluate import save
        from ml.layer2.evaluate import evaluate as run_evaluation

        ev = run_evaluation(gauges)
        if args.publish:
            docs = Path(__file__).resolve().parents[2] / "docs"
            save(ev, args.label, docs / "layer2_results.md", docs / "layer2", "layer2")
            print(f"Wrote {docs / 'layer2_results.md'} and {docs / 'layer2'}/")
        else:
            out = sources.CACHE.parent / "trial"
            save(ev, args.label, out / "layer2_results.md", out / "layer2", "layer2")
            print(f"Wrote {out}/ (not committed)")
        print(f"Held out: {', '.join(ev['held_out'])}")
        for r in ev["results"]:
            print(f"{r.test:22} Task {r.task}: test days {r.test_rows}, flood days {int(r.test_truth.sum())}, "
                  f"baseline POD {r.baseline['pod']:.2f} FAR {r.baseline['far']:.2f} CSI {r.baseline['csi']:.2f} | "
                  f"model POD {r.model['pod']:.2f} FAR {r.model['far']:.2f} CSI {r.model['csi']:.2f} "
                  f"Brier {r.brier:.3f} (reference {r.brier_reference:.3f})")


if __name__ == "__main__":
    main()
