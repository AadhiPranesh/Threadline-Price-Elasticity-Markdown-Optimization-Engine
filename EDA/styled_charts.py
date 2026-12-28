"""Redraw two styled EDA charts: 05 store-level sales and 07 markdown impact.

Uses TRAIN rows only. Run from the project root:
    python -B EDA/styled_charts.py [output folder]
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "reports/eda/figures_styled"
DEMAND = ROOT / "data/processed/final_preprocessing/Hybrid_Demand_Modeling_Dataset.parquet"
NAVY, TEAL, RUST, GREY = "#1F4464", "#00796D", "#B34122", "#456078"
plt.rcParams.update({
    "font.family": "DejaVu Sans", "axes.labelcolor": NAVY, "xtick.color": GREY, "ytick.color": GREY,
    "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False, "axes.edgecolor": "#B1C1CF",
    "axes.labelsize": 10, "xtick.labelsize": 10, "ytick.labelsize": 10, "legend.frameon": False,
})


def canvas(title, subtitle, note, bottom):
    fig, ax = plt.subplots(figsize=(11.6, 5.6))
    fig.subplots_adjust(left=.09, right=.94, bottom=bottom, top=.68)
    fig.text(.07, .96, "THREADLINE  /  RETAIL REVIEW  /  SIMULATED TRAINING DATA", color=TEAL, weight="bold", size=10)
    fig.text(.07, .87, title, color=NAVY, weight="bold", size=19)
    fig.text(.07, .825, subtitle, color=GREY, size=10, va="top", linespacing=1.6)
    fig.text(.07, .035, note, color=GREY, size=9)
    ax.tick_params(length=0, pad=6)
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#E3EAEE", lw=.8)
    return fig, ax


def save(fig, name):
    fig.canvas.draw()  # stop if any two pieces of text overlap
    ax = fig.axes[0]
    texts = [t for t in fig.texts + ax.texts + [ax.xaxis.label, ax.yaxis.label] + ax.get_xticklabels()
             + (ax.get_legend().get_texts() if ax.get_legend() else []) if t.get_text().strip()]
    boxes = [t.get_window_extent() for t in texts]
    for i, a in enumerate(boxes):
        assert a.x0 >= 0 and a.y0 >= 0 and a.x1 <= fig.bbox.width and a.y1 <= fig.bbox.height, texts[i].get_text()
        for j in range(i + 1, len(boxes)):
            assert not a.overlaps(boxes[j]), (texts[i].get_text(), texts[j].get_text())
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / name, dpi=300, facecolor="white")
    plt.close(fig)


def store_chart():
    d = pq.read_table(DEMAND, columns=["store_id", "channel_type", "week_id", "units_sold"],
                      filters=[("split", "=", "TRAIN")]).to_pandas()
    weekly = d.groupby(["store_id", "channel_type", "week_id"], observed=True).units_sold.sum()
    s = weekly.groupby(["store_id", "channel_type"], observed=True).mean().sort_values().reset_index()
    s["rank"] = np.arange(1, len(s) + 1)
    online = s.channel_type.eq("ONLINE")
    fig, ax = canvas("How many total units does an average store sell per week?",
                     f"Total weekly units across all products per store, averaged over {len(weekly):,} active store-weeks (training data).",
                     "Weekly store totals sum units across styles before averaging. A week enters a store’s average when it has an active style.", .17)
    ax.scatter(s["rank"][~online], s.units_sold[~online], s=32, color=TEAL, label="Physical stores")
    ax.scatter(s["rank"][online], s.units_sold[online], s=75, color=RUST, label="Online store")
    low, top = s.iloc[0], s[online].iloc[0]
    ax.annotate(f"Smallest store: {low.units_sold:.1f}", (low["rank"], low.units_sold), xytext=(1, 125), color=NAVY, size=10,
                arrowprops=dict(arrowstyle="-", color=GREY, lw=.8, shrinkB=4))
    ax.annotate(f"Online: {top.units_sold:.1f}", (top["rank"], top.units_sold), xytext=(-12, 0), textcoords="offset points",
                ha="right", va="center", color=NAVY, size=10)
    ax.set(xlabel="Store rank by average weekly units sold", ylabel="Average weekly units sold per store", ylim=(0, 640), xlim=(-2, 107), xticks=range(0, 101, 20))
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=2, labelcolor=NAVY, fontsize=10.5)
    save(fig, "05_store_level_sales.png")
    print("stores", len(s), "| store-weeks", len(weekly), "| smallest", round(low.units_sold, 1), "| online", round(top.units_sold, 1))


def markdown_chart():
    t = pd.read_csv(ROOT / "reports/eda/tables/policy_transitions.csv", encoding="utf-8-sig").set_index("week_of_season")
    change = {k: [100 * (t.loc[b, k] / t.loc[a, k] - 1) for a, b in ((17, 18), (22, 23))] for k in ("units", "revenue", "profit")}
    fig, ax = canvas("How do units, revenue, and gross profit change at each markdown?",
                     "Same products in the same stores across consecutive weeks.\nGross profit fell but stayed positive at both transitions.",
                     "Gross profit declined and remained positive at both steps. Week, inventory and price changed together.", .24)
    for i, (key, label, color) in enumerate((("units", "Units sold", TEAL), ("revenue", "Revenue", NAVY), ("profit", "Gross profit", RUST))):
        bars = ax.bar(np.arange(2) + (i - 1) * .23, change[key], .2, color=color, label=label)
        ax.bar_label(bars, labels=[f"{v:+.1f}%" for v in change[key]], padding=4, color=NAVY, size=10)
    ax.axhline(0, color=NAVY, lw=1)
    ax.set_xticks([0, 1], ["Week 17 → 18\n30% markdown begins", "Week 22 → 23\n50% markdown begins"])
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0f}%")
    ax.set(xlabel="Scheduled markdown transition", ylabel="Week-over-week change (%)", ylim=(-78, 72), xlim=(-.5, 1.5))
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=3, labelcolor=NAVY, fontsize=10.5)
    save(fig, "07_markdown_impact.png")
    print({k: [round(x, 1) for x in v] for k, v in change.items()})


if __name__ == "__main__":
    store_chart()
    markdown_chart()
