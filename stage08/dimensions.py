"""Full dimensions, frozen demand inputs and starting assortment."""
from decimal import Decimal
from statistics import median

import numpy as np
import pandas as pd

from stage05.common import PAIR, check, unique, rng
from stage05.dimensions import scenario_stores
from stage05.history import calendar_fields
from stage05.pricing import price_inputs, money
from stage07.effects import shrink
from .core import (CFG, S, REC, ROOT, N, ONLINE, COHORTS, GROUP, AGE, PILOT,
                   get, put, release)


def product_rates(sales,prices,weeks):
    rates=pd.read_parquet(ROOT/CFG["calibration"])
    unique(rates,[GROUP,AGE])
    cutoff=pd.Timestamp(S["demand"]["calibration_cutoff_exclusive"])
    check(rates.latest_week_end.lt(cutoff).all() and not rates.global_fallback.any(),"Calibration scope")
    samples=[]
    for i,w in enumerate(weeks):
        end=sales.launch+pd.Timedelta(weeks=i,days=6)
        keep=end.lt(cutoff)&prices[w].eq(0)&sales[w].ge(0)
        group=rates[rates[AGE]==i].set_index(GROUP)
        rows=sales.loc[keep,["style_id",GROUP]].copy()
        rows["units"]=sales.loc[keep,w]
        rows["end"]=end[keep]
        rows["expected"]=rows[GROUP].map(group.observed_mean)
        counts=rows.groupby(GROUP).units.agg(["size","mean"]).reindex(group.index)
        np.testing.assert_array_equal(counts["size"],group.group_count)
        np.testing.assert_allclose(counts["mean"],group.observed_mean,rtol=1e-13)
        samples.append(rows)
    evidence=pd.concat(samples,ignore_index=True)
    spec=REC["factor_settings"]["product"]
    factors=shrink(evidence,"style_id",sales.style_id.unique(),spec)
    factors[GROUP]=sales.drop_duplicates("style_id").set_index("style_id")[GROUP]
    check(factors.evidence.sum()==len(evidence) and factors.latest_end.dropna().lt(cutoff).all(),"Evidence")
    pilot=pd.read_csv(ROOT/"reports/stage_07/product_demand_factors.csv",
                      float_precision="round_trip").set_index("style_id")
    np.testing.assert_allclose(factors.loc[pilot.index,"multiplier"],pilot.multiplier,rtol=1e-13)
    put("supporting","calibration",rates)
    put("supporting","product_demand_factors",factors.reset_index())
    return dict(eligible_styles=int(factors.eligible.sum()),neutral_fallback=int((~factors.eligible).sum()),
                clipped=int(factors.clipped.sum()),eligible_observations=len(evidence),
                last_evidence=str(evidence.end.max().date()),rates_preserved=len(rates))


def calendars():
    mapping=pd.DataFrame(COHORTS,columns=["source_season_id","season_id"])
    unique(mapping,["source_season_id"])
    unique(mapping,["season_id"])
    codes=mapping.season_id
    season=pd.DataFrame({"season_id":codes,"season_name":codes.str[:2].map(
        {"SS":"Spring/Summer","AW":"Autumn/Winter"}),"season_year":2000+codes.str[-2:].astype(int)})
    check(S["calendar"]["anchor"]=="first_monday_of_january","Unsupported calendar anchor")
    january=pd.to_datetime(season.season_year.astype(str)+"-01-01")
    first_mondays=january+pd.to_timedelta((-january.dt.weekday)%7,unit="D")
    starts=first_mondays+pd.to_timedelta(codes.str.startswith("AW").astype(int)*N*7,unit="D")
    total=N*len(codes)
    weeks=calendar_fields(pd.DataFrame(dict(season_id=np.repeat(codes.to_numpy(),N),
        week_start_date=np.repeat(starts.to_numpy(),N)+pd.to_timedelta(
            np.tile(np.arange(N),len(codes))*7,unit="D"),week_id=np.arange(1,total+1),
        week_of_season=np.tile(np.arange(1,N+1),len(codes)))))
    season["start_date"]=weeks.week_start_date.iloc[::N].to_numpy()
    season["end_date"]=weeks.week_end_date.iloc[N-1::N].to_numpy()
    unique(season,["season_name","season_year"])
    check(weeks.week_start_date.dt.weekday.eq(0).all() and weeks.week_end_date.dt.weekday.eq(6).all()
          and season.season_name.notna().all() and weeks.groupby("season_id").size().eq(N).all(),"Calendar")
    put("supporting","season_mapping",mapping)
    put("synthetic","dim_season",season)
    put("synthetic","dim_season_week",weeks)
    return str(starts.min().date()),str(weeks.week_end_date.max().date())


def assortment(sales):
    physical=sales[PAIR+["season"]].copy()
    online=physical[["style_id","season"]].drop_duplicates().assign(store_id=ONLINE)
    check(ONLINE not in set(physical.store_id),"Online ID collision")
    pairs=pd.concat([physical,online],ignore_index=True).sort_values(PAIR).reset_index(drop=True)
    pairs["season_id"]=pairs.pop("season").map(CFG["cohorts"])
    unique(pairs,PAIR)
    unique(pairs,PAIR+["season_id"])
    cal=S["calendar"]
    pairs["launch_week"]=[rng(S,"launch",style,shop).integers(cal["launch_week_min"],cal["launch_week_max"]+1)
                          for style,shop in pairs[PAIR].itertuples(index=False,name=None)]
    pairs["pair_rank"]=np.arange(1,len(pairs)+1)
    return pairs


def prepare():
    sales,prices,_,weeks,_=release()
    factor_summary=product_rates(sales,prices,weeks)
    products=get("historical","dim_product")
    products[GROUP]=products.category_name.map(
        {label:group for group,labels in CFG["taxonomy"]["groups"].items() for label in labels})
    stores=scenario_stores(get("historical","dim_store"),S)
    pd.testing.assert_frame_equal(stores,pd.read_parquet(ROOT/PILOT["dim_store"]),check_exact=True)
    check(stores.loc[stores.store_id==ONLINE,["city_name","store_code"]].isna().all().all(),"Online nulls")
    put("synthetic","dim_store",stores)
    start,end=calendars()
    tables={"dim_product":products,"assortment":assortment(sales)}
    price_inputs(tables,prices,S)
    pairs=tables["assortment"]
    costs=tables["cost_inputs"].set_index("style_id")
    product=tables["dim_product"].set_index("style_id")
    scale=Decimal(str(S["price"]["scale_candidate"]))
    physical=pairs[pairs.store_id!=ONLINE].reset_index(drop=True)
    pd.testing.assert_frame_equal(physical[PAIR],prices[PAIR])
    check(physical.regular_price.tolist()==[money(Decimal(str(v))*scale,S) for v in prices.price],
          "Physical reference scaling")
    refs=physical.groupby("style_id").regular_price.apply(median)
    online=pairs[pairs.store_id==ONLINE].set_index("style_id")
    for style,row in product.iterrows():
        ratio=rng(S,"cost",style).triangular(*S["cost"]["triangular_cost_ratios"][row[GROUP]])
        check(costs.at[style,"cost_ratio"]==ratio and costs.at[style,"style_median_inr"]==refs[style]
              and money(refs[style]*Decimal(str(ratio)),S)==row.unit_cost>0
              and online.at[style,"regular_price"]==money(refs[style],S),"Price or cost")
    pilot=pd.read_parquet(ROOT/PILOT["dim_product"]).set_index("style_id")
    pd.testing.assert_frame_equal(product.loc[pilot.index],pilot,check_exact=True)
    pilot_pairs=pd.read_parquet(ROOT/PILOT["assortment"]).set_index(PAIR)
    pd.testing.assert_frame_equal(pairs.set_index(PAIR).loc[pilot_pairs.index,pilot_pairs.columns],
                                  pilot_pairs,check_exact=True)
    put("synthetic","dim_product",tables["dim_product"])
    put("supporting","cost_inputs",tables["cost_inputs"])
    put("supporting","assortment",pairs)
    return dict(styles=len(products),stores=len(stores),physical=len(physical),online=len(online),
        pairs=len(pairs),weekly_expected=int((N+1-pairs.launch_week).sum()),start=start,end=end,
        stable_costs=True,geography_preserved=True,pilot_pair_launch_and_price_match=True,**factor_summary)
