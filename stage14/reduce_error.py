"""Stage 14 - how low can the product-store error fairly go with more past information?

Experiment only: main results are not overwritten and TEST is never loaded. Every input is known before the week
starts (deliveries count as known because the simulator orders them earlier). Trained without SS17.
LightGBM settings are chosen on the last 8 training weeks, not on the scored weeks.
Run from the project root:  python -B stage14/reduce_error.py
"""
import numpy as np
import pandas as pd

import audit_synthetic_data as au
import elasticity_models as em
import reach_target as rt


def main():
    d = au.development({})
    for key, name in ((["style_id", "week_id"], "product_last_week"), (["store_id", "week_id"], "store_last_week")):
        t = d.groupby(key)["y"].mean().rename(name).reset_index()
        t["week_id"] += 1
        d = d.merge(t, on=key, how="left")
    d["supply"] = d["opening_stock_units"] + d["units_received"]

    # Poisson: the existing inputs plus deliveries, then plus longer history.
    df, _ = em.load()
    keys = ["style_id", "store_id", "week_id"]
    e = df[keys].merge(d[keys + ["units_received", "supply", "lag2", "lag3", "mean_so_far", "product_last_week", "store_last_week"]],
                       on=keys, how="left", validate="1:1")
    X, blocks = em.build_blocks(df)
    deliveries = [np.log1p(e["units_received"]), e["units_received"].eq(0), np.log1p(e["supply"]), e["supply"].eq(0)]
    history = []
    for c in ["lag2", "lag3", "mean_so_far", "product_last_week", "store_last_week"]:
        history += [np.log1p(e[c].fillna(0)), e[c].isna()]
    extra = np.column_stack(deliveries + history).astype(np.float32)
    old = em.cols_of(blocks, em.ROLLING)
    k = X.shape[1]
    sets = {"Poisson, current": old, "Poisson + deliveries": np.r_[old, np.arange(k, k + 4)],
            "Poisson + deliveries + history": np.r_[old, np.arange(k, k + extra.shape[1])]}
    X = np.hstack([X, extra])

    y = df["units_sold"].to_numpy(float)
    week, season = df["week_id"].to_numpy(), df["season_id"].to_numpy()
    start = week[(df["split"] == "VALIDATION").to_numpy()].min()
    features = rt.BASE + rt.EXTRA
    train = d[(d["week_id"] < start) & (d["season_id"] != "SS17")]
    early, late = train[train["week_id"] < start - 8], train[train["week_id"] >= start - 8]
    grid = [(leaves, trees) for leaves in (31, 127) for trees in (300, 900)]
    best = min(grid, key=lambda s: au.wape(late["y"].to_numpy(), au.boost(early, late, features, leaves=s[0], trees=s[1])))
    print("LightGBM settings (leaves, trees):", best, flush=True)

    rows = []
    for period, first in (("May-Jul 2019", start), ("Oct 2018-Jul 2019", start - 27)):
        tr = np.flatnonzero((week < first) & (season != "SS17"))
        ev = np.flatnonzero(week >= first)
        preds = {name: (df.iloc[ev], np.exp(em.predict_linear(X, ev, cols, em.fit_poisson(X, y, tr, cols)))) for name, cols in sets.items()}
        a, b = d[(d["week_id"] < first) & (d["season_id"] != "SS17")], d[d["week_id"] >= first]
        preds["LightGBM + deliveries + history"] = (b, au.boost(a, b, features, leaves=best[0], trees=best[1]))
        for name, (frame, p) in preds.items():
            t = frame[["store_id", "week_id"]].assign(y=frame["y" if "y" in frame else "units_sold"].to_numpy(float), p=p)
            s = t.groupby(["store_id", "week_id"])[["y", "p"]].sum()
            rows.append({"period": period, "model": name, "product_store_wape": au.wape(t["y"].to_numpy(), p),
                         "store_total_wape": au.wape(s["y"].to_numpy(), s["p"].to_numpy()), "bias_pct": 100 * (p.sum() / t["y"].sum() - 1)})
    out = pd.DataFrame(rows)
    out.to_csv(em.OUT_DIR / "reduce_error.csv", index=False)
    print(out.round(2).to_string(index=False))


if __name__ == "__main__":
    main()
