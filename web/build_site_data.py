"""Collect the numbers and documents the website shows. TEST is never loaded.

Run from the project root:  python -B web/build_site_data.py
"""
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
REPORTS = ROOT / "reports" / "elasticity_modeling"
sys.path.insert(0, str(ROOT / "stage14"))
import elasticity_models as em  # noqa: E402

DOCS = [  # file name on the site, title, source
    ("model_card.md", "Model card", ROOT / "docs/MODEL_CARD.md"),
    ("data_sourcing.md", "Data-sourcing note", ROOT / "docs/Data_Sourcing_Note.md"),
    ("group_store.md", "Forecast report (group x store)", REPORTS / "Group_Store_Forecast_Report.md"),
    ("later_test.md", "Price test on later seasons", REPORTS / "Price_Later_Period_Test.md"),
    ("plan_search.md", "Markdown plan search", REPORTS / "Markdown_Plan_Search.md"),
]


SEASONS = ["SS17", "AW17", "SS18", "AW18", "SS19"]  # oldest first


def season_demand(df):
    """Units sold in each week of each season, for all products and for each group."""
    assert set(df["season_id"].astype(str)) == set(SEASONS)
    keys = [df["season_id"].astype(str), df["week_of_season"].astype(int)]
    groups = {"All products": slice(None), **{g: df["product_group_name"].astype(str) == g for g in em.GROUPS}}
    out = {}
    for name, rows in groups.items():
        units = df.loc[rows, "units_sold"].groupby([k[rows] for k in keys]).sum()
        out[name] = {s: [int(units[s, w]) for w in range(1, 27)] for s in SEASONS}
    return out


def eda():
    df, _ = em.load()
    assert set(df["split"]) == {"TRAIN", "VALIDATION"}
    units = df["units_sold"]
    discount = 1 - np.exp(df["log_relative_price"].astype(float))
    band = pd.cut(discount, [-1, .01, .25, .35, .45, 1], labels=["Full price", "1-25% off", "30% off", "40% off", "50% off"])
    stocked = df["opening_stock_units"] > 0
    by_band = units[stocked].groupby(band[stocked], observed=True).mean()
    week = df.groupby("week_of_season")["units_sold"].mean()
    group = df.groupby("product_group_name", observed=True)["units_sold"].sum().sort_values(ascending=False)
    count = units.clip(upper=5).value_counts(normalize=True).sort_index()
    return {
        "seasons": season_demand(df),
        "facts": {"Weekly rows": f"{len(df):,}", "Styles": f"{df['style_id'].nunique():,}", "Stores": f"{df['store_id'].nunique():,}",
                  "Weeks with no sale": f"{(units == 0).mean():.0%}"},
        "week": [{"label": int(w), "value": round(float(v), 3)} for w, v in week.items()],
        "discount": [{"label": str(b), "value": round(float(v), 3)} for b, v in by_band.items()],
        "group": [{"label": str(g), "value": int(v)} for g, v in group.items()],
        "units": [{"label": "5 or more" if k == 5 else str(int(k)), "value": round(100 * float(v), 1)} for k, v in count.items()],
    }


def results():
    f = pd.read_csv(REPORTS / "level_validation_forecast.csv")
    f = f[(f["period"] == "May-Jul 2019") & (f["training"] == "SS17 kept and flagged")].set_index(["scored_at", "model"])["wape_pct"]
    base = "baseline: similar-product average"
    levels = [("Product x store", "product x store", "product-store model, summed up"),
              ("Group x store", "product group x store", "direct product group x store model"),
              ("Store (benchmark only)", "store", "direct store model")]
    forecast = [{"label": name, "model": round(float(f[key, model]), 1), "baseline": round(float(f["product group x store" if key == "store" else key, base]), 1)
                 if key != "store" else round(float(f["store", base]), 1)} for name, key, model in levels]

    el = pd.read_csv(REPORTS / "level_validation_elasticity.csv")
    el = el[(el["training"] == "SS17 kept and flagged") & (el["level"] == "product x store")]
    main = el[el["method"] == "calendar controls"].set_index("product_group")
    promo = el[el["method"] == "promotion weeks, week effects"].set_index("product_group")["elasticity"]
    elasticity = [{"label": g, "model": round(float(r["elasticity"]), 2), "true": float(r["simulator_setting"]),
                   "promo": round(float(promo[g]), 2)} for g, r in main.iterrows()]

    p = pd.read_csv(REPORTS / "price_later_forecast.csv")
    p = p[(p["forecast"] == "as learned, weeks 18-26") & (p["level"] == "product group total")].set_index(["later_season", "model"])["wape_pct"]
    later = [{"label": s, "model": round(float(p[s, "model with price effect"]), 1),
              "baseline": round(float(p[s, "same model, no price effect"]), 1)} for s in ["SS18", "AW18", "SS19"]]

    best = pd.read_csv(REPORTS / "markdown_search_best.csv")
    stress = [{"label": r["product_group"], "x0.5": round(r["profit_pct_elasticity_x0.5"], 1), "x1": round(r["profit_pct"], 1),
               "x1.5": round(r["profit_pct_elasticity_x1.5"], 1), "x2": round(r["profit_pct_elasticity_x2.0"], 1)} for _, r in best.iterrows()]
    return {"forecast": forecast, "elasticity": elasticity, "later": later, "stress": stress}


def targets():
    """Actual sales against two targets: last year's same season, and the forecast made before the season."""
    df, _ = em.load()
    units = df.groupby([df["product_group_name"].astype(str), df["season_id"].astype(str)])["units_sold"].sum()
    totals = pd.read_csv(REPORTS / "full_season_totals.csv")
    totals = totals[(totals["start"] == "whole season") & (totals["model"] == "full_simulation")].set_index("season")
    out = {}
    for season, before in (("SS19", "SS18"), ("AW18", "AW17")):
        row = totals.loc[season]
        out[season] = {
            "last_year_season": before,
            "forecast": {"actual": int(row["units_actual"]), "target": int(round(row["units_actual"] * (1 + row["units_error_pct"] / 100)))},
            "last_year": {g: {"actual": int(units[g, season]), "target": int(units[g, before])} for g in em.GROUPS},
        }
    return out


def main():
    (WEB / "data").mkdir(exist_ok=True)
    (WEB / "docs").mkdir(exist_ok=True)
    (WEB / "data/site.json").write_text(json.dumps({"eda": eda(), **results(), "targets": targets(),
                                                    "docs": [{"file": f, "title": t} for f, t, _ in DOCS]}, indent=1), encoding="utf-8")
    for name, _, source in DOCS:
        shutil.copyfile(source, WEB / "docs" / name)
    name = "Threadline_ER_Diagram_Fixed.png"  # "er diagram" in the working folder, docs/er_diagram in the repository
    er = next(p for p in (ROOT / "docs/er_diagram" / name, ROOT / "er diagram" / name) if p.exists())
    shutil.copyfile(er, WEB / "docs/er_diagram.png")
    print("wrote site.json and", len(DOCS) + 1, "documents")


if __name__ == "__main__":
    main()
