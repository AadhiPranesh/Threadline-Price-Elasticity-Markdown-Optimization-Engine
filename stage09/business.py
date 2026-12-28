"""Independent merchant-week, stock, demand and exact paise checks. No generator imports."""
from decimal import Decimal as Dec, ROUND_HALF_UP
from statistics import median
from scipy.stats import nbinom, poisson
from .history import raw
from .integrity import *
from .schema import A,G,H,U,S

def cents(x):
    return int((x*100).to_integral_value(rounding=ROUND_HALF_UP))
def money(x):
    return f'{Dec(int(x))/100:.2f}'
def part(n,s):
    layer=U if n in ['shared_inputs','outcomes','competitor_inputs'] else S
    frame=pq.read_table(D/layer/n/(s+'.parquet')).to_pandas(date_as_object=False)
    for c in ('regular_price','offered_price','net_revenue','total_cogs','gross_profit','reference_inr','competitor_price'):
        if c in frame: frame[c]=frame[c].map(cents)
    return frame
eq=np.testing.assert_array_equal
def parents():
    a=table('assortment',U).set_index(P).sort_index()
    b=raw('sales.csv').set_index(P).sort_index()
    prices=raw('price_discount_series.csv').set_index(P).sort_index()
    prod=table('dim_product').set_index('style_id').sort_index()
    hist=table('dim_product',H).set_index('style_id').sort_index()
    pd.testing.assert_frame_equal(hist,prod[hist.columns])
    stores=table('dim_store').set_index('store_id')
    online=stores.loc[1000]
    check(online.channel_type=='ONLINE' and pd.isna(online.store_code) and pd.isna(online.city_name)
          and stores.country_code.eq('IN').all(),'Online store')
    phys=stores.drop(1000)
    eq(phys.index,phys.store_code)
    check(phys.channel_type.eq('PHYSICAL').all() and set(phys.index)==set(b.index.get_level_values(1)),'Stores')
    eq(a.pair_rank,np.arange(1,len(a)+1))
    check(a.index.is_unique and a.launch_week.between(1,20).all(),'Assortment')
    physical=a.drop(1000,level=1)
    check(physical.index.equals(b.index),'Observed pairs')
    eq(physical.season_id,b.season.map(C['cohorts']))
    online=a.xs(1000,level=1)
    check(online.index.equals(prod.index),'Online styles')
    eq(online.season_id,b.groupby(level=0).season.first().map(C['cohorts']))
    eq(physical.regular_price.map(cents),prices.price.map(lambda v:cents(Dec(str(v))*Dec('19498.07'))))
    med=physical.groupby(level=0).regular_price.apply(median)
    inputs=table('cost_inputs',U).set_index('style_id').sort_index()
    eq(med,inputs.style_median_inr)
    eq(online.regular_price.map(cents),med.map(cents))
    prod['median_inr']=med.astype(float)
    prod['unit_cost']=prod.unit_cost.map(cents)
    eq(prod.unit_cost,[cents(v*Dec(str(q))) for v,q in zip(med,inputs.cost_ratio)])
    for g,(lo,mode,hi) in C['simulation']['cost']['triangular_cost_ratios'].items():
        check(inputs.loc[prod[G]==g].cost_ratio.between(lo,hi).all(),g)
    a.regular_price=a.regular_price.map(cents)
    weeks=table('dim_season_week').set_index('week_id').sort_index()
    eq(weeks.index,np.arange(1,157))
    eq(weeks.week_of_season,np.tile(np.arange(1,27),6))
    eq(weeks.season_id,np.repeat(list(C['cohorts'].values()),26))
    calendar=C['simulation']['calendar']
    check(calendar['anchor']=='first_monday_of_january' and calendar['weeks']==26,'Calendar contract')
    expected=[]
    for code in C['cohorts'].values():
        january=pd.Timestamp(year=2000+int(code[-2:]),month=1,day=1)
        anchor=january+pd.offsets.Week(weekday=0) if january.weekday() else january
        start=anchor+pd.Timedelta(weeks=26 if code.startswith('AW') else 0)
        expected.extend(pd.date_range(start,periods=26,freq='W-MON'))
    eq(weeks.week_start_date,pd.DatetimeIndex(expected))
    eq(weeks.week_end_date,weeks.week_start_date+pd.Timedelta(days=6))
    eq(weeks.calendar_year,weeks.week_start_date.dt.year)
    eq(weeks.calendar_month,weeks.week_start_date.dt.month)
    mapping=table('season_mapping',U).set_index('source_season_id').season_id.to_dict()
    check(mapping==C['cohorts'] and all(k==v for k,v in mapping.items()),'Source cohort identity')
    seasons=table('dim_season').set_index('season_id')
    for s,w in weeks.groupby('season_id'):
        label={'SS':'Spring/Summer','AW':'Autumn/Winter'}[s[:2]]
        check(seasons.loc[s,'season_year']==2000+int(s[-2:]) and seasons.loc[s,'season_name']==label,s)
        check(seasons.loc[s,'start_date']==w.week_start_date.min() and seasons.loc[s,'end_date']==w.week_end_date.max(),s)
    return a.reset_index(),prod,stores,weeks

def rivals(s,keys,prod,weeks):
    q=part('fact_competitor_price',s).merge(part('competitor_inputs',s),on='comp_price_id',validate='1:1')
    days=keys[['style_id','week_id']].drop_duplicates()
    check(len(q)==3*len(days) and len(q.merge(days))==len(q) and q.market_code.eq('IN').all() and
          q.currency_code.eq('INR').all() and q.competitor_name.isin(C['recommended']['competitors']).all(),'Quote coverage')
    eq(q.observed_date,q.week_id.map(weeks.week_start_date))
    check(q.discount.isin([0,.05,.10,.15,.20]).all(),'Quote discounts')
    med=table('cost_inputs',U).set_index('style_id').style_median_inr
    for firm,(tier,lo,hi) in C['recommended']['competitors'].items():
        v=q[q.competitor_name==firm]
        check(v.tier.eq(tier).all() and v.ratio.between(lo,hi).all() and v.groupby('style_id').ratio.nunique().eq(1).all(),'Tier')
        eq(v.competitor_style_ref,'SIM-'+firm[-1]+'-'+v.style_id.astype(str))
        eq(v.reference_inr,[cents(med.at[k]*Dec(str(r))) for k,r in zip(v.style_id,v.ratio)])
    eq(q.competitor_price,(q.reference_inr*(100-(q.discount*100).round().astype(int))+50)//100)
    return q

def cohort(s,i,a,prod,stores,weeks):
    x=part('fact_weekly_sales',s)
    for name in ['fact_price_history','fact_inventory','outcomes','shared_inputs']:
        z=part(name,s)
        x=x.merge(z,on=K+([A] if name=='shared_inputs' else []),validate='1:1')
    x=x.sort_values(K).reset_index(drop=True)
    sub=a[a.season_id==s]
    x=x.join(sub.set_index(P)[['regular_price','launch_week','pair_rank']],on=P,rsuffix='_base')
    w=x.week_id.map(weeks.week_of_season)
    check(x.week_id.map(weeks.season_id).eq(s).all() and len(x)==(27-sub.launch_week).sum() and
          w.ge(x.launch_week).all() and x.regular_price.gt(0).all(),'Active coverage')
    eq(x[A],w-x.launch_week)
    eq(x.regular_price,x.regular_price_base)
    eq(x.sales_id,(x.week_id-1)*len(a)+x.pair_rank)
    eq(x.inventory_id,x.sales_id)
    x['unit_cost']=x.style_id.map(prod.unit_cost)
    x[G]=x.style_id.map(prod[G])
    md=np.select([w>=23,w>=18],[50,30],0)
    pct=md.copy()
    promos=part('fact_promotion_style',s)
    campaigns=table('dim_promotion').set_index('promo_id')
    for j,c in enumerate(C['simulation']['promotions']['campaigns']):
        pid=2*i+j+1
        v=campaigns.loc[pid]
        week=c['first_week']+26*i
        check(v.start_date==weeks.loc[week,'week_start_date'] and v.end_date==weeks.loc[week,'week_end_date']
              and v.promo_type==c['type'] and v.promo_name==c['name'],'Campaign')
        mask=(x.week_id==week)&x[G].isin(c['eligible_groups'])&x.store_id.map(stores.channel_type).isin(c['eligible_channels'])
        u=promos[promos.promo_id==pid]
        check(len(u)==mask.sum()==len(u.merge(x.loc[mask,K],on=K,validate='1:1')) and u.exposure_days.eq(7).all()
              and u.promo_discount_fraction.astype(float).eq(c['discount_fraction']).all(),'Eligibility')
        pct[mask]=round(100*c['discount_fraction'])
    eq(x.markdown_fraction.astype(float),md/100)
    eq(x.discount_fraction.astype(float),pct/100)
    eq(x.price_type,np.select([md>0,pct>0],['MARKDOWN','PROMOTIONAL'],'REGULAR'))
    eq(x.offered_price,(x.regular_price*(100-pct)+50)//100)
    check(x.offered_price.gt(0).all(),'Nonpositive offer')
    rates=table('calibration',U).set_index([G,A])
    factors=table('product_demand_factors',U).set_index('style_id')
    cal=rates.reindex(pd.MultiIndex.from_arrays([x[G],x[A].clip(upper=11)])).reset_index(drop=True)
    base=cal.base_rate*x.style_id.map(factors.multiplier)
    age=np.maximum(.10,cal.age_factor*.90**(x[A]-11).clip(lower=0))
    mu=base*age*(x.offered_price/x.regular_price)**-1.5
    for u,v in [(base,x.base_rate),(age,x.age_factor),(mu,x.expected_demand)]:
        np.testing.assert_allclose(u,v,rtol=1e-13)
    alpha=C['recommended']['applied_settings']['alpha']
    for first in [True,False]:
        mask=x[A].eq(0)==first
        d=poisson(mu[mask]) if first else nbinom(1/alpha,1/(1+alpha*mu[mask]))
        y=x.demand_units[mask]
        check(((d.cdf(y-1)<x.uniform[mask])&(x.uniform[mask]<=d.cdf(y))).all(),'Draw brackets')
    eq(x.initial_stock,np.ceil(8*base)*x[A].eq(0))
    eq(x.planned_receipts,np.ceil(2*base)*x[A].isin([4,8]))
    eq(x.units_received,x.planned_receipts)
    eq(x.opening_stock_units,x.groupby(P).closing_stock_units.shift().fillna(x.initial_stock))
    available=x.opening_stock_units+x.units_received
    eq(x.units_sold,np.minimum(x.demand_units,available))
    eq(x.closing_stock_units,available-x.units_sold+x.other_stock_movements)
    eq(x.unfilled_units,x.demand_units-x.units_sold)
    check(x[['opening_stock_units','closing_stock_units','units_sold','unfilled_units']].ge(0).all().all()
          and x.days_out_of_stock.isna().all() and x.other_stock_movements.eq(0).all() and x.units_returned.eq(0).all(),'Balances')
    net=x.units_sold-x.units_returned
    eq(net,x.reported_units)
    eq(net.eq(0),x.zero_reported_units_flag)
    eq(net*x.offered_price,x.net_revenue)
    eq(net*x.unit_cost,x.total_cogs)
    eq(x.net_revenue-x.total_cogs,x.gross_profit)
    eq(x.below_cost,x.offered_price<x.unit_cost)
    x['pct']=pct
    return x,rivals(s,x,prod,weeks),promos

def examples(x,q,p,prod,stores,weeks):
    sold=x.units_sold.gt(0)
    physical=x.store_id.ne(1000)
    choices={'Regular':physical&sold&(x.pct==0)&~x.below_cost,
             'Promotion':physical&sold&x.price_type.eq('PROMOTIONAL')&x.units_received.gt(0),
             '30% markdown':physical&sold&(x.pct==30),'50% markdown':physical&sold&(x.pct==50),
             'Zero sales':physical&~sold&x.opening_stock_units.gt(0)&x.demand_units.eq(0),
             'Shortage':physical&x.unfilled_units.gt(0)&sold,
             'Regular below cost':sold&(x.pct==0)&x.below_cost,'Online':sold&~physical,
             'Competitor quote':sold&(x.pct==50)&x.style_id.gt(40)}
    rows=[]
    for label,mask in choices.items():
        y=x[mask].iloc[0]
        k,t,w=[y[c] for c in K]
        row=dict(example=label,layer=S,**{c:y[c] for c in K+[A,'sales_id','inventory_id','price_type','pct',
               'opening_stock_units','units_received','demand_units','units_sold','closing_stock_units','unfilled_units','below_cost']})
        row.update(prod.loc[k,['category_name','color','fabric',G]].to_dict())
        row.update(stores.loc[t].to_dict())
        row.update(weeks.loc[w,['season_id','week_of_season','week_start_date']].to_dict())
        for c in ['regular_price','offered_price','unit_cost','net_revenue','total_cogs','gross_profit']:
            row[c+'_inr']=money(y[c])
        exp=p[(p.style_id==k)&(p.store_id==t)&(p.week_id==w)]
        row['reported_units']=y.reported_units
        row['discount_fraction']=str(y.discount_fraction)
        row['promo_id']=None if exp.empty else exp.promo_id.item()
        row['market_code']='IN'
        row['campaign']=('No eligible campaign' if exp.empty else table('dim_promotion').set_index('promo_id').loc[exp.promo_id.item(),'promo_name'])
        row['exposure_days']=0 if exp.empty else exp.exposure_days.item()
        quotes=q[(q.style_id==k)&(q.week_id==w)]
        for v in quotes.itertuples():
            row[v.competitor_name+'_INR']=money(v.competitor_price)
            row[v.competitor_name+'_quote_id']=v.comp_price_id
        row['provenance']='Source style and descriptors, assumed channel and location, simulated calendar, prices, demand, stock and INR. Competitors fictional.'
        row['explanation']=f"Sell {y.units_sold} of {y.demand_units} requested. Stock {y.opening_stock_units} + {y.units_received} - {y.units_sold} = {y.closing_stock_units}. INR {money(y.net_revenue)} less {money(y.total_cogs)} gives {money(y.gross_profit)}."
        rows.append(row)
    h=pd.read_csv(O/'historical_trace.csv').iloc[0]
    original={c:h[c] for c in K+[A,'season_id','week_start_date','reported_units','reference_index','offer_index','discount_fraction','units_received']}
    original.update(table('dim_product',H).set_index('style_id').loc[h.style_id].to_dict())
    rows.append(dict(example='Original sale',layer=H,store_code=h.store_id,**original,
        provenance='sales.csv and price_discount_series.csv line 2. See historical_trace.csv for all 12 positions.',
        explanation='Signed source units. Offer index equals reference times one minus source discount. No monetary or inventory assumptions.'))
    frame=pd.DataFrame(rows)
    for col in list(frame.columns):
        if (col.endswith('_id') and col!='season_id') or col in ['store_code','week_of_season','units_received','pct','demand_units','closing_stock_units','opening_stock_units','unfilled_units','units_sold','exposure_days']:
            frame[col]=frame[col].astype('Int64')
    csv('record_traceability.csv',frame)

def audit():
    a,prod,stores,weeks=parents()
    totals=[]
    pairs=[]
    losses=[]
    for i,s in enumerate(C['cohorts'].values()):
        x,q,p=cohort(s,i,a,prod,stores,weeks)
        if not i: examples(x,q,p,prod,stores,weeks)
        x['reg']=x.pct.eq(0)
        x['cheap']=x.reg&x.below_cost
        x['floor_hit']=(x[A]>=12)&(x.age_factor==.10)
        x['tail']=x[A]>=12
        pairs.append(x.groupby(P).agg(rows=('week_id','size'),sold=('units_sold','sum'),unfilled=('unfilled_units','sum'),
            remaining=('closing_stock_units','last'),regular=('reg','sum'),cheap=('cheap','sum'),tail=('tail','sum'),
            floor=('floor_hit','sum'),price=('regular_price','first'),cost=('unit_cost','first')).reset_index())
        losses.append(x.loc[x.below_cost,P+['pct','units_sold','gross_profit']])
        counts=dict(season=s,weekly=len(x),online=int(x.store_id.eq(1000).sum()),quotes=len(q),exposures=len(p),
                 initial=x.initial_stock.sum(),receipts=x.units_received.sum(),demand=x.demand_units.sum(),sold=x.units_sold.sum(),
                 remaining=pairs[-1].remaining.sum(),unfilled=x.unfilled_units.sum(),
                 revenue=x.net_revenue.sum(),cogs=x.total_cogs.sum(),profit=x.gross_profit.sum())
        check(counts['initial']+counts['receipts']==counts['sold']+counts['remaining'] and
              counts['sold']+counts['unfilled']==counts['demand'],s)
        totals.append(counts)
        print('Verified',s,len(x),flush=True)
        del x,q,p
    csv('season_totals_paise.csv',totals)
    t=pd.DataFrame(totals).drop(columns='season').sum()
    inv={k:int(t[k]) for k in 'initial receipts demand sold remaining unfilled'.split()}
    inv.update(supply=inv['initial']+inv['receipts'],
               stock_difference=int(t.initial+t.receipts-t.sold-t.remaining),
               demand_difference=int(t.demand-t.sold-t.unfilled))
    check(list(inv.values())==[1662909,879981,2303243,2092775,450115,210468,2542890,0,0],'Reference quantities')
    finance={k:money(t[k]) for k in ['revenue','cogs','profit']}
    finance.update(scope='Synthetic scenario INR only',difference_paise=int(t.revenue-t.cogs-t.profit))
    check([t.revenue,t.cogs,t.profit]==[267353711694,145187280752,122166430942],'Financial reference')
    write('inventory_reconciliation.json',inv)
    write('financial_reconciliation.json',finance)
    check([t.weekly,t.online,t.quotes,t.exposures,len(a)]==[1848276,88296,393969,55139,112205],'Population')
    from .review import issues
    issues(pd.concat(pairs,ignore_index=True),pd.concat(losses,ignore_index=True),prod)
if __name__=='__main__':
    audit()
