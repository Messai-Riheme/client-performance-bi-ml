"""Cleaning rules for the invoice extracts.

Design principles (changed from the original notebooks):

* **Never invent financial values.** The original notebooks replaced missing
  ``Recouvrement`` amounts with the column median, i.e. they created cash
  that was never collected. Here a missing recovered amount is *derived* only
  when it is arithmetically determined (``invoice - outstanding``);
  otherwise it stays missing and is reported.
* **Flag, don't silently fix.** Inconsistent rows (e.g. recovered amount
  greater than the invoice, balance that does not add up) are kept and
  flagged with ``dq_*`` columns so that analysts can decide.
* **Deterministic and idempotent**: running the cleaning twice gives the
  same result.
"""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd

from clientperf import config
from clientperf.data.loaders import read_raw

#: Accepted invoice period. Dates outside it are flagged (the real extract
#: contained a 2020 date in a 2022-2023 file).
PERIOD_START = pd.Timestamp("2022-01-01")
PERIOD_END = pd.Timestamp("2023-12-31")

#: Tolerance (in invoice currency) when checking that balances add up.
BALANCE_TOLERANCE = 1.0

_TEXT_COLUMNS = ["country", "client_name", "department", "bank"]
_AMOUNT_COLUMNS = [
    "invoice_amount",
    "recovered_amount",
    "outstanding_amount",
    "fx_rate_tnd",
    "amount_excl_tax",
    "vat_amount",
    "invoice_amount_tnd_source",
    "fx_loss",
]


def normalize_text(value: object) -> object:
    """Strip, collapse internal whitespace (incl. ``\\n``) and upper-case."""
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return np.nan
    text = re.sub(r"\s+", " ", str(value)).strip()
    return text.upper() if text else np.nan


def parse_dates(series: pd.Series) -> pd.Series:
    """Parse a column mixing ``datetime`` objects, ISO and ``dd/mm/yyyy`` strings.

    Each format is parsed explicitly instead of relying on
    ``dayfirst=True`` heuristics, which silently swapped day and month in
    the original notebook for ambiguous dates.
    """
    as_text = series.astype("string").str.strip()
    iso = pd.to_datetime(as_text.str.slice(0, 10), format="%Y-%m-%d", errors="coerce")
    slash_ymd = pd.to_datetime(as_text, format="%Y/%m/%d", errors="coerce")
    slash_dmy = pd.to_datetime(as_text, format="%d/%m/%Y", errors="coerce")
    return iso.fillna(slash_ymd).fillna(slash_dmy)


def clean_invoices(raw: pd.DataFrame) -> pd.DataFrame:
    """Return a cleaned copy of the stacked raw extracts with ``dq_*`` flags."""
    df = raw.copy()

    for col in _TEXT_COLUMNS:
        df[col] = df[col].map(normalize_text)
    df["country"] = df["country"].str.title()

    for col in _AMOUNT_COLUMNS:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    df["invoice_date"] = parse_dates(df["invoice_date"])
    df["invoice_id"] = pd.to_numeric(df["invoice_id"], errors="coerce").astype("Int64")

    # Exact duplicates (same invoice exported twice) are removed.
    n_before = len(df)
    df = df.drop_duplicates()
    df.attrs["duplicates_removed"] = n_before - len(df)

    # Derive a missing recovered/outstanding amount only when it is determined.
    derive_rec = df["recovered_amount"].isna() & df["invoice_amount"].notna() & df["outstanding_amount"].notna()
    df.loc[derive_rec, "recovered_amount"] = df["invoice_amount"] - df["outstanding_amount"]
    derive_out = df["outstanding_amount"].isna() & df["invoice_amount"].notna() & df["recovered_amount"].notna()
    df.loc[derive_out, "outstanding_amount"] = df["invoice_amount"] - df["recovered_amount"]
    df["dq_derived_amount"] = derive_rec | derive_out

    # Conversions to TND (reporting currency).
    df["invoice_amount_tnd"] = df["invoice_amount"] * df["fx_rate_tnd"]
    df["recovered_amount_tnd"] = df["recovered_amount"] * df["fx_rate_tnd"]
    df["outstanding_amount_tnd"] = df["outstanding_amount"] * df["fx_rate_tnd"]

    # Quality flags ------------------------------------------------------
    balance_gap = (df["invoice_amount"] - df["recovered_amount"] - df["outstanding_amount"]).abs()
    df["dq_balance_mismatch"] = balance_gap > BALANCE_TOLERANCE
    df["dq_overpaid"] = df["recovered_amount"] > df["invoice_amount"] + BALANCE_TOLERANCE
    df["dq_negative_amount"] = (df[["invoice_amount", "recovered_amount"]] < 0).any(axis=1)
    df["dq_missing_amount"] = df[["invoice_amount", "recovered_amount"]].isna().any(axis=1)
    df["dq_date_out_of_period"] = df["invoice_date"].notna() & ~df["invoice_date"].between(PERIOD_START, PERIOD_END)
    df["dq_missing_date"] = df["invoice_date"].isna()
    if "invoice_amount_tnd_source" in df.columns:
        src = df["invoice_amount_tnd_source"]
        df["dq_fx_mismatch"] = src.notna() & ((df["invoice_amount_tnd"] - src).abs() > BALANCE_TOLERANCE)
    else:
        df["dq_fx_mismatch"] = False
    df["dq_fx_mismatch"] = df["dq_fx_mismatch"].fillna(False).astype(bool)
    if {"amount_excl_tax", "vat_amount"}.issubset(df.columns):
        ttc = df["amount_excl_tax"] + df["vat_amount"]
        df["dq_vat_mismatch"] = ttc.notna() & ((ttc - df["invoice_amount"]).abs() > BALANCE_TOLERANCE)
    else:
        df["dq_vat_mismatch"] = False

    ordered = config.INVOICE_COLUMNS + [c for c in df.columns if c not in config.INVOICE_COLUMNS]
    return df[ordered].sort_values(["segment", "invoice_date", "invoice_id"], na_position="last").reset_index(drop=True)


def load_invoices(raw_dir: Path | None = None) -> pd.DataFrame:
    """Read both raw extracts from ``raw_dir`` and return the cleaned table."""
    return clean_invoices(read_raw(raw_dir))
