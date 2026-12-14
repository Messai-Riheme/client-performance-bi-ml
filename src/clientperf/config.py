"""Central configuration: paths, column names and constants.

Every path can be overridden with an environment variable so the same code
runs locally, in tests and inside Docker.
"""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

#: Folder holding the raw invoice extracts. Defaults to the synthetic sample
#: shipped with the repository. Point it to the confidential extracts with
#: ``CLIENTPERF_RAW_DIR`` to reproduce the real results locally.
RAW_DIR = Path(os.getenv("CLIENTPERF_RAW_DIR", PROJECT_ROOT / "data" / "sample"))
PROCESSED_DIR = Path(os.getenv("CLIENTPERF_PROCESSED_DIR", PROJECT_ROOT / "data" / "processed"))
MODELS_DIR = Path(os.getenv("CLIENTPERF_MODELS_DIR", PROJECT_ROOT / "models"))
REPORTS_DIR = Path(os.getenv("CLIENTPERF_REPORTS_DIR", PROJECT_ROOT / "reports"))

MODEL_PATH = Path(os.getenv("MODEL_PATH", MODELS_DIR / "client_performance.joblib"))

#: File names of the two consolidated extracts (2022 + 2023), one per segment.
EXPORT_FILE_CANDIDATES = ("export_invoices_2022_2023.csv", "EXPORT_2022_2023.xlsx")
LOCAL_FILE_CANDIDATES = ("local_invoices_2022_2023.csv", "LOCAL_2022_2023.xlsx")

RANDOM_STATE = 42

# Canonical (cleaned) invoice schema --------------------------------------
INVOICE_COLUMNS = [
    "invoice_id",
    "invoice_date",
    "segment",  # LOCAL | EXPORT
    "country",
    "client_name",
    "department",
    "bank",
    "currency",  # TND | EUR
    "fx_rate_tnd",  # 1 TND = 1 TND, 1 EUR = fx_rate_tnd TND
    "invoice_amount",  # billed amount, invoice currency (TTC for LOCAL)
    "recovered_amount",  # cash collected, invoice currency
    "outstanding_amount",  # still to be collected, invoice currency
    "invoice_amount_tnd",
    "recovered_amount_tnd",
    "outstanding_amount_tnd",
]

# Model features. The public names mirror the original API contract
# ("CA_TND", "Recouvrement_€") used by the Symfony form.
FEATURES = ["ca_tnd", "recouvrement_eur"]
API_FIELD_ALIASES = {
    "ca_tnd": ("ca_tnd", "CA_TND", "CA TND"),
    "recouvrement_eur": ("recouvrement_eur", "Recouvrement_€", "Recouvrement €", "Recouvrement_EUR"),
}

#: Quantile used by the business rule that defines a "performant" client.
PERFORMANCE_QUANTILE = 0.75
