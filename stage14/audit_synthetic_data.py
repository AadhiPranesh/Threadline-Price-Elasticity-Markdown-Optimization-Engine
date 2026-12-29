"""Stage 14 - audit of the simulated sales: what in the generator makes the forecast error high?

Read-only: no dataset is changed. TEST (AW19) is never opened; real reports are used only before 6 May 2019.
Run from the project root:  python -B stage14/audit_synthetic_data.py compare | limit | features
"""
import sys

import lightgbm as lgb
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from scipy.special import ndtri

import elasticity_models as em

D = em.ROOT / "data" / "final_dataset"
PAIR, AGE = ["style_id", "store_id"], "lifecycle_week_index"
KEYS = PAIR + ["week_id"]
CUT = pd.Timestamp("2019-05-06")
SEASONS = ["SS17", "AW17", "SS18", "AW18", "SS19"]


def wape(y, p):
    return 100 * np.abs(y - p).sum() / y.sum()


def boost(train, test, features, y="y", objective="poisson", trees=250, leaves=31):
    data = lgb.Dataset(train[features], train[y], free_raw_data=True)
    m = lgb.train({"objective": objective, "learning_rate": .06, "num_leaves": leaves, "min_data_in_leaf": 300, "lambda_l2": 1,
                   "cat_smooth": 50, "seed": 42, "deterministic": True, "force_row_wise": True, "verbosity": -1, "num_threads": 8}, data, trees)
    return np.maximum(0, m.predict(test[features]))


def history(d, order):
    """Values known before the week starts. `order` is the column that counts weeks within a pair."""
    d = d.sort_values(PAIR + [order]).reset_index(drop=True)
    g = d.groupby(PAIR)["y"]
    for k in (1, 2, 3):
        d[f"lag{k}"] = g.shift(k)
    seen = d.groupby(PAIR).cumcount()
    d["mean_so_far"] = (g.cumsum() - d["y"]) / seen.where(seen > 0)
    return d


# ------------------------------------------------------------------ real against simulated
def compare():
    prod = pd.read_parquet(D / "synthetic/dim_product.parquet")[["style_id", "category_name"]]
    real = pq.read_table(D / "historical/panel.parquet", columns=PAIR + ["season_id", AGE, "week_start_date", "reported_units", "discount_fraction"],
                         filters=[("week_start_date", "<", CUT.date())]).to_pandas().rename(columns={"reported_units": "y"})
    sim = pq.read_table(em.s13.DATASET_PATH, columns=KEYS + [AGE, "season_id", "week_of_season", "units_sold", "log_relative_price"],
                        filters=[("split", "=", "TRAIN")]).to_pandas().rename(columns={"units_sold": "y"})
    sim["discount_fraction"] = 1 - np.exp(sim["log_relative_price"])
    out = []

    # Same product-store pairs and same ages in both sources.
    key = PAIR + [AGE]
    r = real.merge(sim[key], on=key, validate="1:1")
    s = sim[sim[AGE] < 12].merge(real[key], on=key, validate="1:1")
    assert len(r) == len(s)
    for name, d in (("real", r), ("simulated", s)):
        d = d.merge(prod, on="style_id")
        d["y"] = d["y"].clip(lower=0).astype(float)
        d["discount_fraction"] = d["discount_fraction"].astype(float).fillna(0)
        d = history(d, AGE)
        # Residual after category x age x discounted-or-not x season, so ordinary mix differences are removed.
        cell = [d["category_name"], d[AGE], d["discount_fraction"] > .01, d["season_id"]]
        d["res"] = d["y"] - d.groupby(cell)["y"].transform("mean")
        d["store_half"] = d["store_id"] % 2
        half = d.groupby(["style_id", "store_half"])["res"].agg(["mean", "size"]).unstack()
        ok = (half["size"] >= 60).all(axis=1)
        d["res1"] = d.groupby(PAIR)["res"].shift(1)
        d["res4"] = d.groupby(PAIR)["res"].shift(4)
        full = d.groupby(["store_id"])["res"].mean()
        row = {"source": name, "rows": len(d), "mean_units": d["y"].mean(), "zero_pct": 100 * d["y"].eq(0).mean(),
               "lag1_corr": d["y"].corr(d["lag1"]), "lag1_corr_adjusted": d["res"].corr(d["res1"]), "lag4_corr_adjusted": d["res"].corr(d["res4"]),
               "same_product_other_stores_corr": half["mean"][0][ok].corr(half["mean"][1][ok]), "products_in_that_test": int(ok.sum()),
               "store_mean_sd": full.std(), "mean_abs_weekly_change": (d["y"] - d["lag1"]).abs().mean()}
        # The same simple models on both sources: learn AW17 + SS18, forecast AW18, ages 1-11.
        d["category_name"], d["store_cat"] = d["category_name"].astype("category"), d["store_id"].astype("category")
        style_week = d.groupby(["style_id", AGE])["y"].agg(["sum", "size"]).reset_index()
        style_week[AGE] += 1
        d = d.merge(style_week, on=["style_id", AGE], how="left")
        d["other_stores_last_week"] = (d["sum"] - d["lag1"]) / (d["size"] - 1).where(d["size"] > 1)
        d = d[d[AGE] > 0]
        a, b = d[d["season_id"].isin(["AW17", "SS18"])], d[d["season_id"] == "AW18"]
        avg = a.groupby(["category_name", AGE], observed=True)["y"].mean().rename("p").reset_index()
        p = b[["category_name", AGE]].merge(avg, how="left", on=["category_name", AGE])["p"].fillna(a["y"].mean()).to_numpy()
        basic = ["category_name", AGE, "discount_fraction", "store_cat"]
        row |= {"forecast_rows": len(b), "wape_average": wape(b["y"].to_numpy(), p), "wape_no_history": wape(b["y"], boost(a, b, basic)),
                "wape_last_week": wape(b["y"], boost(a, b, basic + ["lag1"])),
                "wape_full_history": wape(b["y"], boost(a, b, basic + ["lag1", "lag2", "lag3", "mean_so_far"])),
                "wape_history_and_other_stores": wape(b["y"], boost(a, b, basic + ["lag1", "lag2", "lag3", "mean_so_far", "other_stores_last_week"]))}
        out.append(row)
    t = pd.DataFrame(out).set_index("source").T
    t.to_csv(em.OUT_DIR / "synthetic_audit_real_vs_simulated.csv")
    print(t.round(3).to_string(), flush=True)

    # Expected demand before price, by age and season: does it fall with age?
    cal = pd.concat([pq.read_table(D / f"supporting/shared_inputs/{x}.parquet", columns=PAIR + [AGE, "base_rate", "age_factor"]).to_pandas().assign(season=x)
                     for x in SEASONS])
    cal["m"] = cal["base_rate"] * cal["age_factor"]
    c = cal[cal["store_id"] != 1000].groupby(["season", AGE])["m"].mean().unstack()[[0, 1, 2, 4, 6, 8, 11, 15, 20]].loc[SEASONS]
    c.to_csv(em.OUT_DIR / "synthetic_audit_demand_by_age.csv")
    print("\nexpected demand before price, by age\n", c.round(2).to_string(), flush=True)


# ------------------------------------------------------------------ development rows with extra columns
def development(extra_support):
    df, _ = em.load()
    d = df[KEYS + ["season_id", "split", AGE, "week_of_season", "category_name", "product_group_name", "channel_type", "color", "fabric", "season_name",
                   "log_relative_price", "opening_stock_units", "lag1_discount_fraction", "lag1_days_out_of_stock", "units_sold"]].rename(columns={"units_sold": "y"})
    inv = pd.concat([pq.read_table(D / f"synthetic/fact_inventory/{x}.parquet", columns=KEYS + ["units_received"]).to_pandas() for x in SEASONS])
    d = d.merge(inv, on=KEYS, validate="1:1")
    for table, cols in extra_support.items():
        d = d.merge(pd.concat([pq.read_table(D / f"supporting/{table}/{x}.parquet", columns=KEYS + cols).to_pandas() for x in SEASONS]), on=KEYS, validate="1:1")
    assert len(d) == len(df) and set(d["split"]) == {"TRAIN", "VALIDATION"}
    for c in ["category_name", "product_group_name", "channel_type", "color", "fabric", "season_name"]:
        d[c] = d[c].astype("category")
    d["y"] = d["y"].astype(float)
    return history(d, "week_id")


def score(name, y, p, rows):
    rows.append({"forecaster": name, "wape_pct": wape(y, p), "bias_pct": 100 * (p.sum() / y.sum() - 1)})
    print(rows[-1], flush=True)


def limit():
    """Lowest realistic error: give a model the simulator's hidden values, but not this week's new luck."""
    d = development({"outcomes": ["expected_demand"], "shared_inputs": ["base_rate", "age_factor", "uniform"]})
    z = ndtri(d["uniform"].clip(1e-9, 1 - 1e-9).to_numpy())
    pair = d.groupby(PAIR).ngroup().to_numpy()
    age = d[AGE].to_numpy()
    grid = np.full((pair.max() + 1, 26), np.nan)
    grid[pair, age] = z
    season = d["season_id"].to_numpy()
    first = np.full(pair.max() + 1, "", object)
    first[pair] = season
    pred, info = np.zeros_like(grid), []
    for s in SEASONS:
        g = grid[first == s]
        c = []
        for k in range(1, 13):
            a, b = g[:, :-k].ravel(), g[:, k:].ravel()
            ok = np.isfinite(a + b)
            c.append(np.corrcoef(a[ok], b[ok])[0, 1])
        info.append({"season": s, "hidden_corr_1_week": c[0], "hidden_corr_4_weeks": c[3], "hidden_corr_12_weeks": c[11]})
        # Copula: corr(k) = pair + (1 - pair) * rho^k. Best linear guess of this week's score from all earlier ones.
        fits = [(sum((pp + (1 - pp) * r ** k - c[k - 1]) ** 2 for k in range(1, 13)), pp, r) for pp in np.arange(0, .76, .01) for r in np.arange(0, .86, .01)]
        _, pp, r = min(fits)
        cov = pp + (1 - pp) * r ** np.abs(np.subtract.outer(np.arange(26), np.arange(26)))
        out = np.zeros_like(g)
        for t in range(1, 26):
            out[:, t] = np.nan_to_num(g[:, :t]) @ np.linalg.solve(cov[:t, :t], cov[:t, t])
        pred[first == s] = out
    print(pd.DataFrame(info).round(3).to_string(), flush=True)
    d["hidden_popularity"] = pred[pair, age]
    d["supply"] = d["opening_stock_units"] + d["units_received"]
    d["before_price"] = d["base_rate"] * d["age_factor"]
    d["lift"] = d["expected_demand"] - d["before_price"]
    a, b = d[(d["split"] == "TRAIN") & (d["season_id"] != "SS17")], d[d["split"] == "VALIDATION"]
    y, rows, known = b["y"].to_numpy(), [], ["expected_demand", "before_price", "lift", "supply", AGE, "category_name"]
    score("knows expected demand and stock", y, boost(a, b, known), rows)
    score("also knows each store's hidden popularity", y, boost(a, b, known + ["hidden_popularity"]), rows)
    score("same, guessing the median (smallest error)", y, boost(a, b, known + ["hidden_popularity"], objective="l1"), rows)
    pd.DataFrame(rows).to_csv(em.OUT_DIR / "synthetic_audit_limit.csv", index=False)


def features():
    """How much can better inputs help without touching the data? Every input is known before the week starts."""
    d = development({})
    for key, name in ((["style_id", "week_id"], "product_last_week"), (["store_id", "week_id"], "store_last_week")):
        t = d.groupby(key)["y"].mean().rename(name).reset_index()
        t["week_id"] += 1
        d = d.merge(t, on=key, how="left")
    d["supply"] = d["opening_stock_units"] + d["units_received"]
    a, b = d[(d["split"] == "TRAIN") & (d["season_id"] != "SS17")], d[d["split"] == "VALIDATION"]
    y, rows = b["y"].to_numpy(), []
    now = ["category_name", "product_group_name", "channel_type", "color", "fabric", "season_name", AGE, "week_of_season", "log_relative_price",
           "opening_stock_units", "lag1", "lag1_discount_fraction", "lag1_days_out_of_stock"]
    past = now + ["lag2", "lag3", "mean_so_far", "product_last_week", "store_last_week"]
    full = past + ["units_received", "supply"]
    for name, cols, objective in (("current inputs", now, "poisson"), ("+ longer sales history", past, "poisson"),
                                  ("+ deliveries due this week", full, "poisson"), ("same, guessing the median", full, "l1")):
        score(name, y, boost(a, b, cols, objective=objective), rows)
    pd.DataFrame(rows).to_csv(em.OUT_DIR / "synthetic_audit_features.csv", index=False)


if __name__ == "__main__":
    {"compare": compare, "limit": limit, "features": features}[sys.argv[1]]()
