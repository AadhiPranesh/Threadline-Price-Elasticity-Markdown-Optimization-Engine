"""Run only the Stage 11.1 source contract against a candidate directory."""
import pandas as pd
from rebuild import P
def validate(stage, source=None):
 path=P/'stage11_1/final_preprocessing.py'
 code=(source or path).read_bytes()
 env={'__file__':str(path),'__name__':'readiness_gate'}
 exec(compile(code,str(path),'exec'),env)
 s=stage/'release'
 env.update(src=s,syn=s/'synthetic',rep=stage/'readiness',prov=pd.read_csv(s/'attribute_provenance.csv').query("layer=='synthetic'"))
 env['rep'].mkdir(exist_ok=True)
 env['validate_release']()
 assert len(env['checks'])==15

