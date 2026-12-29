"""Stage 14 - the Poisson forecast with this week's deliveries as an extra input.

Experiment only: the main results are not overwritten and TEST is never loaded.
Assumes this week's delivery quantity is known before the week starts (the simulator orders it earlier).
Run from the project root:  python -B stage14/poisson_deliveries.py
"""
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

import elasticity_models as em

KEYS = ["style_id", "store_id", "week_id"]


def main():
    df, _ = em.load()
    inv = pd.concat([pq.read_table(em.ROOT / f"data/final_dataset/synthetic/fact_inventory/{s}.parquet", columns=KEYS + ["units_received"]).to_pandas()
                     for s in ["SS17", "AW17", "SS18", "AW18", "SS19"]])
    received = df[KEYS].merge(inv, on=KEYS, how="left", validate="1:1")["units_received"]
    assert received.notna().all()
    received = received.to_numpy(float)
    supply = df["opening_stock_units"].to_numpy(float) + received

    X, blocks = em.build_blocks(df)
    extra = np.column_stack([np.log1p(received), received == 0, np.log1p(supply), supply == 0]).astype(np.float32)
    old = em.cols_of(blocks, em.ROLLING)
    new = np.r_[old, np.arange(X.shape[1], X.shape[1] + extra.shape[1])]
    X = np.hstack([X, extra])

    y = df["units_sold"].to_numpy(float)
    week, season = df["week_id"].to_numpy(), df["season_id"].to_numpy()
    start = week[(df["split"] == "VALIDATION").to_numpy()].min()
    rows = []
    for period, first in (("May-Jul 2019", start), ("Oct 2018-Jul 2019", start - 27)):
        ev = np.flatnonzero(week >= first)
        for version, dropped in em.TRAINING_VERSIONS.items():
            tr = np.flatnonzero((week < first) & ~np.isin(season, dropped))
            for name, cols in (("current", old), ("with deliveries", new)):
                p = np.exp(em.predict_linear(X, ev, cols, em.fit_poisson(X, y, tr, cols)))
                d = df.iloc[ev][["store_id", "week_id"]].assign(y=y[ev], p=p)
                for level, t in (("one product, one store", d), ("store total", d.groupby(["store_id", "week_id"])[["y", "p"]].sum())):
                    rows.append({"period": period, "training": version, "inputs": name, "level": level,
                                 "wape_pct": 100 * (t["y"] - t["p"]).abs().sum() / t["y"].sum(),
                                 "bias_pct": 100 * (t["p"].sum() / t["y"].sum() - 1)})
    out = pd.DataFrame(rows)
    out.to_csv(em.OUT_DIR / "poisson_deliveries.csv", index=False)
    print(out.round(2).to_string(index=False))


if __name__ == "__main__":
    main()
