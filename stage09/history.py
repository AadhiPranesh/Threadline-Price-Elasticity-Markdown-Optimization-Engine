"""Compare full historical observations to the two wide files and event log."""
from .integrity import *
from .schema import H,U,A,G

def raw(name):
    return pd.read_csv(V/name,float_precision='round_trip').rename(columns={'external_code':'style_id','retail':'store_id'})
def audit():
    sales=raw('sales.csv').assign(sales_csv_line=lambda x:x.index+2).set_index(P).sort_index()
    prices=raw('price_discount_series.csv').assign(price_csv_line=lambda x:x.index+2).set_index(P).sort_index()
    check(sales.index.equals(prices.index) and sales.index.is_unique and len(sales)==106850,'Pair alignment')
    hist=table('panel',H).sort_values(P+[A]).reset_index(drop=True)
    cal=table('dim_season_week',H).set_index('week_id')
    check(hist.week_id.map(cal.season_id).eq(hist.season_id).all() and
          hist.week_id.map(cal.week_start_date).eq(hist.week_start_date).all(),'Historical calendar')
    for i in range(12):
        x=hist.iloc[i::12].set_index(P)
        check(x.index.equals(sales.index) and x[A].eq(i).all() and x.release_date.eq(sales.release_date).all()
              and x.season_id.eq(sales.season).all() and x.week_start_date.eq(pd.to_datetime(sales.release_date)+pd.Timedelta(weeks=i)).all(),'Historical keys')
        for left,right in [(x.reported_units,sales[str(i)]),(x.zero_reported_units_flag,sales[str(i)]==0),
                           (x.reference_index,prices.price),(x.discount_fraction,prices[str(i)]),
                           (x.offer_index,prices.price*(1-prices[str(i)]))]:
            np.testing.assert_array_equal(left,right)
    prod=table('dim_product',H).set_index('style_id')
    check(set(prod.index)==set(sales.index.get_level_values(0)),'Historical styles')
    for name in ['category','color','fabric']:
        np.testing.assert_array_equal(sales[name],sales.index.get_level_values(0).map(prod['category_name' if name=='category' else name]))
    stores=table('dim_store',H)
    check(set(stores.store_id)==set(sales.index.get_level_values(1)) and stores.store_id.eq(stores.store_code).all(),'Source codes')
    events=pd.concat([table(t,H) for t in ['receipt_events','unmatched_receipts']]).set_index('source_row').sort_index()
    r=raw('restocks.csv')
    pd.testing.assert_frame_equal(events[r.columns],r,check_names=False,check_exact=True)
    monday=pd.to_datetime(r.year.astype(str)+'-'+r.week.astype(str).str.zfill(2)+'-1',format='%G-%V-%u')
    elapsed=(monday-pd.to_datetime(r.join(sales.release_date,on=P).release_date)).dt.days
    flags=np.select([elapsed.isna(),elapsed<0,elapsed>=84],['unmatched_pair','before_launch','after_window'],'in_window')
    np.testing.assert_array_equal(events.alignment,flags)
    np.testing.assert_array_equal(events.week_start_date,monday)
    key=P+['week_start_date']
    total=r.assign(week_start_date=monday).groupby(key).qty.sum()
    np.testing.assert_array_equal(hist.units_received,total.reindex(pd.MultiIndex.from_frame(hist[key])))
    trace=hist[(hist.style_id==5)&(hist.store_id==36)].copy()
    for field,source in [('sales_csv_line',sales),('price_csv_line',prices)]:
        trace[field]=source.loc[(5,36),field]
    trace['source_column']=trace[A].astype(str)
    trace['sales_csv_units']=sales.loc[(5,36),list(map(str,range(12)))].values
    trace['price_csv_discount']=prices.loc[(5,36),list(map(str,range(12)))].values
    trace['price_csv_reference']=prices.loc[(5,36),'price']
    trace['restocks_csv_lines']=trace.week_start_date.map((events[(events.style_id==5)&(events.store_id==36)].reset_index()
        .groupby('week_start_date').source_row.apply(lambda s:' '.join(map(str,s+2)))))
    csv('historical_trace.csv',trace)
    prod=table('dim_product').set_index('style_id')
    cross={k:v for v,labels in C['taxonomy']['groups'].items() for k in labels}
    check(prod.category_name.map(cross).eq(prod[G]).all(),'Crosswalk')
    evidence=hist[(hist.week_start_date+pd.Timedelta(days=6)<pd.Timestamp('2019-05-06'))&(hist.discount_fraction==0)&(hist.reported_units>=0)].copy()
    evidence[G]=evidence.style_id.map(prod[G])
    evidence['end']=evidence.week_start_date+pd.Timedelta(days=6)
    rates=table('calibration',U).set_index([G,A]).sort_index()
    obs=evidence.groupby([G,A]).reported_units.agg(['size','mean'])
    np.testing.assert_array_equal(obs['size'],rates.group_count)
    np.testing.assert_allclose(obs['mean'],rates.observed_mean)
    np.testing.assert_allclose(rates.base_rate,rates.index.get_level_values(0).map(obs['mean'].xs(0,level=1)))
    np.testing.assert_allclose(rates.age_factor,np.maximum(.2,rates.observed_mean/rates.base_rate))
    np.testing.assert_array_equal(rates.latest_week_end,rates.index.get_level_values(1).map(evidence.groupby(A).end.max()))
    check(not rates.global_fallback.any() and rates.group_count.ge(30).all(),'Support threshold')
    f=table('product_demand_factors',U).set_index('style_id')
    evidence=evidence.join(obs['mean'],on=[G,A])
    exp=evidence.sort_values([A]+P).groupby('style_id').agg(n=('end','size'),actual=('reported_units','sum'),expected=('mean','sum'),latest=('end','max')).reindex(f.index)
    np.testing.assert_array_equal(f.evidence,exp.n.fillna(0))
    for k,v in [('observed','actual'),('expected','expected'),('latest_end','latest')]:
        np.testing.assert_array_equal(f[k],exp[v])
    w=np.where(f.evidence>=12,f.evidence/(f.evidence+30),0)
    np.testing.assert_allclose(f.multiplier,(1+w*(exp.actual/exp.expected-1)).fillna(1).clip(.55,1.80),rtol=1e-14)
    out=dict(weekly=len(hist),pairs=len(sales),receipts=len(events),styles=len(prod),stores=len(stores),seasons=hist.season_id.nunique(),
        zero=int((hist.reported_units==0).sum()),negative=int((hist.reported_units<0).sum()),eligible=len(evidence),
        missing_discount=int(hist.discount_fraction.isna().sum()),status='PASS')
    write('historical_reconciliation.json',out)
    print(out)
if __name__=='__main__':
    audit()
