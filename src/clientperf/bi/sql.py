"""Helpers to run the named KPI queries of ``sql/kpi_queries.sql``."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

import pandas as pd

from clientperf import config

KPI_SQL_PATH = config.PROJECT_ROOT / "sql" / "kpi_queries.sql"


def load_queries(path: Path = KPI_SQL_PATH) -> dict[str, str]:
    """Parse ``-- name: xxx`` blocks into ``{name: sql}``."""
    text = Path(path).read_text(encoding="utf-8")
    blocks = re.split(r"^-- name:\s*(\w+)\s*$", text, flags=re.MULTILINE)
    return {blocks[i]: blocks[i + 1].strip().rstrip(";") for i in range(1, len(blocks), 2)}


def run_query(con: sqlite3.Connection, name: str, path: Path = KPI_SQL_PATH) -> pd.DataFrame:
    return pd.read_sql_query(load_queries(path)[name], con)
