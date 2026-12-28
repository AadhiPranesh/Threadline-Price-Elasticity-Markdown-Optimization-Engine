"""Descriptive summaries only. No fitting or alternate simulations."""
from .integrity import *
from .schema import G

def issues(x,losses,prod):
    x=x.join(prod[[G,'category_name','median_inr']],on='style_id')
    x['ratio']=x.price/100/x.median_inr
    x['affected']=x.cheap.gt(0)
    affected=x[x.affected]
    check(affected.price.lt(affected.cost).all() and affected.ratio.lt(1).all(),'Cost explanation')
    for key in [G,'store_id','category_name']:
        summary=[]
        for label,g in x.groupby(key):
            y=g[g.affected]
            prices=np.repeat(g.price.values,g.rows.values)/100
            summary.append({key:label,'pairs':len(g),'affected_pairs':len(y),'affected_styles':y.style_id.nunique(),
                'regular_weeks':g.regular.sum(),'regular_below_cost':g.cheap.sum(),'pct_of_regular':100*g.cheap.sum()/g.regular.sum(),
                'affected_pair_median_shop_to_style_ratio':y.ratio.median(),'min_inr':prices.min(),
                'weekly_median_inr':np.median(prices),'max_inr':prices.max()})
        csv('profile_'+key+'.csv',summary)
    def count(g):
        return dict(rows=len(g),styles=g.style_id.nunique(),pairs=len(g[P].drop_duplicates()),
            units=g.units_sold.sum(),loss_paise=-g.gross_profit.sum())
    breakdown={str(p):count(g) for p,g in losses.groupby('pct')}
    breakdown['all']=count(losses)
    pilot=pd.read_parquet(R/load(C['pilot'])['tables']['fact_weekly_sales'])
    base=pilot.groupby(P).units_sold.agg(rows='size',sold='sum').reset_index()
    matched=x.merge(base[P],validate='1:1')
    check(len(matched)==len(base),'Pilot matching')
    v=[]
    for name,b in [('pilot',base),('full_same_pairs',matched),('full',x)]:
        for key in P:
            groups=b.groupby(key)[['sold','rows']].sum()
            v.append(dict(sample=name,entity=key,count=len(groups),mean_rows=groups.rows.mean(),
                median_rows=groups.rows.median(),mean_sd=(groups.sold/groups.rows).std(ddof=0),
                median_pairs=b.groupby(key).size().median()))
    csv('variation.csv',v)
    group=x.groupby('style_id')[['unfilled','remaining']].sum()
    both=(group.unfilled>0)&(group.remaining>0)
    different=x[(x.remaining>0)&(x.unfilled==0)].merge(x[(x.unfilled>0)&(x.remaining==0)],on='style_id',suffixes=('_left','_short'))
    proof=different.iloc[0]
    out=dict(losses=breakdown,regular_observations=x.regular.sum(),regular_affected_pct=100*x.cheap.sum()/x.regular.sum(),
        affected_stores=affected.store_id.nunique(),affected_price_ratio=affected.ratio.describe().to_dict(),
        tail=x['tail'].sum(),floor=x.floor.sum(),weekly_min_inr=x.price.min()/100,
        weekly_median_inr=np.median(np.repeat(x.price.values,x.rows.values))/100,weekly_max_inr=x.price.max()/100,
        pairs_with_remaining=int(x.remaining.gt(0).sum()),pairs_with_unfilled=int(x.unfilled.gt(0).sum()),
        pairs_with_both=int(((x.remaining>0)&(x.unfilled>0)).sum()),styles_with_both=int(both.sum()),
        example=proof[['style_id','store_id_left','remaining_left','store_id_short','unfilled_short']].to_dict())
    write('issue_metrics.json',out)
    print(out)
