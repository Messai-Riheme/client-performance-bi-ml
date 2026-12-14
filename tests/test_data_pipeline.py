import numpy as np
import pandas as pd
import pytest

from clientperf import config
from clientperf.data.cleaning import clean_invoices, normalize_text, parse_dates
from clientperf.data.loaders import EXPORT_COLUMN_MAP, LOCAL_COLUMN_MAP, read_raw
from clientperf.data.synthetic import EXPORT_CLIENTS, LOCAL_CLIENTS, generate
from clientperf.data.validation import validate_invoices


def test_normalize_text_strips_newlines_and_case():
    assert normalize_text("  electricite\n") == "ELECTRICITE"
    assert normalize_text("GENIE   CIVIL") == "GENIE CIVIL"
    assert np.isnan(normalize_text("   "))
    assert np.isnan(normalize_text(np.nan))


def test_parse_dates_mixed_formats():
    s = pd.Series([pd.Timestamp("2023-01-13"), "2023-02-02", "02/03/2023", "2023/04/05", "not a date"])
    parsed = parse_dates(s)
    assert list(parsed[:4].dt.strftime("%Y-%m-%d")) == ["2023-01-13", "2023-02-02", "2023-03-02", "2023-04-05"]
    assert pd.isna(parsed[4])


def test_synthetic_generator_is_reproducible_and_fictional():
    e1, l1 = generate(10, seed=1)
    e2, _ = generate(10, seed=1)
    pd.testing.assert_frame_equal(e1, e2)
    assert set(EXPORT_COLUMN_MAP).issubset(e1.columns)
    assert set(LOCAL_COLUMN_MAP).issubset(l1.columns)
    assert set(e1["Nom du client"]) <= set(EXPORT_CLIENTS)
    assert set(l1["NOM DU CLIENT"]) <= set(LOCAL_CLIENTS)


def test_cleaning_output_schema_and_quality(invoices, raw_dir):
    assert list(invoices.columns[: len(config.INVOICE_COLUMNS)]) == config.INVOICE_COLUMNS
    raw = read_raw(raw_dir)
    assert invoices.attrs["duplicates_removed"] == 2  # one duplicate injected per segment
    assert len(invoices) == len(raw) - 2
    assert invoices["invoice_date"].notna().all()
    assert not invoices["department"].str.contains("\n").any()
    assert set(invoices["country"]) <= {"France", "Belgique", "Tunisie"}
    assert invoices["dq_derived_amount"].sum() == 2  # missing recovered amounts derived, not imputed
    assert invoices["recovered_amount"].notna().all()


def test_cleaning_does_not_change_amounts(invoices, raw_dir):
    raw = read_raw(raw_dir).drop_duplicates()
    assert invoices["invoice_amount"].sum() == pytest.approx(raw["invoice_amount"].sum())


def test_cleaning_is_idempotent(raw_dir):
    once = clean_invoices(read_raw(raw_dir))
    twice = clean_invoices(once[read_raw(raw_dir).columns.intersection(once.columns)])
    pd.testing.assert_series_equal(once["invoice_amount_tnd"], twice["invoice_amount_tnd"])


def test_quality_flags_detect_problems():
    raw = pd.DataFrame(
        {
            "segment": ["LOCAL", "LOCAL"],
            "invoice_id": [1, 2],
            "invoice_date": ["2020-11-21", "2023-01-01"],
            "country": ["tunisie", "Tunisie"],
            "client_name": ["a", "b"],
            "department": ["x", "y"],
            "bank": ["k", "k"],
            "currency": ["TND", "TND"],
            "fx_rate_tnd": [1.0, 1.0],
            "invoice_amount": [100.0, 100.0],
            "recovered_amount": [150.0, 50.0],
            "outstanding_amount": [0.0, 10.0],
        }
    )
    df = clean_invoices(raw)
    flagged = df.set_index("invoice_id")
    assert flagged.loc[1, "dq_overpaid"] and flagged.loc[1, "dq_date_out_of_period"]
    assert flagged.loc[2, "dq_balance_mismatch"]
    assert not flagged.loc[2, "dq_overpaid"]


def test_validation_report(invoices):
    report = validate_invoices(invoices)
    assert report.is_valid, report.errors
    assert report.n_by_segment == {"EXPORT": 80, "LOCAL": 80}
    bad = invoices.copy()
    bad.loc[0, "client_name"] = None
    assert not validate_invoices(bad).is_valid


def test_missing_file_has_helpful_message(tmp_path):
    with pytest.raises(FileNotFoundError, match="synthetic"):
        read_raw(tmp_path)
