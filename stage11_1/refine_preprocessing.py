"""From project root run python -B -m stage11_1.refine_preprocessing."""
import shutil
from .audit_existing_preprocessing import *
from .validate_preprocessing import validate

def refine():
    fields=K+['week_start_date','season_id']+cfg['predictors']+[cfg['target']]
    table=pq.read_table(md,columns=fields)
    dates=table['week_start_date'].to_pandas()
    split=np.where(dates<cut,'TRAIN',np.where(dates<test,'VALIDATION','TEST'))
    table=table.append_column('split',pa.array(split))
    pq.write_table(table,demand,compression='zstd')
    shutil.copyfile(md,opt)
    save(out/'dataset_manifest.json',dict(source='data/final_dataset/synthetic',via=str(md.relative_to(root)),
        independent_reference=str(hist.relative_to(root)),config=cfg,validation_start=cut.date(),test_start=test.date(),
        mode='Rolling one week ahead, prior outcomes available after close',source_manifest_sha256=sha(src/'manifest.json'),
        files={p.name:dict(rows=pq.ParquetFile(p).metadata.num_rows,columns=len(pq.read_schema(p)),sha256=sha(p),fields=pq.read_schema(p).names) for p in (demand,opt)}))

def main():
    checks.clear()
    audit()
    if any(c['status']=='FAIL' for c in checks):
        raise ValueError('Source checks failed. Inspect validation CSV.')
    refine()
    validate()
    from .generate_report import report
    report()

if __name__=='__main__':
    main()
