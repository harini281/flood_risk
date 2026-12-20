"""Layer 2: compare a gauged-flow flood model with the GloFAS baseline.

This module is intentionally I/O-light: download and cache helpers live in
`sources.py`; this file turns cached series into features and evaluates models.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd
from scipy.stats import pearsonr
from sklearn.calibration import CalibratedClassifierCV
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import brier_score_loss

from app.risk.thresholds import annual_maxima, gumbel_return_levels

TRAIN_END = date(2014, 12, 31)
VALID_START = date(2015, 1, 1)
VALID_END = date(2017, 12, 31)
TEST_START = date(2018, 1, 1)


def iso_year(day: str | date) -> int:
    return date.fromisoformat(day) if isinstance(day, str) else day


def training_correlation(
    gauge: dict[str, float], candidate: dict[str, float], training_end: date = TRAIN_END
) -> float:
    """Pearson correlation of daily flows on shared days up to the end of training (NaN if too few)."""
    gauge_frame = pd.Series({d: v for d, v in gauge.items() if not d.startswith("_")}, dtype=float)
    gauge_frame.index = pd.to_datetime(gauge_frame.index)
    flow = pd.Series({d: v for d, v in candidate.items() if not d.startswith("_")}, dtype=float)
    if flow.empty:
        return float("nan")
    flow.index = pd.to_datetime(flow.index)
    overlap = gauge_frame.loc[:pd.Timestamp(training_end)].to_frame("gauge").join(
        flow.rename("glofas"), how="inner"
    ).dropna()
    if len(overlap) <= 2 or overlap["glofas"].nunique() < 2:
        return float("nan")
    return float(pearsonr(overlap["gauge"], overlap["glofas"]).statistic)


def choose_glofas_cell(
    gauge: dict[str, float], candidates: Iterable[dict[str, float]], training_end: date = TRAIN_END
) -> tuple[dict[str, float], float]:
    """Choose the candidate with the highest Pearson correlation in training years."""
    best = None
    best_rho = -np.inf
    for candidate in candidates:
        rho = training_correlation(gauge, candidate, training_end)
        if np.isfinite(rho) and rho > best_rho:
            best_rho = float(rho)
            best = candidate
    if best is None:
        raise ValueError("No candidate has enough training overlap")
    return best, best_rho


def observed_flood_threshold(
    gauge: dict[str, float], training_end: date = TRAIN_END
) -> float:
    """Fit the observed 2 year flow from training annual maxima only."""
    dates = [d for d in gauge if date.fromisoformat(d) <= training_end]
    values = [gauge[d] for d in dates]
    maxima = annual_maxima(dates, values)
    return gumbel_return_levels(maxima.values()).levels[2]


def gumbel_flood_levels(series: dict[str, float], training_end: date = TRAIN_END) -> dict[int, float]:
    dates = [d for d in series if date.fromisoformat(d) <= training_end]
    values = [series[d] for d in dates]
    return gumbel_return_levels(annual_maxima(dates, values).values()).levels


def task_b_label(gauge: dict[str, float], threshold: float) -> dict[str, bool]:
    """Labels at day t look only at t+1, t+2 and t+3."""
    days = sorted(gauge)
    by_day = {d: gauge[d] > threshold for d in days}
    return {
        d: any(by_day.get((date.fromisoformat(d) + timedelta(days=n)).isoformat(), False) for n in (1, 2, 3))
        for d in days
    }


def make_features(
    gauge: dict[str, float],
    glofas: dict[str, float],
    rain: dict[str, float],
    drainage_area_km2: float,
    levels: dict[int, float],
) -> pd.DataFrame:
    """Past/same-day features only. GloFAS t-7..t and rainfall t-1..t windows."""
    index = sorted(set(gauge).intersection(glofas).intersection(rain))
    rows = []
    for d in index:
        day = date.fromisoformat(d)
        glo = [glofas.get((day - timedelta(days=n)).isoformat()) for n in range(7, -1, -1)]
        if any(v is None for v in glo):
            continue
        q = glo[-1]
        rain_1 = [rain.get((day - timedelta(days=n)).isoformat()) for n in range(1)]
        rain_3 = [rain.get((day - timedelta(days=n)).isoformat()) for n in range(3)]
        rain_7 = [rain.get((day - timedelta(days=n)).isoformat()) for n in range(7)]
        if any(v is None for v in rain_1 + rain_3 + rain_7):
            continue
        row = {f"glofas_t_minus_{n}": glofas.get((day - timedelta(days=n)).isoformat()) for n in range(7, -1, -1)}
        row.update({
            "glofas_ratio_2y": q / levels[2],
            "glofas_ratio_5y": q / levels[5],
            "glofas_ratio_20y": q / levels[20],
            "glofas_change_1d": q - glofas.get((day - timedelta(days=1)).isoformat()),
            "glofas_change_3d": q - glofas.get((day - timedelta(days=3)).isoformat()),
            "glofas_change_7d": q - glofas.get((day - timedelta(days=7)).isoformat()),
            "rain_1d": sum(rain_1),
            "rain_3d": sum(rain_3),
            "rain_7d": sum(rain_7),
            "month": day.month,
            "drainage_area_km2": drainage_area_km2,
        })
        rows.append((d, row))
    return pd.DataFrame({d: row for d, row in rows}).T


def split_frame(frame: pd.DataFrame):
    days = pd.to_datetime(frame.index)
    train = frame[days <= pd.Timestamp(TRAIN_END)]
    valid = frame[(days >= pd.Timestamp(VALID_START)) & (days <= pd.Timestamp(VALID_END))]
    test = frame[days >= pd.Timestamp(TEST_START)]
    return train, valid, test


def contingency(y_true, y_pred) -> dict[str, float]:
    y_true = np.asarray(y_true, dtype=bool)
    y_pred = np.asarray(y_pred, dtype=bool)
    hit = int(np.sum(y_true & y_pred))
    miss = int(np.sum(y_true & ~y_pred))
    fa = int(np.sum(~y_true & y_pred))
    pod = hit / (hit + miss) if hit + miss else 0.0
    far = fa / (hit + fa) if hit + fa else 0.0
    csi = hit / (hit + miss + fa) if hit + miss + fa else 0.0
    return {"hit": hit, "miss": miss, "false_alarm": fa, "pod": pod, "far": far, "csi": csi}


def choose_csi_threshold(y_true, probabilities) -> float:
    candidates = np.unique(np.concatenate(([0.0], np.asarray(probabilities), [1.0])))
    best_t, best_csi = 0.5, -1.0
    for threshold in candidates:
        score = contingency(y_true, np.asarray(probabilities) >= threshold)["csi"]
        if score > best_csi:
            best_t, best_csi = float(threshold), score
    return best_t


# Cell matching: a correlation winner whose 2 year flow is under SCALE_MIN_RATIO of the
# gauge's is a side stream; a cell keeping SCALE_MIN_CORRELATION of its correlation may replace it.
SCALE_MIN_RATIO = 0.1
SCALE_MIN_CORRELATION = 0.95


def choose_scale_safe_cell(candidates: list[dict], gauge_2y: float) -> tuple[dict, str]:
    """Pick the best-correlated cell, unless it is implausibly small for the gauge.

    Returns the cell and how it was chosen: "correlation" (the winner is a plausible size,
    or its size is unknown), "correlation_scale_safe" (a near-equal cell of plausible size
    replaced a winner under SCALE_MIN_RATIO of the gauge's 2 year flow), or
    "correlation_severe_mismatch" (the winner is too small and no cell can replace it).
    Among replacements, the one closest in size to the gauge wins. Candidates without a
    known glofas_2y can never be a replacement.
    """
    valid = [c for c in candidates if c.get("correlation") is not None]
    if not valid:
        raise ValueError("No candidate has a correlation")
    if gauge_2y <= 0:
        raise ValueError("The gauge's 2 year flow must be positive")
    winner = max(valid, key=lambda c: c["correlation"])
    if winner.get("glofas_2y") is None or winner["glofas_2y"] >= SCALE_MIN_RATIO * gauge_2y:
        return winner, "correlation"
    close = [
        c for c in valid
        if c["correlation"] >= SCALE_MIN_CORRELATION * winner["correlation"]
        and c.get("glofas_2y") is not None
        and c["glofas_2y"] >= SCALE_MIN_RATIO * gauge_2y
    ]
    if not close:
        return winner, "correlation_severe_mismatch"
    return min(close, key=lambda c: abs(np.log(c["glofas_2y"] / gauge_2y))), "correlation_scale_safe"


def calibrate_isotonic(model, x_valid, y_valid):
    raw = model.predict_proba(x_valid)[:, 1]
    return IsotonicRegression(out_of_bounds="clip").fit(raw, y_valid)


def train_lightgbm(x_train, y_train):
    try:
        import lightgbm as lgb
    except ImportError as exc:
        raise RuntimeError("LightGBM is required; install lightgbm") from exc
    positive = max(int(np.sum(y_train)), 1)
    negative = max(len(y_train) - positive, 1)
    model = lgb.LGBMClassifier(
        n_estimators=300,
        learning_rate=0.05,
        num_leaves=31,
        class_weight={0: 1.0, 1: negative / positive},
        random_state=17,
        verbosity=-1,
    )
    model.fit(np.asarray(x_train), np.asarray(y_train))
    return model


def main() -> None:
    gauges = json.loads((Path(__file__).resolve().parents[1] / "usgs" / "gauges.json").read_text())
    print(f"Configured {len(gauges)} USGS gauges; use the download runner to populate ml/data before training.")


if __name__ == "__main__":
    main()
