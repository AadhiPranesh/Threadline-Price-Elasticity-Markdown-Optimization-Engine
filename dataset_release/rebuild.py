"""Rebuild the frozen release into a NEW staging directory. No live-data writes."""
from pathlib import Path
import argparse,hashlib,shutil,sys,subprocess,zipfile,json
import numpy as np,pandas as pd,pyarrow as pa,pyarrow.parquet as pq
sys.path.insert(0,str(Path(__file__).resolve().parent))
P=Path(r'A:\Threadline-Price-Elasticity-Markdown-Optimization-Engine')
R=P/'reports/final_synthetic_refinement'
W=P/'data/final_dataset'
def sha(f):
 with f.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def hashes(root):return {p.relative_to(root).as_posix():sha(p) for p in root.rglob('*') if p.is_file()}
def replay(stage):
 stage.mkdir(parents=True,exist_ok=False)
 S=stage/'release'
 shutil.copytree(W,S)
 C=R/'candidate/synthetic_csv'
 checks=pd.read_csv(R/'Final_Validation_Results.csv')
 assert checks.status.value_counts().to_dict()=={'PASS':97,'WARN':3}
 assert len(hashes(C))==38
 backup=R/'integration_backup'
 manifest=pd.read_csv(backup/'working_manifest.csv').set_index('relative_path').sha256.to_dict()
 with zipfile.ZipFile(backup/'working_synthetic_csv.zip') as z:
  assert set(z.namelist())==set(manifest)
  for name,v in manifest.items():assert hashlib.sha256(z.read(name)).hexdigest()==v
 replaydir=stage/'replay';replaydir.mkdir()
 for name in ['finish.py','Real_World_Retail_References.csv']:shutil.copyfile(R/name,replaydir/name)
 src=(R/'generate.py').read_text(encoding='utf-8-sig')
 anchor="   if label=='final':\n"
 assert src.count(anchor)==1
 # Export model state already computed by the validated generator.
 hook="""
    from decimal import Decimal
    import pyarrow as pa,pyarrow.parquet as pq
    for name in ['outcomes','shared_inputs']:
     out=s[keys].copy()
     if name=='outcomes':
      out['expected_demand']=(marginal_mean*base+mu)[ix]
      out['demand_units']=requests[ix]
      out['gross_profit']=[Decimal(int(v)).scaleb(-2) for v in np.rint((rev-cogs)*100)]
      out['below_cost']=(updated.offered_price<unitcost).values
      out['unfilled_units']=requests[ix]-sold[ix]
     else:
      out[A]=s[A];launch_rate=marginal_mean[:,0]*store_factor
      out['base_rate']=launch_rate[pos.values]
      out['age_factor']=np.divide((marginal_mean*base)[ix],out.base_rate,out=np.zeros(len(out)),where=out.base_rate>0)
      out['initial_stock']=np.where(ages==0,begin[ix],0)
      out['planned_receipts']=recv[ix];out['uniform']=u[ix]
     target=O.parent/'release/supporting'/name/(season+'.parquet')
     pq.write_table(pa.Table.from_pandas(out,schema=pq.read_schema(target),preserve_index=False),target)
"""
 (replaydir/'generate.py').write_text(src.replace(anchor,anchor+hook+'\n'),encoding='utf-8')
 for name in ['generate.py','finish.py']:subprocess.run([sys.executable,'-B',str(replaydir/name)],check=True)
 assert hashes(replaydir/'candidate/synthetic_csv')==hashes(C)
 shutil.copytree(C,S/'synthetic_csv',dirs_exist_ok=True)
 assert hashes(S/'synthetic_csv')==hashes(C)
 assert hashes(S/'historical')==hashes(W/'historical') and hashes(S/'historical_csv')==hashes(W/'historical_csv')
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('stage',type=Path);args=parser.parse_args()
 replay(args.stage.resolve())
 from assemble import assemble
 assemble(args.stage.resolve())


 from readiness import validate
 from finalize import finalize
 validate(args.stage.resolve())
 finalize(args.stage.resolve())
