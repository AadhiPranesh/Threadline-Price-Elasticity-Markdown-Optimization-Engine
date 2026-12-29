"""Stage 14 - search many markdown plans, then choose on one season and check on the other.

Plans are built from business rules: discounts of 0/20/30/40/50%, a price never goes back up,
at most three discount levels, changes only at weeks 18, 20, 23 and 25. The ten earlier plans
are kept. Same simulator, shoppers and elasticities as compare_markdown_plans.py flagged.
TEST is never loaded. Run from the project root:  python -B stage14/search_markdown_plans.py
"""
import itertools

import numpy as np
import pandas as pd

import compare_markdown_plans as cm
import elasticity_models as em
import full_season_test as fs

BLOCKS = [(16, 17), (18, 19), (20, 22), (23, 24), (25, 26)]
LEVELS = [0, .20, .30, .40, .50]
LIMIT = 20  # allowed rise in leftover stock, % of the current rule
SCALES = [0.5, 1.5, 2.0]  # elasticity wrong by this factor, checked for the chosen plans


def make_plans():
    """Name -> schedule. Plans with the same weekly discounts appear once."""
    plans, seen = {}, set()

    def add(name, plan):
        weekly = [0.0] * cm.W
        for first, last, d in plan:
            weekly[first - 1:last] = [d] * (last - first + 1)
        if tuple(weekly) not in seen:
            seen.add(tuple(weekly))
            plans[name] = plan

    for name, plan in cm.PLANS.items():
        add(name, plan)
    for levels in itertools.combinations_with_replacement(LEVELS, len(BLOCKS)):  # never decreasing
        if len({d for d in levels if d}) > 3:
            continue
        plan = [(a, b, d) for (a, b), d in zip(BLOCKS, levels) if d]
        merged = []
        for a, b, d in plan:
            if merged and merged[-1][2] == d:
                merged[-1] = (merged[-1][0], b, d)
            else:
                merged.append((a, b, d))
        add(", ".join(f"{int(100 * d)}% wk{a}-{b}" for a, b, d in merged) or "no markdown", merged)
    return plans


def seasons():
    """Yield (season, simulate) where simulate(plan, scale) gives profit and leftover per product group."""
    df = fs.load()
    y, rec = (df[c].to_numpy(float) for c in ["units_sold", "units_received"])
    o = df["opening_stock_units"].to_numpy()
    season, wk, lp = df["season_id"].to_numpy(), df["week_of_season"].to_numpy(), df["log_relative_price"].to_numpy()
    X, blocks = em.build_blocks(df)
    ss17, k0 = season == "SS17", X.shape[1]
    X = np.hstack([X, np.column_stack([ss17, ss17 & (wk >= 18)]).astype(np.float32)])
    blocks["names"] = np.r_[blocks["names"], ["ss17", "ss17_markdown"]]
    cols, comp_col = np.r_[em.cols_of(blocks, em.ROLLING), k0, k0 + 1], list(blocks["names"]).index("log_lag1_comp_price")
    e_file = pd.read_csv(em.OUT_DIR / "price_later_elasticity.csv")
    for target, used in fs.BACKTESTS.items():
        tr = np.flatnonzero(np.isin(season, used))
        beta = em.fit_poisson(X, y, np.flatnonzero(np.isin(season, used + ["SS17"])), cols)
        est = e_file[e_file["later_season"] == target].set_index("product_group")["elasticity_earlier"]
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
        luck = cm.Shoppers(s.n, alpha, np.random.default_rng(em.SEED))
        one = np.ones((s.n, cm.W))
        stream = cm.run(s, rule, factors, luck, one)[3]
        elasticity = np.array([est[g] for g in group])

        yield target, simulator(target, s, rule, factors, luck, stream, base_disc, regular, group, cost, elasticity)


def simulator(target, s, rule, factors, luck, stream, base_disc, regular, group, cost, elasticity):
    """A season's own simulate(), so that it keeps its data after the next season is prepared."""
    one = np.ones((s.n, cm.W))

    def simulate(name, plan, scale=1.0):
        disc = cm.discounts(plan, base_disc)
        ratio = ((1 - disc) / (1 - base_disc)) ** (elasticity * scale)[:, None]
        if name == cm.CURRENT:
            ratio, disc = one, base_disc
        Y, _, left, _ = cm.run(s, rule, factors, luck, ratio, stream)
        price = (regular * (1 - disc))[:, cm.ORIGIN:]
        rows = []
        for g in em.GROUPS:
            k = group == g
            gp = (Y[:, k] * (price[k] - cost[k, None])).sum() / cm.PATHS
            rows.append({"season": target, "plan": name, "product_group": g, "elasticity_scale": scale,
                         "gross_profit": gp, "units": Y[:, k].sum() / cm.PATHS,
                         "leftover_units": left[:, k].sum() / cm.PATHS,
                         "profit_recover_0": gp - (left[:, k] * cost[k]).sum() / cm.PATHS})
        return rows

    return simulate


def against_current(rows):
    """Add percentage change from the current rule, season by season and group by group."""
    d = pd.DataFrame(rows)
    keys = ["season", "product_group", "elasticity_scale"]
    base = d[d["plan"] == cm.CURRENT].set_index(keys)
    index = pd.MultiIndex.from_frame(d[keys])
    for col, out in [("gross_profit", "profit_pct"), ("leftover_units", "stock_pct")]:
        b = base[col].reindex(index).to_numpy()
        d[out] = 100 * (d[col] - b) / np.abs(b)
    return d


def best(table):
    """Most profit among plans within the stock limit, per product group."""
    allowed = table[table["stock_pct"] <= LIMIT + 1e-9]
    return allowed.loc[allowed.groupby("product_group")["profit_pct"].idxmax()].set_index("product_group")


def main():
    plans = make_plans()
    print(len(plans), "plans", flush=True)
    rows, sims = [], {}
    for target, simulate in seasons():
        sims[target] = simulate
        for name, plan in plans.items():
            rows += simulate(name, plan)
        print(target, "searched", flush=True)
    res = against_current(rows)
    res.to_csv(em.OUT_DIR / "markdown_search_all.csv", index=False)

    checks = []  # choose on one season, score on the other
    for choose, check in [("AW18", "SS19"), ("SS19", "AW18")]:
        other = res[res["season"] == check].set_index(["plan", "product_group"])
        for g, r in best(res[res["season"] == choose]).iterrows():
            o = other.loc[(r["plan"], g)]
            checks.append({"chosen_on": choose, "checked_on": check, "product_group": g, "plan": r["plan"],
                           "profit_pct_chosen": r["profit_pct"], "profit_pct_checked": o["profit_pct"],
                           "stock_pct_chosen": r["stock_pct"], "stock_pct_checked": o["stock_pct"]})
    checks = pd.DataFrame(checks)
    checks.to_csv(em.OUT_DIR / "markdown_search_checks.csv", index=False)
    print(checks.round(1).to_string(index=False), flush=True)

    # final pick: average of both seasons, stock limit must hold in each one
    mean = res.groupby(["plan", "product_group"])[["profit_pct", "stock_pct"]].mean()
    mean["stock_pct"] = res.groupby(["plan", "product_group"])["stock_pct"].max()
    final = best(mean.reset_index())
    print("\nbest over both seasons (stock_pct = worst season)")
    print(final.round(1).to_string(), flush=True)

    stress = []
    for target, simulate in sims.items():
        for scale in SCALES:
            for name in dict.fromkeys([cm.CURRENT, *final["plan"]]):
                stress += simulate(name, plans[name], scale)
    stress = against_current(stress)
    chosen = stress.set_index(["plan", "product_group"]).loc[[(p, g) for g, p in final["plan"].items()]]
    table = chosen.groupby(["product_group", "elasticity_scale"])["profit_pct"].mean().unstack()
    final = final.join(table.add_prefix("profit_pct_elasticity_x"))
    final.to_csv(em.OUT_DIR / "markdown_search_best.csv")
    print("\nif elasticity is wrong (x0.5, x1.5, x2.0): profit change %")
    print(table.round(1).to_string(), flush=True)


if __name__ == "__main__":
    main()
