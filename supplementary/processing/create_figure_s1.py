#!/usr/bin/env python3
"""Create the Supporting Information country-composition decomposition figure."""

from __future__ import annotations

import csv
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch


ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "tables" / "geographic_decomposition_summary.csv"
OUTPUT = ROOT.parent / "outputs" / "FigureS1.pdf"

WITHIN = "#3D7F98"
COMPOSITION = "#D5833D"
INK = "#242B33"
GRID = "#D9DEE4"
SUBTLE = "#66717D"


def load_rows() -> dict[str, dict[str, str]]:
    with INPUT.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    return {row["metric"]: row for row in rows}


def main() -> None:
    mpl.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["Helvetica", "DejaVu Sans"],
            "font.size": 8.5,
            "axes.labelsize": 9,
            "xtick.labelsize": 8,
            "ytick.labelsize": 8.5,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "axes.unicode_minus": False,
        }
    )

    rows = load_rows()
    metrics = [
        ("2025 youth share", "Youth share, 2025\n121 countries", 1.95),
        (
            "2025 older-adult share (48-country retained sample)",
            "Older-adult share, 2025\n48 countries",
            0.95,
        ),
        ("2015–2025 modeled growth", "Modeled growth, 2015–2025\n121 countries", -0.05),
    ]

    fig, ax = plt.subplots(figsize=(7.2, 4.25))
    fig.subplots_adjust(left=0.31, right=0.98, top=0.96, bottom=0.25)

    # The same horizontal scale makes the signs and magnitudes comparable.
    ax.set_xlim(-5.2, 11.2)
    ax.set_ylim(-0.65, 2.45)
    ax.set_xticks([-4, -2, 0, 2, 4, 6, 8, 10])
    ax.set_yticks([y for _, _, y in metrics])
    ax.set_yticklabels([label for _, label, _ in metrics], linespacing=1.25)
    ax.tick_params(axis="y", length=3, pad=10, color=SUBTLE, labelcolor=INK)
    ax.tick_params(axis="x", length=3, color=SUBTLE, labelcolor=INK)
    ax.set_xlabel("Highland minus lowland contrast (percentage points)", labelpad=8)
    ax.set_ylabel("Outcome", labelpad=13, color=INK)
    ax.grid(axis="x", color=GRID, linewidth=0.65, zorder=0)
    ax.axvline(0, color=INK, linewidth=0.9, zorder=1)

    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    ax.spines["left"].set_color("#89939D")
    ax.spines["left"].set_linewidth(0.7)
    ax.spines["bottom"].set_color("#89939D")
    ax.spines["bottom"].set_linewidth(0.7)

    for y in (1.45, 0.45):
        ax.axhline(y, color="#E8EBEF", linewidth=0.65, zorder=0)

    bar_height = 0.19
    for key, _, y in metrics:
        row = rows[key]
        within = float(row["within_country_component_pp"])
        composition = float(row["between_country_composition_component_pp"])
        total = float(row["aggregate_contrast_pp"])

        # A waterfall bar shows how the two components combine to the total.
        ax.barh(
            y,
            within,
            left=0,
            height=bar_height,
            color=WITHIN,
            edgecolor="white",
            linewidth=0.7,
            zorder=3,
        )
        ax.barh(
            y,
            composition,
            left=within,
            height=bar_height,
            color=COMPOSITION,
            edgecolor="white",
            linewidth=0.7,
            zorder=3,
        )

        # Label the small within-country segment just above it, and label the
        # longer composition segment inside the bar for a clean reading order.
        ax.text(
            within / 2,
            y + 0.14,
            f"{within:+.2f}",
            ha="center",
            va="bottom",
            color=WITHIN,
            fontsize=8.2,
            fontweight="bold",
            zorder=5,
        )
        midpoint = within + composition / 2
        ax.text(
            midpoint,
            y,
            f"{composition:+.2f}",
            ha="center",
            va="center",
            color="white",
            fontsize=8.2,
            fontweight="bold",
            zorder=5,
        )

        ax.plot(
            total,
            y,
            marker="D",
            markersize=5.2,
            markerfacecolor=INK,
            markeredgecolor="white",
            markeredgewidth=0.6,
            zorder=6,
        )
        ax.text(
            total,
            y - 0.14,
            f"{total:+.2f}",
            ha="center",
            va="top",
            color=INK,
            fontsize=8.2,
            fontweight="bold",
            zorder=5,
        )

    legend_handles = [
        Patch(facecolor=WITHIN, edgecolor="none", label="Within-country component"),
        Patch(facecolor=COMPOSITION, edgecolor="none", label="Country-composition component"),
        Line2D(
            [0],
            [0],
            marker="D",
            color=INK,
            linewidth=0,
            markersize=5,
            label="Aggregate contrast",
        ),
    ]
    fig.legend(
        handles=legend_handles,
        loc="lower center",
        bbox_to_anchor=(0.5, 0.035),
        ncol=3,
        frameon=False,
        handlelength=1.2,
        handletextpad=0.5,
        columnspacing=1.5,
        fontsize=8.2,
    )

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUTPUT, format="pdf", facecolor="white", metadata={"Title": "Country-composition decomposition"})
    plt.close(fig)
    print(f"Wrote {OUTPUT}")


if __name__ == "__main__":
    main()
