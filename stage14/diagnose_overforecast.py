"""Stage 14 diagnosis - why clearance weeks are over-forecast. No new model.

Same Poisson models as elasticity_models.py; only the training rows change.
TEST is never loaded. Simulator demand tables are read for diagnosis only, never as features.
Run from the project root:  python -B stage14/diagnose_overforecast.py
"""
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

import elasticity_models as em

SUPPORT = em.ROOT / "data" / "final_dataset" / "supporting" / "outcomes"
SEASONS = ["SS17", "AW17", "SS18", "AW18", "SS19"]  # AW19 is TEST: never opened
KEYS = ["style_id", "store_id", "week_id"]


def block(w):
    return np.select([w <= 9, w <= 17, w <= 22], ["01-09", "10-17", "18-22"], "23-26")


def bias(y, p):
    return 100 * (p.sum() - y.sum()) / y.sum()


def main():
    df, _ = em.load()
    y = df["units_sold"].to_numpy(float)
    wk, season = df["week_of_season"].to_numpy(), df["season_id"].to_numpy()
    blk, train = block(wk), (df["split"] == "TRAIN").to_numpy()
    stock0 = df["opening_stock_units"].eq(0).to_numpy()
    val = ~train

    # 1. Demand before the stock limit, against what was sold, per season and block.
    out = pd.concat([pq.read_table(SUPPORT / f"{s}.parquet", columns=KEYS + ["demand_units", "unfilled_units"]).to_pandas()
                     for s in SEASONS])
    d = df[KEYS + ["season_id", "units_sold", "opening_stock_units"]].assign(block=blk).merge(out, on=KEYS, how="left", validate="1:1")
    assert d["demand_units"].notna().all()
    d["zero_open"] = d["opening_stock_units"].eq(0)
    g = d.groupby(["season_id", "block"]).agg(rows=("units_sold", "size"), sold=("units_sold", "mean"),
        demand=("demand_units", "mean"), opening_stock=("opening_stock_units", "mean"), zero_opening_pct=("zero_open", "mean"),
        unfilled=("unfilled_units", "sum"), total=("demand_units", "sum")).reset_index()
    g["zero_opening_pct"] *= 100
    g["demand_unfilled_pct"] = 100 * g.pop("unfilled") / g.pop("total")
    g.to_csv(em.OUT_DIR / "overforecast_season_profile.csv", index=False)
    print(g.round(2).to_string(), flush=True)

    # 2. Product-mix test: give validation rows the average sales of an earlier season's same cells.
    mix, cell = [], ["category_name", "channel_type", "week_of_season"]
    for s in ["SS17", "SS18", "AW17", "AW18"]:
        ref = df[season == s].groupby(cell)["units_sold"].mean().rename("p").reset_index()
        p = df[val].merge(ref, on=cell, how="left")
        ok = p["p"].notna()
        mix.append({"reference_season": s, "coverage_pct": 100 * ok.mean(), "bias_pct": bias(p.loc[ok, "units_sold"], p.loc[ok, "p"])})
    pd.DataFrame(mix).to_csv(em.OUT_DIR / "overforecast_mix_test.csv", index=False)
    print(pd.DataFrame(mix).round(1).to_string(), flush=True)

    # 3. Refit with rows removed. SS18 clearance is a placebo: does the same thing happen there?
    X, blocks = em.build_blocks(df)
    before_ss18 = np.isin(season, ["SS17", "AW17"]) | ((season == "SS18") & (wk < 18))
    ss18_clear = (season == "SS18") & (wk >= 18)
    runs = [("SS19 validation", "all training rows", train, val)]
    runs += [("SS19 validation", f"without {s}", train & (season != s), val) for s in ["SS17", "AW17", "SS18", "AW18"]]
    runs += [("SS18 clearance", "all earlier rows", before_ss18, ss18_clear),
             ("SS18 clearance", "without SS17", before_ss18 & (season != "SS17"), ss18_clear)]
    res, resid = [], []
    for label, use in [("static", em.STATIC), ("rolling", em.ROLLING)]:
        cols = em.cols_of(blocks, use)
        for target, name, tr, ev in runs:
            tr, ev = np.flatnonzero(tr), np.flatnonzero(ev)
            beta = em.fit_poisson(X, y, tr, cols)
            p = np.exp(em.predict_linear(X, ev, cols, beta))
            m = em.s13.compute_metrics(y[ev], p)
            res.append({"evaluated_on": target, "training_rows": name, "feature_set": label, "wape_pct": m["wape_pct"],
                        "bias_pct": m["pct_bias"], "bias_30_off": bias(y[ev][wk[ev] <= 22], p[wk[ev] <= 22]),
                        "bias_50_off": bias(y[ev][wk[ev] >= 23], p[wk[ev] >= 23]),
                        "bias_in_stock": bias(y[ev][~stock0[ev]], p[~stock0[ev]]),
                        "excess_units": m["signed_unit_error"], "excess_units_zero_opening": (p - y[ev])[stock0[ev]].sum(),
                        "deviance": em.poisson_deviance(y[ev], p)})
            if name == "all training rows":
                full = np.exp(em.predict_linear(X, np.arange(len(y)), cols, beta))
                t = pd.DataFrame({"season": season, "block": blk, "y": y, "p": full}).groupby(["season", "block"]).sum()
                resid.append((100 * (t.p / t.y - 1)).rename(label))
            print(res[-1], flush=True)
    pd.DataFrame(res).to_csv(em.OUT_DIR / "overforecast_refits.csv", index=False)
    r = pd.concat(resid, axis=1).reset_index()
    r.to_csv(em.OUT_DIR / "overforecast_bias_by_season.csv", index=False)
    print(r.round(1).to_string())
    print(pd.DataFrame(res).round(2).to_string())


if __name__ == "__main__":
    main()
