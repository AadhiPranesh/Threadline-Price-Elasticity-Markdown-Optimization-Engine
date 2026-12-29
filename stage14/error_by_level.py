"""Stage 14 - forecast error at different levels, and the lowest error possible per product-store-week.

Uses the existing models and settings. TEST is never loaded. The simulator's expected demand is used
only to measure the best possible score, never as a model input.
Run from the project root:  python -B stage14/error_by_level.py
"""
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

import elasticity_models as em
import lightgbm_model as lm

KEYS = ["style_id", "store_id", "week_id"]
LEVELS = {
    "product, store, week": KEYS,
    "product, store, all weeks": ["style_id", "store_id"],
    "product, week, all stores": ["style_id", "week_id"],
    "store, week, all products": ["store_id", "week_id"],
    "category, week, all stores": ["category_name", "week_id"],
    "product, all stores and weeks": ["style_id"],
    "store, all products and weeks": ["store_id"],
    "product group, week": ["product_group_name", "week_id"],
    "company, week": ["week_id"],
}


def wape(y, p):
    return 100 * np.abs(y - p).sum() / y.sum()


def best_possible(df):
    """Score of a forecaster that knows the simulator's true expected demand and the week's full supply.

    It gives each group of near-identical rows its own median sales: the guess with the smallest
    absolute error. The medians use the scored rows themselves, so this is slightly too optimistic.
    """
    v = df.loc[df["split"] == "VALIDATION", KEYS + ["units_sold", "opening_stock_units"]]
    sim = pq.read_table(em.ROOT / "data/final_dataset/supporting/outcomes/SS19.parquet",
                        columns=KEYS + ["expected_demand", "demand_units", "unfilled_units"]).to_pandas()
    inv = pq.read_table(em.ROOT / "data/final_dataset/synthetic/fact_inventory/SS19.parquet",
                        columns=KEYS + ["units_received"]).to_pandas()
    v = v.merge(sim, on=KEYS, how="left", validate="1:1").merge(inv, on=KEYS, how="left", validate="1:1")
    assert v.notna().all().all() and (v["demand_units"] - v["unfilled_units"]).eq(v["units_sold"]).all()
    supply = (v["opening_stock_units"] + v["units_received"]).clip(upper=15)
    y, out = v["units_sold"].to_numpy(float), []
    for bins in (20, 50, 100):
        cell = [pd.qcut(v["expected_demand"], bins, duplicates="drop", labels=False), supply]
        g = v.groupby(cell)["units_sold"]
        for name, p in (("median guess (smallest error)", g.transform("median")), ("average guess (no bias)", g.transform("mean"))):
            out.append({"demand_bins": bins, "guess": name, "wape_pct": wape(y, p.to_numpy()), "bias_pct": 100 * (p.sum() / y.sum() - 1),
                        "rows_per_cell": len(v) / g.ngroups})
    return pd.DataFrame(out)


def main():
    df, _ = em.load()
    best = best_possible(df)
    best.to_csv(em.OUT_DIR / "error_best_possible.csv", index=False)
    print(best.round(2).to_string(), flush=True)

    X, blocks = em.build_blocks(df)
    y = df["units_sold"].to_numpy(float)
    dates, season = df["week_start_date"].to_numpy(), df["season_id"].to_numpy()
    F = df[lm.ROLLING].copy()
    for c in lm.CATS:
        F[c] = F[c].astype("category")
    for c in set(lm.ROLLING) - set(lm.CATS):
        F[c] = F[c].astype("float32")
    t = pd.read_csv(em.OUT_DIR / "lightgbm_tuning.csv").query("training_version == 'without_ss17' and feature_set == 'rolling'")
    leaves, trees = t.loc[t["holdout_deviance"].idxmin(), ["leaves", "trees"]].astype(int)
    cols, rows = em.cols_of(blocks, em.ROLLING), []
    for s in em.s13.build_splits(df, "2019-05-06")[0]:
        if s["split_name"] not in ("official_train_val", "dev_65_35"):
            continue
        window = np.flatnonzero(dates <= np.datetime64(s["train_end"]))
        ev = np.flatnonzero(dates >= np.datetime64(s["eval_start"]))
        preds = {}
        for version, dropped in em.TRAINING_VERSIONS.items():
            tr = window[~np.isin(season[window], dropped)]
            preds["average", version] = em.s13.predict_hierarchical_group_mean(df.iloc[ev], em.s13.fit_group_means(df.iloc[tr]))[0]
            preds["poisson", version] = np.exp(em.predict_linear(X, ev, cols, em.fit_poisson(X, y, tr, cols)))
        preds["lightgbm", "without_ss17"] = lm.fit(F, y, tr, lm.ROLLING, int(leaves), int(trees)).predict(F.iloc[ev][lm.ROLLING])
        for level, keys in LEVELS.items():
            g = df.iloc[ev][list(dict.fromkeys(keys))].astype(str).groupby(keys, observed=True).ngroup().to_numpy()
            total = np.bincount(g, y[ev])
            for (model, version), p in preds.items():
                rows.append({"split_name": s["split_name"], "level": level, "model": model, "training_version": version,
                             "numbers_scored": len(total), "avg_units_each": total.mean(), "wape_pct": wape(total, np.bincount(g, np.asarray(p, float)))})
        print("scored", s["split_name"], flush=True)
    out = pd.DataFrame(rows)
    out.to_csv(em.OUT_DIR / "error_by_level.csv", index=False)
    print(out.pivot_table(index=["split_name", "level", "numbers_scored"], columns=["training_version", "model"], values="wape_pct", sort=False).round(1).to_string())


if __name__ == "__main__":
    main()
