"""Verify written CSVs, document the finished release and plot measured comparisons."""
from pathlib import Path
import hashlib
import pandas as pd,numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
O=Path(__file__).resolve().parent
P=Path(r'A:\Threadline-Price-Elasticity-Markdown-Optimization-Engine')
D=Path(r'A:\dataset\visuelle2\visuelle2')
N=O/'candidate/synthetic_csv'
B=P/'reports/retail_realism_revision/candidate/synthetic_csv'
K=['style_id','store_id','week_id']
V=O/'Final_Validation_Results.csv'
checks=pd.read_csv(V).to_dict('records')
def test(name,truth,detail):
 checks.append(dict(test=name,status='PASS' if truth else 'FAIL',evidence=str(detail)))
 pd.DataFrame(checks).drop_duplicates('test',keep='last').to_csv(V,index=False)
 if not truth:raise ValueError(name,detail)
def digest(f):
 with f.open('rb') as s:return hashlib.file_digest(s,'sha256').hexdigest()
def table(d):
 def fmt(v):return f'{v:,.4f}'.rstrip('0').rstrip('.') if isinstance(v,(float,np.floating)) else str(v)
 lines=[d.columns.tolist(),['---']*len(d.columns)]
 lines.extend([[fmt(v) for v in row] for row in d.itertuples(index=False,name=None)])
 return '\n'.join('| '+' | '.join(row)+' |' for row in lines)
prod=pd.read_csv(N/'dim_product.csv').set_index('style_id')
cal=pd.read_csv(N/'dim_season_week.csv').set_index('week_id')
dim=pd.read_csv(N/'dim_promotion.csv').set_index('promo_id')
nulls=0;exps=[];profiles=[];segments=[];effects=[]
stats=pd.read_csv(O/'Synthetic_Realism_Comparison.csv')
for season in cal.season_id.unique():
 def read(path,name):return pd.read_csv(path/name/(season+'.csv'))
 for label,path in [('Previous',B),('Final',N)]:
  p=read(path,'fact_price_history');s=read(path,'fact_weekly_sales');i=read(path,'fact_inventory');x=read(path,'fact_promotion_style')
  for age,g in s[s.store_id!=1000].groupby('lifecycle_week_index'):
   profiles.append((label,age,len(g),g.units_sold.sum()))
  group=s.style_id.map(prod.product_group_name)
  for g,ii in group.groupby(group).groups.items():
   segments.append((season,label,g,len(ii),s.units_sold[ii].sum(),s.net_revenue[ii].sum(),(s.net_revenue[ii]-s.total_cogs[ii]).sum()))
  exps.append(x.assign(version=label,season=season))
  if label=='Previous':bs=s;bi=i;bp=p;continue
  test(season+' readback keys and schema',all(a[K].equals(bs[K]) for a in [s,i,p]) and not s.duplicated(K).any() and all(a.columns.equals(b.columns) for a,b in [(s,bs),(i,bi),(p,bp),(x,read(B,'fact_promotion_style'))]),'same ordered keys, weekly rows, splits and business columns')
  test(season+' protected attributes',s[['sales_id',*K,'lifecycle_week_index','units_returned']].equals(bs[['sales_id',*K,'lifecycle_week_index','units_returned']]) and i[['inventory_id',*K,'other_stock_movements']].equals(bi[['inventory_id',*K,'other_stock_movements']]) and p.regular_price.equals(bp.regular_price),'IDs, ages, returns, movements and base prices')
  y=s.units_sold; opening=i.opening_stock_units;available=opening+i.units_received;closing=i.closing_stock_units
  expected=np.select([(opening>0)&(closing>0),available==0],[0,7],default=np.nan)
  test(season+' serialized ledger',(closing==available-y).all() and (closing>=0).all() and np.allclose(i.days_out_of_stock,expected,equal_nan=True) and np.allclose(s.net_revenue,y*p.offered_price,atol=.001,rtol=0) and np.allclose(s.total_cogs,y*s.style_id.map(prod.unit_cost),atol=.001,rtol=0),'all stock, durations, revenue and cost rows')
  nulls+=i.days_out_of_stock.isna().sum()
  join=x.merge(p,on=K,validate='1:1')
  start=pd.to_datetime(x.week_id.map(cal.week_start_date))
  end=start+pd.Timedelta(days=6)
  eventstart=pd.to_datetime(x.promo_id.map(dim.start_date));eventend=pd.to_datetime(x.promo_id.map(dim.end_date))
  days=(pd.concat([end,eventend],axis=1).min(axis=1)-pd.concat([start,eventstart],axis=1).max(axis=1)).dt.days+1
  test(season+' week mapping and price',days.eq(x.exposure_days).all() and np.allclose(join.discount_fraction,(join.promo_discount_fraction*join.exposure_days/7).round(5)) and (abs(p.offered_price-p.regular_price*(1-p.discount_fraction))<.00501).all(),'calendar overlap and half-up cents')
  effects.append((season,(s.units_sold!=bs.units_sold).sum(),len(s)))
allx=pd.concat(exps)
test('unique exposure IDs',not allx.query("version=='Final'").promo_style_id.duplicated().any(),'all seasons')
for name in ['attribute_provenance.csv','dataset_dictionary.csv']:
 d=pd.read_csv(B/name)
 formulas={'promo_name':'Threadline scenario label','promo_type':'Configured festival or special','start_date':'Inclusive scheduled campaign start','end_date':'Inclusive scheduled campaign end','exposure_days':'Inclusive intersection of campaign and merchant week','promo_discount_fraction':'Seeded product event depth conditional on store and style eligibility','discount_fraction':'Mandatory markdown or event depth times exposure days / 7 rounded to five decimals','offered_price':'Regular price times one minus weekly effective discount, half-up cents'}
 for attr,rule in formulas.items():
  sel=d.attribute.eq(attr);d.loc[sel,'generation_method_or_formula']=rule;d.loc[sel,'description']=rule;d.loc[sel,'data_source']='Threadline simulated campaign calendar and pricing policy'
 sel=d.attribute.eq('promo_id');d.loc[sel,'generation_method_or_formula']='Stable scenario campaign ordinal'
 sel=d.attribute.eq('days_out_of_stock')
 if 'missing_count' in d:d.loc[sel,'missing_count']=nulls
 for col in ['limitations','provenance_notes']:
  if col in d:d.loc[sel,col]=f'{nulls:,} unknown durations under weekly accounting.'
 d.to_csv(N/name,index=False)
 for ent,g in d.groupby('entity'):
  files=N/ent.lower()
  f=next(files.glob('*.csv')) if files.is_dir() else N/(ent.lower()+'.csv')
  test(name+' coverage '+ent,set(g.attribute)==set(pd.read_csv(f,nrows=0).columns),len(g))
for row in pd.read_csv(P/'reports/retail_realism_revision/source_integrity.csv').itertuples():
 test('original '+row.file,digest(D/row.file)==row.source_sha256,'Matches previously verified original release')
h=pd.read_csv(D/'sales.csv').sort_values(['external_code','retail'])
p=pd.read_csv(D/'price_discount_series.csv').sort_values(['external_code','retail'])
assert np.array_equal(h[['external_code','retail']],p[['external_code','retail']])
cols=list(map(str,range(12)));observed=h[cols].values;discount=p[cols].values;g=h.external_code.map(prod.product_group_name)
desc=[]
for k in g.unique():
 a=observed[g==k];d=discount[g==k]
 desc.append((k,np.nanmean(d>0),np.nanmean(d[d>0]),a[d==0].mean(),a[d>0].mean()))
descriptive=pd.DataFrame(desc,columns=['group','discounted share','mean positive depth','regular units','discounted units'])
summary=stats.groupby('scenario').agg(rows=('rows','sum'),units=('units','sum'),revenue=('revenue','sum'),gross_profit=('gross_profit','sum'),lag=('lag','mean'),weekly_change=('abs_change','mean'),zero=('zero','mean'),zero_after_zero=('zero_after_zero','mean')).reset_index()
b=summary.set_index('scenario')
test('persistence regression',abs(b.loc['final','lag']-b.loc['previous','lag'])<.05 and abs(b.loc['final','weekly_change']-b.loc['previous','weekly_change'])<.15,'descriptive guardrails 0.05 correlation and 0.15 units. Cohort means on physical ages 0–11')
for name,msg in [('Causal elasticity','Elasticities are scenario settings. Seasonal timing, selection and inventory confound historical associations.'),('Source coverage','Festive brand creatives provide timing context. End dates, achieved discounts and conversion are unknown.'),('Deployment scope','Candidate covers business CSVs. Parquet and derived modeling tables require synchronized rebuild before promotion of the full project.')]:
 checks.append(dict(test=name,status='WARN',evidence=msg))
pd.DataFrame(checks).drop_duplicates('test',keep='last').to_csv(V,index=False)
e=allx.query("version=='Final'").groupby('promo_id').agg(exposures=('promo_id','size'),stores=('store_id','nunique'),styles=('style_id','nunique'),min_days=('exposure_days','min'),max_days=('exposure_days','max'),min_depth=('promo_discount_fraction','min'),max_depth=('promo_discount_fraction','max')).join(dim.promo_name)
fig,axes=plt.subplots(1,3,figsize=(15,4.7))
for name,x in allx.groupby('version'):
 counts=x.groupby('exposure_days').size()/len(x)
 axes[0].plot(counts.index,counts.values,'o-',label=name)
 f=pd.DataFrame(profiles,columns=['version','age','n','units']).query('version==@name').groupby('age').sum(numeric_only=True)
 axes[1].plot(f.index,f.units/f.n,label=name)
axes[0].set(title='Promotion exposure duration',xlabel='Days in merchant week',ylabel='Share of exposed pair-weeks')
axes[1].set(title='Physical-store sales',xlabel='Lifecycle index',ylabel='Mean weekly units')
axes[1].axvspan(11.5,25,color='#dddddd',alpha=.45)
sens=b.loc[['less sensitive','new calendar fixed','final','more sensitive'],'units']
axes[2].barh(['0.75 × group','Uniform −1.5','Group scenario','1.25 × group'],100*(sens/sens.iloc[1]-1),color='#207d87')
axes[2].set(title='Elasticity sensitivity',xlabel='% units relative to uniform −1.5')
axes[0].legend();axes[1].legend();fig.tight_layout();fig.savefig(O/'Pricing_and_Retail_Realism.png',dpi=155)
refs=pd.read_csv(O/'Real_World_Retail_References.csv')
mapping=[]
for row in refs.itertuples():
 if row.verified_start=='unknown':continue
 date=pd.to_datetime(cal.week_start_date);m=(date<=(row.verified_start if row.verified_end=='unknown' else row.verified_end))&(date+pd.Timedelta(days=6)>=row.verified_start)
 mapping.append((row.retailer,row.verified_start,', '.join(cal[m].season_id+' week '+cal[m].week_of_season.astype(str))))
report="""# Final promotion and elasticity refinement

**Decision. GO for controlled integration of the verified CSV release. Hold full-project cutover until the Parquet mirror and downstream modeling tables have been rebuilt and compared with these CSVs.** The existing calendar assigns all 1,848,276 rows to the same splits. Week 18–22 and 23–26 markdowns have priority on every active key. Three dated clearance events have zero incremental exposures because their calendar windows fall within those rules.

## Measured effects
Rupee amounts sum over the full scenario. Demand diagnostics average six cohort metrics on matched physical-store ages 0–11. The previous row replays the exact prior seed-42 release. The uniform row changes the calendar alone. The final row then changes the group response. Alternative sensitivities scale all five group parameters together. GP is simulated revenue less COGS.

"""+table(summary)+"""

## Evidence and implementation
The seven external campaign references and their directly supported details are in Real_World_Retail_References.csv. Observed external dates mapped to Threadline merchant weeks as follows.

"""+table(pd.DataFrame(mapping,columns=['retailer','start','merchant weeks']))+"""

The spring online previews, recurring national-brand events, Pujo and Diwali offer windows are simulated plans. Their dates are in dim_promotion.csv. Kolkata is a synthetic store geography. Published Pujo/Diwali creative and store activity support the theme. Their discounts and membership assumptions are simulation choices. Shoppers Stop announced a December 23 start and up to 51% off. Only its start week is mapped because the end date is unknown. The online previews move earlier than the June clearance references so that Threadline can offer a distinct spring event. External observations do not enter fitted demand parameters or model features.

Realized exposure by active campaign:

"""+table(e.reset_index())+"""

An independent seeded store and style gate determines participation per campaign. The same participating style receives the same event depth across stores. Advertised reference ceilings are context. Weekly effective depth weights simulated event depth by eligible days divided by seven, assuming equal exposure per day. Duration, item depth, group sensitivity, store demand and stock constraints jointly determine realized effectiveness. There is no extra event-specific conversion coefficient. This weekly price is a modeled average and cannot recover daily basket prices.

Group elasticities are Topwear −1.8, Bottomwear −1.4, Dresses −1.6, Outerwear −1.1 and One-piece wear −1.3. This modest spread brackets the earlier −1.5 control. Values and their ordering are explicit assumptions. Full-history Visuelle summaries below describe confounding and price support only. Discounted weeks often occur later in the lifecycle. One historical discount is missing. No slope was fitted to these summaries.

"""+table(descriptive)+"""

The generator uses the prior seasonal origin cutoffs, correlated shocks, marginal distributions, seed, lifecycle decay, opening allocation and inventory review. It replays the original incremental Poisson count at each key. A smaller expected lift thins that original count, while a larger lift adds only the difference in expected counts. Common baseline counts isolate effects of price. The supply forecast incorporates the known offer calendar. Only changed demand, future known offers or their ledger consequences affect realized outcomes. Elasticity settings reside exclusively in the generation implementation. Weekly outcomes and generated profit are excluded from pre-week pricing inputs.

## Reproduction and integration
Run generate.py then finish.py using the project Python environment. Final_Validation_Results.csv records release checks and interpretation limits. The backup is a ZIP of the existing working synthetic_csv directory with member-level byte verification. To stage integration, unpack the candidate to a new sibling release, compare schemas, keys and splits, then rebuild corresponding Parquet and preprocessing outputs against that staged release. Require row/column parity, decimal precision, nullable duration and cent-level financial reconciliation before switching the consuming path. To roll back, switch consumers to the prior release. If the working CSV directory needs restoration, extract the verified archive into an empty sibling directory, compare each file hash to the backup manifest and switch the configured CSV path to that directory. Retain version-matched downstream artifacts during rollback. No working pointer was switched.

![Pricing and demand comparison](Pricing_and_Retail_Realism.png)
"""
(O/'Final_Synthetic_Data_Report.md').write_text(report,encoding='utf-8')
(N/'README.md').write_text('Threadline final synthetic pricing scenario. See ../../Final_Synthetic_Data_Report.md for weekly effective prices, calibration, source evidence, validation and rollback. Weekly facts join on style_id, store_id, week_id. Aggregate competitor quotes before joining.\n',encoding='utf-8')


import json
predictors=json.loads((P/'config/stage_11_1.json').read_text(encoding='utf-8-sig'))['predictors']
allowed={'category_name','color','fabric','channel_type','region','season_name','week_of_season','lifecycle_week_index','opening_stock_units','log_relative_price','lag1_units_sold','lag1_discount_fraction','lag1_days_out_of_stock','lag1_comp_price_mean_inr'}
test('predictor contract',set(predictors)==allowed,'14 established pre-week predictors. No response parameters, same-week outcomes or financial targets.')
exposure_rows=[]
for label,xx in allx.groupby('version'):
 exposure_rows.append((label,len(xx),xx.promo_discount_fraction.nunique(),xx.exposure_days.mean(),xx.promo_discount_fraction.mean()))
with (O/'Final_Synthetic_Data_Report.md').open('a',encoding='utf-8') as report_file:
 report_file.write('\n## Weekly participation and scenario interpretation\n\n'+table(pd.DataFrame(exposure_rows,columns=['version','exposed pair-weeks','event depth levels','mean exposure days','mean event depth']))+'\n\n')
 report_file.write('At a common 30% markdown, the assumed demand multipliers range from 1.48 for Outerwear to 1.90 for Topwear before stock constraints. The 14 configured demand predictors pass the existing feature allowlist check. Model-ready tables must be regenerated from the staged facts.\n')

test('response sensitivity',b.loc['less sensitive','units']<b.loc['final','units']<b.loc['more sensitive','units'],'paired scenario unit totals rise across 0.75x, 1x and 1.25x elasticity magnitudes')
test('promotion variation',allx.query("version=='Final'").exposure_days.nunique()>1 and allx.query("version=='Final'").promo_discount_fraction.nunique()>2,'variable event depth and weekly exposure')
with (O/'Final_Synthetic_Data_Report.md').open('a',encoding='utf-8') as f:
 f.write('\n## Campaign sources\n\n')
 for row in refs.itertuples():
  f.write(f'- [{row.retailer} • {row.event} • {row.known_publication_or_period}]({row.source})\n')
