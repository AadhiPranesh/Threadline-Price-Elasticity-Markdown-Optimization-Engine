"""Generate the evidence pack. Desktop Word exports the matching PDF."""
from collections import Counter
from docx import Document
from docx.shared import Pt,Inches,RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from .audit_existing_preprocessing import *

def write(name,body):
    (rep/(name+'.md')).write_text(body,encoding='utf8')

def dictionaries():
    fc=pd.read_csv(prior/'feature_classification.csv')
    fc['entity']=fc.source_entity.str.lower()
    fc['attribute']=fc.attribute_name
    review=prov.merge(fc,on=['entity','attribute'],validate='1:1',suffixes=('','_legacy'))
    review=review.rename(columns={c:'legacy_'+c for c in ['assigned_role','available_at_decision_time','leakage_risk','preprocessing_treatment','inclusion_exclusion_justification','applicable_business_objective']})
    def role(c):
        if c=='units_sold': return 'Realized target only','After close','High'
        if c=='opening_stock_units': return 'Inventory constraint and predictor','At opening','Confirm timing'
        if c in cfg['predictors']: return 'Forecast predictor','Prior close' if c.startswith('lag') else 'Planned or static','Require timely feed' if c.startswith('lag') else 'Policy confounding' if c=='log_relative_price' else 'Low'
        if c in K+['season_id','promo_id','store_code'] or c.endswith('_id'): return 'Business key only','Join only','Memorization'
        if c in ['available_stock_units','units_received']: return 'Inventory constraint if committed','Verify plan first','High if realized'
        if c in ['reported_units','zero_reported_units_flag','units_returned','net_revenue','total_cogs','closing_stock_units','other_stock_movements','days_out_of_stock','stockout_regime','zero_sales_category','days_out_of_stock_missing_flag']: return 'Realized evaluation only','After close','High'
        if c.startswith('comp') or c=='observed_date' or c=='has_competitor_quote': return 'Excluded current quote','Timestamp unverified','High'
        if 'price' in c or 'margin' in c or 'discount' in c or c in ['markdown_fraction','unit_cost','has_active_promotion'] or 'baseline' in c: return 'Pricing decision or economics','At scenario decision','Policy dependent'
        return 'Excluded from forecast','Metadata or redundant','Allowlist only'
    review[['role','availability','risk']]=[role(c) for c in review.attribute]
    review.to_csv(rep/'Data_Leakage_Audit.csv',index=False,encoding='utf-8-sig')
    formulas={
        'data_layer':('source path','HYBRID_SYNTHETIC_SCENARIO','Scenario label'),
        'is_online_channel':('store_id','= 1000','Online channel'),
        'is_extrapolated_age':('lifecycle_week_index','>= 12','Beyond observed age window'),
        'has_active_promotion':('promo_style_id','matched exposure','Campaign applies'),
        'has_competitor_quote':('comp_price_id','matched style-week','Market coverage'),
        'available_stock_units':('opening_stock_units, units_received','sum','Supply ceiling'),
        'stockout_regime':('days_out_of_stock, opening_stock_units, closing_stock_units, units_received','0 in stock, 7 blocked, null depleted if opening positive else restocked','Censoring diagnostic'),
        'zero_sales_category':('units_sold, available_stock_units','positive else zero with or without supply','Separate blocked zeros'),
        'days_out_of_stock_missing_flag':('days_out_of_stock','is null','Unknown duration'),
        'log_relative_price':('offered_price, regular_price','ln(offer / regular)','Scale-free offer response'),
        'comp_price_ratio_to_regular':('comp_price_mean_inr, regular_price','mean / regular','Market positioning'),
        'split':('week_start_date','before calibration cutoff, then before last season, then remainder','Time evaluation')}
    for k,rule in [('markdown','>=18'),('md30','18 through 22'),('md50','>=23')]:
        formulas['is_baseline_'+k+'_window']=('week_of_season',rule,'Benchmark timing')
    for k,c in [('regular','regular_price'),('offer','offered_price')]:
        formulas['unit_margin_at_'+k+'_inr']=(c+', unit_cost','price minus cost, 2 decimals','Contribution per unit')
        formulas['is_below_cost_'+c]=(c+', unit_cost','price < cost','Loss warning')
    formulas['is_below_cost_regular_offer']=('price_type, offered_price, unit_cost','REGULAR and offer < cost','Unmarked loss')
    for op in ['min','mean','median','max','a','b','c','count']:
        formulas['comp_price_'+op+'_inr' if len(op)>1 and op!='count' else 'comp_quote_count' if op=='count' else 'comp_'+op+'_price_inr']=('competitor_name, competitor_price, style_id, week_id','style-week '+('pivot firm '+op.upper() if len(op)==1 else op),'Competitor benchmark')
    missing=pd.read_csv(rep/'Missing_Value_Treatment.csv').set_index('field').policy.to_dict()
    rows=[]
    for c in pq.read_schema(opt).names+['split']:
        name=c.replace('season_start_date','start_date').replace('season_end_date','end_date').replace('promo_start_date','start_date').replace('promo_end_date','end_date')
        group=prov[prov.attribute==name]
        if name!=c: group=group[group.entity==('dim_season' if c.startswith('season') else 'dim_promotion')]
        if c.startswith('lag1_'): inputs,rule,meaning=c[5:],'previous calendar week within style and store','Recent '+c[5:].replace('_',' ')
        elif c in formulas: inputs,rule,meaning=formulas[c]
        else:
            item=group.iloc[0]
            inputs=', '.join(group.entity)+'.'+name
            rule='Copy by key. '+str(item.formula)
            meaning=item.method
        purpose,availability,risk=role(c)
        rows.append(dict(field=c,source=inputs,formula=rule,meaning=meaning,purpose=purpose,availability=availability,risk=risk,missing=missing[c],demand=c in pq.read_schema(demand).names))
    pd.DataFrame(rows).to_csv(rep/'Feature_Engineering_Dictionary.csv',index=False,encoding='utf-8-sig')
    return rows

def render(pages):
    name='Hybrid_Preprocessing_Report'
    write(name,'# Threadline hybrid preprocessing\n\n'+'\n\n'.join('## '+h+'\n\n'+b for page in pages for h,b in page))
    doc=Document()
    section=doc.sections[0]
    section.page_width=Inches(8.5)
    section.page_height=Inches(11)
    section.left_margin=section.right_margin=section.top_margin=section.bottom_margin=Inches(1)
    for k,size in [('Normal',12),('Heading 1',18),('Heading 2',15),('Header',10),('Footer',10)]:
        st=doc.styles[k]
        st.font.name='Times New Roman'
        st.font.size=Pt(size)
        st.font.color.rgb=RGBColor.from_string('000000')
        fonts=st.element.rPr.rFonts
        for attr in list(fonts.attrib):
            if 'theme' in attr.lower(): del fonts.attrib[attr]
        st.paragraph_format.space_before=Pt(8 if k.startswith('Heading') else 0)
        st.paragraph_format.space_after=Pt(6)
        st.paragraph_format.line_spacing=1.1
    section.header.paragraphs[0].text='THREADLINE                                      PRICE ELASTICITY AND MARKDOWNS'
    foot=section.footer.paragraphs[0]
    foot.alignment=1
    foot.add_run('Stage 11.1     /     ')
    field=OxmlElement('w:fldSimple')
    field.set(qn('w:instr'),'PAGE')
    foot._p.append(field)
    for i,page in enumerate(pages):
        if i: doc.add_page_break()
        for j,(h,b) in enumerate(page):
            doc.add_heading(h,1 if not j else 2)
            for line in b.split('\n'): doc.add_paragraph(line)
    path=rep/(name+'.docx')
    doc.save(path)
    import win32com.client
    word=win32com.client.DispatchEx('Word.Application')
    try:
        word.Visible=False
        word.DisplayAlerts=0
        document=word.Documents.Open(str(path),ReadOnly=True,AddToRecentFiles=False)
        document.ExportAsFixedFormat(str(path.with_suffix('.pdf')),17)
        document.Close(False)
    finally:
        word.Quit(False)

def report():
    state=load(rep/'verified.json')
    f=state['facts']
    counts=Counter(c['status'] for c in state['checks'])
    status='NO-GO' if counts['FAIL'] else 'CONDITIONAL GO'
    rows=dictionaries()
    manifest=load(out/'dataset_manifest.json')
    summary=dict(status=status,validation={k:counts[k] for k in ['PASS','WARNING','FAIL','NOT VERIFIED']},checks=len(state['checks']),manifest=manifest,removed=0,predictor_count=len(cfg['predictors']),**{k:v for k,v in f.items() if not isinstance(v,dict)})
    save(rep/'preprocessing_summary.json',summary)
    comparisons=[('Integrated rows',1848276,1848276,'All retained'),('Demand rows',1282200,1848276,'Different source population'),('Demand columns',36,21,'14 predictors, target, five keys or dates and split'),('Optimization columns',82,82,'Exact copy'),('Optimization rows',1848276,1848276,'All retained')]
    for key in ['negative','below','regular_below','regular_offer_below','zero','unknown','blocked','online','promo','tail','md30','md50']:
        comparisons.append((key,f[key],f[key],'Unchanged hybrid ledger'))
    pd.DataFrame(comparisons,columns=['metric','stage11','stage11_1','interpretation']).to_csv(rep/'Before_After_Comparison.csv',index=False)
    stats=', '.join(str(v)+' '+k for k,v in summary['validation'].items())
    distribution='\n'.join(f"{r['split'].title()} from {r['start']} through {r['last_start']} had {r['records']:,} rows ({r['share_pct']}%). Of {r['pairs']:,} pairs, {r['varying_pairs']:,} had multiple offer depths." for r in f['splits'])
    pages=[
    [('Hybrid preprocessing and readiness',f"{status} for scenario EDA. Both outputs retain all 1,848,276 hybrid weeks. The demand file has 21 columns and the optimization file has 82. The strongest constraint is interpretation. A predefined response drives every sales draw."),
     ('Business objectives','Forecast weekly sales and compare markdown economics against a common inventory ledger. Use scenario response for stress tests. Require observed variation and credible identification before using response estimates in live pricing.'),
     ('Final dataset strategy','Use Parquet under data/final_dataset/synthetic through the verified Stage 11 integration. CSV serves inspection. Keep historical observations separate for reference. No records were pooled across layers.'),
     ('What Stage 11 delivered','The archive contains 1,848,276 integrated rows with 60 fields, 1,282,200 historical rows with 36 fields and the 82-field optimization file. Its validation log has 14 passes and one warning about historical cold starts.'),
     ('Why refine the pipeline','The old demand file used observed reporting while optimization used simulated sales. Aligning the two tasks gives every prediction the same product, store, week and price context as the decision it supports.')],
    [('Evidence and lineage',f"All 95 manifest hashes and 35 typed CSV comparisons passed. The historical panel retained its reported units, reference and offer indices and discounts. Of {f['matched']:,} pair-age matches, {f['different_sales']:,} sales and {f['different_discount']:,} discount values differed. Equal values alone cannot prove observation."),
     ('Reused operations','Retain the eight integration steps, competitor summaries, channel flags, inventory states, margins, pricing windows and five lags. The optimization copy matches its predecessor byte for byte. Stage 11 has unquoted notes at line 810, so this stage reads its artifacts without importing the broken script.'),
     ('New operations','Reconcile each cohort to source, check every lag and reconstruct expected demand. Select the forecast columns, assign time blocks and publish explicit input permissions. Record output hashes in the manifest.'),
     ('Integration','Join sales to price and inventory one to one. Resolve product, store, week and season by key. Attach the optional campaign through its exposure and aggregate three competitor quotes per style-week before attaching them to stores. No duplicate weekly keys remained.'),
     ('Cleaning and exceptions','Hybrid sales had no negatives. Retain 858,975 zeros including 100,537 without supply. Regular price fell below cost on 2,621 rows, including 1,123 regular offers. Across all policies, 52,029 offers were below cost. Flag these for policy review.')],
    [('Missing values and availability','Keep 75,788 unknown durations null. The 88,296 online rows lack city and physical store code. Only 55,139 rows carry campaign data. All rows have three competitor quotes. Leave prior values missing at launch or after unknown duration.'),
     ('Classification of 73 attributes','The leakage audit links each entity and field to its provenance and role. Keys support joins. Opening stock constrains sales. Proposed prices define the action. Closing stock, revenue, costs of goods sold and realized stockouts support evaluation only.'),
     ('Feature engineering','Use log(offer / regular) once. Discount includes promotions while markdown measures the permanent cut. Keep weeks 18 through 22 at 30% and weeks 23 onward at 50%. Retain product and store context, season and age. Flag 587,247 ages beyond the first 12 weeks.'),
     ('Sales target',f"Expected units equal base rate times age factor times the offer ratio raised to -1.5. The exponent changes the mean directly on {f['discounted']:,} discounted rows. At full price the ratio is one. Earlier discounts can still affect later inventory. Sales equal the smaller of the draw and supply. Stock limited {f['censored']:,} draws."),
     ('Monetary assumptions','Physical regular prices scale the normalized reference by 19,498.07 and round to paise. Online prices use style medians. Costs use simulated group-specific triangular ratios. Revenue equals offer times units sold. Gross profit subtracts cost of goods sold.')],
    [('Chronological evaluation',distribution),
     ('Leakage controls','Both group calibration and product evidence end on 5 May 2019. Validation starts the next day. The last full season starts on 8 July. Use only the 14 configured predictors for rolling one-week forecasts. Later weeks may use earlier closed weeks. Multiweek decisions require simulated state updates.'),
     ('Before and after','The demand population changed from 106,850 historical pairs to 112,205 scenario pairs. No hybrid rows were deleted or imputed. Validation shares 17,440 pairs with training. Its two discount levels cover only markdown weeks. All 1,054 test styles are new to training.'),
     ('Validation findings',f"{summary['checks']} checks yielded {stats}. Warnings cover the archived script, scenario lineage, fixed timing, cold starts and constrained sales. Full empirical independence remains unverified. See the validation CSV for expected values, results and actions."),
     ('Limits and modelling readiness','Use these files for descriptive analysis and scenario benchmarking. The historical test starts on 7 October 2019, beyond training and demand calibration. Shared identifiers and reference prices prevent a claim of fully independent evaluation. Fixed markdown weeks confound season and price. No model or EDA was run.')]]
    audit='\n\n'.join('## '+h+'\n\n'+b for h,b in pages[0]+pages[1])
    audit+='\n\n## Archive reconciliation\n\nStage 10 logged 100 passes, eight warnings and two unverified checks. The earlier data quality percentage is not a release criterion. Stage 11 classified 73 distinct entity-field pairs. Its launch-only lag test could miss shifted values within a season. The refinement checks all five series at every transition.\n\n'
    for c in state['checks']:
        if c['check_id']=='Frozen': break
        audit+=f"- **{c['check_id']}** {c['status']} — {c['actual']} ({c['evidence']})\n"
    write('Existing_Preprocessing_Audit','# Audit of the existing preprocessing\n\n'+audit)
    explain(f,rows,pages,stats,distribution)
    render(pages)
    print(status,stats)

def explain(f,rows,pages,stats,distribution):
    intro="""# How the two preprocessing stages work

Run `python -B -m stage11_1.refine_preprocessing` from the project root on Windows with Python, pandas, NumPy, PyArrow, python-docx, pywin32 and desktop Word. The final export uses Word. Run the validation module independently after the audit and build to inspect persisted files. Keep the Stage 11 files alongside the release. The old script cannot be imported because meeting notes follow its main block.

## Follow one row

All examples below come from saved records. Read ages as zero based and season weeks as one based. At style 1, store 3, age 0 the historical panel reports 3 units, reference 0.0549442093112735 and discount 0.17. The scenario uses INR 1,071.31 at zero discount and sells 1 unit. Launch dates are generated, so this comparison tests lineage by age and does not align calendar dates.

## Historical reference

In stage11/preprocess_dataset.py, build_historical_dataset starts with 13 panel fields. It attaches category, color, fabric, group, store code, calendar and season labels using many-to-one joins. Category maps through the Stage 8 taxonomy. The 1,282,200 rows remain at the same grain and finish with 36 fields. The 13 original fields match the archived panel after sorting by key. History has 106,850 pairs across twelve ages each.

A timestamp copy of release_date supports date arithmetic. The layer label marks the source. Receipt matching is unknown for 969,178 rows. The matched flag tests units_received for presence without converting missing receipts to zero. The entire panel lacks a stock ledger. The constant stockout status records that limitation.

One discount stays null and gets a missing flag. All 3,386 negative reports keep their sign and a negative flag. A separate nonnegative proxy clips them at zero. For style 10, store 19 on 2017-01-02 the report is -1 and the proxy is 0. A negative report might reflect corrections. The proxy cannot recover gross demand.

Positive indices permit natural logs of reference and offer divided by reference. Missing or invalid arguments stay null. The example above has reference log about -2.90144 and relative log zero. Three historical lags shift reported units, discount and offer index within a pair. Launch has no earlier row. Time splitting placed 845,354 rows through 29 April 2019 in training, 230,451 from 6 May through 30 September in validation and 206,395 from 7 October onward in test. All dates are week starts. The historical train and test share zero pairs.

## Assemble the weekly ledger

Stage 11 build_integrated_hybrid_dataset begins with 1,848,276 sales keys. A direct quote join would multiply observations because rival data has three quotes per style-week. The pivot and summary reduce 393,969 quotes to 131,323 style-weeks. A campaign inner join would discard 1,793,137 weeks. Left joins preserve those weeks. The original join log follows. The Stage 11.1 audit independently matches keys and values in all six cohorts.
"""
    for j in load(prior/'preprocessing_summary.json')['join_audit']:
        intro+=f"\n- {j['right']} on {j['key']} ({j['expected_cardinality']}) took {j['rows_before']:,} rows to {j['rows_after']:,} with {j['unmatched_rows']:,} unmatched.\n"
    intro+="""
## Verify the mechanism

stage08/dimensions.py uses product_rates to freeze calibration and assortment to add online pairs and sample launch weeks. stage05/pricing.py uses price_inputs for scaled references and unit costs, then price_schedule for promotions and markdowns. stage08/season.py calls batches, which passes every active pair-week to stage07/experiments.py nb_plan. Launch draws use Poisson and later draws use negative binomial. The generator uses this code.

```python
mu = plan.base_rate * plan.age_factor * ratio**sim["demand"]["elasticity"]
sold = min(row.demand_units,supply)
```

The audit recomputes the mean and cap against stored outcomes. It does not resample random draws. At full price the exponent has no immediate effect. The late-age behavior is extrapolated. Prior calibration can encode information from later dates within the training window, so this is unsuitable for claims about point-in-time historical deployment.

## Read verified transformations

Stage 11 build_markdown_optimization_dataset extends 60 columns to 82. Stage 11.1 validate_preprocessing.py checks the ledger against the formulas. Each sample uses the saved style, store and week key.
"""
    for label,cols,note in [
        ('unknown','opening_stock_units units_received closing_stock_units days_out_of_stock stockout_regime','From weekly totals we cannot infer the day supply ran out or returned. Keep null.'),
        ('blocked','opening_stock_units units_received units_sold days_out_of_stock zero_sales_category','No supply prevents a sale. Treating this as weak interest would bias sensitivity.'),
        ('online','store_code city_name channel_type is_online_channel','Geography is structurally absent. Use channel instead of inventing a city.'),
        ('promo','promo_id discount_fraction markdown_fraction has_active_promotion','Temporary campaigns can change the effective price before clearance.'),
        ('below','regular_price offered_price unit_cost unit_margin_at_offer_inr','The negative spread is business evidence. Retain it for margin review.'),
        ('md30','regular_price offered_price log_relative_price week_of_season lag1_units_sold units_sold','Use the log ratio as the single price input. Avoid adding equivalent discount encodings.'),
        ('md50','week_of_season offered_price units_sold net_revenue total_cogs','Subtract realized cost from revenue only after the week closes.'),
        ('launch','lifecycle_week_index lag1_units_sold opening_stock_units','Keep first-week history missing. No prior sale differs from zero prior sales.'),
        ('tail','lifecycle_week_index is_extrapolated_age','Later ages extend beyond the available observed horizon.')]:
        sample=f[label+'_sample']
        intro+=f"\n### {label.replace('_',' ').title()} — {f[label]:,} rows\n\n"+', '.join(k+' = '+str(sample[k]) for k in K+cols.split())+'. '+note+'\n'
    intro+="""
## Build the rolling forecast view

refine_preprocessing.refine projects the verified ledger into 14 predictors, five identifiers or dates, units_sold and split. It omits same-week outcomes, current rival quotes and receipts with uncertain timing. Opening inventory already represents the previous close for continuing pairs. Use lagged competitor mean only when available by decision time. No scaling, encoding or imputation is fitted here. Learn those on training only.

The validator sorts by real week start, tests seven-day intervals and compares each lag with a grouped shift. This catches the case where a product accidentally inherits another product's last sale. Across 112,205 launches the prior sale is null. Prior days out of stock can also be unknown after launch. These are the core expressions from refine and validate.

```python
split=np.where(dates<cut,'TRAIN',np.where(dates<test,'VALIDATION','TEST'))
g=x.groupby(P,sort=False)
for c in x:
    if c.startswith('lag1_'): verify(c,np.isclose(x[c],g[c[5:]].shift(),rtol=0,atol=1e-10,equal_nan=True))
```

For optimization, hold the baseline at 30% from week 18 and 50% from week 23. A changed earlier price changes later stock. Roll the ledger forward for alternatives and never reuse future baseline closing balances as alternative inputs.

"""
    intro+='\n\n'.join('### '+h+'\n\n'+b for page in pages for h,b in page)
    intro+='\n\n## Field-by-field walkthrough\n\nBefore means input values in the cited source. After means the persisted result. Coverage counts non-null results across 1,848,276 weeks. The missing-value CSV gives exact before and after null totals. Stage 11 build_integrated_hybrid_dataset supplies the base fields, build_markdown_optimization_dataset adds the remaining features and Stage 11.1 refine assigns split. Each line uses a verified week 18 example.\n'
    missing=pd.read_csv(rep/'Missing_Value_Treatment.csv').set_index('field').after.to_dict()
    sample=f['md30_sample']
    sample['split']=next(r['split'] for r in f['splits'] if str(r['start'])<=sample['week_start_date'][:10]<=str(r['last_start']))
    for row in rows:
        c=row['field']
        intro+=f"\n- **{c}** — {row['meaning']}. From {row['source']} using {row['formula']}. Result {sample[c]} across {1848276-missing[c]:,} populated rows. Use as {row['purpose'].lower()}. Timing or risk — {row['risk']}. {row['missing']}.\n"
    write('Complete_Preprocessing_Explanation',intro)
    guide="""# Mentor meeting guide

## Two-minute overview

We started with two different forecasting and optimization populations. The historical file held reported sales and normalized prices. The hybrid ledger had simulated inventory, campaigns, prices and sales. To keep future forecasts aligned with markdown decisions, I used the same hybrid ledger for both tasks and kept history separate.

I checked the published hashes, matched every hybrid CSV to Parquet and reconciled the ten tables to the existing integration. All 1,848,276 weeks survived. I preserved missing stockout durations and separated zero sales without supply from zero sales with stock. The demand view has 14 candidate inputs. Revenue, closing stock and the current stockout result stay outside the forecast.

I used the last calibration date to start validation and held out the final full season. This exposes a hard cold-start test because every test style is new. I also verified every weekly lag and the inventory balance.

The central limitation is the assumed elasticity of minus 1.5. I reproduced the expected demand formula and the stock cap. That gives us a consistent setting to test scenario behavior. It cannot tell us how real customers would respond. My recommendation is to proceed with scenario EDA and reserve observed evidence for separate validation.

## Show the code in this order

1. Open stage11/preprocess_dataset.py as text. Show build_integrated_hybrid_dataset for joins, build_feature_classification for roles, build_historical_dataset for the reference, build_markdown_optimization_dataset for decision fields and verify_outputs for the old tests. The notes at line 810 prevent direct execution.
2. Trace stage08/season.batches into stage07/experiments.nb_plan for the fixed response and stock cap.
3. Show audit_existing_preprocessing.audit for hashes and schemas, replay for joins and history for matched evidence.
4. Show refine_preprocessing.refine for the allowlist and split. Show validate_preprocessing.validate for stock and lags, then split_stats for overlap and variation.
5. Open generate_report.dictionaries for field roles and report for counts. explain supplies the learning notes and render exports Word and PDF.

## Numbers to show

"""+distribution+'\n\n'+stats+"""

## Questions to expect

**Is any hybrid sale observed?** All active pair-weeks pass through the generator. A matching number can occur by chance, so there is no observed-sales flag.

**Why keep historical data?** It preserves the original panel including 3,386 negative reports and one missing discount. Its late test weeks fall outside calibration but shared pricing anchors and population selection limit independence.

**Can we estimate elasticity?** There is within-pair price movement, but markdown timing follows a fixed schedule. A fitted slope would mix the assumed response, season effects and stock constraints.

**Why is validation short?** Both calibration sources end on 5 May. Nine remaining weeks precede the final season, so validation focuses on clearance and does not represent a full season.

**Can test lags use test sales?** A rolling forecast can use a completed prior week. A fixed-origin forecast must replace those later observations with simulated or predicted states.

**What prevents deployment?** Costs and monetary prices are scenario assumptions, and 85,372 draws were supply capped. Real decision-time feeds and independent evaluation are still needed.

**Why retain below-cost offers?** They reveal exposure to loss under the baseline. The 1,123 regular offers below cost are a subset of 52,029 below-cost offers.

**What remains unresolved?** The archived script has trailing prose, validation covers only two markdown depths and test styles are unseen. Unknown stockout duration and synthetic calibration limit what we can infer even when arithmetic passes.
"""
    write('Mentor_Meeting_Guide',guide)

if __name__=='__main__':
    report()


