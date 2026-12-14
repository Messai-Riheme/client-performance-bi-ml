"""Candidate models for the client-performance classifier."""

from __future__ import annotations

import numpy as np
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import GradientBoostingClassifier, HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier

from clientperf import config

RS = config.RANDOM_STATE


class ThresholdRuleClassifier(ClassifierMixin, BaseEstimator):
    """The business rule expressed as a scikit-learn estimator.

    ``fit`` learns the two percentiles from the training data; ``predict``
    applies ``CA >= q(CA) and Recouvrement >= q(Recouvrement)``. Used as the
    reference baseline.
    """

    def __init__(self, quantile: float = config.PERFORMANCE_QUANTILE):
        self.quantile = quantile

    def fit(self, X, y=None):
        X = np.asarray(X, dtype=float)
        self.thresholds_ = np.quantile(X, self.quantile, axis=0)
        self.classes_ = np.array([0, 1])
        return self

    def predict(self, X):
        X = np.asarray(X, dtype=float)
        return (self.thresholds_ <= X).all(axis=1).astype(int)

    def predict_proba(self, X):
        p = self.predict(X).astype(float)
        return np.column_stack([1 - p, p])


def candidate_models() -> dict[str, BaseEstimator]:
    """Models compared in cross-validation.

    * ``majority_baseline`` - always predicts the majority class;
    * ``business_rule`` - the rule itself with train-fold percentiles;
    * ``logistic_regression`` - linear baseline (standardised inputs);
    * ``decision_tree_depth2`` - the simplest tree able to express an AND of two thresholds;
    * ``gradient_boosting_legacy`` - the configuration deployed during the internship;
    * ``svm_sigmoid_legacy`` - the SVM tried in the internship notebook;
    * ``hist_gb_monotonic`` - gradient boosting constrained to be
      non-decreasing in both inputs (a higher revenue or recovery can never
      lower the predicted performance - the legacy model violated this).
    """
    return {
        "majority_baseline": DummyClassifier(strategy="most_frequent"),
        "business_rule": ThresholdRuleClassifier(),
        "logistic_regression": make_pipeline(
            StandardScaler(), LogisticRegression(class_weight="balanced", solver="liblinear", random_state=RS)
        ),
        "decision_tree_depth2": DecisionTreeClassifier(max_depth=2, class_weight="balanced", random_state=RS),
        "gradient_boosting_legacy": GradientBoostingClassifier(random_state=RS),
        # unscaled, exactly as in the internship notebook
        "svm_sigmoid_legacy": SVC(kernel="sigmoid", probability=True, random_state=RS),
        "hist_gb_monotonic": HistGradientBoostingClassifier(
            monotonic_cst=[1, 1], max_depth=3, learning_rate=0.1, max_iter=200,
            min_samples_leaf=3, class_weight="balanced", random_state=RS,
        ),
    }  # fmt: skip


#: Models that are reference points and never selected for deployment.
NON_DEPLOYABLE = {"majority_baseline", "business_rule"}
