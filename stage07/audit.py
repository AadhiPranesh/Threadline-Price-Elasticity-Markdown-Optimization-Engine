"""Independent checks for candidate-specific fields and their shared V7 parents."""
import numpy as np
import pandas as pd
from scipy.stats import poisson, nbinom

from stage05.common import check, unique, KEY, PAIR
from .checks import AGE
from .experiments import CHANGING
from .rivals import FIELDS


def validate_case(tables, base, spec, uniforms, sim, product, store):
    shared = tables["shared_inputs"]
    stock = tables["fact_inventory"]
    sales = tables["fact_weekly_sales"]
    result = tables["outcomes"]
    for name in CHANGING:
        frame = tables[name]
        check(frame.dtypes.equals(base[name].dtypes),f"Schema {name}")
        unique(frame, KEY)
        check(frame[KEY].equals(base[name][KEY]),f"Eligibility and references {name}")
    unique(stock,["inventory_id"])
    unique(sales,["sales_id"])
    check(sales[AGE].equals(base["fact_weekly_sales"][AGE]) and
          shared[AGE].equals(sales[AGE]), "Lifecycle clock")
    np.testing.assert_array_equal(shared.uniform,uniforms)
    check(stock.days_out_of_stock.isna().all() and stock.other_stock_movements.eq(0).all()
          and sales.units_returned.eq(0).all(),"Unknown availability or unexpected movement")
    check(shared.planned_receipts.eq(stock.units_received).all() and
          shared.initial_stock.ge(0).all() and stock.units_received.ge(0).all(), "Receipts")
    prior = stock.groupby(PAIR).closing_stock_units.shift()
    check(stock.opening_stock_units.eq(prior.fillna(shared.initial_stock)).all(),"Continuity")
    available = stock.opening_stock_units + stock.units_received
    check(stock.closing_stock_units.eq(available-sales.units_sold).all() and
          stock.closing_stock_units.ge(0).all() and sales.units_sold.ge(0).all() and
          sales.units_sold.eq(np.minimum(available,result.demand_units)).all() and
          result.unfilled_units.eq(result.demand_units-sales.units_sold).all(),"Weekly stock caps")
    check(sales.reported_units.eq(sales.units_sold).all() and
          sales.zero_reported_units_flag.eq(sales.units_sold.eq(0)).all(),"Reported units")
    p = tables["fact_price_history"].set_index(KEY).reindex(pd.MultiIndex.from_frame(shared[KEY])).reset_index()
    cost = sales.style_id.map(tables["dim_product"].set_index("style_id").unit_cost)
    check(sales.net_revenue.eq(sales.units_sold*p.offered_price).all() and
          sales.total_cogs.eq(sales.units_sold*cost).all() and
          result.gross_profit.eq(sales.net_revenue-sales.total_cogs).all() and
          result.below_cost.eq(p.offered_price<cost).all(),"Financial identity")
    b = base["shared_inputs"]
    age = shared[AGE]
    rate = b.base_rate.copy()
    if spec.get("product"):
        rate *= shared.style_id.map(product.multiplier)
    if spec.get("store"):
        rate *= shared.store_id.map(store.multiplier)
    np.testing.assert_allclose(shared.base_rate,rate,rtol=1e-13)
    if "cover" in spec:
        opening,receipt = spec["cover"]
        basis = rate if spec.get("adjust_supply") else b.base_rate
        np.testing.assert_array_equal(shared.initial_stock,np.ceil(opening*basis)*age.eq(0))
        np.testing.assert_array_equal(shared.planned_receipts,np.ceil(receipt*basis)*age.isin([4,8]))
    else:
        np.testing.assert_array_equal(shared.initial_stock,b.initial_stock)
        np.testing.assert_array_equal(shared.planned_receipts,b.planned_receipts)
    np.testing.assert_array_equal(shared.age_factor[age<12],b.age_factor[age<12])
    late = age.gt(11)
    lag = shared.groupby(PAIR).age_factor.shift()
    np.testing.assert_allclose(shared.age_factor[late],np.maximum(
        spec.get("floor",.2),lag[late]*spec.get("decay",.9)),rtol=1e-12)
    mu = rate*shared.age_factor*(p.offered_price.astype(float)/p.regular_price.astype(float))**sim["demand"]["elasticity"]
    np.testing.assert_allclose(mu,result.expected_demand,rtol=1e-13)
    # The saved count must be the smallest integer whose CDF reaches the common uniform.
    count = result.demand_units.to_numpy()
    lo,hi = poisson.cdf(count-1,mu),poisson.cdf(count,mu)
    if "alpha" in spec:
        use = age.gt(0).to_numpy()
        k = 1/spec["alpha"]
        prob = 1/(1+spec["alpha"]*mu[use])
        lo[use] = nbinom.cdf(count[use]-1,k,prob)
        hi[use] = nbinom.cdf(count[use],k,prob)
    check(((lo<uniforms)&(hi>=uniforms)).all(),"Demand CDF")
    return dict(schema_and_keys=True,valid_parents_and_dates=True,supply_and_receipts=True,
                stock_continuity=True,stock_limits=True,financials=True,below_cost_flags=True,
                common_draws=True,demand_quantiles=True,age_and_rate=True)


def provenance(base, folder, source):
    rules = pd.read_csv(source)
    rules = rules[rules.layer.eq("simulation")].copy()
    extra = []
    for table,fields in [("fact_competitor_price",FIELDS),
                         ("competitor_inputs",["comp_price_id","tier","ratio","reference_inr","discount"])]:
        for field in fields:
            direct = field in {"competitor_name","market_code","currency_code","ratio","tier","discount"}
            extra.append(dict(layer="simulation",table=table,attribute=field,
                provenance="Synthetic generated" if direct else "Derived from synthetic information",
                rule="Fictional style-week market quote. Stable style ratio, independent discount and Monday date."))
    rules = pd.concat([rules,pd.DataFrame(extra)],ignore_index=True)
    updates = {
        "base_rate":"Historical group launch proxy multiplied by configured product and optional store effects",
        "age_factor":"Stage 5 through age 11. Candidate decay and floor thereafter",
        "initial_stock":"Ex ante cover at launch using original or adjusted rate per case",
        "planned_receipts":"Fixed cover at ages 4 and 8 if active, set before demand",
        "expected_demand":"Adjusted base times age times price ratio raised to assumed elasticity",
        "demand_units":"Shared quantile, Poisson or specified post-launch NB2 sensitivity"}
    for name,rule in updates.items():
        rules.loc[rules.attribute.eq(name)&rules.table.isin(["shared_inputs","outcomes"]),"rule"]=rule
    unique(rules,["table","attribute"])
    for name,t in base.items():
        check(set(t)==set(rules.loc[rules.table.eq(name),"attribute"]),name)
    check(rules.rule.notna().all() and rules.provenance.notna().all(),"Incomplete provenance")
    rules.to_csv(folder/"attribute_provenance.csv",index=False)
    return len(rules)
