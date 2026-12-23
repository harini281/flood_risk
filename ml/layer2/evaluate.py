"""Layer 2 evaluation: datasets, training, metrics and reports. Reads caches only.

Every gauge-specific threshold is fitted on training years (1997-2014) only, every
feature uses values up to day t only, and the test years (2018-2022) are used once, at
the end, for the reported numbers.
"""

from __future__ import annotations

import json
import random
import warnings
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import brier_score_loss

from ml.layer2 import sources
from ml.layer2.pipeline import (
    TEST_START,
    TRAIN_END,
    VALID_END,
    VALID_START,
    calibrate_isotonic,
    choose_csi_threshold,
    contingency,
    gumbel_flood_levels,
    make_features,
    observed_flood_threshold,
    task_b_label,
    train_lightgbm,
)

# LightGBM keeps feature names from training; plain arrays at prediction are fine here.
warnings.filterwarnings("ignore", message="X does not have valid feature names")

TASKS = {"A": "Detection (flood on day t)", "B": "3 day lead (flood on t+1 to t+3)"}
LEAD_DAYS = 3
HOLDOUT_GAUGES = 5
SEED = 17


class MissingCacheError(RuntimeError):
    """A download the evaluation needs is not cached; run the download step first."""


def _strip(series: dict) -> dict[str, float]:
    return {d: v for d, v in series.items() if not d.startswith("_")}


def split_of(day: str) -> str:
    d = date.fromisoformat(day)
    if d <= TRAIN_END:
        return "train"
    if VALID_START <= d <= VALID_END:
        return "valid"
    return "test" if d >= TEST_START else "gap"


def task_b_frame_labels(gauge: dict[str, float], threshold: float) -> dict[str, bool | None]:
    """Task B label at day t, or None when a lead day is unobserved or in a later split.

    A label whose t+1..t+3 window reaches into the next split (the last 3 days of 2014
    and of 2017) is dropped, so no label carries information across a split boundary.
    """
    labels = task_b_label(gauge, threshold)
    out: dict[str, bool | None] = {}
    for d, label in labels.items():
        day = date.fromisoformat(d)
        lead = [(day + timedelta(days=n)).isoformat() for n in range(1, LEAD_DAYS + 1)]
        if any(x not in gauge for x in lead) or any(split_of(x) != split_of(d) for x in lead):
            out[d] = None
        else:
            out[d] = label
    return out


@dataclass
class GaugeData:
    gauge: dict
    match: dict
    obs_threshold: float  # observed 2 year flow, training years only
    glofas_levels: dict[int, float]  # GloFAS 2/5/20 year levels, training years only
    frame: pd.DataFrame = field(repr=False)


def build_gauge(g: dict) -> GaugeData:
    """Features, labels and baseline for one gauge, from the caches."""
    flow = sources._read_cache("usgs_daily", f"{g['site_id']}_{sources.START}_{sources.END}")
    match = sources._read_cache("match", g["site_id"])
    if flow is None or match is None:
        raise MissingCacheError(f"{g['site_id']}: run `download` first")
    cell = match["cell"]
    glofas = sources._read_cache("glofas", f"{cell[0]:.4f}_{cell[1]:.4f}_{sources.START}_{sources.END}")
    rain = sources._read_cache("rain", f"{g['lat']:.4f}_{g['lon']:.4f}_{sources.START}_{sources.END}")
    if glofas is None or rain is None:
        raise MissingCacheError(f"{g['site_id']}: run `download` first")
    glofas, flow = _strip(glofas), _strip(flow)

    obs_threshold = observed_flood_threshold(flow)
    levels = gumbel_flood_levels(glofas)
    frame = make_features(flow, glofas, rain, g["drainage_area_km2"], levels).astype(float)
    frame.index.name = "day"
    b = task_b_frame_labels(flow, obs_threshold)
    frame["y_A"] = [float(flow[d] > obs_threshold) for d in frame.index]
    frame["y_B"] = [np.nan if b.get(d) is None else float(b[d]) for d in frame.index]
    # Baseline: the live rule, GloFAS above its own 2 year level on day t (both tasks).
    frame["baseline"] = (frame["glofas_t_minus_0"] > levels[2]).astype(float)
    frame["split"] = [split_of(d) for d in frame.index]
    frame["site_id"] = g["site_id"]
    return GaugeData(g, match, obs_threshold, levels, frame)


FEATURES: list[str] | None = None


def feature_columns(frame: pd.DataFrame) -> list[str]:
    return [c for c in frame.columns if c not in ("y_A", "y_B", "baseline", "split", "site_id")]


@dataclass
class TaskResult:
    test: str
    task: str
    baseline: dict
    model: dict
    brier: float
    brier_reference: float  # always forecasting the training flood rate
    threshold: float
    test_rows: int
    per_gauge: pd.DataFrame = field(repr=False)
    test_probs: np.ndarray = field(repr=False)
    test_truth: np.ndarray = field(repr=False)


def fit_and_score(test_name: str, task: str, data: pd.DataFrame, train_ids, test_ids) -> TaskResult:
    """Train on train years of train_ids, calibrate and pick the threshold on their
    validation years, then score the test years of test_ids, once."""
    y = f"y_{task}"
    usable = data[data[y].notna()]
    cols = feature_columns(data)
    train = usable[(usable.split == "train") & usable.site_id.isin(train_ids)]
    valid = usable[(usable.split == "valid") & usable.site_id.isin(train_ids)]
    test = usable[(usable.split == "test") & usable.site_id.isin(test_ids)]
    if train[y].sum() == 0 or valid[y].sum() == 0:
        raise ValueError(f"{test_name} task {task}: no flood days in training or validation")

    model = train_lightgbm(train[cols].to_numpy(), train[y].to_numpy().astype(int))
    iso = calibrate_isotonic(model, valid[cols].to_numpy(), valid[y].to_numpy().astype(int))
    valid_p = iso.predict(model.predict_proba(valid[cols].to_numpy())[:, 1])
    threshold = choose_csi_threshold(valid[y].to_numpy().astype(int), valid_p)

    # Test years: touched only here.
    test_p = iso.predict(model.predict_proba(test[cols].to_numpy())[:, 1])
    truth = test[y].to_numpy().astype(int)
    alarms = test_p >= threshold
    base_rate = float(train[y].mean())

    per_gauge = []
    for site, rows in test.groupby("site_id"):
        mask = test.site_id.to_numpy() == site
        per_gauge.append({
            "site_id": site,
            "flood_days": int(truth[mask].sum()),
            **{f"base_{k}": v for k, v in contingency(truth[mask], rows["baseline"].to_numpy().astype(bool)).items()},
            **{f"model_{k}": v for k, v in contingency(truth[mask], alarms[mask]).items()},
        })
    return TaskResult(
        test=test_name,
        task=task,
        baseline=contingency(truth, test["baseline"].to_numpy().astype(bool)),
        model=contingency(truth, alarms),
        brier=float(brier_score_loss(truth, test_p)),
        brier_reference=float(brier_score_loss(truth, np.full(len(truth), base_rate))),
        threshold=float(threshold),
        test_rows=len(test),
        per_gauge=pd.DataFrame(per_gauge),
        test_probs=test_p,
        test_truth=truth,
    )


def choose_holdout(site_ids: list[str], n: int) -> list[str]:
    """Gauges kept out of training entirely, chosen with a fixed seed."""
    return sorted(random.Random(SEED).sample(sorted(site_ids), n))


def evaluate(gauges: list[dict]) -> dict:
    built = [build_gauge(g) for g in gauges]
    data = pd.concat([b.frame for b in built])
    ids = [g["site_id"] for g in gauges]
    holdout_n = min(HOLDOUT_GAUGES, max(1, len(ids) // 3))
    held_out = choose_holdout(ids, holdout_n)
    kept = [s for s in ids if s not in held_out]

    results = []
    for task in TASKS:
        results.append(fit_and_score("Standard (time split)", task, data, ids, ids))
        results.append(fit_and_score("Leave gauges out", task, data, kept, held_out))
    return {"built": built, "results": results, "held_out": held_out, "data": data}


# --- reporting ------------------------------------------------------------------------


def _f(x: float | None, digits: int = 2) -> str:
    return "n/a" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:.{digits}f}"


def _csi(row: dict, who: str) -> float | None:
    total = row[f"{who}_hit"] + row[f"{who}_miss"] + row[f"{who}_false_alarm"]
    return None if total == 0 else row[f"{who}_csi"]


def overall_table(results: list[TaskResult]) -> list[str]:
    lines = [
        "| Test | Task | Test days | Flood days | Baseline POD | Model POD | Baseline FAR | Model FAR "
        "| Baseline CSI | Model CSI | Model Brier | Reference Brier |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in results:
        lines.append(
            f"| {r.test} | {r.task}: {TASKS[r.task]} | {r.test_rows} | {int(r.test_truth.sum())} "
            f"| {_f(r.baseline['pod'])} | {_f(r.model['pod'])} | {_f(r.baseline['far'])} | {_f(r.model['far'])} "
            f"| {_f(r.baseline['csi'])} | {_f(r.model['csi'])} | {_f(r.brier, 3)} | {_f(r.brier_reference, 3)} |"
        )
    return lines


def per_gauge_table(r: TaskResult, names: dict[str, str]) -> list[str]:
    lines = [
        "| Gauge | Flood days | Baseline POD / FAR / CSI | Model POD / FAR / CSI |",
        "|---|---:|---|---|",
    ]
    for row in r.per_gauge.sort_values("site_id").to_dict("records"):
        lines.append(
            f"| {row['site_id']} {names[row['site_id']]} | {row['flood_days']} "
            f"| {_f(row['base_pod'])} / {_f(row['base_far'])} / {_f(_csi(row, 'base'))} "
            f"| {_f(row['model_pod'])} / {_f(row['model_far'])} / {_f(_csi(row, 'model'))} |"
        )
    return lines


def ranked_gauges(r: TaskResult) -> pd.DataFrame:
    rows = r.per_gauge.copy()
    rows["model_csi_v"] = [_csi(x, "model") for x in rows.to_dict("records")]
    rows["base_csi_v"] = [_csi(x, "base") for x in rows.to_dict("records")]
    rows = rows[rows.model_csi_v.notna() & (rows.flood_days > 0)]
    return rows.sort_values("model_csi_v", ascending=False)


def plot_outputs(results: list[TaskResult], out: Path, label: str) -> list[str]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    out.mkdir(parents=True, exist_ok=True)
    names = []

    fig, ax = plt.subplots(figsize=(8, 4))
    xs = np.arange(len(results))
    ax.bar(xs - 0.2, [r.baseline["csi"] for r in results], 0.4, label="Baseline (GloFAS above its 2 year level)", color="#9e9e9e")
    ax.bar(xs + 0.2, [r.model["csi"] for r in results], 0.4, label="Model (LightGBM)", color="#1f4e79")
    ax.set_xticks(xs, [f"{r.test}\nTask {r.task}" for r in results], fontsize=8)
    ax.set_ylabel("CSI on test years 2018-2022")
    ax.set_title(f"Layer 2: baseline vs model ({label})")
    ax.legend(fontsize=8)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(out / "csi_overall.png", dpi=110)
    plt.close(fig)
    names.append("csi_overall.png")

    fig, axes = plt.subplots(1, 2, figsize=(9, 4.2))
    for ax, r in zip(axes, [r for r in results if r.test.startswith("Standard")]):
        g = ranked_gauges(r)
        ax.scatter(g.base_csi_v.fillna(0), g.model_csi_v, color="#1f4e79")
        ax.plot([0, 1], [0, 1], color="#999", linestyle="--", linewidth=1)
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        ax.set_xlabel("Baseline CSI")
        ax.set_ylabel("Model CSI")
        ax.set_title(f"Task {r.task}, per gauge (above the line: model better)", fontsize=9)
        ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(out / "csi_per_gauge.png", dpi=110)
    plt.close(fig)
    names.append("csi_per_gauge.png")

    fig, ax = plt.subplots(figsize=(5, 5))
    for r, colour in zip([r for r in results if r.test.startswith("Standard")], ("#1f4e79", "#e66101")):
        bins = np.linspace(0, 1, 11)
        which = np.clip(np.digitize(r.test_probs, bins) - 1, 0, 9)
        xs_, ys_ = [], []
        for b in range(10):
            m = which == b
            if m.sum() >= 20:
                xs_.append(r.test_probs[m].mean())
                ys_.append(r.test_truth[m].mean())
        ax.plot(xs_, ys_, marker="o", color=colour, label=f"Task {r.task}")
    ax.plot([0, 1], [0, 1], color="#999", linestyle="--", linewidth=1)
    ax.set_xlabel("Forecast probability (calibrated)")
    ax.set_ylabel("Observed flood frequency")
    ax.set_title("Reliability on test years (bins with 20+ days)", fontsize=9)
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(out / "reliability.png", dpi=110)
    plt.close(fig)
    names.append("reliability.png")
    return names


def _best_r(match: dict) -> float:
    """The highest correlation among a match's candidate cells."""
    return max(c["correlation"] for c in match["candidates"] if c["correlation"] is not None)


def render(ev: dict, label: str, image_dir: str) -> str:
    built, results, held_out = ev["built"], ev["results"], ev["held_out"]
    names = {b.gauge["site_id"]: b.gauge["name"] for b in built}
    lines = [
        f"# Layer 2 results: {label}",
        "",
        "Generated by `ml/layer2/run.py evaluate`. Every number below comes from the cached "
        "USGS, GloFAS and rainfall data; nothing is typed in by hand.",
        "",
        "**Setup.** Gauges: real USGS daily mean discharge. A day is a *flood day* when observed "
        "flow is above the gauge's 2 year flood flow, fitted (Gumbel) on observed annual maxima of "
        "the training years only. Train 1997-2014, validate 2015-2017 (isotonic calibration and the "
        "decision threshold that maximises CSI), test 2018-2022, used once. The baseline is today's "
        "rule: GloFAS discharge above its own 2 year level (fitted on training years) on day t.",
        "",
        "## Overall, test years 2018-2022",
        "",
        *overall_table(results),
        "",
        "*POD* (hit rate): share of flood days that were flagged. *FAR* (false alarm ratio): share "
        "of flagged days that were not flood days. *CSI*: hits / (hits + misses + false alarms), "
        "1 is perfect. *Brier*: mean squared error of the model's probabilities, lower is better; "
        "the *reference* always forecasts the training years' flood rate.",
        "",
        f"Leave gauges out: {len(held_out)} gauges ({', '.join(held_out)}) were kept out of "
        "training, calibration and threshold choice, and the test rows are only theirs.",
        "",
        f"![CSI, baseline vs model]({image_dir}/csi_overall.png)",
        "",
        "## Gauges",
        "",
        "| Gauge | State | Area (km²) | Matched GloFAS cell | r (2008-2014) | Observed 2 year flow (m³/s) | GloFAS 2 year level (m³/s) |",
        "|---|---|---:|---|---:|---:|---:|",
    ]
    for b in built:
        g, m = b.gauge, b.match
        lines.append(
            f"| {g['site_id']} {g['name']} | {g.get('state', '')} | {g['drainage_area_km2']:.0f} "
            f"| {m['cell'][0]:.3f}, {m['cell'][1]:.3f} | {m['correlation']:.2f} "
            f"| {b.obs_threshold:.1f} | {b.glofas_levels[2]:.1f} |"
        )
    moved = [b for b in built if b.match.get("selection") == "correlation_scale_safe"]
    small = [b for b in built if b.glofas_levels[2] < 0.1 * b.obs_threshold]
    lines += [
        "",
        "**How cells are matched.** Of the nearest GloFAS cell and its 8 neighbours, the one whose "
        "flow correlates best with the gauge over 2008-2014 wins, unless its GloFAS 2 year level is "
        "under a tenth of the gauge's observed 2 year flow. Correlation ignores size, so a small side "
        "stream that rises with the same storms can win. In that case a cell with at least 95% of the "
        "winning correlation and a plausible size replaces it, the one closest in size to the gauge. "
        "Both 2 year flows are fitted on training years only.",
    ]
    if moved:
        lines += [
            "",
            f"**Replaced side streams.** For {len(moved)} of {len(built)} gauges the best-correlated cell "
            "was a side stream and a main river cell replaced it: "
            + "; ".join(
                f"{b.gauge['site_id']} {b.gauge['name']} (r {_best_r(b.match):.3f} side stream, "
                f"r {b.match['correlation']:.3f} chosen)" for b in moved)
            + ".",
        ]
    if small:
        lines += [
            "",
            f"**Cell matching limit.** For {len(small)} of {len(built)} gauges no cell close enough in "
            "correlation was a plausible size, so the matched cell is most likely still a small side "
            "stream, not the gauged river: "
            + "; ".join(f"{b.gauge['site_id']} {b.gauge['name']} ({b.glofas_levels[2]:.1f} against "
                        f"{b.obs_threshold:.1f} m³/s)" for b in small)
            + ". The baseline and the model both use that cell, so the comparison is still like for like.",
        ]
    for r in results:
        lines += ["", f"## Per gauge: {r.test}, Task {r.task} ({TASKS[r.task]})", "", *per_gauge_table(r, names)]
    for r in [r for r in results if r.test.startswith("Standard")]:
        ranked = ranked_gauges(r)
        if len(ranked) >= 2:
            k = min(5, len(ranked) // 2)
            lines += ["", f"## Best and worst gauges, Task {r.task} (model CSI)", ""]
            for title, part in (("Best", ranked.head(k)), ("Worst", ranked.tail(k).iloc[::-1])):
                lines.append(f"**{title}:** " + "; ".join(
                    f"{x.site_id} {names[x.site_id]} (model {x.model_csi_v:.2f}, baseline {_f(x.base_csi_v)}, "
                    f"{x.flood_days} flood days)" for x in part.itertuples()))
                lines.append("")
    lines += [
        "Possible reasons for these rankings, checked against the numbers: "
        "[layer2_notes.md](layer2_notes.md).",
        "",
        f"![CSI per gauge]({image_dir}/csi_per_gauge.png)",
        "",
        f"![Reliability]({image_dir}/reliability.png)",
        "",
    ]
    return "\n".join(lines)


def summary_json(ev: dict) -> list[dict]:
    return [
        {"test": r.test, "task": r.task, "test_days": r.test_rows, "flood_days": int(r.test_truth.sum()),
         "baseline": r.baseline, "model": r.model, "brier": r.brier, "brier_reference": r.brier_reference,
         "threshold": r.threshold}
        for r in ev["results"]
    ]


def render_metrics_for_card(ev: dict) -> str:
    """The model card's metrics block: the same numbers as the results page."""
    built = ev["built"]
    floods = {r.task: int(r.test_truth.sum()) for r in ev["results"] if r.test.startswith("Standard")}
    lines = [
        f"Test years 2018-2022, {len(built)} gauges ({floods.get('A', 0)} Task A flood days in the "
        f"standard test). Held-out gauges for the leave-gauges-out test: {', '.join(ev['held_out'])}.",
        "",
        *overall_table(ev["results"]),
    ]
    return "\n".join(lines)


def save(ev: dict, label: str, md_path: Path, image_dir: Path, image_ref: str) -> None:
    plot_outputs(ev["results"], image_dir, label)
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(render(ev, label, image_ref), encoding="utf-8")
    (image_dir / "model_card_metrics.md").write_text(render_metrics_for_card(ev), encoding="utf-8")
    (image_dir / "summary.json").write_text(json.dumps(summary_json(ev), indent=1), encoding="utf-8")
