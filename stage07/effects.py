"""Historical evidence for pilot multipliers. No scenario outcomes enter the estimates."""
import pandas as pd
import numpy as np

from stage05.common import check
from .checks import AGE, GROUP, PAIR


def shrink(rows, entity, ids, spec):
    grouped = rows.groupby(entity).agg(evidence=("units","size"), observed=("units","sum"),
                                       expected=("expected","sum"), latest_end=("end","max"))
    table = grouped.reindex(sorted(ids))
    table["evidence"] = table.evidence.fillna(0).astype(int)
    table["raw_ratio"] = table.observed / table.expected
    valid = (table.evidence >= spec["minimum"]) & table.expected.gt(0)
    table["weight"] = (table.evidence / (table.evidence + spec["prior"])).where(valid,0.)
    adjusted = 1 + table.weight * (table.raw_ratio.fillna(1) - 1)
    table["multiplier"] = adjusted.clip(*spec["bounds"])
    table["clipped"] = adjusted.ne(table.multiplier)
    table["eligible"] = valid
    check(table.loc[~valid,"multiplier"].eq(1).all() and
          table.multiplier.between(*spec["bounds"]).all(),entity)
    return table


def factors(sales, prices, weeks, rates, cfg, cutoff):
    samples = []
    for i,col in enumerate(weeks):
        end = sales.launch + pd.Timedelta(weeks=i,days=6)
        eligible = end.lt(cutoff) & sales[col].ge(0) & prices[col].eq(0)
        part = sales.loc[eligible,PAIR+[GROUP]].copy()
        part[AGE] = i
        part["units"] = sales.loc[eligible,col]
        part["end"] = end.loc[eligible]
        samples.append(part)
    rows = pd.concat(samples,ignore_index=True)
    check(rows.end.max() < cutoff, "Calibration cutoff")
    # Use the raw comparable mean, before the simulator's positive lifecycle floor.
    means = rows.groupby([GROUP,AGE]).units.transform("mean")
    rows["expected"] = means
    rate = rows.groupby([GROUP,AGE]).units.mean()
    np.testing.assert_allclose(rate, rates.set_index([GROUP,AGE]).observed_mean.sort_index(),rtol=1e-12)
    product = shrink(rows,"style_id",sales.style_id.unique(),cfg["product"])
    group_map = sales.drop_duplicates("style_id").set_index("style_id")[GROUP]
    product[GROUP] = group_map
    check(product.evidence.sum()==len(rows),"Product evidence")
    # Condition each store's denominator on its actual product mix.
    rows["expected"] *= rows.style_id.map(product.multiplier)
    store = shrink(rows,"store_id",sales.store_id.unique(),cfg["store"])
    check(store.evidence.sum()==len(rows),"Store evidence")
    # Estimate excess count variance from pre-cutoff counts only, after mean adjustments.
    diagnostics = []
    for name,mu in [("group",means),("product",rows.expected),
                    ("product_store",rows.expected * rows.store_id.map(store.multiplier))]:
        for period, mask in [("launch",rows[AGE].eq(0)),("later",rows[AGE].gt(0))]:
            y = rows.loc[mask,"units"]
            m = mu[mask]
            alpha = (((y-m)**2-y).sum()/(m**2).sum())
            diagnostics.append(dict(effects=name,period=period,n=len(y),
                pearson=float(((y-m)**2/m).mean()),alpha=float(alpha)))
    return product,store,pd.DataFrame(diagnostics)


def pilot_factors(release, base, cfg, original, perturb=False):
    sales, prices, _, weeks, _ = release
    cutoff = pd.Timestamp(original["simulation"]["demand"]["calibration_cutoff_exclusive"])
    if perturb:
        sales, prices = sales.copy(), prices.copy()
        for i,col in enumerate(weeks):
            after = sales.launch + pd.Timedelta(weeks=i,days=6) >= cutoff
            sales.loc[after,col] = 999
            prices.loc[after,col] = 0
    product,store,diagnostics = factors(sales,prices,weeks,base["calibration"],cfg,cutoff)
    pilot = base["dim_product"].style_id
    product = product.loc[product.index.isin(pilot)].copy()
    online = original["simulation"]["stores"]["online_id"]
    store = store.reindex([*store.index,online])
    store.loc[online,["evidence","weight","eligible","multiplier","clipped"]] = [0,0.,False,1.,False]
    store["evidence"] = store.evidence.astype(int)
    store["eligible"] = store.eligible.astype(bool)
    store["clipped"] = store.clipped.astype(bool)
    store["active_in_pilot"] = store.index.isin(base["assortment"].store_id)
    check(len(product)==93 and len(store)==111 and store.loc[online,"multiplier"]==1,"Coverage")
    return product,store,diagnostics
