"""Kimball-style star schema built from the cleaned invoices.

The original project produced one Excel file per dimension and a fact table
``fact_exp_loc`` that paired LOCAL invoice *n* with EXPORT invoice *n*. Those
two invoices are unrelated, so that fact table had no business meaning.

The redesigned model has a single fact table at the **invoice grain**
(one row = one invoice, LOCAL or EXPORT) and conformed dimensions::

            dim_date      dim_client     dim_department
                 \\            |              /
                  +------ fact_invoice -----+
                 /            |              \\
          dim_country     dim_bank        dim_segment

All measures are stored in the invoice currency **and** in TND (reporting
currency) so that LOCAL and EXPORT can be aggregated together.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

MONTHS_FR = [
    "Janvier", "Février", "Mars", "Avril", "Mai", "Juin",
    "Juillet", "Août", "Septembre", "Octobre", "Novembre", "Décembre",
]  # fmt: skip


@dataclass
class StarSchema:
    dim_date: pd.DataFrame
    dim_client: pd.DataFrame
    dim_country: pd.DataFrame
    dim_department: pd.DataFrame
    dim_bank: pd.DataFrame
    dim_segment: pd.DataFrame
    fact_invoice: pd.DataFrame

    def tables(self) -> dict[str, pd.DataFrame]:
        return {name: getattr(self, name) for name in self.__dataclass_fields__}

    def to_csv(self, out_dir: Path) -> list[Path]:
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        paths = []
        for name, table in self.tables().items():
            path = out_dir / f"{name}.csv"
            table.to_csv(path, index=False, encoding="utf-8")
            paths.append(path)
        return paths

    def to_sqlite(self, path: Path | str = ":memory:") -> sqlite3.Connection:
        """Load the schema into SQLite (used by the SQL KPI queries and tests)."""
        con = sqlite3.connect(str(path))
        for name, table in self.tables().items():
            frame = table.copy()
            for col in frame.select_dtypes(include=["datetime64[ns]"]).columns:
                frame[col] = frame[col].dt.strftime("%Y-%m-%d")
            frame.to_sql(name, con, index=False, if_exists="replace")
        return con


def _dimension(values: pd.Series, key: str, name: str) -> pd.DataFrame:
    uniques = sorted(values.dropna().unique())
    return pd.DataFrame({key: range(1, len(uniques) + 1), name: uniques})


def build_date_dimension(start: str, end: str) -> pd.DataFrame:
    dates = pd.date_range(start, end, freq="D")
    return pd.DataFrame(
        {
            "date_key": dates.strftime("%Y%m%d").astype(int),
            "date": dates,
            "day": dates.day,
            "month": dates.month,
            "month_name": [MONTHS_FR[m - 1] for m in dates.month],
            "quarter": dates.quarter,
            "year": dates.year,
            "year_month": dates.strftime("%Y-%m"),
        }
    )


def build_star_schema(invoices: pd.DataFrame) -> StarSchema:
    """Build dimensions and the invoice fact table from cleaned invoices."""
    df = invoices.copy()
    dates = df["invoice_date"].dropna()
    start = f"{dates.min().year}-01-01" if len(dates) else "2022-01-01"
    end = f"{dates.max().year}-12-31" if len(dates) else "2023-12-31"
    dim_date = build_date_dimension(start, end)

    dim_client = (
        df.groupby("client_name", as_index=False)
        .agg(country=("country", "first"), segment=("segment", "first"))
        .sort_values("client_name")
        .reset_index(drop=True)
    )
    dim_client.insert(0, "client_key", range(1, len(dim_client) + 1))
    dim_country = _dimension(df["country"], "country_key", "country")
    dim_department = _dimension(df["department"], "department_key", "department")
    dim_bank = _dimension(df["bank"], "bank_key", "bank")
    dim_segment = pd.DataFrame(
        {
            "segment_key": [1, 2],
            "segment": ["LOCAL", "EXPORT"],
            "segment_label": ["Clients tunisiens", "Clients étrangers"],
            "currency": ["TND", "EUR"],
        }
    )

    fact = df.assign(date_key=df["invoice_date"].dt.strftime("%Y%m%d").astype("Int64"))
    for dim, col in [
        (dim_client[["client_key", "client_name"]], "client_name"),
        (dim_country, "country"),
        (dim_department, "department"),
        (dim_bank, "bank"),
        (dim_segment[["segment_key", "segment"]], "segment"),
    ]:
        fact = fact.merge(dim, on=col, how="left")

    fact_cols = [
        "invoice_id", "date_key", "client_key", "country_key", "department_key", "bank_key", "segment_key",
        "currency", "fx_rate_tnd", "invoice_amount", "recovered_amount", "outstanding_amount",
        "invoice_amount_tnd", "recovered_amount_tnd", "outstanding_amount_tnd",
    ] + [c for c in df.columns if c.startswith("dq_")]  # fmt: skip
    fact_invoice = fact[fact_cols].sort_values(["segment_key", "invoice_id"]).reset_index(drop=True)
    fact_invoice.insert(0, "invoice_key", range(1, len(fact_invoice) + 1))

    return StarSchema(dim_date, dim_client, dim_country, dim_department, dim_bank, dim_segment, fact_invoice)
