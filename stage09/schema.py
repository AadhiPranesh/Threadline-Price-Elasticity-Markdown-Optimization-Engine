"""Compare V7 logical types and keys using the Stage 3 field-by-field contract."""
from .integrity import *
from collections import Counter

H,S,U='historical','synthetic','supporting'
A='lifecycle_week_index'
G='product_group_name'
PK=dict(dim_product='style_id',dim_store='store_id',dim_season='season_id',dim_season_week='week_id',
        dim_promotion='promo_id',fact_weekly_sales='sales_id',fact_inventory='inventory_id',
        fact_promotion_style='promo_style_id',fact_competitor_price='comp_price_id',
        fact_price_history=' '.join(K),panel=' '.join(K),receipt_events='source_row',unmatched_receipts='source_row',
        assortment='style_id store_id season_id',cost_inputs='style_id',product_demand_factors='style_id',
        calibration=G+' '+A,shared_inputs=' '.join(K),outcomes=' '.join(K),
        season_mapping='source_season_id',competitor_inputs='comp_price_id')
UQ=dict(dim_season=['season_name','season_year'],dim_store=['store_code'],dim_season_week=['season_id','week_start_date'],
        fact_inventory=K,fact_weekly_sales=K,fact_promotion_style=K+['promo_id'],
        fact_competitor_price=['style_id','week_id','competitor_name','market_code'])
def mapping():
    text=(R/'docs/Stage_03_Attribute_Mapping.md').read_text(encoding='utf-8')
    out={}
    for name,body in re.findall(r'^### (\w+)\s*\n(.*?)(?=^##|\Z)',text,re.S|re.M):
        for c,t,d in re.findall(r'^- \*\*(\w+)\*\* · (\w+) · .*? · \*\*([DECM])\*\*',body,re.M):
            out[name.lower(),c]=(t,d)
    check(Counter(d for t,d in out.values())==dict(D=9,E=21,C=12,M=31),'Stage 3 contract')
    return out

def origin(l,n,c):
    if l==H:
        if c in ['start_date','end_date']: return 'Unknown'
        if c in 'style_id category_name color fabric season_id store_id store_code release_date lifecycle_week_index reported_units reference_index discount_fraction week year qty'.split():
            return 'Original'
        return 'Derived'
    if c=='days_out_of_stock': return 'Unknown'
    if c in ['latest_week_end','observed','evidence','latest_end']: return 'Derived'
    if (c in ['style_id','category_name','fabric','color','source_season_id','store_code'] and n!='fact_competitor_price') or (n=='calibration' and c==A):
        return 'Original'
    if c in 'region city_name channel_type country_code promo_name promo_type competitor_name market_code currency_code other_stock_movements promo_discount_fraction units_returned launch_week tier ratio discount cost_ratio uniform'.split() or (n=='dim_season' and c=='season_id'):
        return 'Synthetic'
    return 'Synthetic-dependent'

def attributes(l,n,f,N,null,meta,contract):
    c=f.name
    row=meta.loc[l,n,c].to_dict()
    t,d=contract.get((n,c),('','')) if l==S else ('','')
    if t:
        valid={'INT':['int32','int64'],'BIGINT':['int64'],'DATE':['date32[day]'],'BOOL':['bool'],
               'TEXT':['string'],'VARCHAR':['string'],'DECIMAL':['decimal128(18, 2)','decimal128(8, 5)']}
        check(str(f.type) in valid[t],(n,c,t,f.type))
    check(row['data_type']==str(f.type) and row['missing_count']==null,(n,c,'metadata'))
    reviewed=origin(l,n,c)
    check(reviewed==row['origin'],(l,n,c,reviewed))
    evidence={'D':'Direct','E':'Derivable','C':'Conditional','M':'Missing'}
    original=evidence.get(d,{'Derived':'Derived from observations','Original':'Direct',
                 'Unknown':'Unsupported'}.get(reviewed,'Scenario or assumed input'))
    if c=='store_id' and l!=H: original='Original physical IDs plus synthetic 1000'
    if c=='style_id' and n=='fact_competitor_price':
        row.update(formula='Original external_code attached to an active simulated style-week',
                   limitation='The ID value is original. Its association with the fictional quote is synthetic-dependent.')
    if n=='dim_promotion' and c in ('start_date','end_date'):
        row['method']='Campaign Monday' if c=='start_date' else 'Campaign Sunday'
        row['formula']='Calendar '+('Monday' if c=='start_date' else 'Sunday')+' for configured campaign week 8 or 14'
        row['source']='config/stage_08.json simulation.promotions and dim_season_week'
    if n=='calibration' and c==A: row['method']='Source age position'
    if n=='calibration' and c=='base_rate': row['method']='Group launch mean'
    if n=='calibration' and c=='age_factor': row['method']='Observed-age group factor'
    if n=='calibration':
        rule={A:'Numeric source header 0 to 11','base_rate':'Group mean at source age 0 before any style adjustment',
              'age_factor':'max(0.20, observed_mean / base_rate) at ages 0 to 11'}
        if c in rule: row['formula']=rule[c]
    if c=='store_code' and l==H: row['missing_handling']='Required for all physical codes'
    if l==H and c in ('start_date','end_date'): row['source']='No official source boundary'
    if l==S and c=='discount_fraction': row['source']='Scenario campaign and markdown schedule'
    if n=='panel' and c=='discount_fraction': row['source']='price_discount_series.csv columns 0 to 11'
    if c=='style_id' and n=='product_demand_factors': row['source']='sales.csv.external_code'
    if n=='dim_product' and c=='color': row['method']='Source color label'
    if l!=H and c=='promo_id' and n=='fact_promotion_style': row['source']='dim_promotion.promo_id'
    if n=='dim_season' and l==S and c=='season_id': row['source']='config/stage_08.json cohorts'
    if n in ('unmatched_receipts','receipt_events') and c=='alignment': row['source']='restocks.csv year, week, external_code, retail and sales.csv release_date'
    if n=='panel' and c=='discount_fraction': row['formula']='Discount in source column with the same lifecycle index'
    if n=='panel' and c=='reported_units': row['formula']='Signed units in source column with the same lifecycle index'
    if l!=H and c=='product_group_name': row['source']='sales.csv.category and config/stage_08.json taxonomy'
    role=('Connects or uniquely identifies records' if c.endswith('_id') or c in ['source_row','pair_rank','store_code'] else
          'Explains the sales and cost calculation' if any(k in c for k in ['price','cost','cogs','profit','discount','revenue','markdown']) else
          'Measures supply, demand or availability' if any(k in c for k in ['stock','units','receipt','demand','qty','movement']) else
          'Aligns timing and campaign eligibility' if any(k in c for k in ['age','week','season','date','month','year','end']) else
          'Explains scenario assumptions and repeatability' if l==U else 'Identifies merchandise, channel or market context')
    return dict(layer=l,entity=n,attribute=c,business_meaning=row['method'],business_importance=role,
        original_availability=original,stage3_class=d,logical_type=t,reviewed_origin=reviewed,
        current_availability='Absent' if null==N else 'Partial' if null else 'Complete',
        rows=N,populated=N-null,null_pct=round(100*null/N,8),**row)

def audit():
    contract=mapping()
    meta=pd.read_csv(D/'attribute_provenance.csv').set_index(['layer','entity','attribute']).sort_index()
    expected=load(D/'dataset_summary.json')['inventory']['rows']
    entities,attr,rel=[],[],[]
    dims={key:table(n,cols=[key])[key] for n,key in list(PK.items())[:5]}
    for l in (H,S,U):
        names={p.relative_to(D/l).parts[0].split('.')[0] for p in (D/l).rglob('*.parquet')}
        check(names==set(expected[l]),l)
        if l==S: check(names==set(n for n,c in contract),'V7 names')
        for n in sorted(names):
            root=D/l/n
            paths=sorted(root.glob('*.parquet')) if root.is_dir() else [root.with_suffix('.parquet')]
            sch=pq.read_schema(paths[0])
            pk=PK[n].split()
            uq=UQ.get(n,[])
            if l==S:
                check(set(sch.names)=={c for name,c in contract if name==n},n)
            nulls=Counter()
            frames=[]
            for p in paths:
                t=pq.read_table(p)
                check(t.schema.equals(sch),n)
                nulls.update({col:t[col].null_count for col in t.column_names})
                cols=set(pk+uq)
                if l==S and n.startswith('fact'): cols.update(set(sch.names)&set(dims))
                frames.append(t.select(sorted(cols)).to_pandas())
                del t
            x=pd.concat(frames,ignore_index=True)
            N=len(x)
            dupe=int(x.duplicated(pk).sum())
            dup2=int(x[uq].dropna().duplicated().sum()) if uq else 0
            check(N==expected[l][n] and not dupe and not dup2 and not x[pk].isna().any().any(),(n,N,dupe,dup2))
            if l==S:
                for c in set(x)&set(dims)-set(pk if n.startswith('dim') else []):
                    failures=int((~x[c].isin(dims[c])).sum())
                    check(not failures,(n,c))
                    rel.append(dict(child=n,parent=next(k for k,v in PK.items() if v==c),key=c,
                                cardinality='many to one',checked=N,violations=failures,status='PASS'))
                check({k for k,v in nulls.items() if v}=={'dim_store':{'city_name','store_code'},
                       'fact_inventory':{'days_out_of_stock'}}.get(n,set()),'Unexpected nulls '+n)
            for f in sch:
                attr.append(attributes(l,n,f,N,nulls[f.name],meta,contract))
            entities.append(dict(layer=l,entity=n,reference_rows=expected[l][n],actual_rows=N,
                columns=len(sch),mapped_columns=sum(k==n for k,c in contract) if l==S else '',
                primary_key=' '.join(pk),alternate_key=' '.join(uq),duplicates=dupe,alternate_duplicates=dup2,
                null_cells=sum(nulls.values()),partitions=len(paths),status='PASS'))
            del x,frames
    check(len(attr)==len(meta)==171 and len(entities)==25,'Field inventory')
    for n,card in [('fact_inventory','one to one'),('fact_price_history','one to one'),
                   ('shared_inputs','one to one'),('outcomes','one to one'),('fact_promotion_style','zero or one per sale week')]:
        # Exact keys in each season, with no joins based on row order.
        count=0
        for s in C['cohorts'].values():
            base=pd.read_parquet(D/'synthetic/fact_weekly_sales'/(s+'.parquet'),columns=K)
            child=pd.read_parquet(D/(U if n in ('shared_inputs','outcomes') else S)/n/(s+'.parquet'),columns=K)
            overlap=len(base.merge(child,how='inner',on=K,validate='1:1'))
            check(overlap==len(child) and (n=='fact_promotion_style' or overlap==len(base)),n)
            count+=overlap
        rel.append(dict(child=n,parent='fact_weekly_sales',key=' '.join(K),cardinality=card,checked=count,violations=0,status='PASS'))
    csv('entity_validation.csv',entities)
    csv('relationship_validation.csv',rel)
    csv('attribute_validation.csv',attr)
    print(len(entities),len(rel),Counter(x['reviewed_origin'] for x in attr),Counter(x['current_availability'] for x in attr))
if __name__=='__main__':
    audit()
