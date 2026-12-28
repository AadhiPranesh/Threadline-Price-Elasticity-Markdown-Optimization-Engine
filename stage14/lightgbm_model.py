"""Stage 14 - LightGBM with a price constraint, compared with Poisson on the same splits.

Poisson objective; predictions may never rise when price rises (monotone constraint).
Same rows, inputs and training versions as elasticity_models.py. TEST is never loaded.
Tree size and number of trees are chosen only on weeks before the earliest evaluation window.
Run from the project root:  python -B stage14/lightgbm_model.py
"""
import lightgbm as lgb
import numpy as np
import pandas as pd

import elasticity_models as em

CATS = ["product_group_name", "category_name", "channel_type", "color", "fabric", "region", "season_name"]
STATIC = CATS + ["lifecycle_week_index", "week_of_season", "log_relative_price"]
ROLLING = STATIC + ["opening_stock_units", "lag1_units_sold", "lag1_discount_fraction", "lag1_days_out_of_stock",
                    "lag1_comp_price_mean_inr"]
FEATURES = {"static": STATIC, "rolling": ROLLING}
LEAVES, MAX_TREES = [15, 63], 600


def params(leaves, features):
    return {"objective": "poisson", "metric": "poisson", "learning_rate": 0.05, "num_leaves": leaves, "min_data_in_leaf": 500,
            "lambda_l2": 1.0, "cat_smooth": 50, "seed": em.SEED, "deterministic": True, "force_row_wise": True, "verbosity": -1,
            "num_threads": 8, "monotone_constraints": [-1 if f == "log_relative_price" else 0 for f in features],
            "monotone_constraints_method": "basic"}  # "advanced" broke the constraint on 0.01% of rows


def fit(F, y, rows, features, leaves, trees, hold=None):
    data = lgb.Dataset(F.iloc[rows][features], y[rows], categorical_feature=CATS, free_raw_data=True)
    extra = {}
    if hold is not None:
        extra = dict(valid_sets=[lgb.Dataset(F.iloc[hold][features], y[hold], reference=data)],
                     callbacks=[lgb.early_stopping(40, verbose=False)])
    return lgb.train(params(leaves, features), data, trees, **extra)


def main():
    df, _ = em.load()
    y = df["units_sold"].to_numpy(float)
    dates, season = df["week_start_date"].to_numpy(), df["season_id"].to_numpy()
    F = df[ROLLING].copy()
    for c in CATS:
        F[c] = F[c].astype("category")
    for c in set(ROLLING) - set(CATS):
        F[c] = F[c].astype("float32")  # missing launch lags stay missing
    splits, common_start, common_end = em.s13.build_splits(df, "2019-05-06")
    earliest = min(np.datetime64(s["eval_start"]) for s in splits)

    tuned, tuning = {}, []
    for version, dropped in em.TRAINING_VERSIONS.items():
        pool = np.flatnonzero((dates < earliest) & ~np.isin(season, dropped))
        cut = np.sort(np.unique(dates[pool]))[-9]
        inner, hold = pool[dates[pool] < cut], pool[dates[pool] >= cut]
        for label, features in FEATURES.items():
            best = None
            for leaves in LEAVES:
                m = fit(F, y, inner, features, leaves, MAX_TREES, hold)
                loss = em.poisson_deviance(y[hold], m.predict(F.iloc[hold][features]))
                tuning.append({"training_version": version, "feature_set": label, "leaves": leaves, "trees": m.best_iteration,
                               "holdout_deviance": loss, "last_tuning_week": str(pd.Timestamp(dates[hold].max()).date())})
                if best is None or loss < best[0]:
                    best = (loss, leaves, m.best_iteration)
            tuned[version, label] = best[1:]
            print("tuned", version, label, best, flush=True)

    overall, segments, response = [], [], []
    for s in splits:
        window = np.flatnonzero(dates <= np.datetime64(s["train_end"]))
        ev = np.flatnonzero(dates >= np.datetime64(s["eval_start"]))
        assert dates[window].max() < dates[ev].min() and dates[ev].max() < np.datetime64("2019-07-08")
        styles, ev_df = set(df["style_id"].to_numpy()[window]), df.iloc[ev]
        windows = {"full_eval": np.ones(len(ev), bool),
                   "common_window": (dates[ev] >= np.datetime64(common_start)) & (dates[ev] <= np.datetime64(common_end))}
        for version, dropped in em.TRAINING_VERSIONS.items():
            tr, preds = window[~np.isin(season[window], dropped)], {}
            for label, features in FEATURES.items():
                m = fit(F, y, tr, features, *tuned[version, label])
                preds[f"lightgbm_{label}"] = m.predict(F.iloc[ev][features])
                if s["split_name"] == "official_train_val":
                    response += price_response(m, F, df, tr, features, version, label)
            for w, mask in windows.items():
                pm = {k: v[mask] for k, v in preds.items()}
                overall += [{"training_version": version, "split_name": s["split_name"], "window_type": w, "model": k,
                             **em.s13.compute_metrics(y[ev][mask], v), "poisson_deviance": em.poisson_deviance(y[ev][mask], v)}
                            for k, v in pm.items()]
                segments += [{"training_version": version, **r} for r in
                             em.s13.evaluate_segments(ev_df[mask], y[ev][mask], pm, styles, s["split_name"], w)]
            print("scored", s["split_name"], version, flush=True)
    for name, r in [("metrics_overall", overall), ("metrics_segments", segments), ("tuning", tuning), ("price_response", response)]:
        pd.DataFrame(r).to_csv(em.OUT_DIR / f"lightgbm_{name}.csv", index=False)


def price_response(m, F, df, tr, features, version, label):
    """Elasticity implied by changing ONLY price on the same training rows."""
    rng, out = np.random.default_rng(em.SEED), []
    wk = df["week_of_season"].to_numpy()[tr]
    for name, a, b in [("weeks 10-17", 10, 17), ("weeks 18-22", 18, 22), ("weeks 23-26", 23, 26)]:
        rows = tr[(wk >= a) & (wk <= b)]
        rows = rng.choice(rows, min(60_000, len(rows)), replace=False)
        Z, grp = F.iloc[rows][features].copy(), df["product_group_name"].to_numpy()[rows]
        pred = {}
        for d in [0, .2, .3, .4, .5]:
            Z["log_relative_price"] = np.float32(np.log(1 - d))
            pred[d] = m.predict(Z)
        for lo, hi in zip([0, .2, .3, .4], [.2, .3, .4, .5]):
            assert (pred[hi] >= pred[lo] - 1e-9).all()  # constraint: a deeper discount never lowers demand
        for g in ["All"] + em.GROUPS:
            k = np.ones(len(rows), bool) if g == "All" else grp == g
            for lo, hi in [(0, .3), (.3, .5), (0, .5), (0, .2), (.3, .4)]:
                out.append({"training_version": version, "feature_set": label, "weeks": name, "product_group": g,
                            "from_discount": lo, "to_discount": hi, "rows": int(k.sum()),
                            "implied_elasticity": np.log(pred[hi][k].sum() / pred[lo][k].sum()) / np.log((1 - hi) / (1 - lo))})
    return out


if __name__ == "__main__":
    main()
