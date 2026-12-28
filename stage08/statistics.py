"""Use the seed-42 Stage 7 recommendation and the full six cohorts on the same definitions."""
import numpy as np
import pandas as pd
from .core import ROOT, BUILD, REPORT, PILOT, S, SPEC, ONLINE, N, AGE, COHORTS, get
from .season import PARTS, layer
from stage05.common import check


def collect(folder, pilot=False):
    pieces=[]
    quotes=[]
    for _,season in ([("pilot",None)] if pilot else COHORTS):
        def fetch(name):
            if pilot:
                return pd.read_parquet(ROOT/PILOT[name])
            return get(layer(name),name,season,folder)

        sales=fetch("fact_weekly_sales")
        fact=sales[["style_id","store_id",AGE,"units_sold"]].copy()
        fact["local_week"]=(sales.week_id-1)%N+1
        fact["revenue"]=(sales.net_revenue*100).astype("int64")
        fact["cogs"]=(sales.total_cogs*100).astype("int64")
        del sales
        prices=fetch("fact_price_history")
        for field in ["regular_price","offered_price","discount_fraction"]:
            fact[field]=prices[field].astype(float)
        fact["promo"]=prices.price_type.eq("PROMOTIONAL")
        del prices
        stock=fetch("fact_inventory")
        for field in ["opening_stock_units","closing_stock_units","units_received"]:
            fact[field]=stock[field]
        del stock
        result=fetch("outcomes")
        for field in ["below_cost","expected_demand","demand_units","unfilled_units"]:
            fact[field]=result[field]
        del result
        shared=fetch("shared_inputs")
        fact["floor_hit"]=shared.age_factor.eq(SPEC["floor"])
        fact["initial"]=shared.initial_stock
        del shared
        pieces.append(fact)
        quote=fetch("fact_competitor_price")
        quotes.append(quote.competitor_price.astype(float))
    return pd.concat(pieces,ignore_index=True),pd.concat(quotes,ignore_index=True)


def metrics(x,q):
    qty=x.units_sold
    tail=x[AGE].ge(12)
    end=x[x.local_week==N]
    supply=int(x.initial.sum()+x.units_received.sum())
    revenue=int(x.revenue.sum())
    cost=int(x.cogs.sum())
    profit=revenue-cost
    pairs=len(end)
    check(end.closing_stock_units.sum()+qty.sum()==supply,"Supply total")
    regular=x[x.discount_fraction==0]
    values=dict(active_weeks=len(x),pairs=pairs,styles=x.style_id.nunique(),shops=x.store_id.nunique(),
        physical_pairs=int(end.store_id.ne(ONLINE).sum()),online_pairs=int(end.store_id.eq(ONLINE).sum()),
        online_weeks=int(x.store_id.eq(ONLINE).sum()),age_mean=x[AGE].mean(),
        extrapolated_weeks=int(tail.sum()),floor_hits=int(x.floor_hit[tail].sum()),
        tail_floor_share=x.floor_hit[tail].mean(),discount_mean=x.discount_fraction.mean(),
        regular_weeks=len(regular),promo_weeks=int(x.promo.sum()),
        markdown_weeks=int((x.local_week>=18).sum()),regular_share=len(regular)/len(x),
        promo_share=x.promo.mean(),markdown_30_share=x.discount_fraction.eq(.30).mean(),
        markdown_50_share=x.discount_fraction.eq(.50).mean(),
        style_mean_sd=x.groupby("style_id").units_sold.mean().std(ddof=0),
        shop_mean_sd=x.groupby("store_id").units_sold.mean().std(ddof=0),
        initial=int(x.initial.sum()),receipts=int(x.units_received.sum()),supplied=supply,
        mean_opening=x.opening_stock_units.mean(),mean_closing=x.closing_stock_units.mean(),
        empty_end_pairs=int(end.closing_stock_units.eq(0).sum()),demand=int(x.demand_units.sum()),
        sold=int(qty.sum()),unfilled=int(x.unfilled_units.sum()),remaining=int(end.closing_stock_units.sum()),
        sell_through=qty.sum()/supply,unfilled_share=x.unfilled_units.sum()/x.demand_units.sum(),
        leftover_per_pair=end.closing_stock_units.mean(),below_cost_offers=int(x.below_cost.sum()),
        below_cost_share=x.below_cost.mean(),below_cost_styles=x.loc[x.below_cost,"style_id"].nunique(),
        below_cost_units=int(x.loc[x.below_cost,"units_sold"].sum()),
        below_cost_profit_inr=int((x.revenue-x.cogs)[x.below_cost].sum())/100,
        revenue_inr=revenue/100,cogs_inr=cost/100,gross_profit_inr=profit/100,
        margin_rate=profit/revenue if revenue>0 else None,competitor_records=len(q))
    for label,col in [("sales",qty),("demand",x.demand_units),("regular_price",x.regular_price),
                      ("offer",x.offered_price),("competitor_price",q)]:
        values.update({label+"_"+key:float(value) for key,value in dict(mean=col.mean(),
              median=col.median(),variance=col.var(ddof=0),sd=col.std(ddof=0),minimum=col.min(),
              p95=col.quantile(.95),p99=col.quantile(.99),maximum=col.max()).items()})
        if label in ["sales","demand"]:
            values[label+"_zero_share"]=float(col.eq(0).mean())
    for level in [0,.1,.15,.3,.5]:
        values[f"discount_{int(level*100)}_weeks"]=int(x.discount_fraction.eq(level).sum())
    return {k:v.item() if isinstance(v,np.generic) else v for k,v in values.items()}


def compare():
    pilot,rivals=collect(BUILD,True)
    reference=metrics(pilot,rivals)
    approved=pd.read_csv(ROOT/"reports/stage_07/candidate_comparison.csv")
    row=approved[(approved.seed==S["seed"]) & approved.candidate.eq("recommended")].iloc[0]
    for field in ["supplied","sold","remaining","unfilled","gross_profit_inr","sell_through"]:
        check(np.isclose(reference[field],row[field],rtol=0,atol=.001),"Pilot metric "+field)
    full,quotes=collect(BUILD)
    current=metrics(full,quotes)
    comparison=pd.DataFrame({"pilot_seed42":reference,"full_seed42":current})
    comparison["difference"]=comparison.full_seed42-comparison.pilot_seed42
    comparison.rename_axis("metric").to_csv(REPORT/"statistical_comparison.csv")
    ages=[]
    for source,frame in [("pilot",pilot),("full",full)]:
        a=frame.groupby(AGE).agg(rows=("units_sold","size"),sales=("units_sold","mean"),
            demand=("demand_units","mean"),expected=("expected_demand","mean"),
            discount=("discount_fraction","mean"),mean_closing=("closing_stock_units","mean"))
        a["share"]=a.rows/len(frame)
        ages.append(a.assign(scope=source).reset_index())
    pd.concat(ages).to_csv(REPORT/"lifecycle_comparison.csv",index=False)
    prod=get("synthetic","dim_product")
    groups=full.style_id.map(prod.set_index("style_id").product_group_name)
    detail=full.groupby(groups).agg(rows=("units_sold","size"),mean_units=("units_sold","mean"),
        demand=("demand_units","sum"),sold=("units_sold","sum"),unfilled=("unfilled_units","sum"),
        below_cost=("below_cost","sum"),revenue_paise=("revenue","sum"),cogs_paise=("cogs","sum"))
    detail["margin_rate"]=(detail.revenue_paise-detail.cogs_paise)/detail.revenue_paise.replace(0,np.nan)
    detail.rename_axis("product_group_name").to_csv(REPORT/"group_summary.csv")
    low=full[full.below_cost]
    low.groupby("discount_fraction").agg(offers=("units_sold","size"),
        styles=("style_id","nunique"),units=("units_sold","sum"),revenue_paise=("revenue","sum"),
        cogs_paise=("cogs","sum")).to_csv(REPORT/"below_cost_by_discount.csv")
    return current
