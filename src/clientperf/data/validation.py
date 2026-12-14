"""Data-quality report built from the ``dq_*`` flags of the cleaned table."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

import pandas as pd

REQUIRED_NON_NULL = ["segment", "client_name", "currency", "invoice_amount", "fx_rate_tnd"]


@dataclass
class DataQualityReport:
    n_rows: int
    n_by_segment: dict[str, int]
    duplicates_removed: int
    flags: dict[str, int]
    missing_values: dict[str, int]
    errors: list[str] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        """``True`` when no blocking error was found (flags are warnings)."""
        return not self.errors

    def to_dict(self) -> dict:
        data = asdict(self)
        data["is_valid"] = self.is_valid
        return data


def validate_invoices(df: pd.DataFrame) -> DataQualityReport:
    """Check the cleaned invoice table and summarise its quality flags."""
    errors: list[str] = []
    for col in REQUIRED_NON_NULL:
        if col not in df.columns:
            errors.append(f"missing column: {col}")
        elif df[col].isna().any():
            errors.append(f"{int(df[col].isna().sum())} null value(s) in required column {col}")
    if "segment" in df.columns and not set(df["segment"].dropna()).issubset({"LOCAL", "EXPORT"}):
        errors.append("unexpected segment value")
    if "fx_rate_tnd" in df.columns and (df["fx_rate_tnd"] <= 0).any():
        errors.append("non-positive exchange rate")
    if {"segment", "invoice_id"}.issubset(df.columns):
        dup_ids = df.dropna(subset=["invoice_id"]).duplicated(subset=["segment", "invoice_id"]).sum()
        if dup_ids:
            errors.append(f"{int(dup_ids)} duplicated invoice id(s) within a segment")

    flags = {c: int(df[c].sum()) for c in df.columns if c.startswith("dq_")}
    missing = {c: int(n) for c, n in df.isna().sum().items() if n}
    return DataQualityReport(
        n_rows=len(df),
        n_by_segment={k: int(v) for k, v in df["segment"].value_counts().sort_index().items()},
        duplicates_removed=int(df.attrs.get("duplicates_removed", 0)),
        flags=flags,
        missing_values=missing,
        errors=errors,
    )
