"""One fictional offer per active style, merchant week and competitor in India."""
from decimal import Decimal
import pandas as pd

from stage05.common import rng, check, unique
from stage05.pricing import money

FIELDS = ["comp_price_id","style_id","week_id","competitor_name","competitor_style_ref",
          "market_code","competitor_price","currency_code","observed_date"]


def competitors(base, cfg, sim, seed):
    active = base["fact_price_history"][["style_id","week_id"]].drop_duplicates()
    active = active.sort_values(["style_id","week_id"])
    medians = base["cost_inputs"].set_index("style_id").style_median_inr
    dates = base["dim_season_week"].set_index("week_id").week_start_date
    rows, audit = [], []
    for name,(tier,lo,hi) in cfg["competitors"].items():
        for style,group in active.groupby("style_id"):
            stream = rng({"seed":seed},"fictional",name,style)
            ratio = stream.uniform(lo,hi)
            reference = money(medians.at[style]*Decimal(str(ratio)),sim)
            for week in group.week_id:
                promo = stream.random() < cfg["rival_probability"]
                depth = float(stream.choice(cfg["rival_discounts"])) if promo else 0.
                price = money(reference*(1-Decimal(str(depth))),sim)
                identity = len(rows)+1
                rows.append((identity,style,week,name,f"SIM-{name[-1]}-{style}",
                             sim["country_code"],price,sim["currency_code"],dates.at[week]))
                audit.append((identity,tier,ratio,reference,depth))
    fact = pd.DataFrame(rows,columns=FIELDS)
    detail = pd.DataFrame(audit,columns=["comp_price_id","tier","ratio","reference_inr","discount"])
    return fact,detail


def check_rivals(fact, detail, base, cfg, sim):
    check(list(fact)==FIELDS,"Competitor schema")
    unique(fact,["comp_price_id"])
    unique(fact,["style_id","week_id","competitor_name","market_code"])
    joined = fact.merge(detail,on="comp_price_id",validate="1:1")
    active = set(base["fact_price_history"][["style_id","week_id"]].itertuples(index=False,name=None))
    check(len(joined)==len(fact)==len(detail)==len(active)*len(cfg["competitors"]),"Rival rows")
    medians = base["cost_inputs"].set_index("style_id").style_median_inr
    dates = base["dim_season_week"].set_index("week_id")
    check(joined.observed_date.eq(joined.week_id.map(dates.week_start_date)).all() and
          joined.market_code.eq("IN").all() and joined.currency_code.eq("INR").all(),"Competitor context")
    check(joined.competitor_price.gt(0).all() and joined.discount.between(0,1,inclusive="left").all()
          and joined.discount.isin([0]+cfg["rival_discounts"]).all(),"Competitor price range")
    check(set(joined.competitor_name)==set(cfg["competitors"]),"Fictional names")
    for name, rows in joined.groupby("competitor_name"):
        tier,lo,hi = cfg["competitors"][name]
        check(set(rows[["style_id","week_id"]].itertuples(index=False,name=None))==active,"Coverage")
        check(rows.tier.eq(tier).all() and rows.ratio.between(lo,hi).all(),"Tier bounds")
        check(rows.groupby("style_id")[["reference_inr","ratio","competitor_style_ref"]].nunique().eq(1).all().all(),
              "Unstable competitor reference")
        check(rows.competitor_style_ref.nunique()==len(medians),"Style references")
    for row in joined.itertuples():
        ref = money(medians.at[row.style_id]*Decimal(str(row.ratio)),sim)
        check(row.reference_inr==ref and row.competitor_price==money(ref*(1-Decimal(str(row.discount))),sim),
              "Competitor arithmetic")
    return dict(rows=len(fact),active_style_weeks=len(active),styles=fact.style_id.nunique(),
                offers_on_discount=int(joined.discount.gt(0).sum()),
                by_tier=joined.groupby("tier").discount.agg(["size","mean","max"]).to_dict("index"),
                share_discounted_w23_26=float(joined.loc[joined.week_id>=23,"discount"].gt(0).mean()),
                positive_prices=True,stable_reference=True,unique_keys=True,valid_dates=True,
                synthetic_only=True,used_by_demand=False)
