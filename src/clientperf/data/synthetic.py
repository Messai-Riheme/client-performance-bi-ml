"""Synthetic invoice generator.

The real extracts belong to the host company's client and cannot be
published. This module writes **fictional** extracts with exactly the same
layout as the real ones (same French column names, same mix of formats and
the same kinds of quality problems) so that the whole pipeline - cleaning,
data warehouse, KPIs, model training and the web application - can be run
by anyone.

Every client, bank and amount is invented. Results computed on this data
illustrate the pipeline only; they say nothing about the real business.

Usage::

    python -m clientperf.data.synthetic --out data/sample --n 120
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from clientperf import config

EXPORT_CLIENTS = {
    # name: (country, payment-behaviour score in [0, 1])
    "ALPHA BATIMENT": ("France", 0.90),
    "NOVA ENERGIE": ("France", 0.75),
    "ATLAS CONSTRUCTION": ("Belgique", 0.55),
    "HELIOS INGENIERIE": ("Belgique", 0.85),
    "ORION TRAVAUX": ("France", 0.40),
}
LOCAL_CLIENTS = {
    "SOLARIS IMMOBILIER": 0.85,
    "MEDINA PROMOTION": 0.60,
    "CAP BON HOTELS": 0.45,
    "SFAX INDUSTRIE": 0.80,
}
DEPARTMENTS = {"FLUIDE": 0.05, "GENIE CIVIL": -0.05, "ELECTRICITE": 0.0}
EXPORT_BANKS = ["BANQUE A €", "BANQUE B €", "BANQUE A TND"]
LOCAL_BANKS = ["BANQUE A TND", "BANQUE B TND", "BANQUE C TND"]
FX_RATE = {2022: 3.3059, 2023: 3.3702}  # yearly EUR->TND rate used by the source files
VAT = 0.19


def _recovery_ratio(rng: np.random.Generator, score: float) -> float:
    """Draw the share of the invoice already collected for a client."""
    u = rng.random()
    if u < score:  # paid in full
        return 1.0
    if u < score + (1 - score) * 0.7:  # partial payment
        return float(rng.uniform(0.3, 0.95))
    return float(rng.uniform(0.0, 0.3))  # mostly unpaid


def _dates(rng: np.random.Generator, n: int, year: int) -> list[pd.Timestamp]:
    offsets = pd.to_timedelta(np.sort(rng.integers(0, 365, size=n)), unit="D")
    return list(pd.Timestamp(f"{year}-01-01") + offsets)


def generate_export(n_per_year: int, rng: np.random.Generator, first_invoice: int = 18000) -> pd.DataFrame:
    rows = []
    invoice_no = first_invoice
    for year in (2022, 2023):
        growth = 1.0 if year == 2022 else 1.25
        for date in _dates(rng, n_per_year, year):
            client = rng.choice(list(EXPORT_CLIENTS))
            country, score = EXPORT_CLIENTS[client]
            dept = rng.choice(list(DEPARTMENTS))
            amount = round(float(rng.lognormal(mean=9.1, sigma=0.85)) * growth, 2)
            ratio = _recovery_ratio(rng, min(score + DEPARTMENTS[dept], 1.0))
            recovered = round(amount * ratio, 2)
            rate = FX_RATE[year]
            rows.append(
                {
                    "DATE": date,
                    "PAYS": country,
                    "Type": "CLIENTS ETRANGERS",
                    "Nom du client": client,
                    "departement": dept,
                    "N° FCT": invoice_no,
                    "CA €": amount,
                    "tx conv": rate,
                    "CA TND": round(amount * rate, 4),
                    "Recouvrement €": recovered,
                    "Restant €": round(amount - recovered, 2),
                    "Perte de change": round(float(rng.uniform(1000, 5000)), 2),
                    "Banque": rng.choice(EXPORT_BANKS),
                }
            )
            invoice_no += 1
    return pd.DataFrame(rows)


def generate_local(n_per_year: int, rng: np.random.Generator, first_invoice: int = 19000) -> pd.DataFrame:
    rows = []
    invoice_no = first_invoice
    for year in (2022, 2023):
        growth = 1.0 if year == 2022 else 1.15
        for date in _dates(rng, n_per_year, year):
            client = rng.choice(list(LOCAL_CLIENTS))
            dept = rng.choice(list(DEPARTMENTS))
            ht = round(float(rng.lognormal(mean=10.2, sigma=0.8)) * growth, 2)
            vat = round(ht * VAT, 2)
            ttc = round(ht + vat, 2)
            ratio = _recovery_ratio(rng, min(LOCAL_CLIENTS[client] + DEPARTMENTS[dept], 1.0))
            recovered = round(ttc * ratio, 2)
            rows.append(
                {
                    "Date": date,
                    "PAYS": "Tunisie",
                    "TYPE DE CLIENT": "Clients Tunisiens",
                    "NOM DU CLIENT": client,
                    "departement": dept,
                    "N° FCT": invoice_no,
                    "HT": ht,
                    "tva 19%": vat,
                    "TTC": ttc,
                    "RECOUVREMENT": recovered,
                    "RESTANT": round(ttc - recovered, 2),
                    "Banque": rng.choice(LOCAL_BANKS),
                }
            )
            invoice_no += 1
    return pd.DataFrame(rows)


def _inject_quality_issues(df: pd.DataFrame, rng: np.random.Generator, date_col: str, rec_col: str) -> pd.DataFrame:
    """Reproduce the kinds of defects found in the real extracts."""
    df = df.copy()
    df[date_col] = df[date_col].dt.strftime("%Y-%m-%d").astype(object)
    idx = rng.choice(df.index, size=6, replace=False)
    # mixed date formats (dd/mm/yyyy and yyyy/mm/dd)
    df.loc[idx[0], date_col] = pd.Timestamp(df.loc[idx[0], date_col]).strftime("%d/%m/%Y")
    df.loc[idx[1], date_col] = pd.Timestamp(df.loc[idx[1], date_col]).strftime("%Y/%m/%d")
    # trailing new line and lower case in categorical values
    df.loc[idx[2], "departement"] = str(df.loc[idx[2], "departement"]) + "\n"
    df.loc[idx[3], "PAYS"] = str(df.loc[idx[3], "PAYS"]).lower()
    # missing recovered amount (derivable from the outstanding amount)
    df.loc[idx[4], rec_col] = np.nan
    # one invoice exported twice
    return pd.concat([df, df.loc[[idx[5]]]], ignore_index=True)


def generate(n_per_year: int = 60, seed: int = config.RANDOM_STATE) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return ``(export, local)`` synthetic raw extracts."""
    rng = np.random.default_rng(seed)
    export = _inject_quality_issues(generate_export(n_per_year, rng), rng, "DATE", "Recouvrement €")
    local = _inject_quality_issues(generate_local(n_per_year, rng), rng, "Date", "RECOUVREMENT")
    export.insert(0, "N°", range(1, len(export) + 1))
    local.insert(0, "N°", range(1, len(local) + 1))
    return export, local


def write_sample(out_dir: Path, n_per_year: int = 60, seed: int = config.RANDOM_STATE) -> tuple[Path, Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    export, local = generate(n_per_year, seed)
    export_path = out_dir / config.EXPORT_FILE_CANDIDATES[0]
    local_path = out_dir / config.LOCAL_FILE_CANDIDATES[0]
    export.to_csv(export_path, index=False, encoding="utf-8")
    local.to_csv(local_path, index=False, encoding="utf-8")
    return export_path, local_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, default=config.PROJECT_ROOT / "data" / "sample")
    parser.add_argument("--n", type=int, default=60, help="invoices per segment and per year")
    parser.add_argument("--seed", type=int, default=config.RANDOM_STATE)
    args = parser.parse_args()
    for path in write_sample(args.out, args.n, args.seed):
        print(f"written {path}")


if __name__ == "__main__":
    main()
