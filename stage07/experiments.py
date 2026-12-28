"""Controlled experiments. Only the changing facts need a separate copy."""
import numpy as np
import pandas as pd

from stage05.common import KEY, PAIR, check
from stage05.ledger import simulate
from stage05.integration import integrate, summary
from .checks import AGE, measured, draws, stats

CHANGING = ("shared_inputs","fact_weekly_sales","fact_inventory","outcomes")


def scenarios(cfg):
    tests = {
        "control": {},
        "product": {"product":True},
        "product_store":{"product":True,"store":True}
    }
    for floor in cfg["lifecycle"]["floors"]:
        for decay in cfg["lifecycle"]["decays"]:
            if (floor,decay) != (.2,.9):
                tests[f"tail_{int(floor*100):02}_{int(decay*100)}"] = dict(floor=floor,decay=decay)
    for label,cover in cfg["stock"].items():
        tests["stock_"+label] = dict(cover=cover)
    return tests


def supply_and_rate(base, prod, stores, spec, sim):
    original = base["shared_inputs"]
    shared = original.copy()
    d = sim["demand"]
    stock = sim["inventory"]
    floor = spec.get("floor",d["lifecycle_factor_floor"])
    decay = spec.get("decay",d["late_age_weekly_multiplier"])
    age = shared[AGE]
    check(0 <= floor < 1 and 0 < decay <= 1,"Tail settings")
    # Lock the first 12 factors including the observed-window floor applied in Stage 5.
    if "floor" in spec or "decay" in spec:
        last = shared.loc[age.eq(11)].set_index(PAIR).age_factor
        late = age.gt(11)
        anchor = last.reindex(pd.MultiIndex.from_frame(shared.loc[late,PAIR])).to_numpy()
        shared.loc[late,"age_factor"] = np.maximum(floor,anchor * decay**(age[late].to_numpy()-11))
    check(shared.age_factor.gt(0).all(),"Invalid lifecycle")
    pd.testing.assert_series_equal(shared.age_factor[age<12],original.age_factor[age<12])
    # Factor tests freeze original supply. Only explicit cover scenarios change allocations.
    if spec.get("product"):
        shared["base_rate"] *= shared.style_id.map(prod.multiplier)
    if spec.get("store"):
        check(spec.get("product"),"Store adjustment requires product adjustment")
        shared["base_rate"] *= shared.store_id.map(stores.multiplier)
    check(shared.base_rate.gt(0).all(),"Missing multiplier")
    if "cover" in spec:
        opening, delivery = spec["cover"]
        check(opening>0 and delivery>=0,"Cover")
        rate = shared.base_rate if spec.get("adjust_supply") else original.base_rate
        due = [event["lifecycle_index"] for event in stock["receipts"]]
        shared["initial_stock"] = np.where(age.eq(0),np.ceil(rate*opening),0).astype("int64")
        shared["planned_receipts"] = np.where(age.isin(due),np.ceil(rate*delivery),0).astype("int64")
    return shared


def run_case(base, prod, stores, spec, sim, uniforms):
    tables = base.copy()
    shared = supply_and_rate(base,prod,stores,spec,sim)
    shared["uniform"] = uniforms
    if "alpha" in spec:
        plan = nb_plan(shared,base["fact_price_history"],sim,spec["alpha"])
    else:
        plan = simulate(shared,base["fact_price_history"],sim)
    tables["shared_inputs"] = shared
    integrate(tables,plan)
    return tables


def metrics(tables,match,cfg,spec):
    rows, distribution = measured(match,tables["fact_weekly_sales"].units_sold,cfg)
    totals = summary(tables)
    loss = tables["outcomes"].below_cost
    outcome = tables["outcomes"]
    fact = tables["fact_weekly_sales"]
    shared = tables["shared_inputs"]
    tail = shared[AGE].gt(11)
    late = fact.week_id.ge(23)
    floor = spec.get("floor",.2)
    totals.pop("price_types")
    totals.update(floor=floor,decay=spec.get("decay",.9),tail_weeks=int(tail.sum()),
                  hits=int((tail & shared.age_factor.eq(floor)).sum()),
                  tail_sales=int(fact.units_sold[tail].sum()),sales_w23_26=int(fact.units_sold[late].sum()),
                  late_unfilled=int(outcome.unfilled_units[late].sum()),
                  below_cost_styles=fact.style_id[loss].nunique(),loss_units=int(fact.units_sold[loss].sum()),
                  below_cost_profit=float(sum(outcome.gross_profit[loss])),
                  empty_pairs=int(tables["fact_inventory"].query("week_id==26").closing_stock_units.eq(0).sum()),
                  observed_matches=len(rows), scarcity_weeks=int(outcome.unfilled_units.gt(0).sum()))
    totals.update({"all_"+k:v for k,v in stats(fact.units_sold).items()})
    check(totals["supplied"]==totals["sold"]+totals["remaining"] and
          totals["unfilled"]==totals["demand"]-totals["sold"] and totals["below_cost_weeks"]==72,
          "Supply, sales or loss flags")
    return rows,dict(**totals,**distribution)


def paired_uniforms(seed, base, sim):
    uniform = draws(seed,base["shared_inputs"])
    if seed==sim["seed"]:
        np.testing.assert_array_equal(uniform,base["shared_inputs"].uniform)
    return uniform

def nb_plan(shared, offers, sim, alpha):
    """Post-launch NB2 sensitivity. At launch use the original Poisson draw."""
    from scipy.stats import nbinom, poisson
    plan = shared.merge(offers, on=KEY, validate="1:1").sort_values(KEY).reset_index(drop=True)
    check(alpha>0 and sim["demand"]["additional_promotion_multiplier"]==1, "NB2 scope")
    ratio = plan.offered_price.astype(float) / plan.regular_price.astype(float)
    mu = plan.base_rate * plan.age_factor * ratio**sim["demand"]["elasticity"]
    plan["expected_demand"] = mu
    shape = 1/alpha
    plan["demand_units"] = np.where(plan[AGE].eq(0),poisson.ppf(plan.uniform,mu),
        nbinom.ppf(plan.uniform,shape,shape/(shape+mu))).astype("int64")
    ledger = []
    for _, group in plan.groupby(PAIR,sort=False):
        opening = int(group.initial_stock.iloc[0])
        for row in group.itertuples():
            supply = opening + row.planned_receipts
            sold = min(row.demand_units,supply)
            ledger.append((opening,sold,supply-sold))
            opening = supply-sold
    plan[["opening_stock_units","units_sold","closing_stock_units"]] = ledger
    plan["units_received"] = plan.planned_receipts
    plan["units_returned"] = 0
    plan["other_stock_movements"] = 0
    plan["days_out_of_stock"] = pd.array([None]*len(plan),dtype="Int64")
    return plan
