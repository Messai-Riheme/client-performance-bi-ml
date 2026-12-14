"""Leakage-free evaluation of the client-performance classifiers.

Protocol
--------
* Repeated stratified K-fold (default 5 folds x 10 repeats), metrics computed
  on the pooled out-of-fold predictions of each repeat. With ~60 rows
  and ~10 positives, a single 80/20 split (12 test rows, ~2 positives) gives
  an accuracy that moves by 8 points when one row changes - the original
  0.92 / 1.00 accuracies were not statistically meaningful.
* Inside **each fold**, the percentile thresholds that define the label are
  fitted on the training part only, and both parts are labelled with them.
* Metrics suited to an imbalanced binary problem: precision, recall, F1 and
  balanced accuracy on the positive class, ROC-AUC, plus accuracy for
  comparison with the original notebook.
"""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.exceptions import UndefinedMetricWarning
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import RepeatedStratifiedKFold

from clientperf import config
from clientperf.ml.target import PerformanceRule

METRICS = ["accuracy", "balanced_accuracy", "precision", "recall", "f1", "roc_auc"]


def _scores(y_true: np.ndarray, y_pred: np.ndarray, y_score: np.ndarray) -> dict[str, float]:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UndefinedMetricWarning)
        out = {
            "accuracy": accuracy_score(y_true, y_pred),
            "balanced_accuracy": balanced_accuracy_score(y_true, y_pred),
            "precision": precision_score(y_true, y_pred, zero_division=0),
            "recall": recall_score(y_true, y_pred, zero_division=0),
            "f1": f1_score(y_true, y_pred, zero_division=0),
        }
    out["roc_auc"] = roc_auc_score(y_true, y_score) if len(np.unique(y_true)) == 2 else np.nan
    return out


def cross_validate_models(
    X: pd.DataFrame,
    models: dict,
    n_splits: int = 5,
    n_repeats: int = 10,
    random_state: int = config.RANDOM_STATE,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return ``(per_repeat, summary)`` tables.

    For each repetition of the K-fold, out-of-fold predictions are pooled and
    the metrics are computed once on the whole dataset; the summary reports
    the mean and standard deviation over the repetitions. Pooling avoids the
    degenerate folds of a tiny dataset (a test fold with zero positives has
    an undefined F1).

    Stratification uses labels from the full-data rule only to *balance the
    folds*; the labels used for training and scoring are recomputed inside
    each fold from training-fold thresholds.
    """
    strat = PerformanceRule().fit(X).predict(X)
    n_splits = max(2, min(n_splits, int(np.bincount(strat, minlength=2).min())))
    cv = RepeatedStratifiedKFold(n_splits=n_splits, n_repeats=n_repeats, random_state=random_state)
    n = len(X)
    oof = {
        name: {
            "y": np.zeros((n_repeats, n), int),
            "pred": np.zeros((n_repeats, n), int),
            "score": np.zeros((n_repeats, n)),
        }
        for name in models
    }
    for fold, (tr, te) in enumerate(cv.split(X, strat)):
        rep = fold // n_splits
        X_tr, X_te = X.iloc[tr], X.iloc[te]
        rule = PerformanceRule().fit(X_tr)
        y_tr, y_te = rule.predict(X_tr), rule.predict(X_te)
        for name, model in models.items():
            store = oof[name]
            store["y"][rep, te] = y_te
            if len(np.unique(y_tr)) < 2:  # cannot train: predict the only class seen
                store["pred"][rep, te] = y_tr[0]
                store["score"][rep, te] = float(y_tr[0])
                continue
            est = clone(model).fit(X_tr.to_numpy(), y_tr)
            store["pred"][rep, te] = est.predict(X_te.to_numpy())
            store["score"][rep, te] = est.predict_proba(X_te.to_numpy())[:, 1]
    rows = [
        {"model": name, "repeat": rep, **_scores(s["y"][rep], s["pred"][rep], s["score"][rep])}
        for name, s in oof.items()
        for rep in range(n_repeats)
    ]
    per_repeat = pd.DataFrame(rows)
    summary = per_repeat.groupby("model")[METRICS].agg(["mean", "std"])
    summary.columns = [f"{m}_{s}" for m, s in summary.columns]
    summary = summary.sort_values("f1_mean", ascending=False)
    summary.attrs.update(n_splits=n_splits, n_repeats=n_repeats, n_rows=n, n_positive=int(strat.sum()))
    return per_repeat, summary


def reproduce_legacy_protocol(X: pd.DataFrame, model, test_size: float = 0.2, random_state: int = 42) -> dict:
    """Re-run the internship protocol (thresholds on the full data, one
    80/20 split) to check that the original figures are reproduced."""
    from sklearn.model_selection import train_test_split

    y = PerformanceRule().fit(X).predict(X)  # leaky on purpose: original protocol
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=test_size, random_state=random_state)
    est = clone(model).fit(X_tr.to_numpy(), y_tr)
    return {
        "n_test": len(y_te),
        "n_test_positive": int(y_te.sum()),
        "accuracy": float(accuracy_score(y_te, est.predict(X_te.to_numpy()))),
    }


def monotonicity_violations(model, X: pd.DataFrame, n_grid: int = 60) -> dict:
    """Count grid points where increasing an input *lowers* the prediction,
    and disagreements with the business rule fitted on ``X``."""
    rule = PerformanceRule().fit(X)
    ca = np.linspace(0, X["ca_tnd"].max() * 1.5, n_grid)
    rec = np.linspace(0, X["recouvrement_eur"].max() * 1.5, n_grid)
    cc, rr = np.meshgrid(ca, rec, indexing="ij")
    grid = pd.DataFrame({"ca_tnd": cc.ravel(), "recouvrement_eur": rr.ravel()})
    pred = np.asarray(model.predict(grid.to_numpy())).reshape(n_grid, n_grid)
    violations = int((np.diff(pred, axis=0) < 0).sum() + (np.diff(pred, axis=1) < 0).sum())
    disagreement = float((pred.ravel() != rule.predict(grid)).mean())
    return {
        "grid_points": n_grid * n_grid,
        "monotonicity_violations": violations,
        "rule_disagreement_rate": disagreement,
    }
