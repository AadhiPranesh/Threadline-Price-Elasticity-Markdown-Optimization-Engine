"""Stage 14 - Poisson and log-log demand models with price elasticity (TL-V7.2-FINAL-01).

Fits on TRAIN (and chronological development windows) and scores on later weeks.
The official TEST split is never loaded. Splits, segments, metrics and baselines are
imported from Stage 13 so every score is directly comparable.

Forecast models and baselines are fitted twice: on all seasons, and without SS17 (the
recommended version; see Overforecast_Diagnosis.md). Elasticities use all TRAIN seasons.

Run from the project root:  python -B stage14/elasticity_models.py [forecasting|elasticity]
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from stage13 import baseline_models as s13  # noqa: E402

OUT_DIR = ROOT / "reports" / "elasticity_modeling"
GROUPS = ["Topwear", "Bottomwear", "Dresses", "Outerwear", "One-piece wear"]
EXTRA_COLS = ["style_id", "store_id", "week_id", "color", "fabric", "region", "season_name",
              "lag1_discount_fraction", "lag1_days_out_of_stock", "lag1_comp_price_mean_inr"]
WEEK_KNOTS = [1, 7, 13, 20, 26]
CHUNK = 100_000
SEED = 42
BOOTSTRAPS = 500
# SS17, the first simulated season, has atypical stock and clearance sales.
TRAINING_VERSIONS = {"all_seasons": [], "without_ss17": ["SS17"]}
RIDGE_GRID = [0.1, 1.0, 10.0, 100.0, 1000.0]
# Simulator settings. Used ONLY after fitting, to check recovery. Never a model input.
SIMULATOR = {"Topwear": -1.8, "Bottomwear": -1.4, "Dresses": -1.6, "Outerwear": -1.1,
             "One-piece wear": -1.3}


# ---------------------------------------------------------------- data and design
def load() -> tuple[pd.DataFrame, dict]:
    audit = s13.verify_manifest_and_input()
    df = s13.load_dev_data()
    extra = pq.read_table(s13.DATASET_PATH, columns=EXTRA_COLS + ["split"],
                          filters=[("split", "in", ["TRAIN", "VALIDATION"])]).to_pandas()
    keys = ["style_id", "store_id", "week_id"]
    df = df.merge(extra.drop(columns="split"), on=keys, how="left", validate="1:1")
    if len(df) != s13.EXPECTED_TRAIN_ROWS + s13.EXPECTED_VAL_ROWS or (df["split"] == "TEST").any():
        raise AssertionError("Unexpected development rows")
    return df, audit


def natural_spline(x: np.ndarray, knots: list[int]) -> np.ndarray:
    """Restricted cubic spline: smooth, so a price step cannot be absorbed by it."""
    k = np.asarray(knots, float)
    x = x.astype(float)
    pos = lambda v: np.clip(v, 0, None) ** 3  # noqa: E731
    scale = (k[-1] - k[0]) ** 2
    cols = [(x - k[0]) / (k[-1] - k[0])]
    for j in range(len(k) - 2):
        cols.append((pos(x - k[j]) - pos(x - k[-2]) * (k[-1] - k[j]) / (k[-1] - k[-2])
                     + pos(x - k[-1]) * (k[-2] - k[j]) / (k[-1] - k[-2])) / scale)
    return np.column_stack(cols)


def dummies(s: pd.Series, prefix: str) -> tuple[np.ndarray, list[str]]:
    d = pd.get_dummies(s, prefix=prefix, prefix_sep="=", drop_first=True, dtype=np.float32)
    return d.to_numpy(), list(d.columns)


def build_blocks(df: pd.DataFrame) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """Feature matrix (float32) plus the column positions of each named block."""
    parts, names, blocks = [], [], {}

    def add(block: str, arr: np.ndarray, cols: list[str]) -> None:
        start = len(names)
        parts.append(np.asarray(arr, np.float32).reshape(len(df), -1))
        names.extend(cols)
        blocks[block] = np.arange(start, len(names))

    lp = df["log_relative_price"].to_numpy()
    grp = df["product_group_name"].to_numpy()
    add("const", np.ones(len(df)), ["const"])
    add("price", np.column_stack([lp * (grp == g) for g in GROUPS]), [f"log_price:{g}" for g in GROUPS])
    add("category", *dummies(df["category_name"], "category"))
    add("channel", *dummies(df["channel_type"], "channel"))
    for c in ["color", "fabric", "region"]:
        add(c, *dummies(df[c], c))
    add("season", *dummies(df["season_name"], "season"))
    add("age", *dummies(df["lifecycle_week_index"], "age"))
    spline = natural_spline(df["week_of_season"].to_numpy(), WEEK_KNOTS)
    second = (df["season_name"] == sorted(df["season_name"].unique())[-1]).to_numpy()[:, None]
    add("week", np.hstack([spline, spline * second]),
        [f"week_s{i}" for i in range(4)] + [f"week_s{i}:season2" for i in range(4)])
    stock = df["opening_stock_units"].to_numpy()
    add("stock", np.column_stack([np.log1p(stock), stock == 0]), ["log1p_opening_stock", "zero_opening_stock"])
    # Missing lag values are set to 0 only together with an explicit missing flag.
    lag, oos, comp = (df[c] for c in ["lag1_units_sold", "lag1_days_out_of_stock", "lag1_comp_price_mean_inr"])
    comp_log = np.log(comp)
    add("lags", np.column_stack([
        np.log1p(lag.fillna(0)), lag.isna(), df["lag1_discount_fraction"].fillna(0),
        oos.fillna(0) / 7.0, oos.isna() & lag.notna(), (comp_log - 7.0).fillna(0)]),
        ["log1p_lag1_units", "launch_flag", "lag1_discount", "lag1_oos_share",
         "lag1_oos_missing", "log_lag1_comp_price"])
    X = np.hstack(parts)
    if not np.isfinite(X).all():
        raise AssertionError("Non-finite feature values")
    blocks["names"] = np.array(names)
    return X, blocks


STATIC = ["const", "price", "category", "channel", "color", "fabric", "region", "season", "age", "week"]
ROLLING = STATIC + ["stock", "lags"]


def cols_of(blocks: dict, use: list[str]) -> np.ndarray:
    return np.concatenate([blocks[b] for b in use])


# ---------------------------------------------------------------- estimators
def chunks(rows: np.ndarray):
    for i in range(0, len(rows), CHUNK):
        yield rows[i:i + CHUNK]


def predict_linear(X, rows, cols, beta) -> np.ndarray:
    return np.concatenate([X[np.ix_(r, cols)].astype(float) @ beta for r in chunks(rows)])


def penalty(p: int, lam: float) -> np.ndarray:
    d = np.full(p, lam)
    d[0] = 0.0  # intercept unpenalised
    return np.diag(d)


def fit_poisson(X, y, rows, cols, lam=1.0, tol=1e-8, max_iter=40, start=None) -> np.ndarray:
    """Poisson GLM, log link, by IRLS on chunked normal equations. `start` only saves time."""
    p = len(cols)
    beta = np.zeros(p)
    beta[0] = np.log(y[rows].mean())
    if start is not None:
        beta = start.copy()
    P = penalty(p, lam)
    for _ in range(max_iter):
        H, g = P.copy(), -P @ beta
        for r in chunks(rows):
            x = X[np.ix_(r, cols)].astype(float)
            mu = np.exp(np.clip(x @ beta, -20, 10))
            H += x.T @ (x * mu[:, None])
            g += x.T @ (y[r] - mu)
        step = np.linalg.lstsq(H, g, rcond=None)[0]
        beta += np.clip(step, -3, 3)
        if g @ step < tol * len(rows):
            return beta
    raise RuntimeError("Poisson IRLS did not converge")


def normal_eq(X, t, rows, cols):
    A, b = np.zeros((len(cols),) * 2), np.zeros(len(cols))
    for r in chunks(rows):
        x = X[np.ix_(r, cols)].astype(float)
        A += x.T @ x
        b += x.T @ t[r]
    return A, b


def fit_ridge(X, t, rows, cols, lam) -> np.ndarray:
    A, b = normal_eq(X, t, rows, cols)
    return np.linalg.lstsq(A + penalty(len(cols), lam), b, rcond=None)[0]


def choose_ridge(X, t, y, rows, cols, dates) -> float:
    """Pick the penalty on the last 9 weeks of the TRAINING window only."""
    d = dates[rows]
    cut = np.sort(np.unique(d))[-9]
    inner, hold = rows[d < cut], rows[d >= cut]
    A, b = normal_eq(X, t, inner, cols)
    best = {}
    for lam in RIDGE_GRID:
        beta = np.linalg.lstsq(A + penalty(len(cols), lam), b, rcond=None)[0]
        best[lam] = float(np.mean((t[hold] - predict_linear(X, hold, cols, beta)) ** 2))
    return min(best, key=best.get)


def loglog_predict(X, t, rows, eval_rows, cols, beta) -> np.ndarray:
    """log1p model back to units with Duan's smearing factor from training residuals."""
    smear = np.exp(t[rows] - predict_linear(X, rows, cols, beta)).mean()
    return np.clip(np.exp(predict_linear(X, eval_rows, cols, beta)) * smear - 1.0, 0, None)


def poisson_deviance(y, mu) -> float:
    mu = np.clip(mu, 1e-3, None)  # floor so a zero forecast has a finite penalty
    term = np.where(y > 0, y * np.log(np.where(y > 0, y, 1) / mu), 0.0)
    return float(2 * np.mean(term - (y - mu)))


# ---------------------------------------------------------------- forecasting comparison
def forecasting(df, X, blocks) -> None:
    y = df["units_sold"].to_numpy(float)
    t = np.log1p(y)
    dates = df["week_start_date"].to_numpy()
    season = df["season_id"].to_numpy()
    splits, common_start, common_end = s13.build_splits(df, "2019-05-06")
    overall, segments, settings, warm = [], [], [], {}
    for s in splits:
        window = np.flatnonzero(dates <= np.datetime64(s["train_end"]))
        ev = np.flatnonzero(dates >= np.datetime64(s["eval_start"]))
        assert dates[window].max() < dates[ev].min()
        ev_df = df.iloc[ev]
        # Segment labels use the full window, so both versions score identical segments.
        styles = set(df["style_id"].to_numpy()[window])
        windows = {"full_eval": np.ones(len(ev), bool),
                   "common_window": (dates[ev] >= np.datetime64(common_start)) & (dates[ev] <= np.datetime64(common_end))}
        for version, dropped in TRAINING_VERSIONS.items():
            tr = window[~np.isin(season[window], dropped)]
            base = s13.fit_group_means(df.iloc[tr])
            preds = {"baseline_a_lag1_hierarchical": s13.predict_baseline_a(ev_df, base)[0],
                     "baseline_b_group_mean": s13.predict_hierarchical_group_mean(ev_df, base)[0]}
            for label, use in [("static", STATIC), ("rolling", ROLLING)]:
                cols = cols_of(blocks, use)
                beta = warm[label] = fit_poisson(X, y, tr, cols, start=warm.get(label))
                preds[f"poisson_{label}"] = np.exp(predict_linear(X, ev, cols, beta))
                lam = choose_ridge(X, t, y, tr, cols, dates)
                rb = fit_ridge(X, t, tr, cols, lam)
                preds[f"loglog_ridge_{label}"] = loglog_predict(X, t, tr, ev, cols, rb)
                settings.append({"training_version": version, "split_name": s["split_name"], "feature_set": label,
                                 "features": len(cols), "train_rows": len(tr), "ridge_lambda": lam, "poisson_lambda": 1.0})
            for w, mask in windows.items():
                pm = {k: v[mask] for k, v in preds.items()}
                for k, v in pm.items():
                    overall.append({"training_version": version, "split_name": s["split_name"], "window_type": w, "model": k,
                                    **s13.compute_metrics(y[ev][mask], v),
                                    "poisson_deviance": poisson_deviance(y[ev][mask], v)})
                segments += [{"training_version": version, **row} for row in
                             s13.evaluate_segments(ev_df[mask], y[ev][mask], pm, styles, s["split_name"], w)]
            print("scored", s["split_name"], version, flush=True)
    pd.DataFrame(overall).to_csv(OUT_DIR / "model_metrics_overall.csv", index=False)
    pd.DataFrame(segments).to_csv(OUT_DIR / "model_metrics_segments.csv", index=False)
    pd.DataFrame(settings).to_csv(OUT_DIR / "model_settings.csv", index=False)


# ---------------------------------------------------------------- elasticity
def style_bootstrap(X, y, rows, cols, beta, styles, lam) -> np.ndarray:
    """One-step style-cluster bootstrap of the Poisson price slopes."""
    order = rows[np.argsort(styles[rows], kind="stable")]
    starts = np.flatnonzero(np.r_[True, np.diff(styles[order]) != 0])
    groups = np.split(order, starts[1:])
    p = len(cols)
    H = np.empty((len(groups), p, p), np.float32)
    S = np.empty((len(groups), p))
    for i, r in enumerate(groups):
        x = X[np.ix_(r, cols)].astype(float)
        mu = np.exp(x @ beta)
        H[i] = x.T @ (x * mu[:, None])
        S[i] = x.T @ (y[r] - mu)
    rng = np.random.default_rng(SEED)
    P = penalty(p, lam)
    draws = np.empty((BOOTSTRAPS, len(GROUPS)))
    flat = H.reshape(len(groups), -1)
    for b in range(BOOTSTRAPS):
        w = np.bincount(rng.integers(len(groups), size=len(groups)), minlength=len(groups)).astype(np.float32)
        Hb = (w @ flat).reshape(p, p).astype(float) + P
        draws[b] = (beta + np.linalg.lstsq(Hb, w @ S - P @ beta, rcond=None)[0])[1:1 + len(GROUPS)]
    return draws


def elasticity(df, X, blocks) -> None:
    y = df["units_sold"].to_numpy(float)
    styles = df["style_id"].to_numpy()
    train = (df["split"] == "TRAIN").to_numpy()
    wk, stock = df["week_of_season"].to_numpy(), df["opening_stock_units"].to_numpy()
    lp, season = df["log_relative_price"].to_numpy(), df["season_id"].to_numpy()
    grp = df["product_group_name"].to_numpy()
    lam = 1e-3  # numerical stability only; price slopes are effectively unpenalised
    attrs = ["const", "price", "category", "channel"]

    # Weeks in which some styles were on promotion and others were not (before week 18).
    promo = (wk < 18) & (lp < -0.01)
    sw = df["season_id"].astype(str) + "_" + df["week_of_season"].astype(str)
    promo_weeks = np.unique(sw[train & promo])
    in_promo_weeks = train & (wk < 18) & sw.isin(promo_weeks).to_numpy()
    fe = pd.get_dummies(sw.where(in_promo_weeks, promo_weeks[0]), drop_first=True, dtype=np.float32).to_numpy()
    X2 = np.hstack([X, fe])
    fe_cols = np.arange(X.shape[1], X2.shape[1])

    specs = [
        ("1_naive_no_time_controls", train, attrs, None),
        ("2_smooth_calendar_and_age", train, attrs + ["season", "age", "week"], None),
        ("3_plus_opening_stock", train, attrs + ["season", "age", "week", "stock"], None),
        ("4_well_stocked_only", train & (stock >= 5), attrs + ["season", "age", "week", "stock"], None),
        ("5_promo_weeks_only_week_effects", in_promo_weeks, attrs + ["age", "stock"], fe_cols),
        ("6_promo_weeks_well_stocked", in_promo_weeks & (stock >= 5), attrs + ["age", "stock"], fe_cols),
    ]
    out, loso = [], []
    for name, mask, use, extra in specs:
        rows = np.flatnonzero(mask)
        cols = cols_of(blocks, use) if extra is None else np.r_[cols_of(blocks, use), extra]
        cols = cols[np.r_[True, X2[np.ix_(rows, cols[1:])].std(axis=0) > 0]]
        assert (cols[1:6] == blocks["price"]).all()
        beta = fit_poisson(X2, y, rows, cols, lam)
        draws = style_bootstrap(X2, y, rows, cols, beta, styles, lam)
        lo, hi = np.percentile(draws, [2.5, 97.5], axis=0)
        for i, g in enumerate(GROUPS):
            m = rows[grp[rows] == g]
            out.append({"spec": name, "product_group": g, "elasticity": beta[1 + i], "ci_low": lo[i], "ci_high": hi[i],
                        "rows": len(m), "styles": len(np.unique(styles[m])),
                        "discounted_rows": int((lp[m] < -0.01).sum()),
                        "distinct_prices": len(np.unique(lp[m].round(3))),
                        "simulator_setting": SIMULATOR[g]})
        if name.startswith("3"):
            for s in np.unique(season[train]):
                r = np.flatnonzero(mask & (season != s))
                b = fit_poisson(X2, y, r, cols, lam)
                loso += [{"season_left_out": s, "product_group": g, "elasticity": b[1 + i]} for i, g in enumerate(GROUPS)]
        print("elasticity", name, np.round(beta[1:6], 2), flush=True)

    # Log-log on the same rows/controls as spec 3: two zero-handling choices.
    cols = cols_of(blocks, attrs + ["season", "age", "week", "stock"])
    for name, mask, target in [("loglog_log1p_all_rows", train, np.log1p(y)),
                               ("loglog_positive_sales_only", train & (y > 0), np.log(np.maximum(y, 1)))]:
        rows = np.flatnonzero(mask)
        b = fit_ridge(X, target, rows, cols, 1.0)[1:6]
        for i, g in enumerate(GROUPS):
            m = rows[grp[rows] == g]
            # d ln(y) / d ln(p) from a log1p slope, evaluated at the group mean
            k = (1 + y[m].mean()) / y[m].mean() if "log1p" in name else 1.0
            out.append({"spec": name, "product_group": g, "elasticity": b[i] * k, "rows": len(m),
                        "styles": len(np.unique(styles[m])), "discounted_rows": int((lp[m] < -0.01).sum()),
                        "distinct_prices": len(np.unique(lp[m].round(3))), "simulator_setting": SIMULATOR[g]})
    pd.DataFrame(out).to_csv(OUT_DIR / "elasticity_estimates.csv", index=False)
    pd.DataFrame(loso).to_csv(OUT_DIR / "elasticity_leave_one_season_out.csv", index=False)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df, audit = load()
    print("dev rows", len(df), "| sha256 ok", audit["actual_sha256"][:12], flush=True)
    X, blocks = build_blocks(df)
    print("design", X.shape, flush=True)
    wanted = sys.argv[1:] or ["forecasting", "elasticity"]
    if "forecasting" in wanted:
        forecasting(df, X, blocks)
    if "elasticity" in wanted:
        elasticity(df, X, blocks)


if __name__ == "__main__":
    main()
