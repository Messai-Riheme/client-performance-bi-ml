"""Saving and loading the model bundle used by the prediction API."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn

from clientperf import __version__, config

BUNDLE_KEYS = {"model", "model_name", "features", "rule", "metrics", "data_source", "sklearn_version", "created_at"}


def save_bundle(model, model_name: str, rule: dict, metrics: dict, data_source: str, path: Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    bundle = {
        "model": model,
        "model_name": model_name,
        "features": list(config.FEATURES),
        "rule": rule,
        "metrics": metrics,
        "data_source": data_source,
        "sklearn_version": sklearn.__version__,
        "clientperf_version": __version__,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    joblib.dump(bundle, path)
    return path


def load_bundle(path: Path | str = config.MODEL_PATH) -> dict:
    """Load a bundle and check its structure.

    Only load bundles produced by this project: joblib/pickle files can
    execute code when loaded.
    """
    bundle = joblib.load(Path(path))
    if not isinstance(bundle, dict) or not BUNDLE_KEYS.issubset(bundle):
        raise ValueError(f"{path} is not a clientperf model bundle")
    return bundle


def predict_one(bundle: dict, ca_tnd: float, recouvrement_eur: float) -> dict:
    """Predict a single observation and return a JSON-ready dict."""
    X = pd.DataFrame([[ca_tnd, recouvrement_eur]], columns=bundle["features"]).to_numpy(dtype=float)
    model = bundle["model"]
    pred = int(np.asarray(model.predict(X))[0])
    proba = float(model.predict_proba(X)[0, 1]) if hasattr(model, "predict_proba") else None
    rule = bundle["rule"]
    rule_pred = int(ca_tnd >= rule["ca_threshold"] and recouvrement_eur >= rule["recouvrement_threshold"])
    return {
        "prediction": pred,
        "label": "performant" if pred == 1 else "non performant",
        "probability": None if proba is None else round(proba, 4),
        "rule_prediction": rule_pred,
        "thresholds": {"CA_TND": rule["ca_threshold"], "Recouvrement_€": rule["recouvrement_threshold"]},
    }
