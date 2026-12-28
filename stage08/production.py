"""Stage 8 weekly policy variant. Run python -B -m stage08.production from the project root."""
import argparse
import gc
import json
import hashlib
import shutil
import zipfile
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.csv as acsv
import pyarrow.parquet as pq
from scipy.stats import nbinom, wasserstein_distance

from stage05.integration import integrate
from stage08.core import ROOT, FINAL as SRC, S, SPEC as spec, CFG, get, guard
from stage08.season import batches, check_price, row_ids, layer, PARTS
from stage08.prepare_stockout import derive, read_csv

OUT=ROOT/'reports/production_integration'
C=OUT/'candidate'
R='units_received'
P=['style_id','store_id']
K=P+['week_id']
A='lifecycle_week_index'
G='category_name'
Y='units_sold'
T='week_start_date'
cut=pd.Timestamp(S['demand']['calibration_cutoff_exclusive'])
SEED=42
tests=[]
def check(label,ok,info,warn=False):
    tests.append([label,('WARN' if warn else 'PASS') if ok else 'FAIL',str(info)])
    pd.DataFrame(tests,columns=['check','status','evidence']).to_csv(OUT/'Validation.csv',index=False)
    if not ok:raise ValueError(label,info)

def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def history():
    pairs=get('supporting','assortment',folder=SRC)
    cal=get('synthetic','dim_season_week',folder=SRC)
    d=pairs.merge(cal,left_on=['season_id','launch_week'],right_on=['season_id','week_of_season'],validate='m:1')
    assert len(d)==112205 and not d.duplicated(P).any()
    train=d.loc[d[T]<cut,P]
    h=pd.read_parquet(SRC/'historical/panel.parquet',columns=P+[T,A,'reported_units','discount_fraction','units_received','season_id'],filters=[(T,'<',cut.date())])
    h[T]=pd.to_datetime(h[T])
    h=h.merge(train,on=P,validate='m:1').merge(pd.read_parquet(SRC/'historical/dim_product.parquet')[[P[0],G]],validate='m:1',on=P[0])
    h=h.rename(columns={'reported_units':Y}).sort_values(P+[A]).reset_index(drop=True)
    raw=pd.read_csv(ROOT/'visuelle2/sales.csv',usecols=['external_code','retail',*map(str,range(12))]).set_index(['external_code','retail'])
    ix=raw.index.get_indexer(pd.MultiIndex.from_frame(h[P]))
    check('Observed lineage',min(ix)>=0 and np.array_equal(raw[[str(i) for i in range(12)]].values[ix,h[A]],h[Y]) and not h.duplicated(P+[A]).any() and (h[T]+pd.Timedelta(days=6)<cut).all(),[len(h),h[T].max(),h[Y].lt(0).sum()])
    return h
def historical():
    h=history()
    raw=pd.read_csv(ROOT/'visuelle2/restocks.csv').rename(columns={'external_code':'style_id','retail':'store_id'})
    raw[T]=pd.to_datetime(raw.year.astype(str)+'-'+raw.week.astype(str).str.zfill(2)+'-1',format='%G-%V-%u')
    aligned=raw[raw[T]<cut].groupby(P+[T]).qty.agg(['size','sum']).reset_index()
    h=h.merge(aligned,on=P+[T],how='left',validate='1:1').sort_values(P+[A]).reset_index(drop=True)
    check('Raw receipt reconciliation',np.allclose(h[R].astype(float),h['sum'],equal_nan=True) and h[T].max()<cut and not h.duplicated(P+[A]).any(),[len(raw),len(h),int(h['size'].sum()),h[R].count()])
    h['previous']=h.groupby(P)[Y].shift()
    h['next_report']=h.groupby(P)[Y].shift(-1)
    h['receipt']=h[R].notna()
    post=h[h[A]>0].copy()
    pos=post[post.receipt].copy()
    pos['gap']=pos.groupby(P)[A].diff()
    post['gap']=pos.gap
    rows=[]
    def add(scope,k,g):
        q=g[R].dropna().astype(float)
        pair=g.groupby(P).receipt.sum()
        rows.append(dict(scope=scope,group=k,observations=len(g),pairs=len(pair),receipt_pairs=int((pair>0).sum()),
            positive_pair_weeks=len(q),rate_pct=100*len(q)/len(g),units=q.sum(),mean_quantity=q.mean(),p25=q.quantile(.25),median=q.median(),p75=q.quantile(.75),p90=q.quantile(.9),p95=q.quantile(.95),max_quantity=q.max(),
            avg_receipt_weeks_per_pair=pair.mean(),mean_interval=g.gap.mean() if 'gap' in g and g.gap.notna().any() else np.nan,median_interval=g.gap.median() if 'gap' in g and g.gap.notna().any() else np.nan,
            mean_reported=g[Y].mean(),prior_receipt=g.loc[g.receipt,'previous'].mean(),prior_no_receipt=g.loc[~g.receipt,'previous'].mean(),
            sales_with_receipt=g.loc[g.receipt,Y].mean(),sales_without_receipt=g.loc[~g.receipt,Y].mean(),
            following_receipt=g.loc[g.receipt,'next_report'].mean(),following_no_receipt=g.loc[~g.receipt,'next_report'].mean()))
    for age,g in h.groupby(A):add('age',age,g)
    add('post_launch','all',post)
    for label,a,b in [('early',1,4),('middle',5,8),('late',9,11)]:add('window',label,post[post[A].between(a,b)])
    for k,v in pos[R].value_counts().sort_index().items():rows.append(dict(scope='receipt_quantity',group=k,observations=v))
    for key in [G,'store_id']:
        for k,g in post.groupby(key):add(key,k,g)
    for k,v in pos.gap.value_counts().sort_index().items():rows.append(dict(scope='interval_weeks',group=k,observations=v))
    for k,v in post.groupby(P).receipt.sum().value_counts().sort_index().items():rows.append(dict(scope='receipt_weeks_per_pair',group=k,observations=v))
    pd.DataFrame(rows).to_csv(OUT/'Historical_Replenishment_Analysis.csv',index=False)
    check('Observed allocation ambiguity',True,'Age 0 is a recorded receipt, not identifiable opening stock. Missing receipt indicates no aligned record. Historical stockouts and lead times are unknown.',True)
    return h

def fit(h,start):
    # Freeze all policy parameters before season launch, capped at end of training.
    stop=min(start,cut)
    z=h[h[T]+pd.Timedelta(days=6)<stop]
    good=z[(z[Y]>=0)&(z.discount_fraction==0)]
    deliveries=z[(z[A]>0)&z.receipt]
    assert len(deliveries)>0 and len(good)>0
    # Cat x age mean shrinks to each pooled age with sqrt(sample) pseudo-observations.
    pool=good.groupby(A)[Y].mean().reindex(range(12)).ffill()
    ng=good.groupby(A).size().reindex(range(12),fill_value=0)
    rate=good.groupby([G,A])[Y].agg(['sum','size'])
    qty=deliveries.groupby(G)[R].agg(['size','median',lambda s:s.quantile(.75)])
    q=(deliveries[R].median(),deliveries[R].quantile(.75))
    out={}
    for k in list(z[G].unique())+[None]:
        v=rate.loc[k].reindex(range(12),fill_value=0) if k in rate.index.levels[0] else pd.DataFrame({'sum':np.zeros(12),'size':np.zeros(12)})
        w=np.sqrt(np.maximum(ng,1))
        a=((v['sum']+w*pool)/(v['size']+w)).to_numpy()
        prior=np.r_[a,np.maximum(.1*a[0],a[-1]*.9**np.arange(1,15))]
        if k in qty.index:
            n,med,p75=qty.loc[k]
            weight=n/(n+np.sqrt(len(deliveries)))
        else:weight=0;med,p75=q
        out[k]=(prior,weight*med+(1-weight)*q[0],int(np.ceil(weight*p75+(1-weight)*q[1])))
    # Quasi-Poisson variance scale from non-promotional reporting deviations.
    mu=good.groupby([G,A])[Y].transform('mean')
    phi=max(1.,float(((good[Y]-mu)**2).sum()/mu.sum()))
    return out,phi,dict(fit_before=stop.date(),last_week_end=(z[T].max()+pd.Timedelta(days=6)).date(),receipt_rows=len(deliveries),regular_rows=len(good),median_qty=q[0],p75_qty=q[1],phi=phi)

def plan_inputs(pairs,price,params):
    info=[params.get(g,params[None]) for g in pairs[G]]
    prior=np.stack([v[0] for v in info])
    lot=np.array([v[1] for v in info])
    cap=np.array([v[2] for v in info])
    # Only the predetermined offer schedule is consulted. No future sales or latent demand.
    return prior*price**(-1.5),lot,cap

def calibrate(h,stop,ages):
    # Only complete, contiguous, undiscounted four-week histories. No future donor weeks.
    f=h[(h[T]<stop)&h[A].isin(ages)&h.discount_fraction.eq(0)&h[Y].ge(0)]
    wide=f.pivot(index=P+[G],columns=A,values=Y).reindex(columns=ages).dropna()
    idx=wide.index.to_frame(index=False)
    y=wide.to_numpy(float)
    assert y.shape[1]==4 and len(y)>0
    cat=idx[G]
    def moments(k):
        sums=pd.DataFrame(y).groupby(k).transform('sum').to_numpy()
        counts=k.groupby(k).transform('size').to_numpy()[:,None]
        return (sums+np.sqrt(len(y))*y.mean(axis=0))/(counts+np.sqrt(len(y)))
    mean=moments(cat)
    top=(y*(y-1)-mean**2).sum(axis=1)
    bot=(mean**2).sum(axis=1)
    global_alpha=top.sum()/bot.sum()
    assert global_alpha>0
    def shrink(col):
        totals=pd.DataFrame({'num':top,'den':bot}).groupby(idx[col]).sum()
        prior=np.sqrt(len(y))*bot.mean()
        return (totals.num+global_alpha*prior)/(totals.den+prior)
    # Empirical randomized ranks: draw uniformly inside ties, separately by age.
    # Ranks within a category have uniform margins. Tiny categories pool with other donors.
    group=cat.where(cat.map(cat.value_counts())>=np.ceil(np.sqrt(len(y))),'pooled')
    keys=group.to_numpy()
    bins={k:np.flatnonzero(keys==k) for k in group.unique()}
    pools={}
    for k,ids in list(bins.items())+[(None,np.arange(len(y)))]:
        b=y[ids]
        lo=pd.DataFrame(b).rank(method='min').values-1
        hi=pd.DataFrame(b).rank(method='max').values
        pools[k]=(lo/len(b),hi/len(b))
    return dict(pools=pools,alpha=global_alpha,cat=shrink(G),store=shrink('store_id'),mean=y.mean(axis=0),n=len(y),latest=f[T].max(),ages=ages)
def draws(cal,pairs,length,seed):
    rng=np.random.default_rng(seed)
    u=np.empty((len(pairs),length))
    for cat,ii in pairs.groupby(G,observed=True).indices.items():
        low,high=cal['pools'].get(cat,cal['pools'][None])
        # independent donor per four consecutive ages
        donors=rng.integers(len(low),size=(len(ii),(length+3)//4))
        u[ii]=rng.uniform(low[donors],high[donors]).reshape(len(ii),-1)[:,:length]
    aa=np.column_stack([pairs[col].map(cal[name]).fillna(cal['alpha']).to_numpy() for col,name in [(G,'cat'),('store_id','store')]])
    # Information from the two crossed margins enters symmetrically. Enforce count variance >= mean.
    return np.clip(u,np.nextafter(0.,1.),np.nextafter(1.,0.)),np.maximum(aa.mean(1),np.finfo('float32').eps**.5)
def counts(u,alpha,mu):
    r=1/alpha
    return nbinom.ppf(u,r,r/(r+mu)).astype('int64')


def policy_draws(h,start,pairs,j):
    """Pool sparse categories toward the same arrival age and sales signal."""
    stop=min(start,cut)
    z=h[h[T]+pd.Timedelta(days=6)<stop].copy()
    n=len(pairs)
    rng=np.random.default_rng([SEED,311,j])
    lead=rng.integers(1,3,size=(n,26))
    gate=rng.random(lead.shape)
    prob=np.zeros((2,n,26))
    lots=np.zeros_like(lead)
    eligible=z[(z[A]>0)&z.receipt]
    all_q=eligible[R].to_numpy(dtype=int)
    assert all_q.min()>0
    # Mixture of empirical category quantities and empirical network quantities.
    for cat,ii in pairs.groupby(G).indices.items():
        q=eligible.loc[eligible[G]==cat,R].to_numpy(dtype=int)
        lots[ii]=rng.choice(all_q,size=(len(ii),26))
        if len(q):
            local=rng.random(lots[ii].shape)<len(q)/(len(q)+np.sqrt(len(all_q)))
            lots[ii]=np.where(local,rng.choice(q,size=local.shape),lots[ii])
    for lag in (1,2):
        lagged=z.groupby(P)[Y].shift(lag)
        valid=z[(z[A]>=lag)&lagged.ge(0)].copy()
        valid['recent']=lagged.loc[valid.index].gt(0).astype(int)
        # Pool the last four supported ages for extrapolation.
        valid['age']=valid[A].clip(upper=8)
        for level in (0,1):
            sub=valid[valid.recent==level]
            prior=sub.groupby('age').receipt.agg(['size','mean'])
            local=sub.groupby([G,'age']).receipt.agg(['size','sum'])
            for t in range(25):
                age=min(t+lag,8)
                group=local.xs(age,level='age') if age in local.index.get_level_values('age') else None
                p=prior.at[age,'mean'] if age in prior.index else valid.receipt.mean()
                if group is not None:
                    w=np.sqrt(prior.at[age,'size'])
                    p=pairs[G].map((group['sum']+w*p)/(group['size']+w)).fillna(p).to_numpy()
                prob[level,:,t]=np.where(lead[:,t]==lag,p,prob[level,:,t])
    assert np.isfinite(prob).all() and prob.min()>=0 and prob.max()<=1
    return lead,gate,prob,lots

def simulate(opening,requests,forecast,lot,cap,phi,length,random,restore=True):
    """Review after sales. One open delivery per due date. No future sales signals."""
    lead,gate,prob,lots=random
    n=len(length)
    recv,orders,sales,begin,close=[np.zeros((n,26),dtype=np.int64) for _ in range(5)]
    forecast=np.where(np.arange(26)<length[:,None],forecast,0.)
    rows=np.arange(n)
    for t in range(26):
        begin[:,t]=opening if t==0 else close[:,t-1]
        supply=begin[:,t]+recv[:,t]
        sales[:,t]=np.minimum(requests[:,t],supply)
        close[:,t]=supply-sales[:,t]
        due=t+lead[:,t]
        if not (due<length).any():continue
        win=slice(max(0,t-3),t+1)
        has=begin[:,win]+recv[:,win]>0
        expected=forecast[:,win]
        signal=np.where(close[:,win]==0,np.maximum(sales[:,win],expected),sales[:,win])
        velocity=(lot+(signal*has).sum(1))/(lot+(expected*has).sum(1))
        arrival=np.minimum(25,due)
        transit=velocity*forecast[:,t+1]*(lead[:,t]==2)
        during=velocity*forecast[rows,arrival]
        position=close[:,t]+recv[:,t+1]
        projected=np.maximum(0,position-transit)
        remaining=velocity*forecast[:,t+1:].sum(1)-transit
        need=np.floor(np.maximum(0,remaining-projected)).astype(int)
        safety=np.sqrt(phi*(transit+during))
        # Optional reorder within a normal delivery lot of the safety threshold.
        urgent=position<transit+during+safety
        opportunity=position<transit+during+safety+lot
        p=prob[(sales[:,t]>0).astype(int),rows,t]
        review=urgent | (opportunity & (gate[:,t]<p))
        target=np.ceil(np.maximum(0,during+safety+cap-projected)).astype(int)
        eligible=(due<length)&(recv[rows,arrival]==0)&review
        # Restore arrival-week demand and safety cover for urgent deliveries.
        floor=np.ceil(np.maximum(0,during+safety-projected)).astype(int)
        size=np.where(urgent & restore,np.maximum(lots[:,t],floor),lots[:,t])
        order=np.where(eligible,np.minimum.reduce([size,need,target]),0)
        placed=order>0
        orders[:,t]=order
        recv[placed,due[placed]]=order[placed]
    return begin,recv,sales,close,orders





mutable={
    'fact_inventory':[R,'opening_stock_units','closing_stock_units','days_out_of_stock'],
    'fact_weekly_sales':[Y,'reported_units','zero_reported_units_flag','net_revenue','total_cogs'],
    'shared_inputs':['initial_stock','planned_receipts','uniform'],
    'outcomes':['demand_units','unfilled_units','gross_profit']}
def table(t,path):
    return pa.Table.from_pandas(t,schema=pq.read_schema(SRC/path),preserve_index=False,safe=True).replace_schema_metadata(None)

def generate(h,parent,j,name,start):
    print('Rebuilding',name,flush=True)
    pairs=parent['assortment']
    subset=pairs[pairs.season_id==name]
    z=batches(parent,j,subset)
    age=check_price(parent,j,z)
    def rel(t):return Path(layer(t))/t/(name+'.parquet')
    cal=parent['dim_season_week'].set_index('week_id')
    # Prove the original pipeline still recreates each frozen input before applying the variant.
    for t in PARTS:
        orig=pq.read_table(SRC/rel(t))
        from stage08.core import arrow
        generated=arrow(z[t],layer(t))
        if t=='fact_inventory':
            generated,_=derive(generated,table(z['fact_weekly_sales'],rel('fact_weekly_sales')),cal)
        for c in orig.column_names:
            assert generated[c].equals(orig[c]),(name,t,c)
    check(name+' baseline replay',True,f'{len(age)} weeks, all {len(PARTS)} Stage 8 partitions and existing duration rules')
    b=z['shared_inputs']
    s=z['fact_weekly_sales']
    p=z['fact_price_history']
    o=z['outcomes']
    assert s[A].equals(age) and b[A].equals(age) and np.array_equal(s.groupby(P).cumcount(),age)
    assert all(s[K].equals(z[t][K]) for t in ['fact_price_history','shared_inputs','outcomes','fact_inventory'])
    wk=s.week_id.map(cal.week_of_season)
    dates=s.week_id.map(cal[T])
    tail=age.ge(12)
    prod=parent['dim_product'].set_index('style_id')
    group=age.eq(0).cumsum().to_numpy()-1
    items=s.loc[age==0,P].reset_index(drop=True)
    items[G]=items.style_id.map(prod[G])
    assert items[P].iloc[group].reset_index(drop=True).equals(s[P])
    length=(27-wk[age==0]).to_numpy()
    assert np.array_equal(np.bincount(group),length)
    assert not s.duplicated(K).any() and (s.groupby(P).week_id.diff().dropna()==1).all()
    stop=min(dates[tail].min(),cut)
    fit_d=calibrate(h,stop,[8,9,10,11])
    assert fit_d['latest']+pd.Timedelta(days=6)<stop
    targets=items[length>12].reset_index(drop=True)
    streams,alphas=draws(fit_d,targets,14,[SEED,122,j])
    replay=draws(fit_d,targets,14,[SEED,122,j])
    assert all(np.array_equal(x,y) for x,y in zip((streams,alphas),replay))
    order=pd.MultiIndex.from_frame(targets[P]).get_indexer(pd.MultiIndex.from_frame(s.loc[tail,P]))
    assert order.min()>=0
    u=streams[order,age[tail].to_numpy()-12]
    ratio=(p.offered_price.astype(float)/p.regular_price.astype(float)).to_numpy()
    mu=b.base_rate*b.age_factor*ratio**S['demand']['elasticity']
    assert np.allclose(mu,o.expected_demand) and S['demand']['elasticity']==-1.5
    b.loc[tail,'uniform']=u
    o.loc[tail,'demand_units']=counts(u,alphas[order],mu[tail].to_numpy())
    idx=(group,age.to_numpy())
    requests=np.zeros((len(items),26),dtype=np.int64)
    requests[idx]=o.demand_units.to_numpy()
    assert requests.min()>=0
    prices=np.ones_like(requests,dtype=float)
    prices[idx]=ratio
    params,phi,info=fit(h,start)
    assert info['last_week_end']<info['fit_before']<=cut.date()
    forecast,lot,cap=plan_inputs(items,prices,params)
    random=policy_draws(h,start,items,j)
    args=forecast,lot,cap,phi,length
    # Three weeks = one review period plus maximum lead. Constrain to remaining weeks.
    cover=b.base_rate[age==0].to_numpy()*np.minimum(3,length)
    opening=np.ceil(cover+np.sqrt(phi*cover)).astype(int)
    b.loc[age==0,'initial_stock']=opening
    result=simulate(opening,requests,*args,random)
    replay=simulate(opening,requests,*args,policy_draws(h,start,items,j))
    assert all(np.array_equal(v,w) for v,w in zip(result,replay))
    op,recv,sold,cl,orders=result
    r,t=np.nonzero(orders)
    arrival=t+random[0][r,t]
    assert (arrival<length[r]).all() and np.array_equal(recv[r,arrival],orders[r,t])
    assert recv.sum()==orders.sum() and np.count_nonzero(recv)==len(t) and not recv[:,0].any()
    for split in [1,3,9,12,14,22,25]:
        changed=requests.copy()
        changed[:,split:]+=9
        trial=simulate(opening,changed,*args,random)
        assert np.array_equal(orders[:,:split],trial[-1][:,:split])
    check(name+' orders and causality',True,f'{len(t)} orders, {orders.sum()} units. Exact replay and seven future shocks. No late, missing or duplicate deliveries.')
    assert np.array_equal(op[:,0],opening) and np.array_equal(cl[:,:-1],op[:,1:])
    assert (recv>=0).all() and (cl>=0).all() and (sold>=0).all()
    assert np.array_equal(op+recv-sold,cl) and np.array_equal(sold,np.minimum(requests,op+recv))
    assert (cl[:,-1]+sold.sum(axis=1)==opening+recv.sum(axis=1)).all()
    b['planned_receipts']=recv[idx]
    plan=b.copy()
    plan['units_received']=recv[idx]
    plan['opening_stock_units']=op[idx]
    plan['closing_stock_units']=cl[idx]
    plan[Y]=sold[idx]
    plan['other_stock_movements']=plan['units_returned']=0
    plan['days_out_of_stock']=pd.array([None]*len(s),dtype='Int64')
    plan['offered_price']=p.offered_price
    plan[['expected_demand','demand_units']]=o[['expected_demand','demand_units']]
    integrate(z,plan)
    s=z['fact_weekly_sales']
    i=z['fact_inventory']
    q=z['outcomes']
    i['inventory_id']=s['sales_id']=row_ids(s,subset,len(pairs))
    assert (q.unfilled_units>=0).all() and ((q.gross_profit<0)==(q.below_cost&s[Y].gt(0))).all()
    assert (s.reported_units==s[Y]).all() and (s.zero_reported_units_flag==s[Y].eq(0)).all()
    assert (q.gross_profit==s[Y]*(p.offered_price-s.style_id.map(prod.unit_cost))).all()
    assert (s.net_revenue==s[Y]*p.offered_price).all() and (s.total_cogs==s[Y]*s.style_id.map(prod.unit_cost)).all()
    check(name+' weekly ledger and money',True,f'{opening.sum()} initial + {recv.sum()} received = {sold.sum()} fulfilled + {cl[:,-1].sum()} final. Exact decimal reconciliation.')
    changes=[]
    for t,allowed in mutable.items():
        path=rel(t)
        orig=pq.read_table(SRC/path)
        tab=table(z[t],path)
        if t=='fact_inventory':
            tab,durations=derive(tab,table(s,rel('fact_weekly_sales')),cal)
        dest=C/path
        dest.parent.mkdir(parents=True,exist_ok=True)
        pq.write_table(tab,dest,compression='zstd')
        assert pq.read_table(dest).equals(tab)
        if layer(t)=='synthetic':
            csv=C/'synthetic_csv'/t/(name+'.csv')
            csv.parent.mkdir(parents=True,exist_ok=True)
            acsv.write_csv(tab,csv)
        for col in tab.column_names:
            x,y=orig[col],tab[col]
            if col not in allowed:assert x.equals(y),(t,col)
            if col!='days_out_of_stock':assert y.null_count==0
            left,right=x.to_pandas(),y.to_pandas()
            diff=~(left.eq(right)|(left.isna()&right.isna()))
            if col in ['demand_units','uniform']:assert not diff[~tail].any()
            if col=='initial_stock':assert not diff[age>0].any()
            changes.append(dict(path=path.as_posix(),field=col,permitted=col in allowed,rows=len(tab),changed=diff.sum(),old_null=x.null_count,new_null=y.null_count))
    check(name+' protected columns and schema',True,f'Exact key order, typed readback, changes restricted to allowlist. Stockout days {durations}')
    info.update(season=name,donor_pairs=fit_d['n'],latest_donor_end=(fit_d['latest']+pd.Timedelta(days=6)).date(),demand_stop=stop.date(),alpha=fit_d['alpha'],one_week_orders=int((random[0][orders>0]==1).sum()),two_week_orders=int((random[0][orders>0]==2).sum()))
    return changes,info





def build():
    guard()
    h=historical()
    parent={t:get(layer_name,t,folder=SRC) for layer_name,names in [
        ('synthetic',['dim_product','dim_store','dim_season_week']),
        ('supporting',['assortment','cost_inputs','product_demand_factors','calibration'])] for t in names}
    for t,c in [('product_demand_factors','latest_end'),('calibration','latest_week_end')]:
        last=pd.to_datetime(parent[t][c]).max()
        check(t+' cutoff',last<cut,last)
    changes=[];params=[]
    for j,r in enumerate(get('synthetic','dim_season',folder=SRC).sort_values('start_date').itertuples()):
        diff,info=generate(h,parent,j,r.season_id,r.start_date)
        params.append(info)
        changes.extend(diff)
        pd.DataFrame(changes).to_csv(OUT/'Columns.csv',index=False)
        pd.DataFrame(params).to_csv(OUT/'Calibration.csv',index=False)
        gc.collect()


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))
def dump(path,obj):
    path.write_text(json.dumps(obj,indent=2,default=str,allow_nan=False),encoding='utf8')
def files(folder):
    return {p.relative_to(folder).as_posix():sha(p) for p in sorted(folder.rglob('*')) if p.is_file()}
def snapshot():
    return {p.relative_to(ROOT).as_posix():sha(p) for sub in ['visuelle2','data/final_dataset','data/processed/final_preprocessing','eda','reports/eda','stage11_1','stage08','config'] for p in sorted((ROOT/sub).rglob('*')) if p.is_file() and '__pycache__' not in p.parts}

def package():
    # Only the four ledgers and their dependants are mutable.
    source=load(SRC/'manifest.json')
    assert len(source['files'])==95 and all(sha(SRC/k)==v for k,v in source['files'].items())
    assert all(sha(ROOT/k)==v for k,v in source['implementation'].items())
    for p in SRC.rglob('*'):
        if not p.is_file():continue
        rel=p.relative_to(SRC)
        target=C/rel
        if len(rel.parts)==3 and rel.parts[1] in mutable:
            assert target.is_file()
            continue
        if rel.as_posix() in ['synthetic.zip','manifest.json','validation.json','dataset_summary.json']:continue
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(p,target)
    null=int(pd.read_csv(OUT/'Columns.csv').query("field=='days_out_of_stock'").new_null.sum())
    limit=f'{null:,} unknown durations ({null/1848276:.2%}). Weekly events cannot locate depletion or restocking within the week.'
    updates={'units_received':('Arrived units','Orders due after one or two weeks'),
        'initial_stock':('Launch allocation','Ceiling of up to three weeks at adjusted rate plus one demand SD for this cover'),
        'planned_receipts':('Committed deliveries','Weekly stock review and sampled deliveries, aligned to arrival week'),
        'uniform':('Demand quantile','Stage 7 through age 11, then empirical four-week rank blocks'),
        'demand_units':('Potential units','Poisson launch, then NB2 with fitted dispersion at ages 12–25')}
    for folder in [C,C/'synthetic_csv']:
        for name in ['attribute_provenance.csv','dataset_dictionary.csv']:
            path=folder/name
            rows=pd.read_csv(path,keep_default_na=False,dtype=str)
            scope=rows.layer.ne('historical') if 'layer' in rows else pd.Series(True,index=rows.index)
            for a,(title,formula) in updates.items():
                mask=scope & rows.attribute.eq(a)
                for k in ('method','description'):
                    if k in rows:rows.loc[mask,k]=title
                for k in ('formula','generation_method_or_formula'):
                    if k in rows:rows.loc[mask,k]=formula
                if 'configuration' in rows:rows.loc[mask,'configuration']='stage08/production.py and config/stage_08.json'
                if 'dependencies' in rows:
                    rows.loc[mask,'dependencies']='Stock, lagged sales, forecasts and sampled delivery schedule' if a in [R,'planned_receipts'] else 'Rate and active horizon' if a=='initial_stock' else 'Training sales, age, price schedule and seed'
            for col in rows:
                rows[col]=rows[col].str.replace(r'Modeled duration, with no daily receipt or depletion timing\..*',limit,regex=True)
            if 'missing_count' in rows:rows.loc[scope&rows.attribute.eq('days_out_of_stock'),'missing_count']=str(null)
            rows.to_csv(path,index=False)
    guide=(SRC/'synthetic_csv/README.md').read_text(encoding='utf8')
    guide=guide.replace('Stock is allocated at launch and replenished at lifecycle ages 4 and 8.', 'Launch allocation includes up to three weeks of cover and one demand SD. Weekly decisions can deliver throughout the active season. Ages 12–25 use block-sampled quantiles with category and store dispersion. Price elasticity is assumed at −1.5.')
    guide=guide[:guide.index('The nullable integer')]+limit+' Store 1000 has no store code or city. See the technical report for calibration limits.\n'
    (C/'synthetic_csv/README.md').write_text(guide,encoding='utf8')
    (C/'README.md').write_text('# Stage 8 review candidate\n\nHistorical files are unchanged. Use synthetic or its typed synthetic_csv mirror. Supporting contains scenario inputs and outcomes. See synthetic_csv/README.md and the parent technical report. Approval is pending. The manifest lists the original 95 release paths plus separate export hashes.\n',encoding='utf8')
    for t in mutable:
        samples=[]
        n=CFG['samples_per_table']
        for p in sorted((C/layer(t)/t).glob('*.parquet')):
            tab=pq.read_table(p)
            samples.append(tab.take(pa.array(np.linspace(0,len(tab)-1,min(len(tab),n),dtype=int))).to_pandas())
        sample=pd.concat(samples,ignore_index=True)
        sample.iloc[np.linspace(0,len(sample)-1,n,dtype=int)].to_csv(C/'samples'/layer(t)/(t+'.csv'),index=False,na_rep='NULL')
    with zipfile.ZipFile(C/'synthetic.zip','w',zipfile.ZIP_DEFLATED) as z:
        for p in sorted((C/'synthetic').rglob('*.parquet')):z.writestr(zipfile.ZipInfo(p.relative_to(C).as_posix()),p.read_bytes(),compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(C/'synthetic.zip') as z:
        assert len(z.namelist())==35 and all(hashlib.sha256(z.read(k)).hexdigest()==sha(C/k) for k in z.namelist())


def validate():
    inv=load(SRC/'dataset_summary.json')['inventory']
    prov=pd.read_csv(C/'attribute_provenance.csv')
    dic=pd.read_csv(C/'dataset_dictionary.csv')
    assert dic.equals(prov[dic.columns])
    diff=[]
    total=0
    for side,entities in inv['rows'].items():
        for entity,count in entities.items():
            path=C/side/entity
            paths=sorted(path.glob('*.parquet')) if path.is_dir() else [path.with_suffix('.parquet')]
            rule=prov[(prov.layer==side)&(prov.entity==entity)]
            pk=rule.loc[rule.key_component,'attribute'].tolist()
            keys=[]
            rows=0
            for p in paths:
                rel=p.relative_to(C)
                tab=pq.read_table(p)
                rows+=len(tab)
                assert tab.schema.equals(pq.read_schema(SRC/rel))
                if entity not in mutable:assert sha(p)==sha(SRC/rel)
                if side!='synthetic':continue
                assert dict(zip(rule.attribute,rule.data_type))=={f.name:str(f.type) for f in tab.schema}
                assert pk
                keys.append(tab.select(pk).to_pandas())
                csv=Path('synthetic_csv')/p.relative_to(C/'synthetic').with_suffix('.csv')
                assert tab.equals(read_csv(C/csv,tab.schema)),csv
                assert pq.read_table(SRC/rel).equals(read_csv(SRC/csv,tab.schema)),csv
                if entity not in mutable:assert sha(C/csv)==sha(SRC/csv)
                for col in tab.column_names:
                    if tab[col].null_count:
                        assert (entity,col) in {('dim_store','store_code'),('dim_store','city_name'),('fact_inventory','days_out_of_stock')}
                total+=1
            assert rows==count,(entity,count,rows)
            if keys:
                keys=pd.concat(keys)
                assert not keys.duplicated().any() and not keys.isna().any().any()
                check(entity,True,f'{rows:,} records, {len(paths)} partitions, unique {pk}, exact types, CSV and Parquet equality')
    check('File coverage',total==35 and sum(inv['rows']['synthetic'].values())==5999576,'35 pairs of business files, 73 attributes, 25 entities across three Parquet layers')
    comp=pd.read_parquet(C/'synthetic/fact_competitor_price')
    cal=get('synthetic','dim_season_week',folder=C)
    assortment=get('supporting','assortment',folder=C)
    s=pd.read_parquet(C/'synthetic/fact_weekly_sales',columns=K+[A])
    keys=pd.MultiIndex.from_frame(s[['style_id','week_id']].drop_duplicates())
    check('Competitor parents',not comp.duplicated(['style_id','week_id','competitor_name']).any() and pd.MultiIndex.from_frame(comp[['style_id','week_id']]).isin(keys).all(),len(comp))
    check('Pair and week references',not s.duplicated(K).any() and not assortment.duplicated(P).any() and s.groupby(P).ngroups==len(assortment) and s.week_id.isin(cal.week_id).all() and cal.season_id.isin(get('synthetic','dim_season',folder=C).season_id).all(),[len(assortment),len(cal),len(s)])
    split=pd.read_parquet(ROOT/'data/processed/final_preprocessing/Hybrid_Demand_Modeling_Dataset.parquet',columns=K+[T,A,'split'])
    aligned=s.merge(split,on=K+[A],validate='1:1')
    dates=aligned.week_id.map(cal.set_index('week_id')[T])
    ntest=load(ROOT/'config/stage_11_1.json')['test_seasons']
    test=get('synthetic','dim_season',folder=C).start_date.sort_values().iloc[-ntest]
    check('Split and lifecycle',len(s)==len(split)==len(aligned) and dates.eq(aligned[T]).all() and aligned.split.eq(np.select([dates<cut,dates<test],['TRAIN','VALIDATION'],'TEST')).all(),aligned.split.value_counts().to_dict())
    return inv

def finish(before):
    package()
    inv=validate()
    summary=load(SRC/'dataset_summary.json')
    sales=pd.read_parquet(C/'synthetic/fact_weekly_sales',columns=[Y,'net_revenue','total_cogs'])
    invt=pd.read_parquet(C/'synthetic/fact_inventory',columns=[R,'days_out_of_stock'])
    launch=pd.read_parquet(C/'supporting/shared_inputs',columns=['initial_stock']).initial_stock.sum()
    demands=pd.read_parquet(C/'supporting/outcomes',columns=['demand_units']).demand_units.sum()
    total=dict(demand=int(demands),initial=int(launch),received=int(invt[R].sum()),sold=int(sales[Y].sum()),revenue=str(sales.net_revenue.sum()),cogs=str(sales.total_cogs.sum()),unknown_days=int(invt.days_out_of_stock.isna().sum()))
    dump(C/'dataset_summary.json',dict(scope='Stage 8 dynamic candidate, pending approval',history=summary['history'],dimensions=summary['dimensions'],inventory=inv,simulation=total))
    check('Protected source hashes',before==snapshot(),f'{len(before)} files including raw inputs, active release, preprocessing and EDA')
    dump(OUT/'Protected_SHA256.json',before)
    dump(C/'validation.json',dict(status='PASS',promotion='PENDING REVIEW',checks=tests))
    source=load(SRC/'manifest.json')
    data=files(C)
    assert set(data)|{'manifest.json'}==set(files(SRC))
    src=files(SRC)
    pd.DataFrame([dict(path=k,original=src[k],candidate=v,identical=src[k]==v) for k,v in data.items()]).to_csv(OUT/'Files.csv',index=False)
    impl=source['implementation'].copy()
    impl['stage08/production.py']=sha(Path(__file__))
    dump(C/'manifest.json',dict(algorithm='SHA-256',seed=42,files={k:data[k] for k in source['files']},exports={k:v for k,v in data.items() if k not in source['files']},implementation=impl,parent_sha256=sha(SRC/'manifest.json'),versions=source['versions']))
    verify(C)

def verify(folder):
    m=load(folder/'manifest.json')
    actual=files(folder)
    actual.pop('manifest.json')
    if actual!={**m['files'],**m['exports']} or any(sha(ROOT/k)!=v for k,v in m['implementation'].items()):
        raise ValueError('Candidate or generator has changed')
    print('Verified',len(actual),'payload files and implementation')

def main():
    global OUT,C
    if not __debug__:raise RuntimeError('Checks require standard Python without optimization')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify',action='store_true')
    parser.add_argument('--run',default='production_integration')
    args=parser.parse_args()
    if not args.run.replace('_','').isalnum():parser.error('Use a new run name with letters, numbers or underscores')
    OUT=ROOT/'reports'/args.run
    C=OUT/'candidate'
    if args.verify:return verify(C)
    OUT.mkdir(exist_ok=False)
    try:
        before=snapshot()
        build()
        finish(before)
    except Exception as exc:
        tests.append(['Build','FAIL',repr(exc)])
        pd.DataFrame(tests,columns=['check','status','evidence']).to_csv(OUT/'Validation.csv',index=False)
        raise

if __name__=='__main__':main()


