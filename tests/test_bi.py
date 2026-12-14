import pandas as pd
import pytest

from clientperf.bi.dashboard import render_dashboard
from clientperf.bi.kpis import headline_kpis, kpi_summary, kpis_by
from clientperf.bi.sql import load_queries, run_query
from clientperf.bi.star_schema import build_star_schema


@pytest.fixture(scope="module")
def schema(invoices):
    return build_star_schema(invoices)


def test_fact_table_grain_and_keys(schema, invoices):
    fact = schema.fact_invoice
    assert len(fact) == len(invoices)
    assert fact["invoice_key"].is_unique
    assert not fact.duplicated(["segment_key", "invoice_id"]).any()
    for dim, key in [("dim_client", "client_key"), ("dim_country", "country_key"), ("dim_department", "department_key"),
                     ("dim_bank", "bank_key"), ("dim_segment", "segment_key"), ("dim_date", "date_key")]:  # fmt: skip
        table = getattr(schema, dim)
        assert table[key].is_unique
        assert fact[key].dropna().isin(table[key]).all(), f"orphan foreign key {key}"


def test_measures_preserved_in_fact(schema, invoices):
    assert schema.fact_invoice["invoice_amount_tnd"].sum() == pytest.approx(invoices["invoice_amount_tnd"].sum())


def test_recovery_rate_is_ratio_of_sums():
    df = pd.DataFrame({"invoice_amount_tnd": [100.0, 900.0], "recovered_amount_tnd": [100.0, 0.0],
                       "outstanding_amount_tnd": [0.0, 900.0], "invoice_id": [1, 2]})  # fmt: skip
    assert headline_kpis(df)["recovery_rate"] == pytest.approx(0.1)  # mean of ratios would give 0.5


def test_sql_kpis_match_pandas(schema, invoices):
    con = schema.to_sqlite()
    assert set(load_queries()) >= {"headline_kpis", "kpis_by_segment", "revenue_by_year_and_segment"}
    sql = run_query(con, "headline_kpis").iloc[0]
    py = headline_kpis(invoices)
    for col in ("revenue_tnd", "recovered_tnd", "recovery_rate", "n_invoices"):
        assert sql[col] == pytest.approx(py[col], rel=1e-6)
    by_seg_sql = run_query(con, "kpis_by_segment").set_index("segment")
    by_seg_py = kpis_by(invoices, "segment").set_index("segment")
    assert by_seg_sql["revenue_tnd"].to_dict() == pytest.approx(by_seg_py["revenue_tnd"].round(2).to_dict())
    for name in load_queries():  # every query must at least run
        run_query(con, name)


def test_kpi_summary_is_json_ready(invoices):
    import json

    summary = kpi_summary(invoices)
    json.dumps(summary, default=str)
    assert set(summary["by_segment"]) == {"LOCAL", "EXPORT"}


def test_dashboard_renders(invoices, tmp_path):
    out = render_dashboard(invoices, tmp_path / "d.png", "test")
    assert out.exists() and out.stat().st_size > 10_000
