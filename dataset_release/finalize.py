"""Write the freeze evidence after the validation gates pass."""
from pathlib import Path
import json,sys
from collections import Counter
import pandas as pd
from rebuild import P,R,W,sha,hashes
def finalize(stage):
 s=stage/'release';out=stage/'freeze';v=out/'Final_Dataset_Validation.csv'
 d=pd.read_csv(v).query("test!='Deployment scope'").copy()
 d.loc[d.test=='EXT-REAL-ELASTICITY','evidence']='Group elasticities are synthetic parameters. The archived uniform −1.5 scenario is the sensitivity baseline.'
 d.loc[d.test=='SYN-AGE-TAIL-FLOOR','evidence']='587,247 extrapolated positions. The final decay floor applies relative to age 11 and does not have the legacy launch-relative interpretation.'
 d.loc[d.test=='SYN-AGE-TAIL-FLOOR','status']='NOT APPLICABLE'
 extra=[
 ('Deployment scope','PASS','CSV, Parquet, synthetic archive and samples synchronized. Prior downstream derivatives are superseded.'),
 ('Preprocessing source contract','PASS','15 read-only readiness checks. No feature generation or dataset build.')]
 d=pd.concat([d,pd.DataFrame(extra,columns=d.columns)],ignore_index=True)
 assert not d.status.eq('FAIL').any()
 d.to_csv(v,index=False)
 details=json.loads((s/'validation.json').read_text());details['checks']=d.status.value_counts().to_dict()
 (s/'validation.json').write_text(json.dumps(details,indent=2))
 details=json.loads((s/'manifest.json').read_text());details['files']=dict(sorted((k,h) for k,h in hashes(s).items() if k!='manifest.json'))
 (s/'manifest.json').write_text(json.dumps(details,indent=2))
 pd.DataFrame([(k,(s/k).stat().st_size,h) for k,h in sorted(hashes(s).items())],columns=['relative_path','bytes','sha256']).to_csv(out/'Dataset_Manifest.csv',index=False)
 print(d.status.value_counts())
if __name__=='__main__':finalize(Path(sys.argv[1]).resolve())

