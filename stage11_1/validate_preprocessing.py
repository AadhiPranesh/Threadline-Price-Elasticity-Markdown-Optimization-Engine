"""Verify persisted outputs, including all week transitions and the generator ledger."""
from .audit_existing_preprocessing import *

def split_stats():
    d=read(demand)
    rows=[]
    train=set()
    styles=set()
    val=set()
    dates=[]
    check('Assignments','every row in chronological interval',int((d.split!=np.select([d.week_start_date<cut,d.week_start_date<test],['TRAIN','VALIDATION'],'TEST')).sum()),(d.split==np.select([d.week_start_date<cut,d.week_start_date<test],['TRAIN','VALIDATION'],'TEST')).all(),'Demand week_start_date vs configured boundaries')
    for s in ['TRAIN','VALIDATION','TEST']:
        g=d[d.split==s]
        pairs=set(map(tuple,g[P].drop_duplicates().values))
        products=set(g.style_id)
        levels=np.round(1-np.exp(g.log_relative_price),3)
        multi=g.assign(depth=levels).groupby(P).depth.nunique()
        dates.append((g.week_start_date.min(),g.week_start_date.max()))
        rows.append(dict(split=s,records=len(g),share_pct=round(100*len(g)/len(d),3),
            start=dates[-1][0].date(),last_start=dates[-1][1].date(),weeks=g.week_start_date.nunique(),
            pairs=len(pairs),styles=len(products),pairs_in_train=len(train & pairs) if train else None,
            styles_in_train=len(styles & products) if train else None,new_styles_vs_train=len(products-styles) if train else None,
            pairs_in_validation=len(val & pairs) if val else None,simulated=len(g),observed=0,
            varying_pairs=int((multi>1).sum()),rounded_discount_levels=sorted(map(float,levels.unique())),
            zero_sales=int(g.units_sold.eq(0).sum()),lag_sales_missing=int(g.lag1_units_sold.isna().sum())))
        if s=='TRAIN': train,styles=pairs,products
        if s=='VALIDATION': val=pairs
    pd.DataFrame(rows).to_csv(rep/'Dataset_Split_Summary.csv',index=False)
    facts['splits']=rows
    check('Chronology','unique keys and disjoint weeks after calibration',dates,
        dates[0][1]+pd.Timedelta(days=6)<cut==dates[1][0] and dates[1][1]+pd.Timedelta(days=6)<test==dates[2][0] and not d.duplicated(K).any() and sum(r['records'] for r in rows)==len(d),'Dataset_Split_Summary.csv')
    check('Variation','within-pair variation each split',[r['varying_pairs'] for r in rows],all(r['varying_pairs'] for r in rows),'Offer ratios rounded to 0.001')
    check('Support','independent markdown timing', 'Fixed week 18 and 23 transitions','WARNING','stage05/pricing.price_schedule','Season effects confound sensitivity. Limit to scenario tests.')
    check('Overlap','warm and cold evaluation',[(r['pairs_in_train'],r['new_styles_vs_train']) for r in rows[1:]],'WARNING','Dataset_Split_Summary.csv','Report cold launch and continuing pairs separately.')
    allowed=set('category_name color fabric channel_type region season_name week_of_season lifecycle_week_index opening_stock_units log_relative_price lag1_units_sold lag1_discount_fraction lag1_days_out_of_stock lag1_comp_price_mean_inr'.split())
    check('Predictors','only known or lagged and finite when present',cfg['predictors'],
        set(cfg['predictors'])==allowed and cfg['target']=='units_sold' and d.units_sold.min()>=0 and not d.units_sold.isna().any() and not np.isinf(d.select_dtypes('number')).any().any() and not d[[c for c in allowed if not c.startswith('lag')]].isna().any().any(),'Demand Parquet and config')
    check('Target','unconstrained customer demand',f"{facts['censored']} sales capped below scenario draw",'WARNING','supporting/outcomes vs units_sold','Forecast realized sales. Never call this latent demand.')

def validate():
    state=load(rep/'audit.json')
    checks[:]=state['checks']
    facts.update(state['facts'])
    check('Frozen','same audited artifacts',state['hashes'],all(state['hashes'][p.name]==sha(p) for p in (md,base,hist,src/'manifest.json')),'audit.json')
    check('Copy','byte-identical optimization',sha(opt),sha(md)==sha(opt),'SHA256 vs Stage 11')
    for p,source in [(base,opt),(demand,opt)]:
        cols=[c for c in pq.read_schema(p).names if c!='split']
        diff=[]
        for i in range(0,len(cols),6):
            sub=cols[i:i+6]
            if not pq.read_table(p,columns=sub).equals(pq.read_table(source,columns=sub)): diff+=sub
        check('Payload-'+p.stem,'same ordered values and nulls',diff,not diff,'Arrow exact column comparison vs markdown')
    totals={}
    errors={}
    def verify(label,mask):
        errors[label]=errors.get(label,0)+int((~np.asarray(mask,dtype=bool)).sum())
    def count(label,mask):
        totals[label]=totals.get(label,0)+int(mask.sum())
    for s in pd.read_parquet(syn/'dim_season.parquet').season_id:
        t=pq.read_table(opt,filters=[('season_id','=',s)])
        for i,f in enumerate(t.schema):
            if pa.types.is_decimal(f.type): t=t.set_column(i,f.name,t.column(i).cast(pa.float64()))
        x=t.to_pandas().sort_values(P+['week_start_date']).reset_index(drop=True)
        del t
        w=x.week_of_season
        a=x.opening_stock_units
        b=x.closing_stock_units
        r=x.units_received
        u=x.units_sold
        off=x.offered_price
        reg=x.regular_price
        cost=x.unit_cost
        ratio=off/reg
        promo=x.has_active_promotion
        depth=np.select([w>=23,w>=18],[.5,.3],0.)
        verify('Benchmark',np.isclose(x.markdown_fraction,depth)&(x.is_baseline_md30_window==w.between(18,22))&(x.is_baseline_md50_window==(w>=23))&(x.is_baseline_markdown_window==(w>=18)))
        verify('Price',(reg>0)&(cost>0)&(off>0)&(off<=reg)&(abs(off-reg*(1-x.discount_fraction))<=.005001)&np.isclose(x.log_relative_price,np.log(ratio))&np.isclose(x.discount_fraction,np.where(promo,np.round(x.promo_discount_fraction*x.exposure_days/7,5),depth))&(x.price_type==np.select([promo,w>=18],['PROMOTIONAL','MARKDOWN'],'REGULAR')))
        verify('Context',(promo==x.promo_id.notna())&(promo==x.price_type.eq('PROMOTIONAL'))&(~promo|((w<18)&x.week_start_date.le(x.promo_end_date)&x.week_end_date.ge(x.promo_start_date)))&(x.comp_quote_count==3)&x.has_competitor_quote&np.isclose(x.comp_price_ratio_to_regular,x.comp_price_mean_inr/reg)&(x.is_online_channel==x.store_id.eq(1000))&(x.is_extrapolated_age==x.lifecycle_week_index.ge(12)))
        verify('Profit',np.isclose(u*off,x.net_revenue)&np.isclose(u*cost,x.total_cogs)&np.isclose(off-cost,x.unit_margin_at_offer_inr)&np.isclose(reg-cost,x.unit_margin_at_regular_inr)&((off<cost)==x.is_below_cost_offered_price)&((reg<cost)==x.is_below_cost_regular_price)&(((off<cost)&x.price_type.eq('REGULAR'))==x.is_below_cost_regular_offer))
        verify('Stock',(a+r-u==b)&(a+r==x.available_stock_units)&(a>=0)&(b>=0)&(r>=0)&(u>=0)&(x.units_returned==0)&(x.other_stock_movements==0)&(x.reported_units==u)&(x.zero_reported_units_flag==(u==0)))
        days=np.select([(a>0)&(b>0),(a+r)==0],[0,7],np.nan)
        verify('Duration',np.isclose(days,x.days_out_of_stock,equal_nan=True)&(np.isnan(days)==x.days_out_of_stock_missing_flag)&(x.stockout_regime==np.select([days==0,days==7,a>0],['IN_STOCK','FULL_WEEK_STOCKOUT','UNKNOWN_INTRA_WEEK_DEPLETED'],'UNKNOWN_INTRA_WEEK_RESTOCKED')))
        verify('Zero',x.zero_sales_category==np.select([u>0,a+r>0],['NON_ZERO_SALES','ZERO_SALES_AVAILABLE_STOCK'],'ZERO_SALES_FULL_STOCKOUT'))
        g=x.groupby(P,sort=False)
        first=g.cumcount()==0
        verify('Calendar',(first|g.week_start_date.diff().dt.days.eq(7))&(g.cumcount()==x.lifecycle_week_index)&((x.week_start_date-x.season_start_date).dt.days==7*(w-1))&(first|(a==x.lag1_closing_stock_units)))
        for c in x:
            if c.startswith('lag1_'): verify(c,np.isclose(x[c],g[c[5:]].shift(),rtol=0,atol=1e-10,equal_nan=True))
        def support(name):
            y=read(src/'supporting'/name/(s+'.parquet'))
            return x[K].merge(y,on=K,validate='1:1',how='left')
        h=support('shared_inputs')
        y=support('outcomes')
        e=sim['demand']['elasticity']
        verify('Generator',np.isclose(h.base_rate*h.age_factor*ratio**e,y.expected_demand,rtol=1e-11)&(e==-1.5)&(np.minimum(y.demand_units,a+r)==u)&(y.unfilled_units==y.demand_units-u)&np.isclose(y.gross_profit,x.net_revenue-x.total_cogs)&(h.planned_receipts==r))
        for label,mask in dict(censored=y.demand_units>u,discounted=ratio<1,below=off<cost,regular_below=reg<cost,regular_offer_below=(off<cost)&x.price_type.eq('REGULAR'),zero=u==0,blocked=a+r==0,unknown=np.isnan(days),promo=promo,online=x.is_online_channel,tail=x.is_extrapolated_age,md30=w.between(18,22),md50=w>=23,launch=first,negative=u<0).items():
            count(label,mask)
            if mask.any() and label+'_sample' not in facts:
                facts[label+'_sample']=x[mask].iloc[0].to_dict()
        for c in x:
            null=x[c].isna()
            if c.startswith('lag1_'): continue
            expected=~promo if c.startswith('promo') or c=='exposure_days' else x.is_online_channel if c in ('city_name','store_code') else np.isnan(days) if c=='days_out_of_stock' else False
            verify('MissingPatterns',null==expected)
        del x,g,y,h
    facts.update(totals)
    for name,n in errors.items():
        check(name,'0 mismatches',n,n==0,'validate_preprocessing.validate, six cohorts, all rows','Keep' if not n else 'Block release and reconcile source')
    split_stats()
    missing=[]
    for p,q in [(opt,md),(demand,opt)]:
        for c in pq.read_schema(p).names:
            after=pq.read_table(p,columns=[c])[c].null_count
            before=pq.read_table(q,columns=[c])[c].null_count if c!='split' else None
            reason='Unknown duration' if 'days_out' in c else 'Online has no physical mapping' if c in ('store_code','city_name') else 'No campaign exposure' if c.startswith('promo') or c=='exposure_days' else ''
            if c.startswith('lag1_'): reason='No prior week. '+reason
            missing.append(dict(dataset=p.stem,field=c,before=before,after=after,policy='Keep null. '+reason if after else 'Complete',source=q.stem if c!='split' else 'New assignment'))
    pd.DataFrame(missing).to_csv(rep/'Missing_Value_Treatment.csv',index=False)
    check('Nulls','no imputation',sum(m['after'] for m in missing),all(m['before']==m['after'] or m['field']=='split' for m in missing),'Missing_Value_Treatment.csv, total null cells across both files')
    check('Manifest','two exact outputs',len(load(out/'dataset_manifest.json')['files']),all(sha(p)==load(out/'dataset_manifest.json')['files'][p.name]['sha256'] for p in (opt,demand)),'dataset_manifest.json')
    save(rep/'verified.json',dict(facts=facts,checks=checks))

if __name__=='__main__':
    validate()
