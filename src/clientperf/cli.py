"""Command-line entry point: ``clientperf <command>``.

Commands
--------
``sample``    generate the synthetic sample extracts
``pipeline``  clean data, build the warehouse, compute KPIs, render dashboard
``train``     train/evaluate the classifier and save the model bundle
``all``       sample (if missing) + pipeline + train
``serve``     start the prediction API (development server)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from clientperf import config


def cmd_sample(_: argparse.Namespace) -> None:
    from clientperf.data.synthetic import write_sample

    for path in write_sample(config.PROJECT_ROOT / "data" / "sample"):
        print(f"written {path}")


def cmd_pipeline(args: argparse.Namespace) -> None:
    from clientperf.bi.dashboard import render_dashboard
    from clientperf.bi.kpis import kpi_summary
    from clientperf.bi.star_schema import build_star_schema
    from clientperf.data import load_invoices, validate_invoices

    invoices = load_invoices(args.raw_dir)
    report = validate_invoices(invoices)
    if not report.is_valid:
        sys.exit(f"data validation failed: {report.errors}")
    out = Path(args.processed_dir)
    out.mkdir(parents=True, exist_ok=True)
    invoices.to_csv(out / "invoices_clean.csv", index=False, encoding="utf-8")
    schema = build_star_schema(invoices)
    schema.to_csv(out / "warehouse")
    schema.to_sqlite(out / "warehouse.sqlite").close()

    reports = Path(args.reports_dir)
    reports.mkdir(parents=True, exist_ok=True)
    suffix = args.label
    (reports / f"data_quality_{suffix}.json").write_text(json.dumps(report.to_dict(), indent=2), encoding="utf-8")
    if suffix == "synthetic":  # KPI values of the real data are confidential
        (reports / f"kpis_{suffix}.json").write_text(
            json.dumps(kpi_summary(invoices), indent=2, ensure_ascii=False, default=str), encoding="utf-8"
        )
        render_dashboard(invoices, reports / "figures" / f"kpi_dashboard_{suffix}.png",
                         "Données synthétiques - chiffres illustratifs, sans lien avec l'activité réelle")  # fmt: skip
    print(f"{report.n_rows} invoices cleaned; warehouse written to {out}; reports in {reports}")


def cmd_train(args: argparse.Namespace) -> None:
    from clientperf.ml import train

    sys.argv = ["train", "--data-source", args.label]
    if args.raw_dir:
        sys.argv += ["--raw-dir", str(args.raw_dir)]
    train.main()


def cmd_all(args: argparse.Namespace) -> None:
    sample = config.PROJECT_ROOT / "data" / "sample" / config.EXPORT_FILE_CANDIDATES[0]
    if args.raw_dir is None and not sample.exists():
        cmd_sample(args)
    cmd_pipeline(args)
    cmd_train(args)


def cmd_serve(_: argparse.Namespace) -> None:
    from clientperf.api.app import main as serve

    serve()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="clientperf", description=__doc__.split("\n")[0])
    parser.add_argument("--raw-dir", type=Path, default=None)
    parser.add_argument("--processed-dir", type=Path, default=config.PROCESSED_DIR)
    parser.add_argument("--reports-dir", type=Path, default=config.REPORTS_DIR)
    parser.add_argument("--label", default="synthetic", choices=["synthetic", "real"])
    sub = parser.add_subparsers(dest="command", required=True)
    for name, func in [("sample", cmd_sample), ("pipeline", cmd_pipeline), ("train", cmd_train),
                       ("all", cmd_all), ("serve", cmd_serve)]:  # fmt: skip
        sub.add_parser(name).set_defaults(func=func)
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
