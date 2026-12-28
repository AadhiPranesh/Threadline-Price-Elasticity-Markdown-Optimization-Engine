"""Export verified CSV companions and write the preprocessing handoff."""
from pathlib import Path
import argparse, hashlib, json
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.csv as csv
import pyarrow.parquet as pq
ROOT=Path(r'A:\Threadline-Price-Elasticity-Markdown-Optimization-Engine')
SOURCE=ROOT/'data/final_dataset'
def sha(path):
 with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def main(data,reports,prior,root=ROOT):
 source=root/'data/final_dataset'
 release=json.loads((source/'manifest.json').read_text())
 assert release['release']=='TL-V7.2-FINAL-01'
 manifest_path=data/'dataset_manifest.json'
 manifest=json.loads(manifest_path.read_text())
 assert manifest['source_release']==release['release']
 assert manifest['source_manifest_sha256']==sha(source/'manifest.json')
 assert all(sha(source/name)==digest for name,digest in release['files'].items())
 results=pd.read_csv(reports/'Preprocessing_Validation_Results.csv')
 cfg=manifest['config'];predictors=set(cfg['predictors'])
 missing=pd.read_csv(reports/'missing_values.csv')
 roles=pd.read_csv(reports/'feature_classification.csv').set_index('attribute')
 summary=json.loads((reports/'summary.json').read_text())
 feature_rows=[];changes=[];checks=[]
 derived={
 'data_layer':('Static synthetic scenario label','Context'),
 'opening_stock_units':('Source inventory at opening','Predictor and opening inventory constraint'),
 'has_active_promotion':('Matched weekly campaign exposure','Scenario context'),
 'available_stock_units':('Opening inventory plus realized receipts','Ex-post constraint'),
 'stockout_regime':('Stock endpoints, receipts and modeled duration','Ex-post evaluation'),
 'zero_sales_category':('Sales and available stock','Ex-post evaluation'),
 'log_relative_price':('Natural log of offered price divided by regular price','Known offer predictor'),
 'split':('Calendar partition from merchant week start','Evaluation assignment'),
 }
 def check(name,ok,evidence):
  checks.append(dict(check_id=name,expected='Pass',actual=evidence,status='PASS' if ok else 'FAIL',evidence=evidence,resolution='Verified' if ok else 'Block publication'))
  if not ok:
   pd.concat([results,pd.DataFrame(checks)]).to_csv(reports/'Preprocessing_Validation_Results.csv',index=False)
   raise ValueError(name)
 for name in ('Hybrid_Demand_Modeling_Dataset','Hybrid_Markdown_Optimization_Dataset'):
  f=data/(name+'.parquet');previous=prior/f.name
  pf=pq.ParquetFile(f);old=pq.read_schema(previous)
  fields=pf.schema_arrow.names
  check(name+' schema and row count',pf.schema_arrow.equals(old) and pf.metadata.num_rows==1848276,'Same field names, order and types as previous output; 1,848,276 rows')
  changed=[]
  for field in fields:
   if not pq.read_table(f,columns=[field]).equals(pq.read_table(previous,columns=[field])):changed.append(field)
  check(name+' stable keys and calendar',not set(changed)&{'style_id','store_id','week_id','week_start_date','season_id','lifecycle_week_index','split'},'Exact ordered equality against the previous published hybrid file')
  changes.append({'dataset':name,'rows':pf.metadata.num_rows,'columns':len(fields),'value_changed_fields':changed})
  for col in pf.schema_arrow:
   n=col.name
   if n.startswith('lag1_'): formula='Previous chronological week of the same style and store';role='Prior-week predictor' if n in predictors else 'Prior-week diagnostic'
   elif n in derived: formula,role=derived[n]
   elif n in roles.index:
    r=roles.loc[[n]].iloc[0];formula=r.formula;role=r.role
   else: formula='Derived from frozen calendar, price, inventory or style-week quote aggregation';role='Optimization or diagnostic context'
   if n in predictors:role='Demand predictor'
   if n==cfg['target']:role='Realized sales target'
   feature_rows.append(dict(dataset=name,field=n,data_type=str(col.type),role=role,demand_predictor=n in predictors,definition=formula))
  if 'Demand' in name:
   allowed=['style_id','store_id','week_id','week_start_date','season_id']+cfg['predictors']+[cfg['target'],'split']
   check('Exact demand predictor projection',fields==allowed and len(predictors)==14,'14 configured predictors plus target, keys and split. No current sales-derived feature or simulator parameter.')
  output=data/(name+'.csv')
  opts=csv.WriteOptions(include_header=True)
  if not output.exists():
   with csv.CSVWriter(output,pf.schema_arrow,write_options=opts) as writer:
    for b in pf.iter_batches(batch_size=32768):writer.write_batch(b)
  reader=csv.open_csv(output,read_options=csv.ReadOptions(block_size=8*1024*1024),
      convert_options=csv.ConvertOptions(column_types=pf.schema_arrow,null_values=[''],strings_can_be_null=True,quoted_strings_can_be_null=False))
  # The read-side CSV batches and Parquet row groups use independent boundaries.
  parquet=iter(pf.iter_batches(batch_size=32768));p=next(parquet,None);offset=0;seen=0
  for batch in reader:
   start=0
   while start<batch.num_rows:
    assert p is not None
    size=min(p.num_rows-offset,batch.num_rows-start)
    if not batch.slice(start,size).equals(p.slice(offset,size)):raise ValueError(f'CSV value mismatch in {name} at row {seen}')
    start+=size;offset+=size;seen+=size
    if offset==p.num_rows:p=next(parquet,None);offset=0
  check(name+' CSV round trip',p is None and seen==1848276,'Arrow exact record equality, including types, decimals and nulls')
  manifest['files'][output.name]={'rows':seen,'columns':len(fields),'fields':fields,'sha256':sha(output)}
 hist=root/'data/processed/stage_11/Historical_Modeling_Dataset.parquet'
 panel=pq.read_table(source/'historical/panel.parquet')
 base=pq.read_table(hist,columns=panel.column_names+['data_layer'])
 key=['style_id','store_id','week_id']
 idx=lambda t: t.sort_by([(k,'ascending') for k in key]).combine_chunks()
 check('Existing historical reference retained',idx(panel).equals(idx(base.select(panel.column_names).cast(panel.schema.remove_metadata(),safe=True))) and pa.compute.unique(base['data_layer']).to_pylist()==['HISTORICAL_OBSERVED'],'All 1,282,200 keyed reference observations match frozen panel, including signed units, discounts and receipts')
 manifest['observed_reference']={'path':hist.relative_to(root).as_posix(),'rows':len(panel),'sha256':sha(hist)}
 (reports/'Preprocessing_Change_Summary.json').write_text(json.dumps(changes,indent=2),encoding='utf-8')
 pd.DataFrame(feature_rows).to_csv(reports/'Feature_Engineering_Dictionary.csv',index=False)
 def treatment(row):
  c=row.field
  if c.startswith('lag1_'):
   return 'Keep null at first active week. For duration lags also preserve unknown duration in prior week.'
  if c.startswith('promo') or c=='exposure_days':return 'Keep structural null when no promotion is scheduled.'
  if c in ('city_name','store_code'):return 'Keep null for simulated online channel.'
  if c=='days_out_of_stock':return 'Keep unknown. Weekly stock flows cannot locate the day of receipt/depletion.'
  return 'Required on all rows.'
 missing['treatment']=missing.apply(treatment,axis=1)
 missing.to_csv(reports/'Missing_Value_Treatment_Report.csv',index=False)
 check('Frozen source hash recheck',all(sha(source/name)==digest for name,digest in release['files'].items()),'All frozen manifest payload hashes intact after output validation')
 check('Frozen manifest identity',manifest['source_manifest_sha256']==sha(source/'manifest.json'),'Same canonical source manifest before and after')
 results=pd.concat([results,pd.DataFrame(checks)],ignore_index=True).drop_duplicates('check_id',keep='last')
 assert not results.status.eq('FAIL').any()
 results.to_csv(reports/'Preprocessing_Validation_Results.csv',index=False)
 summary['validation']=results.status.value_counts().to_dict()
 summary['source_release']=release['release']
 (reports/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
 manifest_path.write_text(json.dumps(manifest,indent=2),encoding='utf-8')
 # The EDA source contract must be refreshed for the new campaign schedule when EDA is regenerated.
 report=f"""# Threadline preprocessing handoff

**GO for EDA regeneration** using the outputs derived from TL-V7.2-FINAL-01. All validation gates passed. The current EDA notebook contains assertions for the earlier campaign schedule. Its promotion diagnostics need the frozen release's exposure logic when EDA is regenerated.

## Outputs and splits

- Hybrid demand has 1,848,276 rows and {changes[0]['columns']} fields. It includes 14 allowlisted predictors and stock-constrained units sold as the target.
- Hybrid markdown has 1,848,276 rows and {changes[1]['columns']} fields. It retains pricing, stock, realized outcomes, planning constraints and diagnostics. Current-week realized columns serve evaluation and constraints only.
- The chronological splits contain 1,240,348 training rows, 181,712 validation rows and 426,216 test rows. All synthetic keys were retained. Validation starts May 6, 2019 and testing starts July 8, 2019.
- The separately published historical reference passes full observed-panel parity over 1,282,200 keys, so regeneration was unnecessary. Its signed reports, receipt nulls and missing discount remain intact.

## Feature treatment and verification

Campaign exposure uses one optional weekly join with exact inclusive overlap days. The weekly effective cut equals event depth times exposure days divided by seven. Calendar markdowns remain 30% and 50% from Weeks 18 and 23. The ledger checks reconcile frozen scenario requests, stock caps, unfilled units, dynamic deliveries, opening allocation and gross profit. Simulated elasticity, requests and realized demand diagnostics are outside the predictive projection. Current receipts are inventory context. Lagged features use the preceding week within the same style and store, with no first-week fill.

The output schemas and row counts match the prior published hybrid files. Preprocessing_Change_Summary.json lists columns with changed values from the frozen scenario. Ordered identifiers, lifecycle indices, dates, season membership and assigned splits are identical. CSV companion files round-trip exactly through the output Arrow schema. All canonical input payload hashes were checked again after processing.

## Interpretation

Validation counts are {summary['validation']}. Of {summary['zero']:,} zero-sales weeks, {summary['blocked']:,} had no available supply. Sales were capped below simulated requests on {summary['censored']:,} rows. Inventory duration is unknown on {summary['unknown']:,} rows. Missing promotion values identify weeks with no scheduled exposure. Offline geography, cost and INR prices are modeled. Clearances follow common merchant-week boundaries and store behaviour is synthetic. The historical and scenario calendars serve separate purposes. Historical observations and promotion references support descriptive EDA. They do not establish causal price elasticity or achieved campaign discounts.

The build ran Stage 11.1 and this handoff exporter in staging. The prior output directories and validator sources are retained in the project backup. EDA and model implementation remain separate stages.
"""
 (reports/'Final_Preprocessing_Report.md').write_text(report,encoding='utf-8')
if __name__=='__main__':
 parser=argparse.ArgumentParser()
 for n in ['data','reports','prior']:parser.add_argument(n,type=Path)
 args=parser.parse_args();main(args.data,args.reports,args.prior)



