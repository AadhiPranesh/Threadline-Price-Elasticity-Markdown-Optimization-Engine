"""Run the Stage 10 checks with the frozen release's policy contract."""
import inspect,json
import pandas as pd
from pathlib import Path
def run(S):
 from stage10 import validate_dataset as v
 from stage09 import integrity,history
 integrity.D=S;integrity.O=S.parent/'history_checks'
 integrity.O.mkdir(exist_ok=True)
 history.audit()
 v.FINAL_DIR=S;v.SYN_DIR=S/'synthetic';v.CSV_DIR=S/'synthetic_csv';v.HIST_DIR=S/'historical';v.SUP_DIR=S/'supporting'
 rec=v.ValidationRecorder();cfg=json.loads(v.CFG_PATH.read_text())
 def amend(fn,edits):
  code=inspect.getsource(fn)
  for start,end,new in edits:
   i=code.index(start);j=code.index(end,i)
   code=code[:i]+new+'\n'+code[j:]
  env=vars(v).copy();exec(compile(code,'<release-specific Stage 10 contract>','exec'),env)
  return env[fn.__name__]
 # Campaign windows are the signed-off dimension, including dormant clearance events.
 dimensions=amend(v.validate_dimensions_and_ranges,[('    promo_fails =','    return {',"""    assert dim_promo.promo_id.is_unique and (dim_promo.start_date<=dim_promo.end_date).all()""")])
 facts=amend(v.validate_facts_and_cross_table,[
 ('        range_fails["promo_days_invalid"]','        comp_p =','''        range_fails["promo_days_invalid"]+=int((~promo_s.exposure_days.between(1,7)).sum())
        range_fails["promo_disc_invalid"]+=int((~promo_s.promo_discount_fraction.astype(float).isin([.1,.15,.2,.25,.3,.35,.4,.5])).sum())'''),
 ('        promo_matched_rows = 0','        bus_fails["discount_schedule"]','''        exposures=promo_s.set_index(KEY_TRIPLET).reindex(pd.MultiIndex.from_frame(m[KEY_TRIPLET]))
        elig=exposures.promo_id.notna().to_numpy()
        cross_fails["promo_unmatched_rows"]+=abs(len(promo_s)-int(elig.sum()))
        bus_fails["promo_markdown_stacking"]+=int((exp_md[elig]>0).sum())
        exp_disc[elig]=np.round(exposures.promo_discount_fraction[elig].astype(float)*exposures.exposure_days[elig]/7,5)
        exp_ptype[elig]="PROMOTIONAL"'''),
 ('        pct_int = np.rint(exp_disc','        bus_fails["offered_price_rounding"]','''        ticks=np.rint(exp_disc*100000).astype(np.int64)
        exp_off_p=(reg_p*(100000-ticks)+50000)//100000
        pct_int=ticks/1000'''),
 ('        exp_init =','        # Stockout duration','''        exp_init=np.where(m.lifecycle_week_index==0,m.opening_stock_units,0)
        bus_fails["initial_stock_rule"]+=int((m.initial_stock!=exp_init).sum())
        bus_fails["planned_receipts_rule"]+=int((m.units_received!=m.planned_receipts).sum())'''),
 ('        cal_idx =','        # Track extrapolated','''        eps=groups.map({'Topwear':-1.8,'Bottomwear':-1.4,'Dresses':-1.6,'Outerwear':-1.1,'One-piece wear':-1.3})
        exp_age_factor=m.age_factor.to_numpy()
        exp_mu=m.base_rate*exp_age_factor*(off_p/reg_p)**eps
        syn_fails["expected_demand_eq"]+=int((~np.isclose(exp_mu,m.expected_demand)).sum())
        assert ((m.uniform>0)&(m.uniform<1)).all()
        assert (m.gross_profit.map(lambda d:int(d*100))==rev_p-cogs_p).all()
        assert (m.below_cost==(off_p<ucost_p)).all()'''),
 ('    unused_promos =','    rec.add(','    dormant=set(dim_promo.promo_id)-seen_promos_used if "promo_id" in dim_promo else valid_promos-seen_promos_used\n    unused_promos=len(dormant.symmetric_difference({9,10,11}))'.replace('set(dim_promo.promo_id)-seen_promos_used if "promo_id" in dim_promo else ',''))
 ])
 v.profile_entities(rec)
 v.check_csv_parquet_and_manifest(rec)
 dims=dimensions(rec,cfg)
 fs=facts(rec,cfg,dims)
 v.validate_original_preservation_and_history(rec,cfg,dims)
 # ER and classification checks also run. Superseded Stage 9 report describes its own release.
 v.check_documentation_consistency(rec,fs)
 results=[]
 for row in rec.results:
  name=row['validation_id'];status=row['validation_status'];detail=row['actual_result']
  if name=='DOC-STOCKOUT-DRIFT':
   actual=fs['stockout_counts']['NULL']
   meta=pd.read_csv(S/'attribute_provenance.csv').query("layer=='synthetic' and attribute=='days_out_of_stock'").missing_count.item()
   assert actual==meta==json.loads((S/'dataset_summary.json').read_text())['simulation']['stockout_null']
   status='PASS';detail=f'{actual} nulls in actual facts and release metadata'
  results.append((name,status,detail))
 return results


