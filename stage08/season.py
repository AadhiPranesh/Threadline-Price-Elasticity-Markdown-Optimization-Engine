"""Generate and check each cohort with Stage 5 pricing and Stage 7 demand."""
from decimal import Decimal
import gc

import numpy as np
import pandas as pd
from scipy.stats import nbinom, poisson

from stage05.common import KEY, PAIR, check, unique
from stage05.pricing import price_schedule
from stage05.integration import integrate
from stage07.checks import draws
from stage07.experiments import supply_and_rate, nb_plan
from stage07.rivals import competitors, check_rivals
from .core import (ROOT, CFG, S, REC, SPEC, N, ONLINE, COHORTS, AGE, GROUP,
                   BUILD, REPORT, read, save, get, put)

WEEKLY = ["fact_weekly_sales","fact_inventory","fact_price_history","shared_inputs","outcomes"]
PARTS = WEEKLY+["fact_promotion_style","fact_competitor_price","competitor_inputs"]
SUPPORT = {"shared_inputs","outcomes","competitor_inputs"}


def layer(name):
    return "supporting" if name in SUPPORT else "synthetic"


def parents():
    return {name:get(side,name) for side,names in [
        ("synthetic",["dim_product","dim_store","dim_season_week"]),
        ("supporting",["assortment","cost_inputs","product_demand_factors","calibration"])]
        for name in names}


def row_ids(table, pairs, total):
    rank=pairs.set_index(PAIR).pair_rank.reindex(pd.MultiIndex.from_frame(table[PAIR]))
    check(rank.notna().all(),"Pair identity")
    return (table.week_id.to_numpy()-1)*total+rank.to_numpy()


def batches(parent,index,pairs):
    """All stores for a style stay in one batch. Ranks are global."""
    season=COHORTS[index][1]
    check(pairs.season_id.eq(season).all(),"Wrong cohort")
    cal=parent["dim_season_week"]
    cal=cal[cal.season_id==season].copy()
    styles=pairs.style_id.unique()
    tables={"assortment":pairs,"dim_store":parent["dim_store"],"dim_season_week":cal}
    for name in ["dim_product","cost_inputs"]:
        tables[name]=parent[name][parent[name].style_id.isin(styles)]
    active=pairs[PAIR+["launch_week"]].merge(cal[["week_id","week_of_season"]],how="cross")
    active=active[active.week_of_season>=active.launch_week].sort_values(KEY).reset_index(drop=True)
    active[AGE]=active.week_of_season-active.launch_week
    check(len(active)==(N+1-pairs.launch_week).sum(),"Active count")
    price_schedule(tables,active,S)
    exposure=tables["fact_promotion_style"]
    for t in [tables["dim_promotion"],exposure]:
        t["promo_id"]+=index*len(S["promotions"]["campaigns"])
    total=len(parent["assortment"])
    exposure["promo_style_id"]=row_ids(exposure,pairs,total)
    # Reference draw stream is keyed by competitor and style. Each style has a single cohort.
    quotes,detail=competitors(tables,REC,S,S["seed"])
    ranks=pd.Index(sorted(parent["dim_product"].style_id))
    firms=list(REC["competitors"])
    quote_id=((quotes.week_id-1)*len(ranks)+ranks.get_indexer(quotes.style_id))*len(firms)
    quotes["comp_price_id"]=quote_id+quotes.competitor_name.map({n:i+1 for i,n in enumerate(firms)})
    detail["comp_price_id"]=quotes.comp_price_id
    tables["fact_competitor_price"]=quotes
    tables["competitor_inputs"]=detail
    check_rivals(quotes,detail,tables,REC,S)
    # Construct only the pre-demand inputs needed by the approved refinement.
    shared=active[KEY+[AGE]].copy()
    shared[GROUP]=shared.style_id.map(parent["dim_product"].set_index("style_id")[GROUP])
    shared["observed_age"]=shared[AGE].clip(upper=CFG["source"]["lifecycle_positions"]-1)
    rates=parent["calibration"].set_index([GROUP,AGE])
    shared=shared.join(rates[["base_rate","age_factor"]],on=[GROUP,"observed_age"],
                       validate="m:1").drop(columns=[GROUP,"observed_age"])
    shared.loc[shared.store_id.eq(ONLINE),"base_rate"]*=REC["online_multiplier"]
    factors=parent["product_demand_factors"].set_index("style_id")
    shared=supply_and_rate({"shared_inputs":shared},factors,None,SPEC,S)
    shared["uniform"]=draws(S["seed"],shared)
    tables["shared_inputs"]=shared
    plan=nb_plan(shared,tables["fact_price_history"],S,SPEC["alpha"])
    integrate(tables,plan)
    ids=row_ids(shared,pairs,total)
    tables["fact_weekly_sales"]["sales_id"]=ids
    tables["fact_inventory"]["inventory_id"]=ids
    return tables


def check_price(parent,index,tables):
    pairs=tables["assortment"]
    price=tables["fact_price_history"]
    exposure=tables["fact_promotion_style"]
    promotions=tables["dim_promotion"]
    cal=tables["dim_season_week"].set_index("week_id")
    mapped=price.join(pairs.set_index(PAIR)[["launch_week","regular_price"]],
                      on=PAIR,rsuffix="_parent",validate="m:1")
    week=price.week_id.map(cal.week_of_season)
    check(mapped.regular_price.eq(mapped.regular_price_parent).all() and
          week.ge(mapped.launch_week).all() and price.regular_price.gt(0).all(),"Offer parents")
    check(len(price)==(N+1-pairs.launch_week).sum(),"Price coverage")
    groups=price.style_id.map(parent["dim_product"].set_index("style_id")[GROUP])
    channels=price.store_id.map(parent["dim_store"].set_index("store_id").channel_type)
    check(groups.notna().all() and channels.notna().all(),"Product or store FK")
    expected=np.zeros(len(price))
    for event in S["policies"]["baseline"]["markdown_steps"]:
        expected[week>=event["from_week"]]=event["discount_fraction"]
    np.testing.assert_array_equal(price.markdown_fraction.astype(float),expected)
    reason=np.where(expected>0,"MARKDOWN","REGULAR").astype(object)
    unique(exposure,KEY)
    unique(exposure,["promo_style_id"])
    unique(promotions,["promo_id"])
    campaigns=S["promotions"]["campaigns"]
    check(len(campaigns)==len(promotions) and exposure.promo_id.isin(promotions.promo_id).all(),"Campaign FK")
    for j,c in enumerate(campaigns):
        pid=index*len(campaigns)+j+1
        row=promotions.set_index("promo_id").loc[pid]
        first,last=c["first_week"],c["last_week"]
        check(row.start_date==cal.loc[cal.week_of_season==first,"week_start_date"].item() and
              row.end_date==cal.loc[cal.week_of_season==last,"week_end_date"].item() and
              row.promo_name==c["name"] and row.promo_type==c["type"],"Campaign identity")
        eligible=week.between(first,last)&groups.isin(c["eligible_groups"])&channels.isin(c["eligible_channels"])
        check((expected[eligible]==0).all(),"Stacking")
        rows=exposure[exposure.promo_id.eq(pid)]
        pd.testing.assert_frame_equal(rows[KEY].reset_index(drop=True),price.loc[eligible,KEY].reset_index(drop=True))
        check(rows.exposure_days.eq(7).all() and
              rows.promo_discount_fraction.astype(float).eq(c["discount_fraction"]).all(),"Promo depth")
        expected[eligible]=c["discount_fraction"]
        reason[eligible]="PROMOTIONAL"
    np.testing.assert_array_equal(reason,price.price_type)
    np.testing.assert_array_equal(expected,price.discount_fraction.astype(float))
    check((expected>=0).all() and (expected<1).all() and price.offered_price.gt(0).all(),"Price bounds")
    # Independently check half-up money using integer paise and whole percentages.
    cents=np.fromiter((int(x*100) for x in price.regular_price),dtype=np.int64)
    offered=np.fromiter((int(x*100) for x in price.offered_price),dtype=np.int64)
    pct=np.rint(expected*100).astype(int)
    np.testing.assert_allclose(pct,expected*100)
    np.testing.assert_array_equal(offered,(cents*(100-pct)+50)//100)
    return week-mapped.launch_week


def validate(parent,index,t):
    pairs=t["assortment"]
    sh,inv,sales,out=[t[n] for n in ("shared_inputs","fact_inventory","fact_weekly_sales","outcomes")]
    price=t["fact_price_history"]
    age=check_price(parent,index,t)
    for name in WEEKLY:
        unique(t[name],KEY)
        check(t[name][KEY].equals(price[KEY]),"Weekly alignment "+name)
    for table,field in [(inv,"inventory_id"),(sales,"sales_id"),(t["fact_promotion_style"],"promo_style_id")]:
        unique(table,[field])
        np.testing.assert_array_equal(table[field],row_ids(table,pairs,len(parent["assortment"])))
    check(sh[AGE].eq(age).all() and sales[AGE].eq(age).all(),"Age")
    rate=parent["calibration"].set_index([GROUP,AGE])
    group=sh.style_id.map(parent["dim_product"].set_index("style_id")[GROUP])
    idx=pd.MultiIndex.from_arrays([group,age.clip(upper=11)])
    ref=rate.reindex(idx).reset_index(drop=True)
    factor=sh.style_id.map(parent["product_demand_factors"].set_index("style_id").multiplier)
    np.testing.assert_allclose(sh.base_rate,ref.base_rate*factor,rtol=1e-13)
    first=age.lt(12)
    np.testing.assert_array_equal(sh.age_factor[first],ref.age_factor[first])
    np.testing.assert_allclose(sh.age_factor[~first],np.maximum(SPEC["floor"],
        sh.groupby(PAIR).age_factor.shift()[~first]*SPEC["decay"]),rtol=1e-13)
    opening,delivery=SPEC["cover"]
    np.testing.assert_array_equal(sh.initial_stock,np.ceil(sh.base_rate*opening)*age.eq(0))
    np.testing.assert_array_equal(sh.planned_receipts,np.ceil(sh.base_rate*delivery)*age.isin([4,8]))
    check(sh.planned_receipts.eq(inv.units_received).all() and inv.units_received.ge(0).all(),"Receipts")
    check(inv.other_stock_movements.eq(0).all() and sales.units_returned.eq(0).all() and
          inv.days_out_of_stock.isna().all(),"Movements and daily status")
    prev=inv.groupby(PAIR).closing_stock_units.shift()
    check(inv.opening_stock_units.eq(prev.fillna(sh.initial_stock)).all(),"Continuity")
    avail=inv.opening_stock_units+inv.units_received
    check(inv.opening_stock_units.ge(0).all() and inv.closing_stock_units.ge(0).all() and
          sales.units_sold.ge(0).all() and inv.closing_stock_units.eq(avail-sales.units_sold).all()
          and sales.units_sold.eq(np.minimum(avail,out.demand_units)).all()
          and out.unfilled_units.eq(out.demand_units-sales.units_sold).all(),"Stock limit")
    check(sales.reported_units.eq(sales.units_sold).all() and
          sales.zero_reported_units_flag.eq(sales.reported_units.eq(0)).all(),"Simulated units")
    cost=sales.style_id.map(parent["dim_product"].set_index("style_id").unit_cost)
    check(sales.net_revenue.eq(price.offered_price*sales.units_sold).all() and
          sales.total_cogs.eq(cost*sales.units_sold).all() and
          out.gross_profit.eq(sales.net_revenue-sales.total_cogs).all() and
          out.below_cost.eq(price.offered_price<cost).all(),"Finance")
    mu=sh.base_rate*sh.age_factor*(price.offered_price.astype(float)/price.regular_price.astype(float))**S["demand"]["elasticity"]
    np.testing.assert_allclose(mu,out.expected_demand,rtol=1e-13)
    count=out.demand_units.to_numpy()
    u=sh.uniform.to_numpy()
    check(((u>0)&(u<1)).all(),"Random quantile")
    for mask,dist in [(age.eq(0),poisson(mu[age.eq(0)])),
                      (age.gt(0),nbinom(1/SPEC["alpha"],1/(1+SPEC["alpha"]*mu[age.gt(0)])))]:
        check(((dist.cdf(count[mask]-1)<u[mask])&(u[mask]<=dist.cdf(count[mask]))).all(),"Count draw")
    terminal=inv.loc[inv.week_id.eq((index+1)*N),"closing_stock_units"].sum()
    supplied=sh.initial_stock.sum()+sh.planned_receipts.sum()
    check(supplied==sales.units_sold.sum()+terminal,"Terminal stock")
    return dict(rows=len(sh),pairs=len(pairs),quotes=len(t["fact_competitor_price"]),
                promo_rows=len(t["fact_promotion_style"]),supplied=int(supplied),
                sold=int(sales.units_sold.sum()),remaining=int(terminal),unfilled=int(out.unfilled_units.sum()))


def replay(parent,index,pairs,tables):
    # Repeat a whole-style sample in smaller reversed batches. Distinct subsets
    # test the effect of order on dates, uniforms, stocks, amounts, and competitor streams.
    styles=pairs.style_id.unique()[::41]
    tested=0
    for part in np.array_split(styles[::-1],2):
        sample=pairs[pairs.style_id.isin(part)].iloc[::-1]
        replayed=batches(parent,index,sample)
        for name in PARTS:
            f=tables[name]
            if name=="competitor_inputs":
                mask=tables["fact_competitor_price"].style_id.isin(part)
            else:
                mask=f.style_id.isin(part)
            expected=f[mask]
            order=["comp_price_id"] if "comp_price_id" in f else KEY
            pd.testing.assert_frame_equal(expected.sort_values(order).reset_index(drop=True),
                replayed[name].sort_values(order).reset_index(drop=True),check_exact=True)
        tested+=len(replayed["shared_inputs"])
    return tested


def generate():
    parent=parents()
    pairs=parent["assortment"]
    promotions=[]
    totals={}
    for index,(_,season) in enumerate(COHORTS):
        subset=pairs[pairs.season_id==season]
        print(season,len(subset),"pairs",flush=True)
        tables=batches(parent,index,subset)
        result=validate(parent,index,tables)
        result["replayed_weekly_rows"]=replay(parent,index,subset,tables)
        promotions.append(tables["dim_promotion"])
        for name in PARTS:
            put(layer(name),name,tables[name],season)
        totals[season]=result
        save(REPORT/"season_progress.json",totals)
        print(season,"PASS",result,flush=True)
        del tables
        gc.collect()
    master=pd.concat(promotions,ignore_index=True)
    unique(master,["promo_id"])
    put("synthetic","dim_promotion",master)
    check(sum(t["rows"] for t in totals.values())==(N+1-pairs.launch_week).sum(),"Global count")
    return totals
