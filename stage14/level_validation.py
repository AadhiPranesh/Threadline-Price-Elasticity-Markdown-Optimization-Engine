"""Stage 14 - mentor validation: which modelling level supports price elasticity and forecasting?

Compares product x store x week, product group x store x week and store x week Poisson models, each
  - with SS17, without SS17, and with SS17 kept but flagged (its own level and clearance effect).
Read-only on the data; TEST is never loaded. Every input is known before the week starts.
The simulator's elasticity settings are used only to score the estimates, never to fit them.
Run from the project root:  python -B stage14/level_validation.py
"""
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

import elasticity_models as em

KEYS = ["style_id", "store_id", "week_id"]
GROUPS = em.GROUPS
VERSIONS = ["with SS17", "without SS17", "SS17 kept and flagged"]


def load():
    df, _ = em.load()
    reg = pd.concat([pq.read_table(em.ROOT / f"data/final_dataset/synthetic/fact_price_history/{s}.parquet", columns=KEYS + ["regular_price"]).to_pandas()
                     for s in ["SS17", "AW17", "SS18", "AW18", "SS19"]])
    reg = df[KEYS].merge(reg, on=KEYS, how="left", validate="1:1")["regular_price"].astype(float).to_numpy()
    assert np.isfinite(reg).all()
    # Competitor price relative to our own regular price, so it is on the same scale as our price.
    df["comp_ratio"] = np.log(df["lag1_comp_price_mean_inr"].astype(float) / reg).fillna(0)
    df["promo"] = ((df["week_of_season"] < 18) & (df["log_relative_price"] < -0.01)).astype(float)
    return df


def aggregate(df, keys):
    """One row per cell and week. Sales are summed; planned prices and pre-week facts are summarised."""
    t = df.assign(zero_stock=df["opening_stock_units"].eq(0).astype(float), launch=df["lag1_units_sold"].isna().astype(float),
                  lag_units=df["lag1_units_sold"].fillna(0), lag_disc=df["lag1_discount_fraction"].fillna(0),
                  age=df["lifecycle_week_index"].astype(float))
    g = t.groupby(keys + ["week_id"], observed=True).agg(
        y=("units_sold", "sum"), n=("units_sold", "size"), lp=("log_relative_price", "mean"), promo=("promo", "mean"),
        stock=("opening_stock_units", "sum"), zero_stock=("zero_stock", "mean"), lag_units=("lag_units", "sum"),
        lag_disc=("lag_disc", "mean"), launch=("launch", "mean"), age=("age", "mean"), comp=("comp_ratio", "mean"),
        week=("week_of_season", "first"), season_id=("season_id", "first"), season_name=("season_name", "first"),
        split=("split", "first"), channel=("channel_type", "first"), region=("region", "first")).reset_index()
    assert g["y"].sum() == df["units_sold"].sum()
    return g


def design(g, by_group):
    """Matrix for an aggregated level. Price slopes per product group only when the cell belongs to one group."""
    blocks = {}
    def add(name, *cols):
        blocks[name] = [np.asarray(c, float) for c in cols]
    spline = em.natural_spline(g["week"].to_numpy(), em.WEEK_KNOTS)
    autumn = (g["season_name"] == sorted(g["season_name"].unique())[-1]).to_numpy()
    age = em.natural_spline(g["age"].to_numpy(), [0, 4, 9, 15, 22])
    add("const", np.ones(len(g)))
    if by_group:
        grp = g["product_group_name"].to_numpy()
        add("price", *[g["lp"].to_numpy() * (grp == x) for x in GROUPS])
        add("group", *[(grp == x) for x in GROUPS[1:]])
    else:
        add("price", g["lp"])
    add("channel", *[g["channel"] == c for c in sorted(g["channel"].unique())[1:]])
    add("region", *[g["region"] == c for c in sorted(g["region"].unique())[1:]])
    add("season", autumn)
    add("size", np.log(g["n"]))
    add("age", *age.T)
    add("week", *spline.T, *(spline * autumn[:, None]).T)
    add("stock", np.log1p(g["stock"]), g["zero_stock"])
    add("lags", np.log1p(g["lag_units"]), g["lag_disc"], g["launch"], g["comp"])
    first = g["season_id"].eq("SS17").to_numpy()
    add("ss17", first, first & (g["week"].to_numpy() >= 18))
    X, pos, names = [], {}, 0
    for name, cols in blocks.items():
        pos[name] = np.arange(names, names + len(cols))
        names += len(cols)
        X += cols
    return np.column_stack(X).astype(np.float32), pos


def pick(pos, names):
    return np.concatenate([pos[n] for n in names])


def usable(X, rows, cols):
    """Drop columns that do not vary in the training rows (e.g. the SS17 flag when SS17 is left out)."""
    return cols[np.r_[True, X[np.ix_(rows, cols[1:])].std(axis=0) > 0]]


def metrics(y, p, naive_mae):
    e = y - p
    pc = np.clip(p, 1e-9, None)
    dev = 2 * np.mean(np.where(y > 0, y * np.log(np.where(y > 0, y, 1) / pc), 0) - (y - pc))
    return {"rows": len(y), "mean_units": y.mean(), "wape_pct": 100 * np.abs(e).sum() / y.sum(), "mae": np.abs(e).mean(),
            "rmse": np.sqrt((e ** 2).mean()), "bias_pct": 100 * (p.sum() / y.sum() - 1), "r2": 1 - (e ** 2).sum() / ((y - y.mean()) ** 2).sum(),
            "poisson_deviance": dev, "mae_vs_last_week": np.abs(e).mean() / naive_mae}


def score(out, frame, preds, level, keys, meta):
    """Sum row-level predictions to the level asked for, then score every metric."""
    t = frame[keys + ["week_id"]].assign(y=frame["y"].to_numpy(float), naive=frame["naive"].to_numpy(float), **preds)
    t = t.groupby(keys + ["week_id"], observed=True)[["y", "naive", *preds]].sum()
    naive_mae = np.abs(t["y"] - t["naive"]).mean()
    for name in preds:
        out.append({**meta, "scored_at": level, "model": name, **metrics(t["y"].to_numpy(), t[name].to_numpy(), naive_mae)})


def main():
    df = load()
    X, blocks = em.build_blocks(df)
    ss17 = df["season_id"].eq("SS17").to_numpy()
    wk = df["week_of_season"].to_numpy()
    k = X.shape[1]
    X = np.hstack([X, np.column_stack([ss17, ss17 & (wk >= 18)]).astype(np.float32)])
    flag = np.arange(k, k + 2)
    y = df["units_sold"].to_numpy(float)
    group_store = aggregate(df, ["product_group_name", "store_id"])
    store = aggregate(df, ["store_id"])
    levels = {"product group x store": (group_store, *design(group_store, True)), "store": (store, *design(store, False))}
    full = ["const", "price", "group", "channel", "region", "season", "size", "age", "week", "stock", "lags"]

    df["y"], df["naive"] = df["units_sold"], df["lag1_units_sold"].fillna(0)
    start = df.loc[df["split"] == "VALIDATION", "week_id"].min()
    week = df["week_id"].to_numpy()
    out = []
    for period, first in (("May-Jul 2019", start), ("Oct 2018-Jul 2019", start - 27)):
        for version in VERSIONS:
            keep = ~ss17 if version == "without SS17" else np.ones(len(df), bool)
            meta = {"period": period, "training": version}
            tr, ev = np.flatnonzero((week < first) & keep), np.flatnonzero(week >= first)
            cols = em.cols_of(blocks, em.ROLLING)
            if version == "SS17 kept and flagged":
                cols = np.r_[cols, flag]
            cols = usable(X, tr, cols)
            row_pred = np.exp(em.predict_linear(X, ev, cols, em.fit_poisson(X, y, tr, cols)))
            avg = em.s13.predict_hierarchical_group_mean(df.iloc[ev], em.s13.fit_group_means(df.iloc[tr]))[0]
            frame = df.iloc[ev]
            bottom = {"product-store model, summed up": row_pred, "baseline: similar-product average": np.asarray(avg, float)}
            for level, keys in (("product x store", ["style_id", "store_id"]), ("product group x store", ["product_group_name", "store_id"]),
                                ("store", ["store_id"]), ("product (all stores)", ["style_id"]),
                                ("category x store", ["category_name", "store_id"])):
                score(out, frame, bottom, level, keys, meta)
            for level, (g, Xg, pos) in levels.items():
                gweek = g["week_id"].to_numpy()
                gkeep = ~g["season_id"].eq("SS17").to_numpy() if version == "without SS17" else np.ones(len(g), bool)
                gtr, gev = np.flatnonzero((gweek < first) & gkeep), np.flatnonzero(gweek >= first)
                names = [n for n in full if n in pos] + (["ss17"] if version == "SS17 kept and flagged" else [])
                gcols = usable(Xg, gtr, pick(pos, names))
                p = np.exp(em.predict_linear(Xg, gev, gcols, em.fit_poisson(Xg, g["y"].to_numpy(float), gtr, gcols)))
                keys = ["product_group_name", "store_id"] if level.startswith("product group") else ["store_id"]
                part = g.iloc[gev].copy()
                part["naive"] = part["lag_units"]
                direct = {f"direct {level} model": p}
                score(out, part, direct, level, keys, meta)
                if level.startswith("product group"):
                    score(out, part, direct, "store", ["store_id"], meta)
            print("forecast", period, version, flush=True)
    res = pd.DataFrame(out)
    res.to_csv(em.OUT_DIR / "level_validation_forecast.csv", index=False)

    # ---------------------------------------------------------- price elasticity by level
    train = (df["split"] == "TRAIN").to_numpy()
    el = []
    for version in VERSIONS:
        keep = ~ss17 if version == "without SS17" else np.ones(len(df), bool)
        base = ["const", "price", "category", "channel", "season", "age", "week", "stock"]
        rows = np.flatnonzero(train & keep)
        cols = em.cols_of(blocks, base)
        if version == "SS17 kept and flagged":
            cols = np.r_[cols, flag]
        cols = usable(X, rows, cols)
        beta = em.fit_poisson(X, y, rows, cols, 1e-3)
        el += [{"level": "product x store", "training": version, "method": "calendar controls", "product_group": g, "elasticity": beta[1 + i]}
               for i, g in enumerate(GROUPS)]
        g, Xg, pos = levels["product group x store"]
        gkeep = ~g["season_id"].eq("SS17").to_numpy() if version == "without SS17" else np.ones(len(g), bool)
        gtrain = (g["split"] == "TRAIN").to_numpy() & gkeep
        names = ["const", "price", "group", "channel", "region", "season", "size", "age", "week", "stock"]
        names += ["ss17"] if version == "SS17 kept and flagged" else []
        gcols = usable(Xg, np.flatnonzero(gtrain), pick(pos, names))
        beta = em.fit_poisson(Xg, g["y"].to_numpy(float), np.flatnonzero(gtrain), gcols, 1e-3)
        el += [{"level": "product group x store", "training": version, "method": "calendar controls", "product_group": x, "elasticity": beta[1 + i]}
               for i, x in enumerate(GROUPS)]
        # Same controls plus competitor price, then also a separate effect for promotion weeks.
        for method, extra in (("plus competitor price", ["comp"]), ("plus competitor price and promotion flag", ["comp", "promo"])):
            for level, frame, Xm, cols0, mask, target in (
                    ("product x store", df, X, em.cols_of(blocks, base), train & keep, "units_sold"),
                    ("product group x store", g, Xg, pick(pos, names), gtrain, "y")):
                add = frame[["comp_ratio" if level == "product x store" and c == "comp" else c for c in extra]].to_numpy(np.float32)
                X2 = np.hstack([Xm, add])
                c0 = cols0 if version != "SS17 kept and flagged" or level != "product x store" else np.r_[cols0, flag]
                c = usable(X2, np.flatnonzero(mask), np.r_[c0, np.arange(Xm.shape[1], X2.shape[1])])
                beta = em.fit_poisson(X2, frame[target].to_numpy(float), np.flatnonzero(mask), c, 1e-3)
                el += [{"level": level, "training": version, "method": method, "product_group": x, "elasticity": beta[1 + i]}
                       for i, x in enumerate(GROUPS)]
        # Stronger control: one effect per season-week, using the weeks before markdowns that had promotions.
        for level, frame, Xm, cols0, mask, week_col in (
                ("product x store", df, X, em.cols_of(blocks, ["const", "price", "category", "channel", "age", "stock"]), train & keep, "week_of_season"),
                ("product group x store", g, Xg, pick(pos, ["const", "price", "group", "channel", "region", "size", "age", "stock"]), gtrain, "week")):
            sw = frame["season_id"].astype(str) + "_" + frame[week_col].astype(str)
            w = frame[week_col].to_numpy()
            promo_weeks = np.unique(sw[mask & (w < 18) & (frame["promo"].to_numpy() > 0)])
            m = np.flatnonzero(mask & (w < 18) & sw.isin(promo_weeks).to_numpy())
            fe = pd.get_dummies(sw.where(sw.isin(promo_weeks), promo_weeks[0]), drop_first=True, dtype=np.float32).to_numpy()
            X2 = np.hstack([Xm, fe])
            c = usable(X2, m, np.r_[cols0, np.arange(Xm.shape[1], X2.shape[1])])
            beta = em.fit_poisson(X2, frame["units_sold" if level == "product x store" else "y"].to_numpy(float), m, c, 1e-3)
            el += [{"level": level, "training": version, "method": "promotion weeks, week effects", "product_group": x, "elasticity": beta[1 + i]}
                   for i, x in enumerate(GROUPS)]
        print("elasticity", version, flush=True)
    el = pd.DataFrame(el)
    el["simulator_setting"] = el["product_group"].map(em.SIMULATOR)
    el.to_csv(em.OUT_DIR / "level_validation_elasticity.csv", index=False)

    show = res[res["period"] == "May-Jul 2019"]
    print(show[["training", "scored_at", "model", "rows", "mean_units", "wape_pct", "mae", "rmse", "bias_pct", "r2", "mae_vs_last_week"]].round(2).to_string(index=False))
    print(res[res["period"] != "May-Jul 2019"].pivot_table(index=["scored_at", "model"], columns="training", values="wape_pct", sort=False).round(1).to_string())
    print(el.pivot_table(index=["level", "method", "product_group"], columns="training", values="elasticity", sort=False).round(2).to_string())
    el["gap"] = (el["elasticity"] - el["simulator_setting"]).abs()
    print(el.groupby(["level", "method", "training"])["gap"].mean().round(3).to_string())


if __name__ == "__main__":
    main()
