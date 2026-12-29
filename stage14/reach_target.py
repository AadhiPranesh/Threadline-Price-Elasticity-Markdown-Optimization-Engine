"""Stage 14 - which inputs and forecasting levels get the error below 15%?

Read-only on the data. TEST is never loaded. Every input is known before the week starts
(deliveries due this week count as known because the simulator orders them earlier).
Run from the project root:  python -B stage14/reach_target.py [products]
"""
import sys

import numpy as np
import pandas as pd

import audit_synthetic_data as au
import elasticity_models as em

BASE = ["category_name", "product_group_name", "channel_type", "color", "fabric", "season_name", au.AGE, "week_of_season",
        "log_relative_price", "opening_stock_units", "lag1", "lag1_discount_fraction", "lag1_days_out_of_stock"]
EXTRA = ["lag2", "lag3", "mean_so_far", "product_last_week", "store_last_week", "units_received", "supply"]
LEVELS = {"one product, one store": ["style_id", "store_id", "week_id"], "one product, all stores": ["style_id", "week_id"],
          "one store, all products": ["store_id", "week_id"], "one category, all stores": ["category_name", "week_id"]}


def main():
    d = au.development({})
    for key, name in ((["style_id", "week_id"], "product_last_week"), (["store_id", "week_id"], "store_last_week")):
        t = d.groupby(key)["y"].mean().rename(name).reset_index()
        t["week_id"] += 1
        d = d.merge(t, on=key, how="left")
    d["supply"] = d["opening_stock_units"] + d["units_received"]
    rows = []
    start = d["week_id"][d["split"] == "VALIDATION"].min()
    for period, first in (("May-Jul 2019 (9 weeks)", start), ("Oct 2018-Jul 2019 (35 weeks)", start - 27)):
        a, b = d[(d["week_id"] < first) & (d["season_id"] != "SS17")], d[d["week_id"] >= first]
        y = b["y"].to_numpy()
        preds = {"current inputs": au.boost(a, b, BASE), "with deliveries and history": au.boost(a, b, BASE + EXTRA)}
        for level, keys in LEVELS.items():
            g = b.groupby(keys, observed=True).ngroup().to_numpy()
            total = np.bincount(g, y)
            for name, p in preds.items():
                rows.append({"period": period, "level": level, "inputs": name, "wape_pct": au.wape(total, np.bincount(g, p))})
    out = pd.DataFrame(rows)
    out.to_csv(em.OUT_DIR / "reach_target.csv", index=False)
    print(out.pivot_table(index=["period", "level"], columns="inputs", values="wape_pct", sort=False).round(1).to_string())


def product_totals():
    """One product across all stores: a model trained on product-week totals, alone and averaged with the store-level one."""
    d = au.development({})
    d["supply"] = d["opening_stock_units"] + d["units_received"]
    d["offer"] = np.exp(d["log_relative_price"].astype(float))
    d["lag_offer"] = 1 - d["lag1_discount_fraction"].astype(float)
    g = d.groupby(["style_id", "week_id"], observed=True).agg(
        y=("y", "sum"), stores=("y", "size"), category_name=("category_name", "first"), product_group_name=("product_group_name", "first"),
        color=("color", "first"), fabric=("fabric", "first"), season_name=("season_name", "first"), season_id=("season_id", "first"),
        split=("split", "first"), week_of_season=("week_of_season", "first"), age=(au.AGE, "first"), offer=("offer", "mean"),
        lag_offer=("lag_offer", "mean"), opening=("opening_stock_units", "sum"), received=("units_received", "sum"), supply=("supply", "sum"),
        stocked=("supply", lambda v: int((v > 0).sum()))).reset_index().sort_values(["style_id", "week_id"])
    by = g.groupby("style_id")["y"]
    for k in (1, 2, 3):
        g[f"lag{k}"] = by.shift(k)
    g["mean_so_far"] = (by.cumsum() - g["y"]) / g.groupby("style_id").cumcount().where(lambda v: v > 0)
    cols = [c for c in g.columns if c not in ("y", "style_id", "week_id", "season_id", "split")]
    start = g["week_id"][g["split"] == "VALIDATION"].min()
    for period, first in (("May-Jul 2019", start), ("Oct 2018-Jul 2019", start - 27)):
        a, b = g[(g["week_id"] < first) & (g["season_id"] != "SS17")], g[g["week_id"] >= first]
        direct = au.boost(a, b, cols, leaves=15, trees=400)
        rows = d[(d["week_id"] < first) & (d["season_id"] != "SS17")], d[d["week_id"] >= first]
        bottom = rows[1][["style_id", "week_id"]].assign(p=au.boost(*rows, BASE + ["lag2", "lag3", "mean_so_far", "units_received", "supply"]))
        bottom = b[["style_id", "week_id"]].merge(bottom.groupby(["style_id", "week_id"])["p"].sum().reset_index(), how="left")["p"].to_numpy()
        y = b["y"].to_numpy()
        for name, p in (("direct", direct), ("sum of stores", bottom), ("average of both", (direct + bottom) / 2)):
            print(period, name, round(au.wape(y, p), 2), "bias", round(100 * (p.sum() / y.sum() - 1), 1), flush=True)


if __name__ == "__main__":
    product_totals() if "products" in sys.argv else main()
