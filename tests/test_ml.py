import json

import numpy as np
import pandas as pd
import pytest

from clientperf.ml import train
from clientperf.ml.evaluation import cross_validate_models, monotonicity_violations
from clientperf.ml.models import NON_DEPLOYABLE, ThresholdRuleClassifier, candidate_models
from clientperf.ml.persistence import load_bundle, predict_one
from clientperf.ml.target import PerformanceRule


def test_rule_requires_fit():
    with pytest.raises(RuntimeError):
        PerformanceRule().predict(pd.DataFrame({"ca_tnd": [1], "recouvrement_eur": [1]}))


def test_rule_thresholds_come_from_training_data_only(model_frame):
    train_part, test_part = model_frame.iloc[:40], model_frame.iloc[40:]
    rule = PerformanceRule().fit(train_part)
    assert rule.ca_threshold == pytest.approx(train_part["ca_tnd"].quantile(0.75))
    shifted = test_part.assign(ca_tnd=test_part["ca_tnd"] * 100)  # test values must not move the thresholds
    assert PerformanceRule().fit(train_part).ca_threshold == rule.ca_threshold
    assert rule.predict(shifted).sum() >= rule.predict(test_part).sum()


def test_threshold_rule_classifier_matches_rule(model_frame):
    X = model_frame.to_numpy()
    clf = ThresholdRuleClassifier().fit(X)
    np.testing.assert_array_equal(clf.predict(X), PerformanceRule().fit(model_frame).predict(model_frame))


def test_cross_validation_outputs(model_frame):
    models = {
        k: v
        for k, v in candidate_models().items()
        if k in {"majority_baseline", "business_rule", "decision_tree_depth2"}
    }
    per_repeat, summary = cross_validate_models(model_frame, models, n_repeats=2)
    assert len(per_repeat) == 2 * len(models)
    assert {"f1_mean", "roc_auc_mean", "balanced_accuracy_mean"} <= set(summary.columns)
    assert summary.loc["majority_baseline", "f1_mean"] == 0
    assert summary.loc["decision_tree_depth2", "f1_mean"] > 0.7


def test_select_model_never_returns_a_baseline():
    summary = pd.DataFrame(
        {"f1_mean": [1.0, 0.95, 0.949, 0.5]},
        index=["business_rule", "hist_gb_monotonic", "decision_tree_depth2", "logistic_regression"],
    )
    assert train.select_model(summary) == "decision_tree_depth2"  # within tolerance -> simplest
    assert train.select_model(summary, tolerance=0.0) == "hist_gb_monotonic"
    assert not NON_DEPLOYABLE & {train.select_model(summary)}


def test_bundle_roundtrip_and_prediction(bundle_path, model_frame):
    bundle = load_bundle(bundle_path)
    rule = bundle["rule"]
    high = predict_one(bundle, rule["ca_threshold"] * 2, rule["recouvrement_threshold"] * 2)
    low = predict_one(bundle, 0.0, 0.0)
    assert (high["prediction"], high["label"]) == (1, "performant")
    assert low["prediction"] == 0 and low["rule_prediction"] == 0
    assert 0.0 <= high["probability"] <= 1.0


def test_deployed_model_is_monotonic(bundle_path, model_frame):
    report = monotonicity_violations(load_bundle(bundle_path)["model"], model_frame)
    assert report["monotonicity_violations"] == 0


def test_load_bundle_rejects_foreign_objects(tmp_path):
    import joblib

    path = tmp_path / "x.joblib"
    joblib.dump({"not": "a bundle"}, path)
    with pytest.raises(ValueError):
        load_bundle(path)


def test_training_cli_end_to_end(raw_dir, tmp_path, monkeypatch):
    model_out, metrics_out = tmp_path / "m.joblib", tmp_path / "metrics.json"
    monkeypatch.setattr("sys.argv", ["train", "--raw-dir", str(raw_dir), "--model-out", str(model_out),
                                     "--metrics-out", str(metrics_out), "--n-repeats", "2"])  # fmt: skip
    train.main()
    metrics = json.loads(metrics_out.read_text(encoding="utf-8"))
    assert metrics["selected_model"] not in NON_DEPLOYABLE
    assert metrics["protocol"]["label_thresholds"] == "fitted on the training fold only"
    assert "recovery_risk_study" in metrics
    assert load_bundle(model_out)["model_name"] == metrics["selected_model"]
