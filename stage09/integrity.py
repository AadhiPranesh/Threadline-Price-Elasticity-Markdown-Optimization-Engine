"""Read-only checks on the release and its inputs. Only reports/stage_09 is writable."""
import json, hashlib, re
from pathlib import Path
import pandas as pd
import numpy as np
import pyarrow.parquet as pq

R=Path(__file__).resolve().parents[1]
D=R/'data/final_dataset'
O=R/'reports/stage_09'
V=R/'visuelle2'
K=['style_id','store_id','week_id']
P=K[:2]
def check(value,label):
    if not value:
        raise ValueError(label)
def load(path):
    return json.loads((R/path).read_text(encoding='utf-8-sig'))
def write(name,obj):
    O.mkdir(exist_ok=True)
    (O/name).write_text(json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False,default=lambda x:x.item())+'\n',encoding='utf-8')
def csv(name,rows):
    pd.DataFrame(rows).to_csv(O/name,index=False,encoding='utf-8-sig')
def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()
def table(name,layer='synthetic',cols=None):
    p=D/layer/name
    return pq.read_table(p if p.is_dir() else p.with_suffix('.parquet'),columns=cols).to_pandas(date_as_object=False)
C=load('config/stage_08.json')
def external_dependencies(src):
    return [k for k in src['artifacts'] if not (R/k).resolve().is_relative_to(R)]
def release_files():
    return [p for p in D.rglob('*') if p.is_file()
            and p.relative_to(D).parts[0] != 'synthetic_csv']

def audit():
    m=load(D/'manifest.json')
    root=R/C['pilot']
    cand=root.parents[2]
    src=load('reports/stage_05/manifest.json')
    a=load('reports/stage_08/preflight.json')
    refs=load('reports/stage_07/candidate_sha256.json')
    cache={}
    def digest(p):
        if p not in cache:
            cache[p]=sha(p) if p.is_file() else None
        return cache[p]
    result={}
    for n,b,manifest in [('source',V,src['source_sha256']),('stage05',R,src['artifacts']),
         ('stage07',cand,refs),('protected',R,a['protected']),('dataset',D,m['files']),
         ('implementation',R,m['implementation'])]:
        diff=[k for k,h in manifest.items() if digest(b/k)!=h]
        if n in ['source','dataset','stage07']:
            diff+=sorted({f.relative_to(b).as_posix() for f in (release_files() if n=='dataset' else b.rglob('*')) if f.is_file() and f!=D/'manifest.json'}-set(manifest))
        result[n]=dict(entries=len(manifest),differences=diff)
    missing=[k for k in result['stage05']['differences'] if k.startswith('data/processed/') and '/smoke/' in k and not (R/k).exists()]
    result['stage05']['missing_optional_smoke_files']=missing
    result['stage05']['differences']=[k for k in result['stage05']['differences'] if k not in missing]
    result['stage05']['pilot_parquet_verified']=sum('/pilot/' in k and k.endswith('.parquet') and digest(R/k)==h for k,h in src['artifacts'].items())
    check(result['stage05']['pilot_parquet_verified']==20 and not external_dependencies(src),'Pilot and project references')
    links=[v for f in cand.rglob('tables.json') for v in load(f)['tables'].values()]
    check(len(links)==912 and all((R/v).resolve().is_relative_to(R) and (R/v).is_file() for v in links),'Candidate references')
    check(all((R/k).is_file() for k in [C['pilot'],C['calibration'],m['source_manifest'],'er diagram/final1.drawio.png',
        'STAGE_05.md','reports/stage_05/pilot/validation.json','reports/stage_06/eda_summary.json',
        'reports/stage_07/validation.json','reports/stage_08/validation.json']),'Local dependencies')
    check(all(list((R/'docs').glob(f'Stage_0{i}_*.md')) for i in (3,4,6,7,8)),'Documentation')
    check(src['source_sha256']==load(m['source_manifest'])['source_sha256'],'Source inventories')
    check(C['recommended']==load('reports/stage_07/recommended_configuration.json') and m['seed']==C['simulation']['seed']==42,'Configuration')
    scripts=[p for d in ('stage05','stage07','stage08','config') for p in (R/d).iterdir() if p.suffix in ('.py','.json')]
    external=[p.name for p in scripts if re.search(r'(?i)C:[\\/]',p.read_text(encoding='utf-8'))]
    files=release_files()
    parts=list(D.rglob('*.parquet'))
    for p in parts:
        data=pq.read_table(p)
        data.validate(full=True)
        del data
    check(not external,'C drive dependencies')
    check(all((R/v).resolve().is_relative_to(R) for v in a['protected']),'Nonlocal dependency')
    result.update(candidate_links=len(links),code_or_config_C_paths=external,files=len(files),parquet=len(parts),
                  samples=len(list((D/'samples').rglob('*.csv'))),bytes=sum(p.stat().st_size for p in files),
                  manifest_sha256=sha(D/'manifest.json'),seed=m['seed'])
    write('source_integrity.json',result)
    print('Verified inventories',[(k,v['entries'],len(v['differences'])) for k,v in result.items() if isinstance(v,dict)],'absent smoke files',len(missing))
    check(not any(v['differences'] for v in result.values() if isinstance(v,dict)),'Integrity differences')
    check(len(parts)==65 and len(files)==96 and result['samples']==25 and len(src['source_sha256'])==5373,'Inventory')
if __name__=='__main__':
    audit()
