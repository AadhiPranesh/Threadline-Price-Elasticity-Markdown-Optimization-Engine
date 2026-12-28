"""Rebuild Threadline from the finalized release. Python 3.11+, pandas, numpy, pyarrow.

Run python stage11_1/final_preprocessing.py from the project.
Add --compare to verify the completed build against Stage 11.1, read-only.
Inputs are the release, its validation evidence and the project configuration.
No previous processed files or stage modules are needed for a normal run.
"""
import argparse
from collections import Counter
from tempfile import TemporaryDirectory
from pathlib import Path
import json

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pyarrow.csv as csv
import pyarrow as pa
import hashlib

root = Path(__file__).resolve().parents[1]
src = root/'data/final_dataset'
syn = src/'synthetic'

out = root/'data/processed/final_preprocessing'
rep = root/'reports/final_preprocessing'
demand = out/'Hybrid_Demand_Modeling_Dataset.parquet'
opt = out/'Hybrid_Markdown_Optimization_Dataset.parquet'
K = ['style_id', 'store_id', 'week_id']
P = K[:2]


def sha(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def load(p): return json.loads(p.read_text(encoding='utf-8-sig'))


cfg = load(root/'config/stage_11_1.json')
sim = load(root/'config/stage_08.json')['simulation']
cut = pd.Timestamp(sim['demand']['calibration_cutoff_exclusive'])
test = pd.Timestamp(pd.read_parquet(
    syn/'dim_season.parquet').start_date.sort_values().iloc[-cfg['test_seasons']])
prov = pd.read_csv(src/'attribute_provenance.csv').query("layer=='synthetic'")
checks = []
facts = {}


def save(p, obj):
    clean = json.loads(json.dumps(obj, default=str), parse_constant=lambda _: None)
    p.write_text(json.dumps(clean, indent=2, allow_nan=False), encoding='utf8')


def check(name, expected, actual, ok, evidence, action='Retain verified values'):
    status = ok if isinstance(ok, str) else ('PASS' if ok else 'FAIL')
    checks.append(dict(check_id=name, expected=expected, actual=actual,
                  status=status, evidence=evidence, resolution=action))
    pd.DataFrame(checks).to_csv(rep/'Preprocessing_Validation_Results.csv', index=False)
    if status == 'FAIL':
        raise ValueError(f'{name}: {actual}')


def read(p, cols=None):
    t = pq.read_table(p, columns=cols)
    for i, f in enumerate(t.schema):
        if pa.types.is_decimal(f.type):
            t = t.set_column(i, f.name, t.column(i).cast(pa.float64()))
    return t.to_pandas(date_as_object=False)


def validate_release():
    """Verify the release before joining, including fact keys across partitions."""
    frozen = load(src/'manifest.json')
    check('Source release', 'TL-V7.2-FINAL-01', frozen.get('release'),
          frozen.get('release') == 'TL-V7.2-FINAL-01', 'Canonical source manifest')
    files = frozen['files']
    bad = [f for f, h in files.items() if sha(src/f) != h]
    check('SHA256', 'All listed source files intact', f'{len(files)} files, differences {bad}', bool(files) and not bad, 'manifest.json')
    bad = []
    paths = list(syn.rglob('*.parquet'))
    for p in paths:
        t = pq.read_table(p)
        c = csv.read_csv(src/'synthetic_csv'/p.relative_to(syn).with_suffix('.csv'),
                         convert_options=csv.ConvertOptions(column_types=t.schema, null_values=[''], strings_can_be_null=True, quoted_strings_can_be_null=False))
        if not t.equals(c):
            bad.append(p.name)
    check('Parity', '35 identical', f'{len(paths)} compared, differences {bad}', len(
        paths) == 35 and not bad, 'Arrow typed CSV equality including nulls and order')
    dic = pd.read_csv(src/'dataset_dictionary.csv').query("layer=='synthetic'")
    check('Dictionary', '73 aligned', len(prov), len(prov) == 73 and dic.reset_index(drop=True).equals(
        prov[dic.columns].reset_index(drop=True)), 'dataset_dictionary.csv and attribute_provenance.csv')
    for e, g in prov.groupby('entity'):
        p = syn/e if (syn/e).is_dir() else syn/(e+'.parquet')
        pk = g[g.key_component].attribute.tolist()
        t = pq.read_table(p)
        types = {f.name: str(f.type) for f in t.schema}
        key = t.select(pk).to_pandas()
        errors = int(key.duplicated().sum()+key.isna().any(axis=1).sum())
        if e == 'fact_competitor_price':
            errors += int(t.select(['style_id', 'week_id', 'competitor_name']
                                   ).to_pandas().duplicated().sum())
        if e == 'fact_promotion_style':
            errors += int((~t['promo_id'].to_pandas().isin(pd.read_parquet(syn /
                          'dim_promotion.parquet').promo_id)).sum())
        check(e, 'typed, unique keys, no invalid references',
              f'{len(key)} rows, {errors} key errors, types match={types == dict(zip(g.attribute, g.data_type))}', not errors and types == dict(zip(g.attribute, g.data_type)), str(pk))
        del t, key

    for name, col in [('calibration', 'latest_week_end'), ('product_demand_factors', 'latest_end')]:
        last = pd.to_datetime(pd.read_parquet(src/'supporting'/(name+'.parquet'))[col]).max()
        check(name, str(cut.date())+' exclusive', str(last.date()), last < cut, 'supporting/'+name)


def classify_features():
    """Keep identifiers, constraints and realized outcomes separate from forecast inputs."""
    def role(c):
        if c == 'units_sold':
            return 'Realized target only', 'After close', 'High'
        if c == 'opening_stock_units':
            return 'Inventory constraint and predictor', 'At opening', 'Confirm timing'
        if c in cfg['predictors']:
            return 'Forecast predictor', 'Prior close' if c.startswith('lag') else 'Planned or static', 'Require timely feed' if c.startswith('lag') else 'Policy confounding' if c == 'log_relative_price' else 'Low'
        if c in K+['season_id', 'promo_id', 'store_code'] or c.endswith('_id'):
            return 'Business key only', 'Join only', 'Memorization'
        if c in ['available_stock_units', 'units_received']:
            return 'Inventory constraint if committed', 'Verify plan first', 'High if realized'
        if c in ['reported_units', 'zero_reported_units_flag', 'units_returned', 'net_revenue', 'total_cogs', 'closing_stock_units', 'other_stock_movements', 'days_out_of_stock', 'stockout_regime', 'zero_sales_category', 'days_out_of_stock_missing_flag']:
            return 'Realized evaluation only', 'After close', 'High'
        if c.startswith('comp') or c == 'observed_date' or c == 'has_competitor_quote':
            return 'Excluded current quote', 'Timestamp unverified', 'High'
        if 'price' in c or 'margin' in c or 'discount' in c or c in ['markdown_fraction', 'unit_cost', 'has_active_promotion'] or 'baseline' in c:
            return 'Pricing decision or economics', 'At scenario decision', 'Policy dependent'
        return 'Excluded from forecast', 'Metadata or redundant', 'Allowlist only'

    review = prov.copy()
    review[['role', 'availability', 'risk']] = [role(c) for c in review.attribute]
    review.to_csv(rep/'feature_classification.csv', index=False, encoding='utf-8-sig')
    check('Roles', '73 unique source roles', len(review), len(review) ==
          73 and not review.duplicated(['entity', 'attribute']).any(), 'feature_classification.csv')
    predictors = cfg['predictors']
    allowed = set('category_name color fabric channel_type region season_name week_of_season lifecycle_week_index opening_stock_units log_relative_price lag1_units_sold lag1_discount_fraction lag1_days_out_of_stock lag1_comp_price_mean_inr'.split())
    if set(predictors) != allowed or len(predictors) != len(allowed) or cfg['target'] != 'units_sold':
        raise ValueError('Unverified forecast inputs or target. Review leakage before proceeding.')


def integrate(first_style, last_style):
    """Read a range of complete styles. Every mandatory join must preserve weekly grain."""
    def source(name):
        p = syn/name
        if not p.is_dir():
            return pq.read_table(p.with_suffix('.parquet')).to_pandas(date_as_object=False)
        filters = [('style_id', '>=', int(first_style)), ('style_id', '<=', int(last_style))]
        return pq.read_table(p, filters=filters).to_pandas(date_as_object=False)

    def attach(left, right, key, cardinality, label, optional=False):
        joined = left.merge(right, on=key, how='left', validate=cardinality, indicator=True)
        hits = joined.pop('_merge').eq('both')
        if len(joined) != len(left) or (not optional and not hits.all()):
            raise ValueError(f'{label} has missing keys or multiplied records')
        if cardinality == '1:1' and hits.sum() != len(right):
            raise ValueError(f'Orphan records in {label}')
        if optional:
            joined['has_active_promotion'] = hits
        return joined

    integrated = source('fact_weekly_sales')
    for name in ['fact_price_history', 'fact_inventory']:
        integrated = attach(integrated, source(name), K, '1:1', name)
    for name, key in [('dim_product', 'style_id'), ('dim_store', 'store_id'), ('dim_season_week', 'week_id'), ('dim_season', 'season_id')]:
        dimension = source(name).rename(
            columns={'start_date': 'season_start_date', 'end_date': 'season_end_date'})
        integrated = attach(integrated, dimension, key, 'm:1', name)
    campaigns = source('dim_promotion').rename(
        columns={'start_date': 'promo_start_date', 'end_date': 'promo_end_date'})
    exposure = attach(source('fact_promotion_style'), campaigns, 'promo_id', 'm:1', 'campaign')
    integrated = attach(integrated, exposure, K, '1:1', 'exposure', optional=True)

    # Reduce competitor quotes to a single style-week before joining to stores.
    comp = source("fact_competitor_price")
    comp["comp_price_f"] = comp["competitor_price"].astype(float)
    piv = comp.pivot_table(index=["style_id", "week_id"],
                           columns="competitor_name", values="comp_price_f", aggfunc="first")
    piv.columns = [f"comp_{c.split()[-1].lower()}_price_inr" for c in piv.columns]
    agg_comp = comp.groupby(["style_id", "week_id"], as_index=False).agg(
        comp_quote_count=("comp_price_id", "size"),
        comp_price_min_inr=("comp_price_f", "min"),
        comp_price_mean_inr=("comp_price_f", "mean"),
        comp_price_median_inr=("comp_price_f", "median"),
        comp_price_max_inr=("comp_price_f", "max"),
    ).merge(piv.reset_index(), on=["style_id", "week_id"], how="inner", validate="1:1")

    quote_key = ['style_id', 'week_id']
    if len(agg_comp) != len(integrated[quote_key].drop_duplicates()):
        raise ValueError('Competitor coverage mismatch')
    integrated = attach(integrated, agg_comp, quote_key, 'm:1', 'competitor')
    integrated['has_competitor_quote'] = integrated.comp_quote_count.notna()
    return integrated.sort_values(P+['week_start_date']).reset_index(drop=True)


def clean_and_engineer(df):
    """Keep business exceptions and structural nulls. Never invent a stockout duration."""
    if df[K].isna().any().any() or df.duplicated(K).any():
        raise ValueError('Invalid style-store-week key')
    if (df.units_sold < 0).any() or (df.regular_price <= 0).any() or (df.offered_price <= 0).any():
        raise ValueError('Invalid scenario sale or price')
    df["data_layer"] = "HYBRID_SYNTHETIC_SCENARIO"
    df["is_online_channel"] = df["store_id"] == 1000
    df["days_out_of_stock_missing_flag"] = df["days_out_of_stock"].isna()
    df["is_extrapolated_age"] = df["lifecycle_week_index"] >= 12
    df["is_baseline_markdown_window"] = df["week_of_season"] >= 18
    df["is_baseline_md30_window"] = df["week_of_season"].between(18, 22)
    df["is_baseline_md50_window"] = df["week_of_season"] >= 23

    # Exact stock and zero-sales regimes with unknown durations preserved.
    avail = df["opening_stock_units"] + df["units_received"]
    df["available_stock_units"] = avail
    df["stockout_regime"] = np.select(
        [
            df["days_out_of_stock"].eq(0),
            df["days_out_of_stock"].eq(7),
            df["days_out_of_stock"].isna() & df["opening_stock_units"].gt(
                0) & df["closing_stock_units"].eq(0),
            df["days_out_of_stock"].isna() & df["opening_stock_units"].eq(
                0) & df["units_received"].gt(0),
        ],
        [
            "IN_STOCK",
            "FULL_WEEK_STOCKOUT",
            "UNKNOWN_INTRA_WEEK_DEPLETED",
            "UNKNOWN_INTRA_WEEK_RESTOCKED",
        ],
        default="UNKNOWN_OTHER",
    )

    df["zero_sales_category"] = np.select(
        [
            df["units_sold"] > 0,
            (df["units_sold"] == 0) & (avail > 0),
            (df["units_sold"] == 0) & (avail == 0),
        ],
        [
            "NON_ZERO_SALES",
            "ZERO_SALES_AVAILABLE_STOCK",
            "ZERO_SALES_FULL_STOCKOUT",
        ],
        default="OTHER",
    )

    # Below-cost flags (non-destructive diagnostic flags for optimization margin constraints)
    reg_f = df["regular_price"].astype(float)
    off_f = df["offered_price"].astype(float)
    cost_f = df["unit_cost"].astype(float)
    df["is_below_cost_regular_price"] = reg_f < cost_f
    df["is_below_cost_regular_offer"] = (df["price_type"] == "REGULAR") & (off_f < cost_f)
    df["is_below_cost_offered_price"] = off_f < cost_f
    df["unit_margin_at_regular_inr"] = np.round(reg_f - cost_f, 2)
    df["unit_margin_at_offer_inr"] = np.round(off_f - cost_f, 2)
    df["log_relative_price"] = np.log(off_f / reg_f)
    df["comp_price_ratio_to_regular"] = df["comp_price_mean_inr"] / reg_f

    # The first observation has no predecessor. A missing prior duration stays missing.
    groups = df.groupby(P, sort=False)
    for field in ['units_sold', 'closing_stock_units', 'discount_fraction', 'comp_price_mean_inr', 'days_out_of_stock']:
        df['lag1_'+field] = groups[field].shift().astype(float)
    return df


def build_demand(table):
    """The calibration cutoff starts validation. Reserve the last full season for testing."""
    fields = K+['week_start_date', 'season_id']+cfg['predictors']+[cfg['target']]
    selected = table.select(fields)
    dates = selected['week_start_date'].to_pandas()
    split = np.where(dates < cut, 'TRAIN', np.where(dates < test, 'VALIDATION', 'TEST'))
    return selected.append_column('split', pa.array(split))


def build_datasets():
    styles = np.sort(pd.read_parquet(syn/'dim_product.parquet').style_id.unique())
    # Preserve source decimal precision even if a batch contains only small values.
    decimals = {field.name: field.type for name in prov.entity.unique()
                for field in pq.read_schema(next((syn/name).glob('*.parquet')) if (syn/name).is_dir() else (syn/name).with_suffix('.parquet'))
                if pa.types.is_decimal(field.type) and field.name != 'competitor_price'}
    from contextlib import ExitStack
    with ExitStack() as stack:
        writers = {}
        for start in range(0, len(styles), 1000):
            batch = styles[start:start+1000]
            frame = clean_and_engineer(integrate(batch[0], batch[-1]))
            table = pa.Table.from_pandas(frame, preserve_index=False)
            for name, dtype in decimals.items():
                table = table.set_column(table.schema.get_field_index(name),
                                         name, table[name].cast(dtype))
            for path, data in [(opt, table), (demand, build_demand(table))]:
                if path not in writers:
                    writers[path] = stack.enter_context(
                        pq.ParquetWriter(path, data.schema, compression='zstd'))
                writers[path].write_table(data)
            print(f'Built {len(frame):,} weeks for styles {batch[0]} to {batch[-1]}', flush=True)
            del frame, data, table
    sales_rows = sum(pq.ParquetFile(p).metadata.num_rows for p in (
        syn/'fact_weekly_sales').glob('*.parquet'))
    sizes = [pq.ParquetFile(p).metadata.num_rows for p in (demand, opt)]
    check('Integration', sales_rows, sizes, sizes == [
          sales_rows]*2, 'All matched joins with cardinality validation')


def validate_history():
    """Historical data is used only after the hybrid datasets have been built."""
    a = read(src/'historical/panel.parquet')
    check('Exceptions', '3386 negatives and 1 absent discount', [int((a.reported_units < 0).sum()), int(a.discount_fraction.isna(
    ).sum())], (a.reported_units < 0).sum() == 3386 and a.discount_fraction.isna().sum() == 1, 'historical/panel.parquet')
    x = read(opt, P+['lifecycle_week_index', 'regular_price', 'discount_fraction', 'units_sold'])
    j = a.merge(x, on=P+['lifecycle_week_index'], validate='1:1', suffixes=('_obs', '_sim'))
    facts.update(matched=len(j), different_sales=int((j.reported_units != j.units_sold).sum()), different_discount=int(
        (~np.isclose(j.discount_fraction_obs, j.discount_fraction_sim, equal_nan=True)).sum()))
    check('Lineage', 'original sales and discounts in scenario', str({k: facts[k] for k in ['matched', 'different_sales', 'different_discount']}),
          'WARNING', 'Pair and age diagnostic across separate historical and simulated layers', 'Keep history separate. No observation flag.')
    scale = sim['price']['scale_candidate']
    errors = int((abs(j.reference_index*scale-j.regular_price) > .005001).sum())
    check('Scale', 'physical references within half a paise', errors, len(j)
          > 0 and errors == 0, f'reference_index x {scale} vs regular_price')

    check('Independent', 'untouched empirical holdout', 'Shared identities and price anchors', 'NOT VERIFIED',
          'Finalized historical panel', 'Reference only. Require fresh evidence for causal claims.')


def split_stats():
    d = read(demand)
    rows = []
    train = set()
    styles = set()
    val = set()
    dates = []
    check('Assignments', 'every row in chronological interval', int((d.split != np.select([d.week_start_date < cut, d.week_start_date < test], ['TRAIN', 'VALIDATION'], 'TEST')).sum(
    )), (d.split == np.select([d.week_start_date < cut, d.week_start_date < test], ['TRAIN', 'VALIDATION'], 'TEST')).all(), 'Demand week_start_date vs configured boundaries')
    for s in ['TRAIN', 'VALIDATION', 'TEST']:
        g = d[d.split == s]
        pairs = set(map(tuple, g[P].drop_duplicates().values))
        products = set(g.style_id)
        levels = np.round(1-np.exp(g.log_relative_price), 3)
        multi = g.assign(depth=levels).groupby(P).depth.nunique()
        dates.append((g.week_start_date.min(), g.week_start_date.max()))
        rows.append(dict(split=s, records=len(g), share_pct=round(100*len(g)/len(d), 3),
                         start=dates[-1][0].date(), last_start=dates[-1][1].date(), weeks=g.week_start_date.nunique(),
                         pairs=len(pairs), styles=len(products), pairs_in_train=len(train
               & pairs) if train else None,
                         styles_in_train=len(styles
               & products) if train else None, new_styles_vs_train=len(products-styles) if train else None,
                         pairs_in_validation=len(val & pairs) if val else None, simulated=len(g), observed=0,
                         varying_pairs=int((multi > 1).sum()), rounded_discount_levels=sorted(map(float, levels.unique())),
                         zero_sales=int(g.units_sold.eq(0).sum()), lag_sales_missing=int(g.lag1_units_sold.isna().sum())))
        if s == 'TRAIN':
            train, styles = pairs, products
        if s == 'VALIDATION':
            val = pairs
    pd.DataFrame(rows).to_csv(rep/'Dataset_Split_Summary.csv', index=False)
    facts['splits'] = rows
    counts = [row['records'] for row in rows]
    check('Frozen split counts', [1240348,181712,426216], counts,
          counts == [1240348,181712,426216], 'Canonical release and unchanged split dates')
    check('Chronology', 'unique keys and disjoint weeks after calibration', dates,
          dates[0][1]+pd.Timedelta(days=6) < cut == dates[1][0] and dates[1][1]+pd.Timedelta(days=6) < test == dates[2][0] and not d.duplicated(K).any() and sum(r['records'] for r in rows) == len(d), 'Dataset_Split_Summary.csv')
    check('Variation', 'within-pair variation each split', [r['varying_pairs'] for r in rows], all(
        r['varying_pairs'] for r in rows), 'Offer ratios rounded to 0.001')
    check('Support', 'independent markdown timing', 'Fixed week 18 and 23 transitions', 'WARNING',
          'stage05/pricing.price_schedule', 'Season effects confound sensitivity. Limit to scenario tests.')
    check('Overlap', 'warm and cold evaluation', [(r['pairs_in_train'], r['new_styles_vs_train'])
          for r in rows[1:]], 'WARNING', 'Dataset_Split_Summary.csv', 'Report cold launch and continuing pairs separately.')
    check('Predictors', 'only known or lagged and finite when present', cfg['predictors'],
          cfg['target'] == 'units_sold' and d.units_sold.min() >= 0 and not d.units_sold.isna().any() and not np.isinf(d.select_dtypes('number')).any().any() and not d[[c for c in cfg['predictors'] if not c.startswith('lag')]].isna().any().any(), 'Demand Parquet and config')
    check('Target', 'unconstrained customer demand', f"{facts['censored']} sales capped below scenario draw",
          'WARNING', 'supporting/outcomes vs units_sold', 'Forecast realized sales. Never call this latent demand.')


def validate_outputs():
    """Independently recompute stock, pricing, simulation, calendar and lag identities."""
    totals = {}
    errors = {}

    def verify(label, mask):
        errors[label] = errors.get(label, 0)+int((~np.asarray(mask, dtype=bool)).sum())

    def count(label, mask):
        totals[label] = totals.get(label, 0)+int(mask.sum())
    for s in pd.read_parquet(syn/'dim_season.parquet').season_id:
        t = pq.read_table(opt, filters=[('season_id', '=', s)])
        for i, f in enumerate(t.schema):
            if pa.types.is_decimal(f.type):
                t = t.set_column(i, f.name, t.column(i).cast(pa.float64()))
        x = t.to_pandas().sort_values(P+['week_start_date']).reset_index(drop=True)
        del t
        w = x.week_of_season
        a = x.opening_stock_units
        b = x.closing_stock_units
        r = x.units_received
        u = x.units_sold
        off = x.offered_price
        reg = x.regular_price
        cost = x.unit_cost
        ratio = off/reg
        promo = x.has_active_promotion
        depth = np.select([w >= 23, w >= 18], [.5, .3], 0.)
        verify('Benchmark', np.isclose(x.markdown_fraction, depth) & (x.is_baseline_md30_window == w.between(
            18, 22))
               & (x.is_baseline_md50_window == (w >= 23))
               & (x.is_baseline_markdown_window == (w >= 18)))
        verify('Price', (reg > 0)
               & (cost > 0)
               & (off > 0)
               & (off <= reg)
               & (abs(off-reg*(1-x.discount_fraction)) <= .005001)
               & np.isclose(x.log_relative_price, np.log(ratio)) &
               np.isclose(x.discount_fraction, np.where(promo, np.round(x.promo_discount_fraction*x.exposure_days/7, 5), depth))
               & (x.price_type == np.select([promo, w >= 18], ['PROMOTIONAL', 'MARKDOWN'], 'REGULAR')))
        verify('Context', (promo == x.promo_id.notna())
               & (promo == x.price_type.eq('PROMOTIONAL'))
               & (~promo | ((w < 18)
               & x.week_start_date.le(x.promo_end_date)
               & x.week_end_date.ge(x.promo_start_date)))
               & (
            x.comp_quote_count == 3)
               & x.has_competitor_quote
               & np.isclose(x.comp_price_ratio_to_regular, x.comp_price_mean_inr/reg)
               & (x.is_online_channel == x.store_id.eq(1000))
               & (x.is_extrapolated_age == x.lifecycle_week_index.ge(12)))
        overlap_days = ((x[['week_end_date','promo_end_date']].min(axis=1)
                         - x[['week_start_date','promo_start_date']].max(axis=1)).dt.days + 1)
        verify('Exposure days', ~promo | (x.exposure_days.between(1,7) & x.exposure_days.eq(overlap_days)))
        verify('Profit', np.isclose(u*off, x.net_revenue)
               & np.isclose(u*cost, x.total_cogs)
               & np.isclose(off-cost, x.unit_margin_at_offer_inr)
               & np.isclose(reg-cost, x.unit_margin_at_regular_inr)
              
               & ((off < cost) == x.is_below_cost_offered_price)
               & ((reg < cost) == x.is_below_cost_regular_price)
               & (((off < cost)
               & x.price_type.eq('REGULAR')) == x.is_below_cost_regular_offer))
        verify('Stock', (a+r-u == b)
               & (a+r == x.available_stock_units)
               & (a >= 0)
               & (b >= 0)
               & (r >= 0)
               & (u >= 0) &
               (x.units_returned == 0)
               & (x.other_stock_movements == 0)
               & (x.reported_units == u)
               & (x.zero_reported_units_flag == (u == 0)))
        days = np.select([(a > 0) & (b > 0), (a+r) == 0], [0, 7], np.nan)
        verify('Duration', np.isclose(days, x.days_out_of_stock, equal_nan=True)
               & (np.isnan(days) == x.days_out_of_stock_missing_flag)
               & (
            x.stockout_regime == np.select([days == 0, days == 7, a > 0], ['IN_STOCK', 'FULL_WEEK_STOCKOUT', 'UNKNOWN_INTRA_WEEK_DEPLETED'], 'UNKNOWN_INTRA_WEEK_RESTOCKED')))
        verify('Zero', x.zero_sales_category == np.select(
            [u > 0, a+r > 0], ['NON_ZERO_SALES', 'ZERO_SALES_AVAILABLE_STOCK'], 'ZERO_SALES_FULL_STOCKOUT'))
        g = x.groupby(P, sort=False)
        first = g.cumcount() == 0
        verify('Calendar', (first | g.week_start_date.diff().dt.days.eq(7))
               & (g.cumcount() == x.lifecycle_week_index)
               & (
            (x.week_start_date-x.season_start_date).dt.days == 7*(w-1))
               & (first | (a == x.lag1_closing_stock_units)))
        for c in x:
            if c.startswith('lag1_'):
                verify(c, np.isclose(x[c], g[c[5:]].shift(), rtol=0, atol=1e-10, equal_nan=True))

        def support(name):
            y = read(src/'supporting'/name/(s+'.parquet'))
            return x[K].merge(y, on=K, validate='1:1', how='left')
        h = support('shared_inputs')
        y = support('outcomes')
        verify('Generator', np.isfinite(y.expected_demand) & (y.expected_demand >= 0)
               & (y.demand_units >= 0) & (np.minimum(y.demand_units, a+r) == u)
               & (y.unfilled_units == y.demand_units-u)
               & np.isclose(y.gross_profit, x.net_revenue-x.total_cogs, rtol=0, atol=.001)
               & (y.below_cost == (off < cost))
               & (h.initial_stock == np.where(first, a, 0))
               & (h.planned_receipts == r))
        for label, mask in dict(
            censored=y.demand_units > u,
            discounted=ratio < 1,
            below=off < cost,
            regular_below=reg < cost,
            regular_offer_below=(off < cost) & x.price_type.eq('REGULAR'),
            zero=u == 0,
            blocked=a+r == 0,
            unknown=np.isnan(days),
            promo=promo,
            online=x.is_online_channel,
            tail=x.is_extrapolated_age,
            md30=w.between(18,
            22),
            md50=w >= 23,
            launch=first,
            negative=u < 0
        ).items():
            count(label, mask)
        for c in x:
            null = x[c].isna()
            if c.startswith('lag1_'):
                continue
            expected = ~promo if c.startswith('promo') or c == 'exposure_days' else x.is_online_channel if c in (
                'city_name', 'store_code') else np.isnan(days) if c == 'days_out_of_stock' else False
            verify('MissingPatterns', null == expected)
        del x, g, y, h
    facts.update(totals)
    for name, n in errors.items():
        check(name, '0 mismatches', n, n == 0, 'validate_outputs, six cohorts, all rows',
              'Keep' if not n else 'Block release and reconcile source')

    split_stats()
    missing = []
    for p in (demand, opt):
        for c in pq.read_schema(p).names:
            missing.append(dict(dataset=p.stem, field=c,
                           nulls=pq.read_table(p, columns=[c])[c].null_count))
    pd.DataFrame(missing).to_csv(rep/'missing_values.csv', index=False)
    fields = [c for c in pq.read_schema(demand).names if c != 'split']
    differences = [c for c in fields if not pq.read_table(
        demand, columns=[c]).equals(pq.read_table(opt, columns=[c]))]
    check('Projection', 'identical shared values and nulls',
          differences, not differences, 'Demand vs markdown')


def write_manifest():
    files = {}
    for path in (demand, opt):
        meta = pq.ParquetFile(path).metadata
        files[path.name] = dict(rows=meta.num_rows, columns=meta.num_columns,
                                fields=pq.read_schema(path).names, sha256=sha(path))
    save(out/'dataset_manifest.json', dict(source='data/final_dataset/synthetic', config=cfg, source_release=load(src/'manifest.json')['release'],
         validation_start=cut.date(), test_start=test.date(), files=files, source_manifest_sha256=sha(src/'manifest.json')))
    check('Manifest', 'two exact outputs', len(files), all(
        sha(p) == files[p.name]['sha256'] for p in (opt, demand)), 'dataset_manifest.json')
    save(rep/'summary.json', dict(validation=Counter(c['status'] for c in checks), **facts))


def compare_verified():
    """Optional read-only regression check. Never read the baseline during construction."""
    baseline = root/'data/processed/stage_11_1'
    archive = root/'reports/stage_11_1'
    reference = load(baseline/'dataset_manifest.json')
    result = {}
    for path in (demand, opt):
        other = baseline/path.name
        if sha(other) != reference['files'][path.name]['sha256']:
            raise ValueError('Reference hash mismatch: '+path.name)
        schema = pq.read_schema(path)
        prior = pq.read_schema(other)
        changed = []
        for c in schema.names:
            if c not in prior.names or not pq.read_table(path, columns=[c]).equals(pq.read_table(other, columns=[c])):
                changed.append(c)
        result[path.name] = dict(rows=pq.ParquetFile(path).metadata.num_rows, columns=len(schema),
                                 same_schema_and_order=schema.equals(prior), changed_fields=changed,
                                 identical_bytes=sha(path) == sha(other), row_groups=[pq.ParquetFile(p).num_row_groups for p in (path, other)])
    previous = pd.read_csv(
        archive/'Preprocessing_Validation_Results.csv').set_index('check_id').status.to_dict()
    current = {c['check_id']: c['status'] for c in checks}
    old = load(archive/'preprocessing_summary.json')
    changes = {k: [old[k], v] for k, v in load(
        rep/'summary.json').items() if k in old and k != 'validation' and old[k] != v}
    result.update(split_summary_equal=pd.read_csv(rep/'Dataset_Split_Summary.csv').equals(pd.read_csv(archive/'Dataset_Split_Summary.csv')),
                  changed_statistics=changes, previous=Counter(previous.values()), current=Counter(current.values()),
                  changed_status={k: [previous[k], current[k]]
                                  for k in previous.keys() & current.keys() if previous[k] != current[k]},
                  retired=sorted(previous.keys()-current.keys()), added=sorted(current.keys()-previous.keys()),
                  explanation='Source joins and projection checks replace prior-stage archive, historical output, copy and replay checks. Complete style batches change Parquet row groups. Equality checks cover types, ordered keys, every value, null and split.')
    save(rep/'comparison.json', result)
    print(json.dumps(result, indent=2))
    if changes or result['changed_status'] or not result['split_summary_equal'] or any(result[p.name]['changed_fields'] or not result[p.name]['same_schema_and_order'] for p in (demand, opt)):
        raise ValueError('Regression detected. Inspect comparison.json')


def main():
    """Publish only after validation. Keep the verified Stage 11.1 release untouched."""
    global out, rep, demand, opt
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compare', action='store_true',
                        help='Also compare against the verified Stage 11.1 release')
    args = parser.parse_args()
    checks.clear()
    facts.clear()
    output_dir = out
    report_dir = rep
    output_dir.mkdir(parents=True, exist_ok=True)
    report_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output_dir) as staging:
        out = Path(staging)
        rep = out/'reports'
        rep.mkdir()
        demand = out/demand.name
        opt = out/opt.name
        validate_release()
        classify_features()
        build_datasets()
        validate_history()
        validate_outputs()
        write_manifest()
        if args.compare:
            try:
                compare_verified()
            finally:
                if (rep/'comparison.json').exists():
                    (rep/'comparison.json').replace(report_dir/'comparison.json')
        for p in (demand, opt, out/'dataset_manifest.json'):
            p.replace(output_dir/p.name)
        for p in rep.iterdir():
            p.replace(report_dir/p.name)
    print('Published', output_dir, Counter(c['status'] for c in checks))


if __name__ == '__main__':
    main()
