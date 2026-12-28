"""Replay the final export and rehearse restoring the current working CSV release."""
from pathlib import Path
import hashlib,subprocess,sys,tempfile,zipfile
import pandas as pd
O=Path(__file__).resolve().parent
N=O/'candidate/synthetic_csv'
W=Path(r'A:\Threadline-Price-Elasticity-Markdown-Optimization-Engine\data\final_dataset\synthetic_csv')
def digest(f):
 with f.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def inventory(root):
 return {f.relative_to(root).as_posix():digest(f) for f in root.rglob('*') if f.is_file()}
before=inventory(N)
before_stats=digest(O/'Synthetic_Realism_Comparison.csv')
for script in ['generate.py','finish.py']:
 subprocess.run([sys.executable,'-B',str(O/script)],check=True)
assert before==inventory(N) and before_stats==digest(O/'Synthetic_Realism_Comparison.csv')
backup=O/'integration_backup'
backup.mkdir(exist_ok=True)
source=inventory(W)
archive=backup/'working_synthetic_csv.zip'
if not archive.exists():
 with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=3) as z:
  for name in source:z.write(W/name,name)
with tempfile.TemporaryDirectory() as temp,zipfile.ZipFile(archive) as z:
 assert set(z.namelist())==set(source) and z.testzip() is None
 z.extractall(temp)
 assert inventory(Path(temp))==source
pd.Series(source,name='sha256').rename_axis('relative_path').to_csv(backup/'working_manifest.csv')
assert inventory(W)==source
v=O/'Final_Validation_Results.csv'
d=pd.read_csv(v)
extra=pd.DataFrame([('full deterministic replay','PASS',f'{len(before)} files plus sensitivity statistics have identical SHA-256'),('backup restoration','PASS',f'{len(source)} files restored to an empty directory and verified against working hashes'),('working release unchanged','PASS','all working file hashes match after restoration rehearsal')],columns=d.columns)
d=pd.concat([d,extra],ignore_index=True).drop_duplicates('test',keep='last')
d.to_csv(v,index=False)
assert not d.status.eq('FAIL').any()
with (O/'Final_Synthetic_Data_Report.md').open('a',encoding='utf-8') as f:
 f.write(f'\n## Verified release\n\n{(d.status=="PASS").sum()} PASS, {(d.status=="WARN").sum()} WARN, 0 FAIL. Reproduction matched all {len(before)} candidate files and the comparison table. The working backup restored all {len(source)} files with matching SHA-256 hashes. Archive SHA-256: {digest(archive)}.\n')

