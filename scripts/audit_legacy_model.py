"""Audit the model deployed during the internship (``prediction.pkl``).

The legacy file is a pickled scikit-learn ``GradientBoostingClassifier``
trained on the confidential data; it is NOT part of the repository. Run this
script locally against it to reproduce the audit figures in the README::

    python scripts/audit_legacy_model.py --model path/to/prediction.pkl \
        --raw-dir path/to/real/extracts --out reports/legacy_model_audit_real.json

Only open pickle files you created yourself: unpickling can execute code.
"""

from __future__ import annotations

import argparse
import json
import pickle
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from clientperf.data import load_invoices
from clientperf.ml.evaluation import monotonicity_violations
from clientperf.ml.target import PerformanceRule, modeling_frame

#: Inputs reported in the internship notebook / README to illustrate the bug.
PROBES = [(120000, 95000), (80000, 17000), (200000, 20000), (50000, 50000)]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--raw-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("reports/legacy_model_audit_real.json"))
    args = parser.parse_args()

    with args.model.open("rb") as fh:
        model = pickle.load(fh)  # noqa: S301 - the user's own legacy file
    X = modeling_frame(load_invoices(args.raw_dir))
    rule = PerformanceRule().fit(X)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        train_pred = model.predict(X.to_numpy())
        probes = {
            f"CA={ca}, Rec={rec}": {
                "model": int(model.predict(np.array([[ca, rec]]))[0]),
                "rule": int(rule.predict(pd.DataFrame({"ca_tnd": [ca], "recouvrement_eur": [rec]}))[0]),
            }
            for ca, rec in PROBES
        }
        grid = monotonicity_violations(model, X)
    report = {
        "model_class": type(model).__name__,
        "n_rows": len(X),
        "agreement_with_rule_on_data": round(float((train_pred == rule.predict(X)).mean()), 4),
        "probes": probes,
        "grid_check": grid,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
