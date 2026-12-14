"""Train, evaluate and save the client-performance classifier.

Usage::

    python -m clientperf.ml.train                      # synthetic sample
    CLIENTPERF_RAW_DIR=/path/to/real python -m clientperf.ml.train --data-source real \
        --metrics-out reports/metrics_real.json --no-save-model
"""

from __future__ import annotations

import argparse
import json
import warnings
from pathlib import Path

import pandas as pd
from sklearn.base import clone

from clientperf import config
from clientperf.data import load_invoices
from clientperf.ml.evaluation import cross_validate_models, monotonicity_violations, reproduce_legacy_protocol
from clientperf.ml.models import NON_DEPLOYABLE, candidate_models
from clientperf.ml.persistence import save_bundle
from clientperf.ml.recovery_risk import evaluate_recovery_risk
from clientperf.ml.target import PerformanceRule, modeling_frame

#: Tie-break order when two models have the same mean F1: prefer the simplest.
SIMPLICITY = ["decision_tree_depth2", "logistic_regression", "hist_gb_monotonic",
              "gradient_boosting_legacy", "svm_sigmoid_legacy"]  # fmt: skip


def select_model(summary: pd.DataFrame, tolerance: float = 0.01) -> str:
    """Best deployable model by mean F1; within ``tolerance`` prefer the simplest
    and, among those, models with no monotonicity issue (checked by caller)."""
    deployable = summary.loc[[m for m in summary.index if m not in NON_DEPLOYABLE]]
    best = deployable["f1_mean"].max()
    contenders = [m for m in SIMPLICITY if m in deployable.index and deployable.loc[m, "f1_mean"] >= best - tolerance]
    return contenders[0]


def run(raw_dir: Path | None, data_source: str, n_repeats: int = 10) -> tuple[dict, object, PerformanceRule, str]:
    invoices = load_invoices(raw_dir)
    X = modeling_frame(invoices)
    models = candidate_models()
    _, summary = cross_validate_models(X, models, n_repeats=n_repeats)

    name = select_model(summary)
    rule = PerformanceRule().fit(X)
    y = rule.predict(X)
    final = clone(models[name]).fit(X.to_numpy(), y)

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        mono = {m: monotonicity_violations(clone(models[m]).fit(X.to_numpy(), y), X)
                for m in models if m not in NON_DEPLOYABLE}  # fmt: skip

    metrics = {
        "data_source": data_source,
        "dataset": {"n_rows": len(X), "n_positive": int(y.sum()), "positive_rate": round(float(y.mean()), 4)},
        "protocol": {
            "cv": "RepeatedStratifiedKFold",
            "n_splits": summary.attrs["n_splits"],
            "n_repeats": summary.attrs["n_repeats"],
            "label_thresholds": "fitted on the training fold only",
        },
        "cv_summary": summary.round(4).reset_index().to_dict(orient="records"),
        "selected_model": name,
        "selection_rule": "highest mean F1 among deployable models; ties (<=0.01) -> simplest model",
        "grid_checks": mono,
        "legacy_protocol_reproduction": {
            m: reproduce_legacy_protocol(X, models[m]) for m in ("gradient_boosting_legacy", "svm_sigmoid_legacy")
        },
        # Thresholds of the real data are business information: not exported.
        "final_rule": rule.to_dict() if data_source == "synthetic" else {"quantile": rule.quantile},
        "recovery_risk_study": evaluate_recovery_risk(invoices),
    }
    return metrics, final, rule, name


def main() -> None:
    parser = argparse.ArgumentParser(description="Train the client-performance classifier")
    parser.add_argument("--raw-dir", type=Path, default=None, help="folder with the two extracts (default: config)")
    parser.add_argument("--data-source", default="synthetic", choices=["synthetic", "real"])
    parser.add_argument("--model-out", type=Path, default=config.MODEL_PATH)
    parser.add_argument("--metrics-out", type=Path, default=config.REPORTS_DIR / "metrics_synthetic.json")
    parser.add_argument("--n-repeats", type=int, default=10)
    parser.add_argument("--no-save-model", action="store_true", help="only write the metrics")
    args = parser.parse_args()

    metrics, model, rule, name = run(args.raw_dir, args.data_source, args.n_repeats)
    args.metrics_out.parent.mkdir(parents=True, exist_ok=True)
    args.metrics_out.write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"metrics written to {args.metrics_out}")
    cv = {r["model"]: r for r in metrics["cv_summary"]}
    for m, r in cv.items():
        print(f"  {m:26s} F1={r['f1_mean']:.3f}±{r['f1_std']:.3f}  ROC-AUC={r['roc_auc_mean']:.3f}  "
              f"bal.acc={r['balanced_accuracy_mean']:.3f}")  # fmt: skip
    print(f"selected model: {name}")
    if not args.no_save_model:
        sel = next(r for r in metrics["cv_summary"] if r["model"] == name)
        summary = {k: sel[k] for k in ("f1_mean", "f1_std", "roc_auc_mean", "balanced_accuracy_mean")}
        save_bundle(model, name, rule.to_dict(), summary, args.data_source, args.model_out)
        print(f"model saved to {args.model_out}")


if __name__ == "__main__":
    main()
