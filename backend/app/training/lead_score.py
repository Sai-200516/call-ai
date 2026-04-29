"""Lightweight lead-scoring (LightGBM).

Trains nightly from labelled CallRecord rows. Falls back to a hand-tuned
heuristic until enough data accumulates (>=200 rows).
"""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np

log = logging.getLogger("training.lead_score")

_MODEL_PATH = Path("./data/models/lead_score.txt")


def heuristic_score(features: dict) -> float:
    s = 50.0
    s += min(features.get("duration_s", 0) / 60.0, 5) * 4   # up to +20 for long calls
    s += features.get("n_objections", 0) * -3
    s += features.get("sentiment_slope", 0) * 20
    s += {"morning": 5, "afternoon": 3, "evening": 0}.get(features.get("time_bucket", "afternoon"), 0)
    return float(max(0.0, min(100.0, s)))


def predict(features: dict) -> float:
    if not _MODEL_PATH.exists():
        return heuristic_score(features)
    try:
        import lightgbm as lgb

        booster = lgb.Booster(model_file=str(_MODEL_PATH))
        x = np.array([[
            features.get("duration_s", 0),
            features.get("talk_ratio", 0.5),
            features.get("n_objections", 0),
            features.get("sentiment_slope", 0),
            features.get("hour_of_day", 12),
        ]])
        y = booster.predict(x)[0]
        return float(max(0.0, min(100.0, y * 100.0)))
    except Exception as e:
        log.warning("LightGBM predict failed: %s", e)
        return heuristic_score(features)


def train_from_calls(rows: list[dict]) -> None:
    if len(rows) < 200:
        log.info("Not enough rows (%d) for lead score training; skipping.", len(rows))
        return
    import lightgbm as lgb

    X = np.array([[
        r["duration_s"], r["talk_ratio"], r["n_objections"],
        r["sentiment_slope"], r["hour_of_day"],
    ] for r in rows], dtype=np.float32)
    y = np.array([1.0 if r["outcome"] in ("sale", "meeting_booked") else 0.0 for r in rows], dtype=np.float32)
    ds = lgb.Dataset(X, label=y)
    params = {"objective": "binary", "metric": "auc", "verbosity": -1, "num_leaves": 31, "learning_rate": 0.05}
    booster = lgb.train(params, ds, num_boost_round=200)
    _MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    booster.save_model(str(_MODEL_PATH))
    log.info("Lead-score model saved to %s", _MODEL_PATH)
