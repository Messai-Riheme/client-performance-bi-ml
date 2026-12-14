"""Definition of the "client performant" target.

Business rule used during the internship (kept unchanged): an invoice line
is *performant* when both its revenue in TND **and** its recovered amount in
EUR are in the top quartile, i.e. greater than or equal to the 75th
percentile of the reference data.

Two corrections compared with the original notebook:

1. the percentiles are now computed **on the training data only**
   (:class:`PerformanceRule.fit`) - the notebook computed them on the full
   dataset before the train/test split, which leaks test information into
   the labels;
2. the rule is an explicit, serialisable object, so the API can return the
   thresholds used and the model can be checked against them.

Important caveat (documented in the README): because the label is a
deterministic function of the two model inputs, a classifier trained on it
can at best *re-discover* the rule. The rule itself is therefore the
reference baseline every model is compared with.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from clientperf import config


@dataclass
class PerformanceRule:
    quantile: float = config.PERFORMANCE_QUANTILE
    ca_threshold: float | None = None
    recouvrement_threshold: float | None = None

    def fit(self, X: pd.DataFrame) -> PerformanceRule:
        self.ca_threshold = float(X["ca_tnd"].quantile(self.quantile))
        self.recouvrement_threshold = float(X["recouvrement_eur"].quantile(self.quantile))
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        if self.ca_threshold is None or self.recouvrement_threshold is None:
            raise RuntimeError("PerformanceRule must be fitted before predict().")
        return (
            (X["ca_tnd"].to_numpy() >= self.ca_threshold)
            & (X["recouvrement_eur"].to_numpy() >= self.recouvrement_threshold)
        ).astype(int)

    def to_dict(self) -> dict:
        return asdict(self)


def modeling_frame(invoices: pd.DataFrame) -> pd.DataFrame:
    """Build the modelling table used in the internship: EXPORT invoices with
    ``CA TND`` and ``Recouvrement €`` (rows with a missing value are dropped)."""
    export = invoices[invoices["segment"] == "EXPORT"]
    frame = pd.DataFrame(
        {
            "ca_tnd": export["invoice_amount_tnd"].to_numpy(),
            "recouvrement_eur": export["recovered_amount"].to_numpy(),
        }
    )
    return frame.dropna().reset_index(drop=True)
