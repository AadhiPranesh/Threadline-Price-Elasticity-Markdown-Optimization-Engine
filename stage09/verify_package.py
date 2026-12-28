"""Verify a handoff ZIP or the extracted release without accessing any original CSV."""
import hashlib, json, sys, zipfile
from pathlib import Path, PurePosixPath

def need(ok,why):
    if not ok:
        raise ValueError(why)
def digest(b):
    return hashlib.sha256(b).hexdigest()

def verify(read,names):
    root='data/final_dataset/'
    m=json.loads(read(root+'manifest.json'))
    baseline=json.loads(read('reports/stage_09/source_integrity.json'))
    need(digest(read(root+'manifest.json'))==baseline['manifest_sha256'],'manifest')
    listed={root+k:v for k,v in m['files'].items()}
    need({k for k in names if k.startswith(root)}==set(listed)|{root+'manifest.json'},'Release inventory')
    for k,v in {**listed,**m['implementation']}.items():
        need(digest(read(k))==v,k)
    need(json.loads(read('reports/stage_09/final_validation.json'))['status']=='PASS','validation')
    print('Release verified',len(listed)+1,'files and',len(m['implementation']),'implementation hashes')

def archive(path):
    with zipfile.ZipFile(path) as z:
        names=z.namelist()
        need(len(names)==len(set(names)) and z.testzip() is None,'Duplicate or corrupt entry')
        for k in names:
            p=PurePosixPath(k)
            need(not p.is_absolute() and '..' not in p.parts and '\\' not in k and ':' not in k,'Unsafe path')
            need(p.parts[0] not in ['visuelle2','private_notes'] and not k.startswith('data/processed/'),'Excluded files')
        hashes=json.loads(z.read('HANDOFF_SHA256.json'))
        need(set(names)==set(hashes)|{'HANDOFF_SHA256.json'},'Unexpected content')
        for name,h in hashes.items():
            need(digest(z.read(name))==h,name)
        verify(z.read,names)
        return len(names)
if __name__=='__main__':
    if len(sys.argv)>1:
        print('ZIP verified',archive(Path(sys.argv[1])),'files')
    else:
        r=Path(__file__).resolve().parents[1]
        names=[p.relative_to(r).as_posix() for p in (r/'data/final_dataset').rglob('*') if p.is_file() and p.relative_to(r/'data/final_dataset').parts[0] != 'synthetic_csv']
        verify(lambda k:(r/k).read_bytes(),names)
        if (r/'HANDOFF_SHA256.json').exists():
            for k,v in json.loads((r/'HANDOFF_SHA256.json').read_bytes()).items():
                need(digest((r/k).read_bytes())==v,k)
            print('All listed handoff files verified')
