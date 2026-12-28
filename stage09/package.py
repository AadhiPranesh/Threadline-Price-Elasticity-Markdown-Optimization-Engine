"""Assemble an inspection package from an explicit set of public artifacts."""
import re, zipfile
from urllib.parse import unquote
from .integrity import *
from .verify_package import archive

def package():
    dest=R/'Threadline_Stage_09_Final_Dataset_Handoff.zip'
    check(not dest.exists(),'Existing package protected')
    report=load(O/'final_validation.json')
    check(report['status']=='PASS' and report['handoff']=='CONDITIONAL GO','Release approval')
    wrapped_release=release_files()
    sources=list(wrapped_release)
    sources.extend(p for p in O.iterdir() if p.suffix in ['.json','.md','.csv'] and p.name not in ['handoff_summary.json','package_receipt.json'])
    for name in ['stage05','stage07','stage08','stage09']:
        sources.extend((R/name).glob('*.py'))
    sources.extend(R/f'config/stage_{i:02d}.json' for i in [5,7,8])
    sources.extend(R/name for name in [
        'docs/Stage_03_Attribute_Mapping.md','docs/Stage_09_Final_Dataset_Validation.md',
        'docs/Final_Dataset_Handoff.md','docs/Dataset_Generation_Methodology.md','er diagram/final1.drawio.png',
        'reports/stage_07/recommended_configuration.json','reports/stage_08/preflight.json',
        'reports/stage_08/source_integrity.json','reports/stage_08/validation.json'])
    files={p.relative_to(R).as_posix():p for p in sources}
    files['README.md']=R/'stage09/README.md'
    for p in sources:
        if p.suffix=='.md' and (p.parent==O or p.name in ['Final_Dataset_Handoff.md','Stage_09_Final_Dataset_Validation.md','Dataset_Generation_Methodology.md']):
            for link in re.findall(r'\]\(([^)]+)\)',p.read_text(encoding='utf8')):
                destkey=(p.parent/unquote(link)).resolve().relative_to(R).as_posix()
                check(destkey in files or any(k.startswith(destkey+'/') for k in files),link)
    check(len([k for k in files if k.startswith('data/')])==96,'Release scope')
    for k in files:
        check(not any(w in k.lower() for w in ('__pycache__','password','credential','secret','.env','private_notes','visuelle2/')),k)
    summary=dict(decision=report['handoff'],dataset='data/final_dataset',scope='Simulation inspection and dataset handoff',
                 stage_09_steps={f'9.{i}':'COMPLETE' for i in range(1,9)},
                 archive=dest.name,files=len(files)+2,release_files=96,technical_audit='final_validation.json',
                 dependencies='README.md',limitations='known_issues_review.md',
                 external_inputs=['Original Visuelle release','Protected earlier-stage files per reports/stage_08/preflight.json'],
                 package_receipt='For verified bytes and ZIP SHA-256 use reports/stage_09/package_receipt.json outside this archive')
    write('handoff_summary.json',summary)
    files['reports/stage_09/handoff_summary.json']=O/'handoff_summary.json'
    hashes={k:sha(p) for k,p in files.items()}
    with zipfile.ZipFile(dest,'x',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for name,p in sorted(files.items()):
            z.write(p,name)
        z.writestr('HANDOFF_SHA256.json',json.dumps(hashes,indent=2,sort_keys=True))
    count=archive(dest)
    check(count==summary['files'],'Member count')
    with zipfile.ZipFile(dest) as z:
        for k,p in files.items():
            check(z.read(k)==p.read_bytes(),k)
        check(all((p.read_bytes()==z.read(p.relative_to(R).as_posix())) for p in wrapped_release),'Dataset identity')
    receipt=dict(zip=dest.name,files=count,bytes=dest.stat().st_size,MiB=dest.stat().st_size/2**20,
                 sha256=sha(dest),crc='PASS',per_file_hashes='PASS',byte_comparison='PASS')
    write('package_receipt.json',receipt)
    print(receipt)
if __name__=='__main__':
    package()
