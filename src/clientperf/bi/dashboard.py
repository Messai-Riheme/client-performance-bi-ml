"""Static KPI dashboard (PNG) rendered with matplotlib.

The interactive dashboard of the project is the Power BI report embedded in
the web application. This module renders a reproducible, version-controlled
equivalent from the same KPI definitions, so the BI part can be reviewed
without Power BI and is regenerated on every pipeline run.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.ticker import FuncFormatter, PercentFormatter  # noqa: E402

from clientperf.bi.kpis import headline_kpis, kpis_by, monthly_revenue  # noqa: E402

# Validated categorical palette (slot order fixed: LOCAL=1, EXPORT=2).
SEGMENT_COLORS = {"LOCAL": "#257de0", "EXPORT": "#f47230"}
INK, INK_2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
SEQ_BLUE = "#2370cd"


def _thousands(x: float, _pos: int | None = None) -> str:
    return f"{x / 1000:,.0f} k".replace(",", " ")


def _style(ax: plt.Axes, title: str) -> None:
    ax.set_title(title, loc="left", fontsize=11, color=INK, fontweight="bold", pad=10)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(AXIS)
    ax.tick_params(colors=INK_2, labelsize=8, length=0)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def _kpi_tiles(fig: plt.Figure, kpis: dict, top: float) -> None:
    tiles = [
        ("CA total", f"{kpis['revenue_tnd'] / 1e6:,.2f} M TND"),
        ("Recouvré", f"{kpis['recovered_tnd'] / 1e6:,.2f} M TND"),
        ("Reste à recouvrer", f"{kpis['outstanding_tnd'] / 1e6:,.2f} M TND"),
        ("Taux de recouvrement", f"{kpis['recovery_rate']:.1%}"),
        ("Nombre de factures", f"{kpis['n_invoices']}"),
    ]
    width = 0.9 / len(tiles)
    for i, (label, value) in enumerate(tiles):
        x = 0.05 + i * width
        fig.text(x, top, label, fontsize=9, color=INK_2)
        fig.text(x, top - 0.035, value, fontsize=15, color=INK, fontweight="bold")


def render_dashboard(invoices: pd.DataFrame, out_path: Path, subtitle: str = "") -> Path:
    """Render the KPI dashboard of ``invoices`` to ``out_path`` (PNG)."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df = invoices[~invoices.get("dq_date_out_of_period", False)]

    fig = plt.figure(figsize=(14, 9.5), dpi=110, facecolor="white")
    fig.text(0.05, 0.965, "Performance financière clients - LOCAL & EXPORT", fontsize=16, color=INK, fontweight="bold")
    if subtitle:
        fig.text(0.05, 0.94, subtitle, fontsize=9, color=INK_2)
    _kpi_tiles(fig, headline_kpis(df), top=0.895)
    grid = fig.add_gridspec(2, 2, left=0.06, right=0.97, top=0.80, bottom=0.07, hspace=0.42, wspace=0.22)

    # 1. Monthly revenue per segment (lines, direct labels at the end)
    ax = fig.add_subplot(grid[0, :])
    monthly = monthly_revenue(df)
    x = monthly.index.to_timestamp()
    for seg in [s for s in ("LOCAL", "EXPORT") if s in monthly]:
        ax.plot(x, monthly[seg], color=SEGMENT_COLORS[seg], linewidth=2, marker="o", markersize=4)
        ax.annotate(
            seg,
            (x[-1], monthly[seg].iloc[-1]),
            xytext=(6, 0),
            textcoords="offset points",
            color=INK,
            fontsize=9,
            va="center",
        )
    ax.yaxis.set_major_formatter(FuncFormatter(_thousands))
    _style(ax, "CA mensuel par segment (TND)")

    # 2. Revenue per year and segment (grouped bars)
    ax = fig.add_subplot(grid[1, 0])
    yearly = kpis_by(df.assign(year=df["invoice_date"].dt.year), ["year", "segment"])
    years = sorted(yearly["year"].dropna().unique())
    segs = [s for s in ("LOCAL", "EXPORT") if s in set(yearly["segment"])]
    bar_w = 0.36
    for j, seg in enumerate(segs):
        vals = [yearly.query("year == @y and segment == @seg")["revenue_tnd"].sum() for y in years]
        pos = [i + (j - (len(segs) - 1) / 2) * (bar_w + 0.02) for i in range(len(years))]
        ax.bar(pos, vals, width=bar_w, color=SEGMENT_COLORS[seg], label=seg)
    ax.set_xticks(range(len(years)), [str(int(y)) for y in years])
    ax.yaxis.set_major_formatter(FuncFormatter(_thousands))
    ax.legend(frameon=False, fontsize=8, labelcolor=INK_2, loc="upper left")
    _style(ax, "CA annuel par segment (TND)")

    # 3. Recovery rate per client (single hue, sorted)
    ax = fig.add_subplot(grid[1, 1])
    clients = kpis_by(df, "client_name").sort_values("recovery_rate")
    ax.barh(clients["client_name"], clients["recovery_rate"], color=SEQ_BLUE, height=0.6)
    for y, v in enumerate(clients["recovery_rate"]):
        ax.text(v + 0.01, y, f"{v:.0%}", va="center", fontsize=8, color=INK)
    ax.set_xlim(0, 1.12)
    ax.xaxis.set_major_formatter(PercentFormatter(1.0))
    _style(ax, "Taux de recouvrement par client")
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=GRID, linewidth=0.8)

    fig.savefig(out_path, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return out_path
