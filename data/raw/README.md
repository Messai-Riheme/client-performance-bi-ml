# data/raw - confidential extracts (not versioned)

The real extracts used during the internship (`EXPORT_2022_2023.xlsx`,
`LOCAL_2022_2023.xlsx`) contain the financial data of a client of the host
company (client names, invoice numbers, banks). They are **not published**
and every file in this folder is ignored by Git.

To reproduce the "real data" figures of the README locally:

```bash
export CLIENTPERF_RAW_DIR=/path/to/the/extracts      # PowerShell: $env:CLIENTPERF_RAW_DIR="..."
clientperf --label real --raw-dir "$CLIENTPERF_RAW_DIR" pipeline
python -m clientperf.ml.train --raw-dir "$CLIENTPERF_RAW_DIR" --data-source real \
    --metrics-out reports/metrics_real.json --no-save-model
```

Only aggregated, non-identifying outputs (data-quality counts, model metrics)
are written to `reports/`; KPI values and the dashboard are produced for the
synthetic data only.
