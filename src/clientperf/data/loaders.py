"""Readers for the raw invoice extracts.

Two extracts exist, one per business segment, each with its own French
column names:

* **EXPORT** (foreign clients, invoiced in EUR):
  ``N°, DATE, PAYS, Type, Nom du client, departement, N° FCT, CA €, tx conv,
  CA TND, Recouvrement €, Restant €, Perte de change, Banque``
* **LOCAL** (Tunisian clients, invoiced in TND):
  ``N°, Date, PAYS, TYPE DE CLIENT, NOM DU CLIENT, departement, N° FCT, HT,
  tva 19%, TTC, RECOUVREMENT, RESTANT, Banque``

The readers only rename and type the columns into the canonical schema
(:data:`clientperf.config.INVOICE_COLUMNS`); cleaning happens in
:mod:`clientperf.data.cleaning`.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

import pandas as pd

from clientperf import config

EXPORT_COLUMN_MAP = {
    "N° FCT": "invoice_id",
    "DATE": "invoice_date",
    "PAYS": "country",
    "Nom du client": "client_name",
    "departement": "department",
    "Banque": "bank",
    "tx conv": "fx_rate_tnd",
    "CA €": "invoice_amount",
    "CA TND": "invoice_amount_tnd_source",
    "Recouvrement €": "recovered_amount",
    "Restant €": "outstanding_amount",
    "Perte de change": "fx_loss",
}

LOCAL_COLUMN_MAP = {
    "N° FCT": "invoice_id",
    "Date": "invoice_date",
    "PAYS": "country",
    "NOM DU CLIENT": "client_name",
    "departement": "department",
    "Banque": "bank",
    "HT": "amount_excl_tax",
    "tva 19%": "vat_amount",
    "TTC": "invoice_amount",
    "RECOUVREMENT": "recovered_amount",
    "RESTANT": "outstanding_amount",
}


def find_file(directory: Path, candidates: Iterable[str]) -> Path:
    """Return the first existing file among ``candidates`` in ``directory``."""
    directory = Path(directory)
    for name in candidates:
        path = directory / name
        if path.exists():
            return path
    raise FileNotFoundError(
        f"None of {list(candidates)} found in {directory}. "
        "Run `python -m clientperf.data.synthetic` to create the sample data."
    )


def read_table(path: Path) -> pd.DataFrame:
    """Read a CSV or Excel extract without altering its values."""
    path = Path(path)
    if path.suffix.lower() in {".xlsx", ".xls"}:
        return pd.read_excel(path)
    return pd.read_csv(path, encoding="utf-8")


def _rename(df: pd.DataFrame, mapping: dict[str, str], segment: str) -> pd.DataFrame:
    missing = [c for c in mapping if c not in df.columns]
    if missing:
        raise ValueError(f"{segment} extract is missing columns: {missing}")
    out = df.rename(columns=mapping)[list(mapping.values())].copy()
    out.insert(0, "segment", segment)
    return out


def read_export(path: Path) -> pd.DataFrame:
    """Read the EXPORT extract into canonical column names (EUR invoices)."""
    df = _rename(read_table(path), EXPORT_COLUMN_MAP, "EXPORT")
    df["currency"] = "EUR"
    return df


def read_local(path: Path) -> pd.DataFrame:
    """Read the LOCAL extract into canonical column names (TND invoices)."""
    df = _rename(read_table(path), LOCAL_COLUMN_MAP, "LOCAL")
    df["currency"] = "TND"
    df["fx_rate_tnd"] = 1.0
    return df


def read_raw(raw_dir: Path | None = None) -> pd.DataFrame:
    """Read and stack both extracts found in ``raw_dir``."""
    raw_dir = Path(raw_dir or config.RAW_DIR)
    export = read_export(find_file(raw_dir, config.EXPORT_FILE_CANDIDATES))
    local = read_local(find_file(raw_dir, config.LOCAL_FILE_CANDIDATES))
    return pd.concat([export, local], ignore_index=True, sort=False)
