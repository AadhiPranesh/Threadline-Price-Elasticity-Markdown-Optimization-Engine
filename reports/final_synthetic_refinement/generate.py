"""Build the retail realism experiment. Only the new output directory is writable."""
from pathlib import Path
import sys, shutil, hashlib
import pandas as pd
import numpy as np
from scipy.special import ndtr, ndtri
from scipy.stats import rankdata
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
P=Path(r'A:\Threadline-Price-Elasticity-Markdown-Optimization-Engine')
D=Path(r'A:\dataset\visuelle2\visuelle2')
C=P/'reports/production_integration/candidate'
O=Path(__file__).resolve().parent
sys.path.insert(0,str(P))
from stage08.production import simulate,policy_draws,fit,cut
K=['style_id','store_id']
A='lifecycle_week_index'
Y='units_sold'
G='category_name'
T='week_start_date'
R='units_received'
raw=pd.read_csv(D/'sales.csv').rename(columns={'external_code':K[0],'retail':K[1]})
raw['release']=pd.to_datetime(raw.release_date)
raw=raw.set_index(K).sort_index()
price=pd.read_csv(D/'price_discount_series.csv').rename(columns={'external_code':K[0],'retail':K[1]}).set_index(K).reindex(raw.index)
cols=list(map(str,range(12)))
hist=raw[cols].values
disc=price[cols].values
panel=pd.read_parquet(C/'historical/panel.parquet',columns=K+[A,T,'reported_units','discount_fraction',R]).rename(columns={'reported_units':Y})
product=pd.read_csv(C/'synthetic_csv/dim_product.csv').set_index('style_id')
panel[G]=panel.style_id.map(product[G])
panel[T]=pd.to_datetime(panel[T])
panel['receipt']=panel[R].notna()
panel=panel.sort_values(K+[A])
calendar=pd.read_csv(C/'synthetic_csv/dim_season_week.csv').set_index('week_id')
receipt=pd.read_csv(D/'restocks.csv').rename(columns={'external_code':K[0],'retail':K[1]}).join(raw.release,on=K)
receipt['day']=pd.to_datetime(receipt.year.astype(str)+'-'+receipt.week.astype(str)+'-1',format='%G-%V-%u')
receipt['age']=(receipt.day-receipt.release).dt.days/7
def simulate_pipeline(opening,requests,forecast,lot,cap,phi,length,random,restore,pipeline):
    """Review after sales. One open delivery per due date. No future sales signals."""
    lead,gate,prob,lots=random
    n=len(length)
    recv,orders,sales,begin,close=[np.zeros((n,26),dtype=np.int64) for _ in range(5)]
    recv[:,1]=pipeline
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
OLD=P/'reports/retail_realism_revision/candidate/synthetic_csv'
NEW=O/'candidate/synthetic_csv'
NEW.mkdir(parents=True,exist_ok=True)
stats=[];checks=[]
def check(name,ok,detail):
 checks.append((name,'PASS' if ok else 'FAIL',str(detail)))
 pd.DataFrame(checks,columns=['test','status','evidence']).to_csv(O/'Final_Validation_Results.csv',index=False)
 if not ok:raise ValueError(name,detail)
def save(table,season,data):
 dest=NEW/table
 dest.mkdir(exist_ok=True)
 data.to_csv(dest/(season+'.csv'),index=False)
def digest(file):
 with file.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
for f in OLD.rglob('*.csv'):
 if f.parent.name=='fact_competitor_price' or (f.parent==OLD and f.name.startswith('dim_') and f.name!='dim_promotion.csv'):
  target=NEW/f.relative_to(OLD);target.parent.mkdir(exist_ok=True,parents=True)
  shutil.copyfile(f,target);check('protected '+str(f.relative_to(OLD)),digest(f)==digest(target),'SHA-256')
events=[]
def event(name,kind,first,last,channel,store_share,style_share,levels):
 events.append((len(events)+1,name,kind,pd.Timestamp(first),pd.Timestamp(last),channel,store_share,style_share,levels))
for yr,day in [(2017,12),(2018,20),(2019,5)]:
 event('Threadline spring preview '+str(yr),'SPECIAL',f'{yr}-04-{day:02}',f'{yr}-04-{day+3:02}','online',1,.55,[15,25,35])
 event('Threadline national brands '+str(yr),'FESTIVAL',f'{yr}-08-11',f'{yr}-08-15','physical',.78,.65,[20,30,40,50])
event('Threadline Pujo edit','FESTIVAL','2019-09-22','2019-09-29','kolkata',.9,.75,[10,15,20])
event('Threadline Diwali edit','FESTIVAL','2019-10-18','2019-10-26','physical',.8,.6,[10,20,25])
for first,last,channel in [('2017-06-24','2017-06-26','online'),('2018-06-22','2018-06-25','online'),('2019-11-29','2019-12-01','physical')]:
 event('Threadline '+first+' clearance','SPECIAL',first,last,channel,1,.6,[20,30,40])
dim=pd.DataFrame([v[:5] for v in events],columns=pd.read_csv(OLD/'dim_promotion.csv').columns)
dim.to_csv(NEW/'dim_promotion.csv',index=False)
stores=pd.read_csv(OLD/'dim_store.csv').set_index('store_id')
assort=pd.read_parquet(C/'supporting/assortment.parquet').set_index(K)
old_files={f:digest(f) for f in OLD.rglob('*.csv')}
group_eps={'Topwear':-1.8,'Bottomwear':-1.4,'Dresses':-1.6,'Outerwear':-1.1,'One-piece wear':-1.3}
def schedule(pr,season):
 result=pr.copy();w=result.week_id.map(calendar.week_of_season)
 normal=w<18
 result.loc[normal,['discount_fraction','markdown_fraction']]=0
 result.loc[normal,'price_type']='REGULAR'
 result.loc[normal,'offered_price']=result.loc[normal,'regular_price']
 out=[]
 starts=pd.to_datetime(result.week_id.map(calendar.week_start_date))
 for code,name,kind,first,last,channel,ss,ps,levels in events:
  eligible=(starts<=last)&(starts+pd.Timedelta(days=6)>=first)&normal
  if not eligible.any():continue
  gen=np.random.default_rng([42,code,901])
  approved=stores.index[gen.random(len(stores))<ss]
  styles=product.index[gen.random(len(product))<ps]
  depth=pd.Series(gen.choice(levels,len(product))/100,index=product.index)
  eligible &= result.store_id.isin(approved)&result.style_id.isin(styles)
  eligible &= result.store_id.eq(1000) if channel=='online' else result.store_id.ne(1000)
  if channel=='kolkata':eligible &=result.store_id.map(stores.city_name).eq('Kolkata')
  rows=result.loc[eligible,K+['week_id']].copy()
  days=(np.minimum((starts[eligible]+pd.Timedelta(days=6)).values,last.to_datetime64())-np.maximum(starts[eligible].values,first.to_datetime64()))/np.timedelta64(1,'D')+1
  rows['promo_id']=code;rows['promo_discount_fraction']=rows.style_id.map(depth);rows['exposure_days']=days.astype(int)
  rows['promo_style_id']=(rows.week_id-1)*len(assort)+assort.pair_rank.reindex(pd.MultiIndex.from_frame(rows[K])).values
  assert result.loc[eligible,'price_type'].eq('REGULAR').all()
  result.loc[eligible,'price_type']='PROMOTIONAL'
  eff=(rows.promo_discount_fraction*days/7).round(5)
  result.loc[eligible,'discount_fraction']=eff
  cents=np.rint(result.loc[eligible,'regular_price']*100).astype('int64')
  result.loc[eligible,'offered_price']=((cents*(100000-np.rint(eff*100000).astype('int64'))+50000)//100000)/100
  out.append(rows)
 columns=pd.read_csv(OLD/'fact_promotion_style'/f'{season}.csv',nrows=0).columns
 return result,(pd.concat(out)[columns] if out else pd.DataFrame(columns=columns))
nulls=0
for j,season in enumerate(calendar.season_id.unique()):
 s=pd.read_csv(OLD/'fact_weekly_sales'/f'{season}.csv')
 inv=pd.read_csv(OLD/'fact_inventory'/f'{season}.csv')
 pr=pd.read_csv(OLD/'fact_price_history'/f'{season}.csv')
 keys=K+['week_id']
 assert s[keys].equals(inv[keys]) and s[keys].equals(pr[keys])
 items=s[s[A]==0][K].reset_index(drop=True)
 n=len(items);items[G]=items.style_id.map(product[G])
 phys=items.store_id!=1000
 store=items.store_id[phys].values
 pos=np.cumsum(s[A].eq(0))-1;ages=s[A].values
 ix=(pos.values,ages)
 def matrix(v,fill=np.nan):
  x=np.full((n,26),fill,dtype=float);x[ix]=v;return x
 ratio=matrix(pr.offered_price/pr.regular_price,1.)
 length=np.bincount(pos)
 mask=np.arange(26)<length[:,None]
 updated,exposure=schedule(pr,season)
 save('fact_price_history',season,updated);save('fact_promotion_style',season,exposure)
 mapped=matrix(updated.offered_price/updated.regular_price,1.)
 e=items.style_id.map(product.product_group_name).map(group_eps).values[:,None]
 assert np.isfinite(e).all()
 start=pd.Timestamp(calendar.loc[calendar.season_id==season,T].min())
 origin=min(start,cut)
 h=panel[panel[T]+pd.Timedelta(days=6)<origin].copy()
 good=h[(h.discount_fraction==0)&(h[Y]>=0)].copy()
 params,phi,info=fit(h,start)
 assert h[T].max()+pd.Timedelta(days=6)<origin
 # Empirical normal scores with randomized ties for estimating dependence.
 rng=np.random.default_rng(110)
 good['score']=good.groupby([G,A])[Y].transform(lambda v:ndtri((rankdata(v+rng.random(len(v))*.001)-.5)/len(v)))
 wide=good.pivot(index=K,columns=A,values='score').reindex(columns=range(12)).values
 def corr(lag):
  a,b=wide[:,:-lag],wide[:,lag:];ok=np.isfinite(a+b)
  return np.corrcoef(a[ok],b[ok])[0,1] if ok.sum()>100 else 0.
 rho_pair=np.clip(corr(4),0,.75)
 rho=np.clip((corr(1)-rho_pair)/(1-rho_pair),0,.85)
 means=good.groupby([G,A])[Y].mean()
 good['expected']=[means.loc[k] for k in zip(good[G],good[A])]
 bystore=good.groupby('store_id')[[Y,'expected']].sum()
 store_factor=items.store_id.map((bystore[Y]+50)/(bystore.expected+50)).fillna(1).clip(.5,2).values
 profile=np.stack([params.get(k,params[None])[0] for k in items[G]])
 lot=np.array([params.get(k,params[None])[1] for k in items[G]])
 cap=np.array([params.get(k,params[None])[2] for k in items[G]])
 # Unobserved ages at cold start borrow the last available regular-price distribution.
 pools={}
 for cat in items[G].unique():
  for age in range(12):
   sub=good[good[A]<=age];last=sub[A].max()
   loc=sub[(sub[A]==last)&(sub[G]==cat)][Y]
   pools[cat,age]=np.sort((loc if len(loc)>=30 else sub.loc[sub[A]==last,Y]).values)
 groups=items.groupby(G).indices
 marginal_mean=np.zeros((n,26))
 for cat,ids in groups.items():
  marginal_mean[ids]=[pools[cat,min(t,11)].mean() for t in range(26)]
 for seed in [42]:
  rng=np.random.default_rng([seed,j])
  innovations=rng.normal(size=(n,26));persistent=rng.normal(size=(n,1));rounder=rng.random((n,26))
  lead,gate,prob,lots=policy_draws(h,start,items,j)
  # Same decision stream across demand experiments. Opportunity ages use observed recorded arrivals.
  delivery_rng=np.random.default_rng([seed,j,44])
  ticket=delivery_rng.random((n,26))
  due=np.minimum(25,np.arange(26)+lead)
  rates=h.groupby(A).receipt.mean().reindex(range(12)).ffill().values
  later=receipt[(receipt.day+pd.Timedelta(days=6)<origin)&receipt.age.between(12,25)]
  mature=raw.release+pd.Timedelta(weeks=26)<origin
  coverage=later[later.release.isin(raw.release[mature])].drop_duplicates(K+['age']).groupby('age').size().reindex(range(12,26),fill_value=0).values/max(1,mature.sum())
  # Scenario opportunity ceiling allows incomplete recording. Cap sensitivity via actual constrained outcomes.
  rates=np.r_[rates,np.maximum(.015,np.minimum(rates[-1],coverage*3+.015))]
  tail_lots=later.qty.values
  arrival_lots=np.where(due>=12,delivery_rng.choice(tail_lots if len(tail_lots) else h.loc[h.receipt,R],size=due.shape),lots)
  fore=profile*ratio**-1.5*store_factor[:,None]
  opening=np.ceil(fore[:,0]/ratio[:,0]**-1.5*3+np.sqrt(phi*profile[:,0]*3)).astype(int)
  state=innovations.copy()
  for t in range(1,26):state[:,t]=rho*state[:,t-1]+np.sqrt(1-rho*rho)*innovations[:,t]
  u=ndtr(np.sqrt(rho_pair)*persistent+np.sqrt(1-rho_pair)*state)
  sampled=np.zeros_like(u)
  for cat,ids in groups.items():
   for t in range(26):
    pool=pools[cat,min(t,11)]
    sampled[ids,t]=pool[np.minimum(len(pool)-1,(u[ids,t]*len(pool)).astype(int))]
  mult=ratio**-1.5*store_factor[:,None]
  mult[:,12:]*=np.maximum(.1,.9**np.arange(1,15))
  base=mult/(1+np.maximum(0,ratio**-1.5-1))
  counts=np.floor(sampled*base+rounder).astype(int)
  oldmu=marginal_mean*base*(ratio**-1.5-1)
  oldlift=np.random.default_rng([42,j,77]).poisson(oldmu)
  pipeline=np.where((ticket[:,0]<rates[1])&(length>1),lots[:,0],0)
  supply=np.where(ticket<np.minimum(1,rates[due]*2.4),arrival_lots,0)
  for label,relative,elasticity in [('previous',ratio,-1.5),('new calendar fixed',mapped,-1.5),('less sensitive',mapped,e*.75),('more sensitive',mapped,e*1.25),('final',mapped,e)]:
   mu=marginal_mean*base*(relative**elasticity-1)
   gen=np.random.default_rng([42,j,111])
   extra=gen.poisson(np.maximum(0,mu-oldmu))
   keep=np.divide(mu,oldmu,out=np.ones_like(mu),where=oldmu>0).clip(0,1)
   requests=counts+gen.binomial(oldlift,keep)+extra
   forecast=profile*relative**elasticity*store_factor[:,None]
   begin,recv,sold,end,_=simulate_pipeline(opening,requests,forecast,lot,cap,phi,length,(lead,gate,prob,supply),False,pipeline)
   if label=='previous':
    check(season+' baseline replay',np.array_equal(sold[ix],s[Y]) and np.array_equal(recv[ix],inv[R]) and np.array_equal(end[ix],inv.closing_stock_units),'all weekly sales, receipts and closing balances')
   price_used=pr if label=='previous' else updated
   y=sold[ix];unitcost=s.style_id.map(product.unit_cost)
   rev=np.round(y*price_used.offered_price,2);cogs=np.round(y*unitcost,2)
   physical=s.store_id.ne(1000)&s[A].lt(12)
   follow=physical&s[A].gt(0)
   prior=pd.Series(y).shift()
   promo=price_used.price_type.eq('PROMOTIONAL')
   stats.append(dict(season=season,scenario=label,rows=len(y),promo_weeks=promo.sum(),discount_levels=price_used.discount_fraction.nunique(),units=y.sum(),requests=requests[ix].sum(),receipts=recv[ix].sum(),revenue=rev.sum(),cogs=cogs.sum(),gross_profit=(rev-cogs).sum(),mean=y[physical].mean(),zero=(y[physical]==0).mean(),lag=prior[follow].corr(pd.Series(y)[follow]),abs_change=np.abs(y[follow]-prior[follow]).mean(),zero_after_zero=(y[follow&prior.eq(0)]==0).mean(),latest_calibration_end=(h[T].max()+pd.Timedelta(days=6)).date(),origin=origin.date()))
   if label=='final':
    sales=s.copy();stock=inv.copy()
    sales[Y]=sales['reported_units']=y;sales['zero_reported_units_flag']=y==0;sales['net_revenue']=rev;sales['total_cogs']=cogs
    stock[R]=recv[ix];stock['opening_stock_units']=begin[ix];stock['closing_stock_units']=end[ix]
    stock['days_out_of_stock']=pd.array(np.select([(begin[ix]>0)&(end[ix]>0),(begin+recv)[ix]==0],[0,7],default=np.nan),dtype='Int64')
    nulls+=stock.days_out_of_stock.isna().sum()
    save('fact_weekly_sales',season,sales);save('fact_inventory',season,stock)
    check(season+' ledger',np.all(end[ix]>=0) and np.array_equal(end[ix],(begin+recv-sold)[ix]) and np.array_equal(begin[:,1:][mask[:,1:]],end[:,:-1][mask[:,1:]]) and np.array_equal(y,np.minimum((begin+recv)[ix],requests[ix])) and np.allclose(rev-cogs,y*(updated.offered_price-unitcost),atol=.00001,rtol=0),'stock cap, carry, profit')
    check(season+' chronology',h[T].max()+pd.Timedelta(days=6)<origin,'demand and receipt fit')
    check(season+' campaign links',not exposure.duplicated(keys).any() and exposure.promo_id.isin(dim.promo_id).all() and len(exposure)==promo.sum() and exposure.exposure_days.between(1,7).all(),'one active campaign per promoted key')
    w=pr.week_id.map(calendar.week_of_season)
    check(season+' mandatory markdown',updated[w>=18].equals(pr[w>=18]),'all price fields from week 18')
 print(season,flush=True)
pd.DataFrame(stats).to_csv(O/'Synthetic_Realism_Comparison.csv',index=False)
check('input immutability',all(digest(f)==v for f,v in old_files.items()),len(old_files))


