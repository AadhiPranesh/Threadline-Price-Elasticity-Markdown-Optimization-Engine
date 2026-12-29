"""Stage 14 - compare markdown schedules with the current rule in the season simulator.

Demand under a plan = demand under the current rule x (plan price / current price) ^ elasticity.
All plans share the same shoppers, noise and delivery luck, so differences come from price only.
Elasticities are the Stage 14 estimates, scaled up and down. TEST is never loaded.
Run from the project root:  python -B stage14/compare_markdown_plans.py [flagged]
flagged: the sales model also learns from SS17 (with its own flag), and each season uses
elasticities learned only from earlier seasons (needs price_later_test.py to have run).
"""
import sys

import numpy as np
import pandas as pd

import elasticity_models as em
import full_season_test as fs

W, PATHS, ORIGIN = 26, 10, 15  # simulate weeks 16-26 from real week-16 stock
SCALES = [0.5, 0.75, 1.0, 1.25, 1.5, 2.0]
PLANS = {  # list of (first week, last week, discount)
    "current: 30% wk18-22, 50% wk23-26": [(18, 22, .30), (23, 26, .50)],
    "no markdown": [],
    "2 weeks earlier: 30% wk16-20, 50% wk21-26": [(16, 20, .30), (21, 26, .50)],
    "2 weeks later: 30% wk20-24, 50% wk25-26": [(20, 24, .30), (25, 26, .50)],
    "shorter 50%: 30% wk18-24, 50% wk25-26": [(18, 24, .30), (25, 26, .50)],
    "30% only: wk18-26": [(18, 26, .30)],
    "gentler: 20% wk18-22, 40% wk23-26": [(18, 22, .20), (23, 26, .40)],
    "three steps: 20% wk18-20, 30% wk21-23, 50% wk24-26": [(18, 20, .20), (21, 23, .30), (24, 26, .50)],
    "early and gentle: 20% wk16-19, 30% wk20-23, 40% wk24-26": [(16, 19, .20), (20, 23, .30), (24, 26, .40)],
    "40% flat: wk18-26": [(18, 26, .40)],
}
CURRENT = next(iter(PLANS))


def discounts(plan, base):
    """Plan discount per pair-week. Small pre-week-18 promotions stay; the deeper offer wins."""
    out = base.copy()
    out[:, 17:] = 0
    for first, last, d in plan:
        out[:, first - 1:last] = np.maximum(out[:, first - 1:last], d)
    return out


class Shoppers:
    """Random draws shared by every plan."""

    def __init__(self, n, alpha, rng):
        size = (PATHS, n, W - ORIGIN)
        self.noise = rng.gamma(1 / alpha, alpha, size).astype(np.float32)
        self.arrive, self.lot = rng.random(size, np.float32), rng.random(size, np.float32)
        self.seed = int(rng.integers(1 << 30))


def run(s, rule, factors, luck, ratio, base=None, feedback=False):
    """Simulate one plan. ratio = (plan price / current price) ^ elasticity, pair x week.

    base=None simulates the current rule and records its demand stream. Otherwise that stream
    is reused and scaled by ratio. feedback=True instead lets the model react to plan stock."""
    shape = (PATHS, s.n, W - ORIGIN)
    Y, R, E, D = (np.zeros(shape, np.float32) for _ in range(4))
    for i, t in enumerate(range(ORIGIN, W)):
        first = s.launch == t
        if i == 0:
            prev_o, prev_r, prev_y = (np.tile(a[:, t - 1], (PATHS, 1)) for a in (s.open, s.rec, s.y))
            opening = np.tile(s.open[:, t], (PATHS, 1))
            neutral = prev_y
        else:
            prev_o, prev_r, prev_y = opening, R[..., i - 1], Y[..., i - 1]
            opening = np.where(first, s.open[:, t], prev_o + prev_r - prev_y)
            neutral = prev_y / ratio[:, t - 1]  # last week's sales without the plan's price effect
        supply, close = prev_o + prev_r, prev_o + prev_r - prev_y
        none = (supply == 0) & ~first
        unknown = ~((prev_o > 0) & (close > 0)) & ~none & ~first
        comp = np.where(first, 0, np.where(s.mask[:, ORIGIN] & (s.launch < ORIGIN), s.comp[:, ORIGIN], s.comp_plan[:, t]))
        state = lambda lag: (t, opening, np.where(first, 0, lag), first, none.astype(float), unknown, comp)  # noqa: E731
        p = np.minimum(s.mean("arrive", *state(prev_y)) * rule[0][fs.stock_group(opening), t], 0.98)
        sizes = np.sort(rule[1][t])
        rec = np.where(luck.arrive[..., i] < p, sizes[(luck.lot[..., i] * len(sizes)).astype(int)], 0)
        rng = np.random.default_rng([luck.seed, t])
        if base is None or feedback:
            mu = fs.request_mean(s.mean("sales", *state(neutral)), p, opening)
            mu = mu * factors[np.minimum(opening, fs.LEVELS - 1).astype(int), s.depth[:, t]]
            demand = rng.poisson(mu * luck.noise[..., i] * ratio[:, t])
            D[..., i] = mu * luck.noise[..., i]
        else:
            demand = np.random.default_rng([luck.seed, t]).poisson(base[..., i])  # same shoppers as the current rule
            extra = np.random.default_rng([luck.seed, t, 1])
            up, down = np.maximum(ratio[:, t] - 1, 0), np.minimum(ratio[:, t], 1)
            demand = extra.binomial(demand, down) + extra.poisson(base[..., i] * up)
        active = s.mask[:, t]
        R[..., i], Y[..., i] = rec * active, np.minimum(demand, opening + rec) * active
        opening = opening * active
        E[..., i] = opening + R[..., i] - Y[..., i]
        assert E[..., i].min() >= 0
    return Y, R, E[..., -1], D


def main():
    df = fs.load()
    y, rec = (df[c].to_numpy(float) for c in ["units_sold", "units_received"])
    o = df["opening_stock_units"].to_numpy()
    season, wk, lp = df["season_id"].to_numpy(), df["week_of_season"].to_numpy(), df["log_relative_price"].to_numpy()
    X, blocks = em.build_blocks(df)
    flagged = "flagged" in sys.argv[1:]
    suffix = "_flagged" if flagged else ""
    if flagged:
        ss17, k = season == "SS17", X.shape[1]
        X = np.hstack([X, np.column_stack([ss17, ss17 & (wk >= 18)]).astype(np.float32)])
        blocks["names"] = np.r_[blocks["names"], ["ss17", "ss17_markdown"]]
    cols, comp_col = em.cols_of(blocks, em.ROLLING), list(blocks["names"]).index("log_lag1_comp_price")
    if flagged:
        cols = np.r_[cols, k, k + 1]
    est = pd.read_csv(em.OUT_DIR / "elasticity_estimates.csv")
    est = est[est["spec"] == "3_plus_opening_stock"].set_index("product_group")["elasticity"]
    out, by_group = [], []
    for target, used in fs.BACKTESTS.items():
        tr = np.flatnonzero(np.isin(season, used))
        sales_rows = np.flatnonzero(np.isin(season, used + ["SS17"] if flagged else used))
        beta = em.fit_poisson(X, y, sales_rows, cols)
        if flagged:
            e_file = pd.read_csv(em.OUT_DIR / "price_later_elasticity.csv")
            est = e_file[e_file["later_season"] == target].set_index("product_group")["elasticity_earlier"]
            print(target, "elasticities from earlier seasons", est.round(2).to_dict(), flush=True)
        arrive = em.fit_poisson(X, (rec > 0).astype(float), tr, cols)
        mu = np.exp(em.predict_linear(X, tr, cols, beta))
        alpha = ((y[tr] - mu) ** 2 - mu).sum() / (mu ** 2).sum()
        p = np.minimum(np.exp(em.predict_linear(X, tr, cols, arrive)), 0.98)
        rule = fs.delivery_rule(p, rec[tr], o[tr], wk[tr])
        p = np.minimum(p * rule[0][fs.stock_group(o[tr]), wk[tr] - 1], 0.98)
        factors, _ = fs.stock_limit_factors(mu, p, o[tr], (o + rec)[tr], 1 - np.exp(lp[tr]), y[tr], alpha)
        has = tr[df["lag1_units_sold"].notna().to_numpy()[tr]]
        comp = pd.Series(X[has, comp_col]).groupby(df["category_name"].to_numpy()[has]).mean().to_dict()
        s = fs.Season(df, X, blocks, target, beta, arrive, cols, comp)
        d = df.iloc[s.rows]
        base_disc = 1 - np.exp(s.mat(d["log_relative_price"].to_numpy()))
        regular = np.where(s.mask, s.price / (1 - base_disc), 0)
        group = d["product_group_name"].to_numpy()[np.unique(s.ix[0], return_index=True)[1]]
        cost = s.cost.max(1)
        assert np.abs(discounts(PLANS[CURRENT], base_disc) - base_disc)[s.mask].max() < 0.002
        luck = Shoppers(s.n, alpha, np.random.default_rng(em.SEED))
        one = np.ones((s.n, W))
        Y0, _, _, stream = run(s, rule, factors, luck, one)
        real = s.y[:, ORIGIN:].sum()
        print(target, "current rule, simulated units vs actual: %+.1f%%" % (100 * (Y0.sum() / PATHS / real - 1)), flush=True)
        again = run(s, rule, factors, luck, one, stream)[0]  # reusing the stream must give the same season
        assert abs(again.sum() / Y0.sum() - 1) < 1e-4
        base_rows = {}
        for method in ["same shoppers", "model feedback"]:
            for scale in SCALES if method == "same shoppers" else [1.0]:
                e = np.array([est[g] for g in group]) * scale
                for name, plan in PLANS.items():
                    disc = discounts(plan, base_disc)
                    ratio = ((1 - disc) / (1 - base_disc)) ** e[:, None]
                    if name == CURRENT:
                        ratio, disc = one, base_disc
                    Y, R, left, _ = run(s, rule, factors, luck, ratio, stream, method == "model feedback")
                    price = (regular * (1 - disc))[:, ORIGIN:]
                    units, rev = Y.sum((1, 2)), (Y * price).sum((1, 2))
                    gp, stock_cost = rev - (Y.sum(2) * cost).sum(1), (left * cost).sum(1)
                    # Opening stock is a sunk cost, but deliveries differ by plan: a unit left over is
                    # charged at cost less whatever it can be sold for later (recovery).
                    m = {"units": units, "revenue": rev, "gross_profit": gp, "leftover_units": left.sum(1), "delivered": R.sum((1, 2)),
                         **{f"profit_recover_{int(100 * r)}": gp - (1 - r) * stock_cost for r in (0, .5)}}
                    if name == CURRENT:
                        base_rows[method, scale] = m
                    b = base_rows[method, scale]
                    row = {"season": target, "method": method, "elasticity_scale": scale, "plan": name,
                           "gross_margin_pct": 100 * gp.sum() / rev.sum(), "sell_through_pct": 100 * units.sum() / (units.sum() + left.sum()),
                           "units_below_cost_pct": 100 * (Y * (price < cost[:, None])).sum() / units.sum()}
                    for k, v in m.items():
                        row[k], row[f"{k}_change"] = v.mean(), (v - b[k]).mean()
                        row[f"{k}_change_pct"] = 100 * (v - b[k]).mean() / abs(b[k].mean())
                    row["gross_profit_change_sd"] = (gp - b["gross_profit"]).std()
                    out.append(row)
                    if method == "same shoppers" and scale == 1.0:
                        for g in em.GROUPS:
                            k = group == g
                            gg = (Y[:, k] * (price[k] - cost[k, None])).sum() / PATHS
                            by_group.append({"season": target, "plan": name, "product_group": g, "gross_profit": gg,
                                             "leftover_units": left[:, k].sum() / PATHS, "units": Y[:, k].sum() / PATHS,
                                             "profit_recover_0": gg - (left[:, k] * cost[k]).sum() / PATHS})
        print(target, "plans done", flush=True)
    pd.DataFrame(out).to_csv(em.OUT_DIR / f"markdown_plan_comparison{suffix}.csv", index=False)
    pd.DataFrame(by_group).to_csv(em.OUT_DIR / f"markdown_plan_by_group{suffix}.csv", index=False)


if __name__ == "__main__":
    main()
