from __future__ import annotations

from pathlib import Path

import pytest
from sklearn.base import clone

from clientperf.data import load_invoices
from clientperf.data.synthetic import write_sample
from clientperf.ml.models import candidate_models
from clientperf.ml.persistence import save_bundle
from clientperf.ml.target import PerformanceRule, modeling_frame


@pytest.fixture(scope="session")
def raw_dir(tmp_path_factory) -> Path:
    path = tmp_path_factory.mktemp("raw")
    write_sample(path, n_per_year=40, seed=7)
    return path


@pytest.fixture(scope="session")
def invoices(raw_dir):
    return load_invoices(raw_dir)


@pytest.fixture(scope="session")
def model_frame(invoices):
    return modeling_frame(invoices)


@pytest.fixture(scope="session")
def bundle_path(tmp_path_factory, model_frame) -> Path:
    rule = PerformanceRule().fit(model_frame)
    model = clone(candidate_models()["decision_tree_depth2"]).fit(model_frame.to_numpy(), rule.predict(model_frame))
    path = tmp_path_factory.mktemp("models") / "model.joblib"
    return save_bundle(model, "decision_tree_depth2", rule.to_dict(), {"f1_mean": 1.0}, "synthetic", path)
