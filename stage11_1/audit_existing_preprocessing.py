"""Read-only verification of the release and both earlier stages."""
from pathlib import Path
import json

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pyarrow.csv as csv
import pyarrow as pa
import hashlib

root = Path(__file__).resolve().parents[1]
src = root/'data/final_dataset'
syn = src/'synthetic'
prev = root/'data/processed/stage_11'
out = prev.with_name('stage_11_1')
rep = root/'reports/stage_11_1'
prior = rep.with_name('stage_11')
md = prev/'Markdown_Optimization_Dataset.parquet'
base = prev/'Integrated_Hybrid_Dataset.parquet'
hist = prev/'Historical_Modeling_Dataset.parquet'
demand = out/'Hybrid_Demand_Modeling_Dataset.parquet'
opt = out/'Hybrid_Markdown_Optimization_Dataset.parquet'
K = ['style_id','store_id','week_id']
P = K[:2]
def sha(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()
load = lambda p: json.loads(p.read_text(encoding='utf-8-sig'))
cfg = load(root/'config/stage_11_1.json')
sim = load(root/'config/stage_08.json')['simulation']
cut = pd.Timestamp(sim['demand']['calibration_cutoff_exclusive'])
test = pd.Timestamp(pd.read_parquet(syn/'dim_season.parquet').start_date.sort_values().iloc[-cfg['test_seasons']])
prov = pd.read_csv(src/'attribute_provenance.csv').query("layer=='synthetic'")
checks = []
facts = {}

def save(p, obj):
    clean=json.loads(json.dumps(obj,default=str),parse_constant=lambda _: None)
    p.write_text(json.dumps(clean,indent=2,allow_nan=False), encoding='utf8')

def check(name, expected, actual, ok, evidence, action='Retain verified values'):
    status = ok if isinstance(ok,str) else ('PASS' if ok else 'FAIL')
    checks.append(dict(check_id=name,expected=expected,actual=actual,status=status,evidence=evidence,resolution=action))
    pd.DataFrame(checks).to_csv(rep/'Preprocessing_Validation_Results.csv',index=False)
    print(name,status,str(actual)[:180],flush=True)

def read(p, cols=None):
    t = pq.read_table(p,columns=cols)
    for i,f in enumerate(t.schema):
        if pa.types.is_decimal(f.type):
            t=t.set_column(i,f.name,t.column(i).cast(pa.float64()))
    return t.to_pandas(date_as_object=False)

def audit():
    rep.mkdir(exist_ok=True)
    out.mkdir(exist_ok=True)
    for n,path,col,expected in [(10,'validation_results','validation_status',dict(PASS=100,WARNING=8,NOT_VERIFIED=2)),
                                (11,'preprocessing_validation_results','status',dict(PASS=14,WARNING=1))]:
        f=rep.with_name('stage_'+str(n))/(path+'.csv')
        counts=pd.read_csv(f)[col].str.replace(' ','_').value_counts().to_dict()
        check('Archive'+str(n),expected,counts,counts==expected,f.name)
    summary=load(prior/'preprocessing_summary.json')
    for item in summary['datasets'].values():
        path=root/item['path']
        meta=pq.ParquetFile(path).metadata
        dims=[meta.num_rows,meta.num_columns,path.stat().st_size]
        check(path.stem,[item[k] for k in ('rows','columns','bytes')],dims,dims==[item[k] for k in ('rows','columns','bytes')],path.name)
    files=load(src/'manifest.json')['files']
    bad=[f for f,h in files.items() if sha(src/f)!=h]
    check('SHA256','95 intact',f'{len(files)} files, differences {bad}',len(files)==95 and not bad,'manifest.json')
    bad=[]
    paths=list(syn.rglob('*.parquet'))
    for p in paths:
        t=pq.read_table(p)
        c=csv.read_csv(src/'synthetic_csv'/p.relative_to(syn).with_suffix('.csv'),
            convert_options=csv.ConvertOptions(column_types=t.schema,null_values=[''],strings_can_be_null=True,quoted_strings_can_be_null=False))
        if not t.equals(c): bad.append(p.name)
    check('Parity','35 identical',f'{len(paths)} compared, differences {bad}',len(paths)==35 and not bad,'Arrow typed CSV equality including nulls and order')
    dic=pd.read_csv(src/'dataset_dictionary.csv').query("layer=='synthetic'")
    check('Dictionary','73 aligned',len(prov),len(prov)==73 and dic.reset_index(drop=True).equals(prov[dic.columns].reset_index(drop=True)),'dataset_dictionary.csv and attribute_provenance.csv')
    for e,g in prov.groupby('entity'):
        p=syn/e if (syn/e).is_dir() else syn/(e+'.parquet')
        pk=g[g.key_component].attribute.tolist()
        t=pq.read_table(p)
        types={f.name:str(f.type) for f in t.schema}
        key=t.select(pk).to_pandas()
        errors=int(key.duplicated().sum()+key.isna().any(axis=1).sum())
        if e=='fact_competitor_price':
            errors+=int(t.select(['style_id','week_id','competitor_name']).to_pandas().duplicated().sum())
        if e=='fact_promotion_style':
            errors+=int((~t['promo_id'].to_pandas().isin(pd.read_parquet(syn/'dim_promotion.parquet').promo_id)).sum())
        check(e,'typed, unique keys, no invalid references',f'{len(key)} rows, {errors} key errors, types match={types==dict(zip(g.attribute,g.data_type))}',not errors and types==dict(zip(g.attribute,g.data_type)),str(pk))
        del t,key
    fc=pd.read_csv(prior/'feature_classification.csv')
    keys=set(zip(fc.source_entity.str.lower(),fc.attribute_name))
    check('Roles','73 unique source roles',len(keys),len(fc)==73 and keys==set(zip(prov.entity,prov.attribute)),'feature_classification.csv vs provenance')
    script=root/'stage11/preprocess_dataset.py'
    try:
        compile(script.read_text(encoding='utf-8-sig'),str(script),'exec')
        check('Legacy','compiles','compiles',True,script.name)
    except SyntaxError as exc:
        check('Legacy','compiles',f'Invalid syntax at line {exc.lineno}','WARNING',script.name,'Use verified outputs directly. Preserve archived file.')
    replay()
    history()
    save(rep/'audit.json',dict(checks=checks,facts=facts,hashes={p.name:sha(p) for p in (md,base,hist,src/'manifest.json')}))

def replay():
    # Reuse the original joins in bounded memory, one cohort at a time.
    for season in pd.read_parquet(syn/'dim_season.parquet').season_id:
        def part(name):
            p=syn/name
            return read(p/(season+'.parquet') if p.is_dir() else p.with_suffix('.parquet'))
        x=pq.read_table(base,filters=[('season_id','=',season)]).to_pandas(date_as_object=False)
        for c in x.select_dtypes('object'):
            if pa.types.is_decimal(pq.read_schema(base).field(c).type): x[c]=x[c].astype(float)
        bad=[]
        for e in prov.entity.unique():
            y=part(e)
            if e=='fact_competitor_price':
                y['competitor_price']=y.competitor_price.astype(float)
                y=y.pivot(index=['style_id','week_id'],columns='competitor_name',values='competitor_price')
                y.columns=['comp_'+c.split()[-1].lower()+'_price_inr' for c in y]
                for op in ['min','mean','median','max']:
                    y['comp_price_'+op+'_inr']=getattr(y.iloc[:,:3],op)(axis=1)
                y['comp_quote_count']=y.iloc[:,:3].count(axis=1)
                y=y.reset_index()
                key=['style_id','week_id']
            elif e.startswith('fact'): key=K
            else: key=prov[(prov.entity==e)&prov.key_component].attribute.tolist()
            if e in ['dim_promotion','dim_season']:
                y=y.rename(columns={k:('promo_' if e=='dim_promotion' else 'season_')+k for k in ['start_date','end_date']})
            z=x[x.promo_id.notna()] if 'promo' in e else x
            idx=y.set_index(key)
            take=idx.index.get_indexer(z[key].set_index(key).index)
            if (take<0).any() or (e.startswith('fact') and len(np.unique(take))!=len(y)): bad.append(e)
            for c in idx:
                a=idx[c].to_numpy()[take]
                b=z[c].to_numpy()
                if pd.api.types.is_numeric_dtype(b):
                    ok=np.allclose(a.astype(float),b,atol=1e-9,rtol=0,equal_nan=True)
                else: ok=pd.Series(a).equals(pd.Series(b))
                if not ok: bad.append(c)
        check('Join-'+season,'all keys and payloads match',f'{len(x)} rows, differences {bad}',not bad and not x.duplicated(K).any(), '10 source tables vs Integrated, indexed lookup and quote pivot')
        del x,z

def history():
    h=read(hist)
    original=read(src/'historical/panel.parquet')
    a=original.sort_values(K).reset_index(drop=True)
    b=h[a.columns].sort_values(K).reset_index(drop=True)
    bad=[c for c in a if not a[c].equals(b[c])]
    check('History','all panel values retained',bad,not bad and not a.duplicated(K).any(),'historical/panel vs Historical_Modeling')
    facts['history_sample']=h[h.reported_units<0].iloc[0].to_dict()
    facts['history_test']=len(h[h.split=='TEST'])
    check('Exceptions','3386 negatives and 1 absent discount',[int((h.reported_units<0).sum()),int(h.discount_fraction.isna().sum())],(h.reported_units<0).sum()==3386 and h.discount_fraction.isna().sum()==1,'Historical_Modeling')
    ordered=h.sort_values(P+['week_start_date'])
    mismatch=sum(int((~np.isclose(ordered['lag1_'+c],ordered.groupby(P)[c].shift(),equal_nan=True)).sum()) for c in ['reported_units','offer_index','discount_fraction'])
    correct=np.select([h.week_start_date<cut,h.week_start_date<pd.Timestamp('2019-10-07')],['TRAIN','VALIDATION'],'TEST')
    check('HistoricalTiming','prior pair rows and archived date boundaries',mismatch,mismatch==0 and (correct==h.split).all() and h[h.split=='TEST'].week_start_date.min()>=cut,'Historical_Modeling and Stage 11 constants')
    facts['hist_missing_receipts']=int(h.units_received.isna().sum())
    facts['hist_pairs']=len(h[P].drop_duplicates())
    x=read(md,P+['lifecycle_week_index','regular_price','discount_fraction','units_sold'])
    j=a.merge(x,on=P+['lifecycle_week_index'],validate='1:1',suffixes=('_obs','_sim'))
    facts.update(matched=len(j),different_sales=int((j.reported_units!=j.units_sold).sum()),different_discount=int((~np.isclose(j.discount_fraction_obs,j.discount_fraction_sim,equal_nan=True)).sum()),example=j[j.reported_units!=j.units_sold].iloc[0].to_dict())
    check('Lineage','original sales and discounts in scenario',str({k:facts[k] for k in ['matched','different_sales','different_discount']}),'WARNING','Pair and age comparison, not calendar alignment. stage08/season.batches','Keep history separate. No observation flag.')
    scale=sim['price']['scale_candidate']
    errors=int((abs(j.reference_index*scale-j.regular_price)>.005001).sum())
    check('Scale','physical references within half a paise',errors,len(j)>0 and errors==0,f'reference_index x {scale} vs regular_price')
    for name,col in [('calibration','latest_week_end'),('product_demand_factors','latest_end')]:
        last=pd.to_datetime(pd.read_parquet(src/'supporting'/(name+'.parquet'))[col]).max()
        check(name,str(cut.date())+' exclusive',str(last.date()),last<cut,'supporting/'+name)
    check('Independent','untouched empirical holdout', 'Historical test outside demand fit, shared identities and price anchors','NOT VERIFIED','stage08/dimensions.product_rates and stage05/pricing.price_inputs','Reference only. Require fresh external observations for causal claims.')

if __name__=='__main__':
    audit()

