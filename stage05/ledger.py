"""Pre-cutoff descriptive rates, fixed supply, and stock-constrained Poisson sales."""
import numpy as np
import pandas as pd
from scipy.stats import poisson

from .common import KEY, PAIR, check, rng, unique


def calibration(sales, prices, weeks, sim):
    settings = sim["demand"]
    cutoff = pd.Timestamp(settings["calibration_cutoff_exclusive"])
    groups = sorted(sales.product_group_name.unique())
    rows = []
    for i, name in enumerate(weeks):
        end = sales.launch + pd.Timedelta(weeks=i, days=6)
        eligible = (end.lt(cutoff) & prices[name].eq(0) & sales[name].ge(0))
        values = sales.loc[eligible, name]
        check(len(values) > 0 and values.mean() > 0, "Insufficient calibration history")
        stats = values.groupby(sales.loc[eligible, "product_group_name"]).agg(["count", "mean"])
        for group in groups:
            count = int(stats.loc[group, "count"]) if group in stats.index else 0
            fallback = count < settings["minimum_calibration_observations"]
            rate = values.mean() if fallback else stats.loc[group, "mean"]
            rows.append((group, i, count, fallback, rate, end[eligible].max()))
    rates = pd.DataFrame(rows, columns=["product_group_name", "lifecycle_week_index", "group_count",
                                        "global_fallback", "observed_mean", "latest_week_end"])
    base = rates[rates.lifecycle_week_index == settings["base_lifecycle_index"]]
    rates["base_rate"] = rates.product_group_name.map(base.set_index("product_group_name").observed_mean)
    check(rates.base_rate.gt(0).all() and rates.latest_week_end.lt(cutoff).all(), "Invalid rates")
    rates["age_factor"] = (rates.observed_mean / rates.base_rate).clip(lower=settings["lifecycle_factor_floor"])
    return rates


def shared_inputs(tables, active, rates, sim):
    """No policy, realized sales or price-dependent demand enters this calculation."""
    demand, inventory = sim["demand"], sim["inventory"]
    last = int(rates.lifecycle_week_index.max())
    plan = active.merge(tables["dim_product"][["style_id", "product_group_name"]],
                        on="style_id", validate="m:1")
    lookup = rates.set_index(["product_group_name", "lifecycle_week_index"])
    plan["observed_age"] = plan.lifecycle_week_index.clip(upper=last)
    plan = plan.join(lookup[["base_rate", "age_factor"]], on=["product_group_name", "observed_age"],
                     validate="m:1")
    online = plan.store_id.eq(sim["stores"]["online_id"])
    plan.loc[online, "base_rate"] *= demand["online_demand_multiplier"]
    extra = plan.lifecycle_week_index - plan.observed_age
    plan["age_factor"] = (plan.age_factor * demand["late_age_weekly_multiplier"] ** extra).clip(
        lower=demand["lifecycle_factor_floor"])
    plan["initial_stock"] = np.where(plan.lifecycle_week_index.eq(0),
        np.ceil(plan.base_rate * inventory["opening_stock_cover_weeks"]), 0).astype("int64")
    plan["planned_receipts"] = 0
    for event in inventory["receipts"]:
        due = plan.lifecycle_week_index.eq(event["lifecycle_index"])
        plan.loc[due, "planned_receipts"] += np.ceil(
            plan.loc[due, "base_rate"] * event["base_demand_cover_weeks"]).astype("int64")
    plan["uniform"] = [max(rng(sim, "demand", *key).random(), np.nextafter(0., 1.))
                       for key in plan[KEY].itertuples(index=False, name=None)]
    check(plan.uniform.between(0, 1, inclusive="neither").all(), "Invalid Poisson quantile")
    return plan[KEY + ["lifecycle_week_index", "base_rate", "age_factor", "initial_stock",
                       "planned_receipts", "uniform"]].sort_values(KEY).reset_index(drop=True)


def simulate(shared, offers, sim):
    settings = sim["demand"]
    plan = shared.merge(offers, on=KEY, validate="1:1", how="left").sort_values(KEY)
    ratio = plan.offered_price.astype(float) / plan.regular_price.astype(float)
    lift = np.where(plan.price_type.eq("PROMOTIONAL"), settings["additional_promotion_multiplier"], 1.)
    plan["expected_demand"] = plan.base_rate * plan.age_factor * ratio ** settings["elasticity"] * lift
    check(np.isfinite(plan.expected_demand).all() and plan.expected_demand.ge(0).all(), "Invalid demand")
    plan["demand_units"] = poisson.ppf(plan.uniform, plan.expected_demand).astype("int64")
    ledger = []
    for _, rows in plan.groupby(PAIR, sort=False):
        opening = int(rows.initial_stock.iloc[0])
        for row in rows.itertuples():
            available = opening + row.planned_receipts
            sold = min(row.demand_units, available)
            closing = available - sold
            ledger.append((opening, sold, closing))
            opening = closing
    plan[["opening_stock_units", "units_sold", "closing_stock_units"]] = ledger
    plan["other_stock_movements"] = sim["inventory"]["other_movements_units_per_week"]
    plan["units_returned"] = sim["inventory"]["returns_units_per_week"]
    plan["days_out_of_stock"] = pd.array([None] * len(plan), dtype="Int64")
    plan["units_received"] = plan.planned_receipts
    unique(plan, KEY)
    check(plan.closing_stock_units.ge(0).all(), "Negative stock")
    check((plan.initial_stock + plan.units_received - plan.units_sold).groupby(
        [plan.style_id, plan.store_id]).cumsum().eq(plan.closing_stock_units).all(), "Broken ledger")
    return plan.reset_index(drop=True)
