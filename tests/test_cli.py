import json

from clientperf import cli


def test_pipeline_command_end_to_end(raw_dir, tmp_path):
    processed, reports = tmp_path / "processed", tmp_path / "reports"
    cli.main(["--raw-dir", str(raw_dir), "--processed-dir", str(processed), "--reports-dir", str(reports), "pipeline"])
    assert (processed / "invoices_clean.csv").exists()
    assert (processed / "warehouse.sqlite").exists()
    assert (processed / "warehouse" / "fact_invoice.csv").exists()
    assert json.loads((reports / "data_quality_synthetic.json").read_text())["is_valid"] is True
    assert (reports / "figures" / "kpi_dashboard_synthetic.png").exists()


def test_pipeline_real_label_does_not_export_kpis(raw_dir, tmp_path):
    reports = tmp_path / "reports"
    cli.main(["--raw-dir", str(raw_dir), "--processed-dir", str(tmp_path / "p"), "--reports-dir", str(reports),
              "--label", "real", "pipeline"])  # fmt: skip
    assert (reports / "data_quality_real.json").exists()
    assert not (reports / "kpis_real.json").exists()
    assert not (reports / "figures").exists()
