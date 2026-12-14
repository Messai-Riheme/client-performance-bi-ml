"""Exploratory model: risk that an invoice is not fully recovered.

Why this second model? The performance label of the main classifier is a
deterministic rule on the model inputs, so it cannot reveal anything new.
A decision-useful question for the finance team is *at invoicing time*,
"will this invoice still have an outstanding balance?". This model uses
only information known when the invoice is issued (segment, client,
department, country, month, amount) - never the recovered or outstanding
amounts, which would leak the answer.

Two evaluations are reported:

* repeated stratified K-fold (random split);
* a **temporal hold-out**: train on 2022, test on 2023, which is how the
  model would actually be used.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import RepeatedStratifiedKFold, cross_validate
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler

from clientperf import config
from clientperf.ml.evaluation import _scores

CATEGORICAL = ["segment", "client_name", "department", "country"]
NUMERIC = ["log_amount_tnd", "month"]
#: An invoice is "at risk" when more than 1 % of it is still outstanding.
OUTSTANDING_SHARE = 0.01


def risk_frame(invoices: pd.DataFrame) -> pd.DataFrame:
    df = invoices.dropna(subset=["invoice_date", "invoice_amount_tnd", "outstanding_amount_tnd"]).copy()
    df = df[~df["dq_date_out_of_period"] & (df["invoice_amount_tnd"] > 0)]
    df["log_amount_tnd"] = np.log1p(df["invoice_amount_tnd"])
    df["month"] = df["invoice_date"].dt.month
    df["year"] = df["invoice_date"].dt.year
    df["at_risk"] = (df["outstanding_amount_tnd"] > OUTSTANDING_SHARE * df["invoice_amount_tnd"]).astype(int)
    return df[CATEGORICAL + NUMERIC + ["year", "at_risk"]].reset_index(drop=True)


def _preprocessor() -> ColumnTransformer:
    return ColumnTransformer(
        [
            ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL),
            ("num", Pipeline([("id", FunctionTransformer()), ("sc", StandardScaler())]), NUMERIC),
        ]
    )


def risk_models() -> dict[str, Pipeline]:
    rs = config.RANDOM_STATE
    return {
        "majority_baseline": Pipeline([("prep", _preprocessor()), ("clf", DummyClassifier(strategy="most_frequent"))]),
        "logistic_regression": Pipeline(
            [("prep", _preprocessor()), ("clf", LogisticRegression(C=0.5, class_weight="balanced", solver="liblinear"))]
        ),
        "hist_gradient_boosting": Pipeline(
            [
                ("prep", _preprocessor()),
                ("clf", HistGradientBoostingClassifier(max_depth=3, max_iter=150, learning_rate=0.05,
                                                       class_weight="balanced", random_state=rs)),
            ]
        ),
    }  # fmt: skip


def evaluate_recovery_risk(invoices: pd.DataFrame, n_repeats: int = 5) -> dict:
    df = risk_frame(invoices)
    X, y = df[CATEGORICAL + NUMERIC], df["at_risk"].to_numpy()
    result: dict = {"n_rows": len(df), "positive_rate": round(float(y.mean()), 4), "cv": {}, "temporal": {}}
    if y.min() == y.max():
        result["error"] = "single class - nothing to learn"
        return result
    n_splits = max(2, min(5, int(np.bincount(y).min())))
    cv = RepeatedStratifiedKFold(n_splits=n_splits, n_repeats=n_repeats, random_state=config.RANDOM_STATE)
    scoring = {"roc_auc": "roc_auc", "f1": "f1", "balanced_accuracy": "balanced_accuracy"}
    for name, model in risk_models().items():
        scores = cross_validate(model, X, y, cv=cv, scoring=scoring, error_score=np.nan)
        result["cv"][name] = {
            m: {
                "mean": round(float(np.nanmean(scores[f"test_{m}"])), 4),
                "std": round(float(np.nanstd(scores[f"test_{m}"])), 4),
            }
            for m in scoring
        }

    train, test = df[df["year"] == 2022], df[df["year"] == 2023]
    if len(train) and len(test) and train["at_risk"].nunique() == 2 and test["at_risk"].nunique() == 2:
        for name, model in risk_models().items():
            est = clone(model).fit(train[CATEGORICAL + NUMERIC], train["at_risk"])
            y_pred = est.predict(test[CATEGORICAL + NUMERIC])
            y_score = est.predict_proba(test[CATEGORICAL + NUMERIC])[:, 1]
            result["temporal"][name] = {
                k: round(float(v), 4) for k, v in _scores(test["at_risk"].to_numpy(), y_pred, y_score).items()
            }
        result["temporal_split"] = {"train": "2022", "test": "2023", "n_train": len(train), "n_test": len(test)}
    return result
