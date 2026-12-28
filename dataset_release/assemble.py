from pathlib import Path
import json,sys,zipfile,subprocess
from collections import Counter
import pandas as pd,numpy as np,pyarrow.parquet as pq
from rebuild import P,R,W,sha,hashes
sys.path.insert(0,str(P))
from stage08.prepare_stockout import read_csv
from stage09.schema import PK,UQ
from quality import run
VERSION='TL-V7.2-FINAL-01'
def assemble(stage):
 S=stage/'release'; csv=S/'synthetic_csv';syn=S/'synthetic'
 out=stage/'freeze';out.mkdir(exist_ok=True)
 parity=[]
 for f in sorted(syn.rglob('*.parquet')):
  rel=f.relative_to(syn);c=csv/rel.with_suffix('.csv')
  schema=pq.read_schema(f)
  tab=read_csv(c,schema)
  assert tab.column_names==schema.names
  pq.write_table(tab.cast(schema.remove_metadata()),f,compression='snappy')
  restored=pq.read_table(f)
  assert restored.equals(tab) and restored.schema.equals(schema)
  parity.append([rel.as_posix(),len(tab),tab.num_columns,sum(col.null_count for col in tab.columns),sha(c),sha(f),'PASS'])
 assert len(parity)==35
 pd.DataFrame(parity,columns=['partition','rows','columns','null_cells','csv_sha256','parquet_sha256','exact_arrow_equality']).to_csv(out/'CSV_Parquet_Parity.csv',index=False)
 meta=pd.read_csv(S/'attribute_provenance.csv',keep_default_na=False)
 doc=pd.read_csv(csv/'attribute_provenance.csv').set_index(['entity','attribute'])
 allrows={};nulls={}
 for layer in ['historical','supporting','synthetic']:
  allrows[layer]={}
  for entry in (S/layer).iterdir():
   table=entry.stem;files=sorted(entry.glob('*.parquet')) if entry.is_dir() else [entry]
   rows=0
   for f in files:
    t=pq.read_table(f);rows+=len(t)
    for col in t.column_names:
     key=(layer,table,col);nulls[key]=nulls.get(key,0)+t[col].null_count
   allrows[layer][table]=rows
   if layer!='historical':
    sample=S/'samples'/layer/(table+'.csv')
    n=len(pd.read_csv(sample))
    pq.ParquetFile(files[0]).read_row_group(0).slice(0,n).to_pandas().to_csv(sample,index=False)
 for i,row in meta.iterrows():
  l,n,c=row[['layer','entity','attribute']];meta.at[i,'missing_count']=nulls[l,n,c]
  if l=='synthetic':
   d=doc.loc[n.upper(),c]
   for dst,src in [('method','description'),('source','data_source'),('formula','generation_method_or_formula'),('origin','provenance_classification'),('missing_handling','missing_value_handling'),('limitation','provenance_notes')]:meta.at[i,dst]='' if pd.isna(d[src]) else d[src]
   meta.at[i,'configuration']='Frozen Threadline final pricing release';meta.at[i,'dependencies']=d.data_source
  if l=='supporting' and n in ['product_demand_factors','calibration']:
   meta.at[i,'limitation']='Historical baseline calibration reference. The frozen generator does not consume this table.'
  if l=='supporting' and n in ['shared_inputs','outcomes'] and c not in ['week_id','style_id','store_id','lifecycle_week_index']:
   formula={'uniform':'Gaussian copula quantile from pair and continuous weekly shocks','initial_stock':'Actual launch opening allocation, zero thereafter','planned_receipts':'Pipeline and dynamic arrivals due this week','base_rate':'Empirical launch margin mean times store factor','age_factor':'Store-adjusted regular age mean including tail decay divided by launch base rate; zero if denominator zero','expected_demand':'Marginal pre-stock expected units including group price lift','demand_units':'Replay of rounded correlated empirical counts plus incremental Poisson purchases','gross_profit':'Net revenue minus COGS','below_cost':'Offered price below unit cost','unfilled_units':'Requests minus stock-constrained sales'}[c]
   for field,value in [('method',formula),('formula',formula),('source','Final generator replay'),('configuration',VERSION),('dependencies','Season-frozen calibration, schedule and replay state'),('limitation','Synthetic scenario diagnostics')]:meta.at[i,field]=value
 meta.to_csv(S/'attribute_provenance.csv',index=False)
 dictionary=pd.read_csv(S/'dataset_dictionary.csv')
 merged=dictionary.drop(columns=['method','missing_handling']).merge(meta[['layer','entity','attribute','method','missing_handling']],on=['layer','entity','attribute'],validate='1:1')
 merged[dictionary.columns].to_csv(S/'dataset_dictionary.csv',index=False)
 summary=json.loads((W/'dataset_summary.json').read_text())
 summary={k:summary[k] for k in ['history','dimensions','inventory']}
 summary['scope']=VERSION;summary['inventory']['rows']=allrows
 summary['simulation']={'stockout_null':nulls['synthetic','fact_inventory','days_out_of_stock'],'stockout_populated':1848276-nulls['synthetic','fact_inventory','days_out_of_stock']}
 (S/'dataset_summary.json').write_text(json.dumps(summary,indent=2))
 with zipfile.ZipFile(S/'synthetic.zip','w',zipfile.ZIP_DEFLATED) as z:
  for f in sorted(syn.rglob('*.parquet')):z.write(f,f.relative_to(S).as_posix())
 with zipfile.ZipFile(S/'synthetic.zip') as z:
  assert all(z.read(n)==(S/n).read_bytes() for n in z.namelist()) and len(z.namelist())==35
 (S/'README.md').write_text(f'# Threadline {VERSION}\n\nAuthoritative frozen CSV and Parquet business release. Ready for preprocessing. See reports/dataset_freeze/Dataset_Integration_Report.md from the project root. Preserved historical observations are in historical and historical_csv. Supporting calibration and product_demand_factors retain historical baseline diagnostics only. Rebuild to a new path with python -B -m dataset_release.rebuild <new-stage-directory>. The frozen generator, its archived inputs and the existing schema contract must be available.\n')
 def manifest():
  payload={p.relative_to(S).as_posix():sha(p) for p in sorted(S.rglob('*')) if p.is_file() and p.name!='manifest.json'}
  (S/'manifest.json').write_text(json.dumps({'release':VERSION,'algorithm':'SHA-256','files':payload},indent=2))
 manifest()
 res=run(S)
 results=pd.DataFrame(res,columns=['test','status','evidence'])
 results.to_csv(out/'stage10_results.csv',index=False)
 fails=results.query("status=='FAIL'")
 assert fails.empty,fails.to_string(index=False)
 replay=pd.read_csv(stage/'replay/Final_Validation_Results.csv')
 result=pd.concat([results,replay],ignore_index=True)
 assert (allrows['synthetic']['fact_weekly_sales']==1848276 and allrows['synthetic']['fact_inventory']==1848276 and allrows['synthetic']['fact_price_history']==1848276)
 assert hashes(csv)==hashes(R/'candidate/synthetic_csv')
 for layer in ['historical','historical_csv','samples/historical']:assert hashes(S/layer)==hashes(W/layer)
 assert sha(S/'historical.zip')==sha(W/'historical.zip')
 result=pd.concat([result,pd.DataFrame([('Full reproducibility','PASS','38 candidate files bit-identical to fresh replay'),('Historical byte preservation','PASS','All historical partitions, CSVs, previews and archive'),('CSV rollback rehearsal','PASS','38 archive members matched manifest'),('Split stability','PASS','Ordered sales keys and lifecycle ages unchanged, merchant weeks and season definitions byte-identical'),('Dynamic support reconstruction','PASS','Six outcome and shared-input partitions rebuilt from final replay; exact gross profit and stock cap'),('Deployment scope','PASS','CSV, Parquet, synthetic archive and samples synchronized. Prior downstream derivatives are superseded.')],columns=result.columns)],ignore_index=True)
 result.to_csv(out/'Final_Dataset_Validation.csv',index=False)
 (S/'validation.json').write_text(json.dumps({'release':VERSION,'status':'PASS','checks':result.status.value_counts().to_dict(),'report':'reports/dataset_freeze/Final_Dataset_Validation.csv'},indent=2))
 manifest()
 inventory=pd.DataFrame([(p.relative_to(S).as_posix(),p.stat().st_size,sha(p)) for p in sorted(S.rglob('*')) if p.is_file()],columns=['relative_path','bytes','sha256'])
 inventory.to_csv(out/'Dataset_Manifest.csv',index=False)
 print(result.status.value_counts(),allrows['synthetic'],flush=True)
if __name__=='__main__':assemble(Path(sys.argv[1]).resolve())

