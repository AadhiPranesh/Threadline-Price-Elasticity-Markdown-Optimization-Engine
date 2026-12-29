"""Stage 14 - are the price sensitivity estimates still right on LATER periods?

For each later season (SS18, AW18, SS19):
  1. learn elasticity only from weeks before that season starts;
  2. estimate it again from that season alone, and compare;
  3. predict the season's weeks with the old elasticity, against two baselines
     (same model with no price term, and the similar-product average).
"Levelled" forecasts are scaled per product group to the season's own weeks 1-17, then scored on
weeks 18-26. That is what is known on the day the first markdown is decided.
Read-only on the data; TEST is never loaded. Simulator settings are used only for scoring.
Run from the project root:  python -B stage14/price_later_test.py
"""
import numpy as np
import pandas as pd

import elasticity_models as em

SEASONS = ["SS18", "AW18", "SS19"]
CONTROLS = ["const", "price", "category", "channel", "season", "age", "week", "stock"]
WITH, WITHOUT, AVERAGE = "model with price effect", "same model, no price effect", "baseline: similar-product average"


def main():
    df, _ = em.load()
    X, blocks = em.build_blocks(df)
    season = df["season_id"].astype(str).to_numpy()
    wk = df["week_of_season"].to_numpy()
    k = X.shape[1]
    ss17 = season == "SS17"
    X = np.hstack([X, np.column_stack([ss17, ss17 & (wk >= 18)]).astype(np.float32)])
    y = df["units_sold"].to_numpy(float)
    grp = df["product_group_name"].to_numpy()
    dates = df["week_start_date"].to_numpy()
    with_price = np.r_[em.cols_of(blocks, CONTROLS), k, k + 1]
    no_price = with_price[~np.isin(with_price, blocks["price"])]

    def fit(rows, cols):
        cols = cols[np.r_[True, X[np.ix_(rows, cols[1:])].std(axis=0) > 0]]
        return cols, em.fit_poisson(X, y, rows, cols, 1e-3)

    estimates, scores = [], []
    for s in SEASONS:
        later = np.flatnonzero(season == s)
        history = np.flatnonzero(dates < dates[later].min())
        assert len(history) and s not in set(season[history])

        fits = {WITH: fit(history, with_price), WITHOUT: fit(history, no_price)}
        old = fits[WITH][1][1:6]
        new = fit(later, with_price)[1][1:6]
        for i, g in enumerate(em.GROUPS):
            estimates.append({"later_season": s, "learned_from": "+".join(dict.fromkeys(season[history])), "product_group": g,
                              "elasticity_earlier": old[i], "elasticity_later_season": new[i], "simulator_setting": em.SIMULATOR[g]})

        preds = {name: np.exp(em.predict_linear(X, later, cols, beta)) for name, (cols, beta) in fits.items()}
        means = em.s13.fit_group_means(df.iloc[history])
        preds[AVERAGE] = np.asarray(em.s13.predict_hierarchical_group_mean(df.iloc[later], means)[0], float)

        t = pd.DataFrame({"g": grp[later], "w": wk[later], "y": y[later]})
        before, after = t["w"] < 18, t["w"] >= 18
        for name, p in preds.items():
            scale = t[before].groupby("g")["y"].sum() / pd.Series(p[before], index=t.index[before]).groupby(t.loc[before, "g"]).sum()
            levelled = p * t["g"].map(scale).to_numpy()
            for forecast, v, mask in (("as learned, all weeks", p, np.ones(len(t), bool)),
                                      ("as learned, weeks 18-26", p, after.to_numpy()),
                                      ("levelled on weeks 1-17, weeks 18-26", levelled, after.to_numpy())):
                q = t[mask].assign(p=v[mask])
                total = q.groupby(["g", "w"])[["y", "p"]].sum()
                for level, f in (("product x store", q), ("product group total", total)):
                    scores.append({"later_season": s, "forecast": forecast, "level": level, "model": name,
                                   "wape_pct": 100 * np.abs(f["y"] - f["p"]).sum() / f["y"].sum(),
                                   "bias_pct": 100 * (f["p"].sum() / f["y"].sum() - 1)})
        print("done", s, "history rows", len(history), "later rows", len(later), flush=True)

    estimates, scores = pd.DataFrame(estimates), pd.DataFrame(scores)
    estimates.to_csv(em.OUT_DIR / "price_later_elasticity.csv", index=False)
    scores.to_csv(em.OUT_DIR / "price_later_forecast.csv", index=False)
    print(estimates.round(2).to_string(index=False))
    print(scores.pivot_table(index=["forecast", "level", "model"], columns="later_season", values=["wape_pct", "bias_pct"], sort=False).round(1).to_string())
    for c in ["elasticity_earlier", "elasticity_later_season"]:
        print(c, "mean gap from simulator:", estimates.assign(gap=(estimates[c] - estimates["simulator_setting"]).abs()).groupby("later_season", sort=False)["gap"].mean().round(3).to_dict())
    print("mean gap earlier vs later:", estimates.assign(gap=(estimates["elasticity_earlier"] - estimates["elasticity_later_season"]).abs()).groupby("later_season", sort=False)["gap"].mean().round(3).to_dict())


if __name__ == "__main__":
    main()
