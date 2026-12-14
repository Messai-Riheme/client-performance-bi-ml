"""Business KPIs computed from the cleaned invoices.

KPI definitions (identical to the SQL in ``sql/kpi_queries.sql`` and to the
Power BI measures documented in ``docs/bi.md``):

* **CA total (TND)** - ``SUM(invoice_amount_tnd)``; LOCAL invoices are TTC,
  EXPORT invoices are converted with the exchange rate of the source file.
* **Montant recouvré (TND)** - ``SUM(recovered_amount_tnd)``.
* **Reste à recouvrer (TND)** - ``SUM(outstanding_amount_tnd)``.
* **Taux de recouvrement** - ``SUM(recovered) / SUM(invoiced)`` (a ratio of
  sums, not an average of per-invoice ratios, so that large invoices weigh
  more - the original dashboard averaged ratios).
* **Nombre de ventes** - number of distinct invoices.
* **Panier moyen** - ``CA total / nombre de ventes``.
* **Croissance annuelle** - ``CA(N) / CA(N-1) - 1``.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def _safe_ratio(num: float, den: float) -> float:
    return float(num / den) if den else float("nan")


def headline_kpis(df: pd.DataFrame) -> dict[str, float]:
    invoiced = float(df["invoice_amount_tnd"].sum())
    recovered = float(df["recovered_amount_tnd"].sum())
    n = len(df)  # one row per invoice after cleaning (duplicates removed, ids validated)
    return {
        "revenue_tnd": round(invoiced, 2),
        "recovered_tnd": round(recovered, 2),
        "outstanding_tnd": round(float(df["outstanding_amount_tnd"].sum()), 2),
        "recovery_rate": round(_safe_ratio(recovered, invoiced), 4),
        "n_invoices": n,
        "average_invoice_tnd": round(_safe_ratio(invoiced, n), 2),
    }


def kpis_by(df: pd.DataFrame, by: str | list[str]) -> pd.DataFrame:
    """KPI table grouped by one or several columns."""
    grouped = df.groupby(by, dropna=False).agg(
        revenue_tnd=("invoice_amount_tnd", "sum"),
        recovered_tnd=("recovered_amount_tnd", "sum"),
        outstanding_tnd=("outstanding_amount_tnd", "sum"),
        n_invoices=("invoice_id", "count"),
    )
    grouped["recovery_rate"] = grouped["recovered_tnd"] / grouped["revenue_tnd"].replace(0, np.nan)
    grouped["average_invoice_tnd"] = grouped["revenue_tnd"] / grouped["n_invoices"]
    return grouped.reset_index()


def yearly_growth(df: pd.DataFrame) -> pd.DataFrame:
    """Revenue per year and segment with year-over-year growth."""
    data = df.dropna(subset=["invoice_date"]).assign(year=lambda d: d["invoice_date"].dt.year)
    table = data.pivot_table(index="year", columns="segment", values="invoice_amount_tnd", aggfunc="sum").sort_index()
    table["TOTAL"] = table.sum(axis=1)
    growth = table.pct_change().add_suffix("_growth")
    return pd.concat([table, growth], axis=1).reset_index()


def monthly_revenue(df: pd.DataFrame) -> pd.DataFrame:
    data = df.dropna(subset=["invoice_date"]).assign(month=lambda d: d["invoice_date"].dt.to_period("M"))
    out = data.pivot_table(index="month", columns="segment", values="invoice_amount_tnd", aggfunc="sum", fill_value=0)
    return out.sort_index()


def top_clients(df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    return kpis_by(df, ["client_name", "segment"]).nlargest(n, "revenue_tnd").reset_index(drop=True)


def kpi_summary(df: pd.DataFrame) -> dict:
    """All KPIs in a JSON-serialisable structure (used by the report)."""
    period_df = df[~df["dq_date_out_of_period"]] if "dq_date_out_of_period" in df else df
    growth = yearly_growth(period_df)
    return {
        "overall": headline_kpis(df),
        "by_segment": {seg: headline_kpis(part) for seg, part in df.groupby("segment")},
        "yearly_revenue_tnd": {
            int(row["year"]): {k: (None if pd.isna(v) else round(float(v), 4)) for k, v in row.items() if k != "year"}
            for _, row in growth.iterrows()
        },
        "top_clients": top_clients(df, 5)[["client_name", "segment", "revenue_tnd", "recovery_rate"]]
        .round(4)
        .to_dict(orient="records"),
    }
