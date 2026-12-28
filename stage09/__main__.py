"""Full project audit. Run with python -B -m stage09 from the project root."""
from .integrity import *
from . import integrity, history, business, schema
import traceback

def finish():
    files=load(O/'source_integrity.json')
    issue=load(O/'issue_metrics.json')
    ent=pd.read_csv(O/'entity_validation.csv')
    counts={l:dict(zip(g.entity,g.actual_rows)) for l,g in ent.groupby('layer')}
    fields=pd.read_csv(O/'attribute_validation.csv')
    weekly=pd.read_csv(O/'season_totals_paise.csv')
    rel=pd.read_csv(O/'relationship_validation.csv')
    facts=weekly.sum(numeric_only=True)
    hist=load(O/'historical_reconciliation.json')
    sim=counts['synthetic']
    check(len(rel)==21 and rel.violations.sum()==0,'Relationship checks')
    check(len(pd.read_csv(O/'record_traceability.csv'))==10 and len(pd.read_csv(O/'historical_trace.csv'))==12,'Examples')
    check([hist['seasons'],hist['weekly'],hist['pairs'],hist['stores'],hist['styles']]==[6,1282200,106850,110,5355],'Source totals')
    check(sim==dict(dim_product=5355,dim_store=111,dim_promotion=12,dim_season=6,dim_season_week=156,
            fact_inventory=1848276,fact_price_history=1848276,fact_weekly_sales=1848276,
            fact_competitor_price=393969,fact_promotion_style=55139),'V7 totals')
    check(issue['losses']['all']['loss_paise']==396529977 and issue['losses']['0']['rows']==1123 and
          issue['floor']==169491 and issue['tail']==587247,'Issue review references')
    summary=dict(status='PASS',scope='Technical validation of published seed 42 simulation and observed layer',
        handoff='CONDITIONAL GO',source=hist,rows=counts,files=files['files'],bytes=files['bytes'],
        physical_weeks=int(facts.weekly-facts.online),online_weeks=int(facts.online),
        physical_pairs=hist['pairs'],online_pairs=counts['supporting']['assortment']-hist['pairs'],
        logical_tables=len(ent),relationships=len(rel),orphan_count=int(rel.violations.sum()),
        columns=len(fields),origin=fields.reviewed_origin.value_counts().to_dict(),
        availability=fields.current_availability.value_counts().to_dict(),verified_business_fields='30/73',
        inventory=load(O/'inventory_reconciliation.json'),finance=load(O/'financial_reconciliation.json'),
        gates=['SHA-256 and file inventory','V7 types, PK, alternate keys and parent links','Arrow null counts and provenance',
               'Source round trip and ISO receipt alignment','Pre-cutoff demand evidence','Merchant weeks, costs, discounts and quotes',
               'Availability, stock continuity and demand quantiles','Exact paise arithmetic','Issue profiles and record traces'],
        qualifications=['Stage 5 optional smoke Parquet files absent from consolidated workspace',
                        'Use Stage 9 field annotations for campaign dates and calibration formulas',
                        'Single scenario with assumed demand response, store geography, supply and financial values',
                        'No approval for actual pricing decisions or causal inference'])
    write('final_validation.json',summary)
    print('Stage 9 technical checks passed',summary['availability'])
if __name__=='__main__':
    try:
        for fn in (integrity.audit,schema.audit,history.audit,business.audit,finish):
            fn()
    except Exception:
        write('final_validation.json',dict(status='FAIL',handoff='NO-GO',diagnostic=traceback.format_exc()))
        raise
