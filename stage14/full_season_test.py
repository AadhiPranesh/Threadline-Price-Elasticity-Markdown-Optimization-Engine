"""Stage 14 - full-season test of the rolling Poisson model (no SS17, TEST sealed).

The model is fitted on earlier seasons only, then run week by week on its OWN simulated
sales and stock. Known to the planner: product list, launch weeks, launch stock, price plan.
Not known: future sales, deliveries, stock and competitor prices.
Run from the project root:  python -B stage14/full_season_test.py
"""
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

import elasticity_models as em

MARKDOWN = em.s13.DATA_DIR / "Hybrid_Markdown_Optimization_Dataset.parquet"
TEST_START = pd.Timestamp("2019-07-08")
KEYS = ["style_id", "store_id", "week_id"]
BACKTESTS = {"AW18": ["AW17", "SS18"], "SS19": ["AW17", "SS18", "AW18"]}  # season: training seasons
PATHS, W, LEVELS = 60, 26, 13
DYNAMIC = ["log1p_opening_stock", "zero_opening_stock", "log1p_lag1_units", "launch_flag", "lag1_discount",
           "lag1_oos_share", "lag1_oos_missing", "log_lag1_comp_price"]


def load():
    df, _ = em.load()
    extra = pq.read_table(MARKDOWN, columns=KEYS + ["units_received", "closing_stock_units", "offered_price", "unit_cost"],
                          filters=[("week_start_date", "<", TEST_START)]).to_pandas()
    df = df.merge(extra, on=KEYS, how="left", validate="1:1")
    assert df["units_received"].notna().all() and df["week_start_date"].max() < TEST_START
    for c in ["offered_price", "unit_cost"]:
        df[c] = df[c].astype(float)
    return df.sort_values(["season_id", "style_id", "store_id", "week_of_season"], ignore_index=True)


class Season:
    """One season as pair x week matrices."""

    def __init__(self, df, X, blocks, season, sales_beta, arrive_beta, cols, comp_mean):
        rows = np.flatnonzero((df["season_id"] == season).to_numpy())
        d = df.iloc[rows]
        pair = d.groupby(["style_id", "store_id"], sort=False).ngroup().to_numpy()
        wk = d["week_of_season"].to_numpy() - 1
        self.rows, self.ix, self.n = rows, (pair, wk), pair.max() + 1
        self.mask = self.mat(np.ones(len(d))) > 0
        self.launch = self.mask.argmax(1)
        assert (self.mask.sum(1) == W - self.launch).all()  # active from launch to week 26
        for name, c in dict(y="units_sold", open="opening_stock_units", rec="units_received", close="closing_stock_units",
                            price="offered_price", cost="unit_cost").items():
            setattr(self, name, self.mat(d[c].to_numpy(float)))
        self.depth = depth(self.mat(1 - np.exp(d["log_relative_price"].to_numpy())))
        self.disc = self.mat(d["lag1_discount_fraction"].fillna(0).to_numpy())
        names = list(blocks["names"][cols])
        self.dyn = [names.index(c) for c in DYNAMIC]
        static = np.setdiff1d(np.arange(len(cols)), self.dyn)
        self.eta = {}
        for k, b in [("sales", sales_beta), ("arrive", arrive_beta)]:
            self.eta[k] = (self.mat(em.predict_linear(X, rows, cols[static], b[static])), b[self.dyn])
        self.comp = self.mat(X[rows, cols[self.dyn[-1]]].astype(float))
        self.comp_plan = self.mat(d["category_name"].map(comp_mean).fillna(np.mean(list(comp_mean.values()))).to_numpy())

    def mat(self, v):
        m = np.zeros((self.n, W))
        m[self.ix] = v
        return m

    def mean(self, kind, t, opening, lag, first, oos, oos_missing, comp):
        base, b = self.eta[kind]
        z = (base[:, t] + b[0] * np.log1p(opening) + b[1] * (opening == 0) + b[2] * np.log1p(lag) + b[3] * first
             + b[4] * self.disc[:, t] + b[5] * oos + b[6] * oos_missing + b[7] * comp)
        return np.exp(np.clip(z, -20, 6))


def stock_group(opening):
    return np.digitize(opening, [1, 2, 3, 5, 8])  # 0, 1, 2, 3-4, 5-7, 8+


def delivery_rule(p, rec, opening, week, tapered=True):
    """Delivery chance multiplier [stock group, week] and delivery sizes per week, from TRAINING rows.

    Before the season ends, deliveries become rarer, smaller and rarer still where stock
    remains. The tapered rule learns this; the old rule kept sizes flat to week 25."""
    ratio, group = np.ones((6, W)), stock_group(opening)
    band = np.digitize(np.arange(1, W + 1), [18, 22, 23, 24, 25, 26]) if tapered else np.minimum(np.arange(W) // 5, 4)
    sizes = [rec[(band[week - 1] == b) & (rec > 0)] for b in band]
    if tapered:
        for b in np.unique(band):
            for g in range(6):
                k = (band[week - 1] == b) & (group == g)
                if k.sum() >= 200:
                    ratio[g, band == b] = (rec[k] > 0).mean() / p[k].mean()
    return ratio, sizes


def expected_deliveries(rule, p, opening, week):
    ratio, sizes = rule
    return np.minimum(p * ratio[stock_group(opening), week - 1], 0.98) * np.array([x.mean() for x in sizes])[week - 1]


def request_mean(mu, p, opening):
    """With no opening stock, sales need a delivery: keep the model's mean but place it there."""
    return np.where(opening == 0, np.minimum(mu / np.maximum(p, 0.02), 6), mu)


def depth(discount):
    """0 = full price or small promotion, 1 = about 30% off, 2 = about 50% off."""
    return np.digitize(discount, [0.25, 0.40])


def stock_limit_factors(mu, p, opening, supply, discount, y, alpha):
    """Undo the double stock limit, by opening stock and discount depth, from TRAINING rows only.

    The model predicts sales that were already limited by stock. Limiting random demand
    around that mean again would sell too little, so demand is scaled up until the
    limited average equals actual training sales."""
    rng = np.random.default_rng(em.SEED)
    m, noise, level, deep = request_mean(mu, p, opening), rng.gamma(1 / alpha, alpha, len(y)), np.minimum(opening, LEVELS - 1), depth(discount)

    def solve(k):
        sold = lambda f: np.minimum(np.random.default_rng(1).poisson(m[k] * noise[k] * f), supply[k]).mean()  # noqa: E731
        lo, hi = 0.5, 4.0
        for _ in range(12):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if sold(mid) < y[k].mean() else (lo, mid)
        return (lo + hi) / 2, sold(1.0)

    by_stock = np.array([solve(np.flatnonzero(level == o)[:60_000])[0] for o in range(LEVELS)])
    factors, rows = np.ones((LEVELS, 3)), []
    for d in range(3):
        for o in range(LEVELS):
            k = np.flatnonzero((level == o) & (deep == d))[:60_000]
            factors[o, d], twice = solve(k)
            rows.append({"depth": ["full price", "30% off", "50% off"][d], "opening_stock": o, "actual_sales": y[k].mean(),
                         "model_mean": mu[k].mean(), "limited_twice": twice, "factor": factors[o, d]})
    for d, name in enumerate(["full price", "30% off", "50% off"]):  # training check, no evaluation rows
        k = deep == d
        gap = lambda f: 100 * (np.minimum(rng.poisson(m[k] * noise[k] * f), supply[k]).sum() / y[k].sum() - 1)  # noqa: E731
        print(f"  training sales gap at {name}: uncorrected {gap(1.0):+.1f}%, by stock {gap(by_stock[level[k]]):+.1f}%, "
              f"by stock and depth {gap(factors[level[k], d]):+.1f}%", flush=True)
    return factors, pd.DataFrame(rows)


def simulate(s, origin, deliveries, alpha, rule, rng, factors):
    """Return simulated opening stock, receipts and sales: path x pair x week."""
    O, R, Y = (np.zeros((PATHS, s.n, W), np.float32) for _ in range(3))
    for t in range(origin, W):
        active, first = s.mask[:, t], s.launch == t
        start = first | (t == origin)  # state known to the planner
        if t == origin:
            opening = np.tile(s.open[:, t], (PATHS, 1))
            prev_o, prev_r, prev_y = (np.tile(a[:, t - 1] if t else a[:, 0] * 0, (PATHS, 1)) for a in (s.open, s.rec, s.y))
        else:
            prev_o, prev_r, prev_y = O[..., t - 1], R[..., t - 1], Y[..., t - 1]
            opening = np.where(start, s.open[:, t], prev_o + prev_r - prev_y)
        supply, close = prev_o + prev_r, prev_o + prev_r - prev_y
        none = (supply == 0) & ~first
        unknown = ~((prev_o > 0) & (close > 0)) & ~none & ~first
        lag = np.where(first, 0, prev_y)
        # Competitor price: last value seen at the start, otherwise the training average.
        seen = s.mask[:, origin] & (s.launch < origin)
        comp = np.where(first, 0, np.where(seen, s.comp[:, origin], s.comp_plan[:, t]))
        args = (t, opening, lag, first, none.astype(float), unknown, comp)
        mu = s.mean("sales", *args)
        p = np.minimum(s.mean("arrive", *args) * rule[0][stock_group(opening), t], 0.98)
        if deliveries == "actual":
            rec = np.tile(s.rec[:, t], (PATHS, 1))
        else:
            size = rule[1][t]
            rec = np.where(rng.random(p.shape) < p, size[rng.integers(len(size), size=p.shape)], 0)
        mu = request_mean(mu, p, opening) * factors[np.minimum(opening, LEVELS - 1).astype(int), s.depth[:, t]]
        draw = rng.poisson(mu * rng.gamma(1 / alpha, alpha, size=mu.shape))
        O[..., t] = opening * active
        R[..., t] = rec * active
        Y[..., t] = np.minimum(draw, opening + rec) * active
    return O, R, Y


def main():
    df = load()
    y, rec = df["units_sold"].to_numpy(float), df["units_received"].to_numpy(float)
    season, wk = df["season_id"].to_numpy(), df["week_of_season"].to_numpy()
    dates = df["week_start_date"].to_numpy()
    # The model's out-of-stock input must follow from stock alone, or it cannot be simulated.
    o, c = df["opening_stock_units"].to_numpy(), df["closing_stock_units"].to_numpy()
    assert (o + rec - y == c).all()
    status = pd.Series(np.select([(o > 0) & (c > 0), o + rec == 0], [0.0, 7.0], np.nan))
    prev = status.groupby([df["season_id"], df["style_id"], df["store_id"]]).shift(1)
    assert np.allclose(prev, df["lag1_days_out_of_stock"], equal_nan=True)
    X, blocks = em.build_blocks(df)
    cols, scols = em.cols_of(blocks, em.ROLLING), em.cols_of(blocks, em.STATIC)
    comp_col = list(blocks["names"]).index("log_lag1_comp_price")
    detail, totals, weekly, limits, checks = [], [], [], [], []
    for target, used in BACKTESTS.items():
        tr, ev = np.flatnonzero(np.isin(season, used)), np.flatnonzero(season == target)
        assert dates[tr].max() < dates[ev].min()
        beta = em.fit_poisson(X, y, tr, cols)
        arrive = em.fit_poisson(X, (rec > 0).astype(float), tr, cols)
        stat = em.fit_poisson(X, y, tr, scols)
        mu = np.exp(em.predict_linear(X, tr, cols, beta))
        alpha = ((y[tr] - mu) ** 2 - mu).sum() / (mu ** 2).sum()
        p_raw = np.minimum(np.exp(em.predict_linear(X, tr, cols, arrive)), 0.98)
        rules, fixes = {}, {}
        for name in ["tapered", "old"]:
            rules[name] = delivery_rule(p_raw, rec[tr], o[tr], wk[tr], name == "tapered")
            p_tr = np.minimum(p_raw * rules[name][0][stock_group(o[tr]), wk[tr] - 1], 0.98)
            fixes[name], table = stock_limit_factors(mu, p_tr, o[tr], (o + rec)[tr],
                                                     1 - np.exp(df["log_relative_price"].to_numpy()[tr]), y[tr], alpha)
            limits.append(table.assign(season=target, delivery_rule=name))
        # Check the rule on a TRAINING season it has not seen: learn from the others, predict the last.
        a, b = tr[season[tr] != used[-1]], tr[season[tr] == used[-1]]
        fit_a = em.fit_poisson(X, (rec > 0).astype(float), a, cols)
        pa, pb = (np.minimum(np.exp(em.predict_linear(X, k, cols, fit_a)), 0.98) for k in (a, b))
        for name in ["old", "tapered"]:
            e = expected_deliveries(delivery_rule(pa, rec[a], o[a], wk[a], name == "tapered"), pb, o[b], wk[b])
            for lo, hi in [(1, 17), (18, 22), (23, 24), (25, 26)]:
                k = (wk[b] >= lo) & (wk[b] <= hi)
                checks.append({"backtest": target, "checked_on": used[-1], "delivery_rule": name, "weeks": f"{lo:02d}-{hi:02d}",
                               "delivered_actual": rec[b][k].sum(), "error_pct": 100 * (e[k].sum() / rec[b][k].sum() - 1)})
        has = tr[df["lag1_units_sold"].notna().to_numpy()[tr]]
        comp_mean = pd.Series(X[has, comp_col]).groupby(df["category_name"].to_numpy()[has]).mean().to_dict()
        s = Season(df, X, blocks, target, beta, arrive, cols, comp_mean)
        base = em.s13.fit_group_means(df.iloc[tr])
        flat = {"one_week_ahead (uses actuals)": np.exp(em.predict_linear(X, ev, cols, beta)),
                "static_poisson": np.exp(em.predict_linear(X, ev, scols, stat)),
                "baseline_b": em.s13.predict_hierarchical_group_mean(df.iloc[ev], base)[0]}
        assert (s.rows == ev).all()
        actual_end = s.close[:, -1].sum()
        for origin, label in [(0, "whole season"), (17, "from week 18")]:
            use = s.ix[1] >= origin
            forecasts = {k: v[use] for k, v in flat.items()}
            sims = {}
            for mode, rule, fix, k in [("simulated", rules["tapered"], fixes["tapered"], "full_simulation"),
                                       ("simulated", rules["old"], fixes["old"], "full_simulation_old_deliveries"),
                                       ("actual", rules["tapered"], fixes["tapered"], "full_simulation_known_deliveries")]:
                O, R, Y = simulate(s, origin, mode, alpha, rule, np.random.default_rng(em.SEED), fix)
                assert (O + R - Y >= 0).all() and np.array_equal((O + R - Y)[..., origin:-1] * s.mask[:, origin:-1],
                                                                 O[..., origin + 1:] * s.mask[:, origin:-1])
                sims[k] = (O, R, Y)
                forecasts[k] = Y.mean(0)[s.ix][use]
            t, act = s.ix[1][use] + 1, y[ev][use]
            price, cost = (df[c].to_numpy()[ev][use] for c in ["offered_price", "unit_cost"])
            style = df["style_id"].to_numpy()[ev][use]
            for k, p in forecasts.items():
                for a, b in [(1, 26), (1, 9), (10, 17), (18, 22), (23, 26)]:
                    m = (t >= a) & (t <= b)
                    if m.any() and not (origin and (a, b) == (1, 26)):
                        r = em.s13.compute_metrics(act[m], p[m])
                        detail.append({"season": target, "start": label, "model": k, "weeks": f"{a:02d}-{b:02d}",
                                       "rows": r["rows"], "wape_pct": r["wape_pct"], "bias_pct": r["pct_bias"], "mae": r["mae"],
                                       "poisson_deviance": em.poisson_deviance(act[m], p[m])})
                g = pd.DataFrame({"s": style, "w": t, "a": act, "p": p})
                sw = lambda key: (lambda q: 100 * (q.p - q.a).abs().sum() / q.a.sum())(g.groupby(key)[["a", "p"]].sum())  # noqa: E731
                gp_a, gp_p = (act * (price - cost)).sum(), (p * (price - cost)).sum()
                row = {"season": target, "start": label, "model": k, "row_wape_pct": sw(["s", "w", g.groupby(["s", "w"]).cumcount()]),
                       "style_season_wape_pct": sw("s"), "chain_week_wape_pct": sw("w"),
                       "units_actual": act.sum(), "units_error_pct": 100 * (p.sum() / act.sum() - 1),
                       "revenue_error_pct": 100 * ((p * price).sum() / (act * price).sum() - 1),
                       "gross_profit_error_pct": 100 * (gp_p / gp_a - 1)}
                if k in sims:
                    O, R, Y = sims[k]
                    end = (O + R - Y)[..., -1].sum(1)
                    row |= {"end_stock_actual": actual_end, "end_stock_error_pct": 100 * (end.mean() / actual_end - 1),
                            "receipts_error_pct": 100 * (R.sum((1, 2)).mean() / s.rec[:, origin:].sum() - 1),
                            "units_path_sd_pct": 100 * Y.sum((1, 2)).std() / act.sum()}
                    for w in range(origin, W):
                        weekly.append({"season": target, "start": label, "model": k, "week": w + 1, "sold_actual": s.y[:, w].sum(),
                                       "sold_sim": Y[..., w].sum(1).mean(), "opening_actual": s.open[:, w].sum(),
                                       "opening_sim": O[..., w].sum(1).mean(), "received_actual": s.rec[:, w].sum(),
                                       "received_sim": R[..., w].sum(1).mean()})
                totals.append(row)
        print(target, "done | alpha", round(alpha, 3), "| pairs", s.n, flush=True)
    for name, r in [("detail", detail), ("totals", totals), ("weekly", weekly), ("stock_limit_factors", pd.concat(limits).to_dict("records")),
                    ("delivery_check", checks)]:
        pd.DataFrame(r).to_csv(em.OUT_DIR / f"full_season_{name}.csv", index=False)
    pd.set_option("display.width", 250, "display.max_columns", 30, "display.max_rows", 200)
    t = pd.DataFrame(detail)
    for v in ["wape_pct", "bias_pct", "poisson_deviance"]:
        print(v, "\n", t.pivot_table(index=["season", "start", "model"], columns="weeks", values=v).round(2))
    print(pd.DataFrame(totals).round(2).to_string())


if __name__ == "__main__":
    main()
