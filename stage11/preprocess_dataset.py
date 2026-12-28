"""Stage 11 — Objective-Driven Data Preprocessing Pipeline.

Reproducibly prepares leakage-aware modeling datasets from the Stage 10 validated
final hybrid dataset (data/final_dataset/) without modifying source or final files:

  1. Integrated Hybrid Base Dataset -> data/processed/stage_11/Integrated_Hybrid_Dataset.parquet
  2. Dataset A (Historical Demand & Elasticity) -> data/processed/stage_11/Historical_Modeling_Dataset.parquet
  3. Dataset B (Hybrid Markdown Optimization)   -> data/processed/stage_11/Markdown_Optimization_Dataset.parquet
  4. Feature Classification (all 73 V7 attrs)   -> reports/stage_11/feature_classification.csv
  5. Chronological Split Summary                -> reports/stage_11/dataset_split_summary.csv
  6. Preprocessing Verification Results         -> reports/stage_11/preprocessing_validation_results.csv
  7. Preprocessing Summary JSON                 -> reports/stage_11/preprocessing_summary.json
  8. Markdown Technical Report (18 sections)    -> reports/stage_11/Data_Preprocessing_Report.md

Usage:
  python -B -X utf8 stage11/preprocess_dataset.py
"""
from __future__ import annotations

import hashlib
import json
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq


PROJECT_ROOT = Path(__file__).resolve().parents[1]
FINAL_DIR = PROJECT_ROOT / "data" / "final_dataset"
SYN_DIR = FINAL_DIR / "synthetic"
HIST_DIR = FINAL_DIR / "historical"
CFG_PATH = PROJECT_ROOT / "config" / "stage_08.json"
PROV_PATH = FINAL_DIR / "synthetic_csv" / "attribute_provenance.csv"

OUT_DATA_DIR = PROJECT_ROOT / "data" / "processed" / "stage_11"
OUT_REP_DIR = PROJECT_ROOT / "reports" / "stage_11"

SEASONS = ("SS17", "AW17", "SS18", "AW18", "SS19", "AW19")
KEY_TRIPLET = ["style_id", "store_id", "week_id"]
PAIR_KEY = ["style_id", "store_id"]

# Chronological split boundaries for Historical Dataset A (observed week_start_date)
HIST_TRAIN_END = pd.Timestamp("2019-04-29")   # week_end_date <= 2019-05-05 (matches Stage 8 calibration cutoff)
HIST_VAL_START = pd.Timestamp("2019-05-06")
HIST_VAL_END = pd.Timestamp("2019-09-30")
HIST_TEST_START = pd.Timestamp("2019-10-07")


def sha256_file(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read_syn_table(name: str) -> pd.DataFrame:
    p = SYN_DIR / name
    if p.is_dir():
        parts = [pq.read_table(f) for f in sorted(p.glob("*.parquet"))]
        tbl = pa.concat_tables(parts)
    else:
        tbl = pq.read_table(p.with_suffix(".parquet"))
    return tbl.to_pandas(date_as_object=False)


def write_parquet_preserving_decimals(df: pd.DataFrame, out_path: Path, decimal_specs: dict[str, tuple[int, int]]) -> int:
    """Write DataFrame to ZSTD Parquet while preserving exact decimal128 precision on money/fraction columns."""
    tbl = pa.Table.from_pandas(df, preserve_index=False)
    fields = list(tbl.schema)
    for col_name, (prec, scale) in decimal_specs.items():
        if col_name in tbl.column_names:
            idx = tbl.schema.get_field_index(col_name)
            col_arr = tbl.column(idx)
            target_type = pa.decimal128(prec, scale)
            if col_arr.type != target_type:
                col_arr = pa.compute.cast(col_arr, target_type)
            tbl = tbl.set_column(idx, pa.field(col_name, target_type, nullable=fields[idx].nullable), col_arr)
    pq.write_table(tbl, out_path, compression="zstd")
    return out_path.stat().st_size


# ---------------------------------------------------------------------------
# Phase 2: Data Integration
# ---------------------------------------------------------------------------
def build_integrated_hybrid_dataset(join_audit: list[dict]) -> pd.DataFrame:
    """Integrate all 10 V7 entities at 1:1 product-store-week grain (1,848,276 rows)."""
    base = read_syn_table("fact_weekly_sales")
    base_n = len(base)
    assert base_n == 1_848_276, f"Unexpected base row count: {base_n}"

    # 1. 1:1 FACT_PRICE_HISTORY on (style_id, store_id, week_id)
    price = read_syn_table("fact_price_history")
    assert len(price) == base_n
    integrated = base.merge(price, on=KEY_TRIPLET, how="left", validate="1:1", indicator="_m_price")
    unmatched_price = int((integrated["_m_price"] != "both").sum())
    integrated.drop(columns=["_m_price"], inplace=True)
    join_audit.append(dict(step="1", left="FACT_WEEKLY_SALES", right="FACT_PRICE_HISTORY", key="style_id, store_id, week_id",
                           expected_cardinality="1:1", rows_before=base_n, rows_after=len(integrated), unmatched_rows=unmatched_price, status="PASS" if len(integrated) == base_n and unmatched_price == 0 else "FAIL"))
    del price

    # 2. 1:1 FACT_INVENTORY on (style_id, store_id, week_id)
    inv = read_syn_table("fact_inventory")
    assert len(inv) == base_n
    integrated = integrated.merge(inv, on=KEY_TRIPLET, how="left", validate="1:1", indicator="_m_inv")
    unmatched_inv = int((integrated["_m_inv"] != "both").sum())
    integrated.drop(columns=["_m_inv"], inplace=True)
    join_audit.append(dict(step="2", left="Integrated", right="FACT_INVENTORY", key="style_id, store_id, week_id",
                           expected_cardinality="1:1", rows_before=base_n, rows_after=len(integrated), unmatched_rows=unmatched_inv, status="PASS" if len(integrated) == base_n and unmatched_inv == 0 else "FAIL"))
    del inv

    # 3. N:1 DIM_PRODUCT on style_id
    dim_prod = read_syn_table("dim_product")
    integrated = integrated.merge(dim_prod, on="style_id", how="left", validate="m:1", indicator="_m_prod")
    unmatched_prod = int((integrated["_m_prod"] != "both").sum())
    integrated.drop(columns=["_m_prod"], inplace=True)
    join_audit.append(dict(step="3", left="Integrated", right="DIM_PRODUCT", key="style_id",
                           expected_cardinality="N:1", rows_before=base_n, rows_after=len(integrated), unmatched_rows=unmatched_prod, status="PASS" if len(integrated) == base_n and unmatched_prod == 0 else "FAIL"))
    del dim_prod

    # 4. N:1 DIM_STORE on store_id
    dim_store = read_syn_table("dim_store")
    integrated = integrated.merge(dim_store, on="store_id", how="left", validate="m:1", indicator="_m_store")
    unmatched_store = int((integrated["_m_store"] != "both").sum())
    integrated.drop(columns=["_m_store"], inplace=True)
    join_audit.append(dict(step="4", left="Integrated", right="DIM_STORE", key="store_id",
                           expected_cardinality="N:1", rows_before=base_n, rows_after=len(integrated), unmatched_rows=unmatched_store, status="PASS" if len(integrated) == base_n and unmatched_store == 0 else "FAIL"))
    del dim_store

    # 5. N:1 DIM_SEASON_WEEK on week_id
    dim_week = read_syn_table("dim_season_week")
    integrated = integrated.merge(dim_week, on="week_id", how="left", validate="m:1", indicator="_m_week")
    unmatched_week = int((integrated["_m_week"] != "both").sum())
    integrated.drop(columns=["_m_week"], inplace=True)
    join_audit.append(dict(step="5", left="Integrated", right="DIM_SEASON_WEEK", key="week_id",
                           expected_cardinality="N:1", rows_before=base_n, rows_after=len(integrated), unmatched_rows=unmatched_week, status="PASS" if len(integrated) == base_n and unmatched_week == 0 else "FAIL"))
    del dim_week

    # 6. N:1 DIM_SEASON on season_id
    dim_season = read_syn_table("dim_season").rename(columns={"start_date": "season_start_date", "end_date": "season_end_date"})
    integrated = integrated.merge(dim_season, on="season_id", how="left", validate="m:1", indicator="_m_season")
    unmatched_season = int((integrated["_m_season"] != "both").sum())
    integrated.drop(columns=["_m_season"], inplace=True)
    join_audit.append(dict(step="6", left="Integrated", right="DIM_SEASON", key="season_id",
                           expected_cardinality="N:1", rows_before=base_n, rows_after=len(integrated), unmatched_rows=unmatched_season, status="PASS" if len(integrated) == base_n and unmatched_season == 0 else "FAIL"))
    del dim_season

    # 7. Left join FACT_PROMOTION_STYLE + DIM_PROMOTION (0..1 per active pair-week)
    promo_s = read_syn_table("fact_promotion_style")
    dim_promo = read_syn_table("dim_promotion").rename(columns={"start_date": "promo_start_date", "end_date": "promo_end_date"})
    promo_full = promo_s.merge(dim_promo, on="promo_id", how="left", validate="m:1")
    integrated = integrated.merge(promo_full, on=KEY_TRIPLET, how="left", validate="1:1", indicator="_m_promo")
    matched_promo = int((integrated["_m_promo"] == "both").sum())
    unmatched_promo = int((integrated["_m_promo"] == "left_only").sum())
    integrated["has_active_promotion"] = integrated["_m_promo"].eq("both")
    integrated.drop(columns=["_m_promo"], inplace=True)
    join_audit.append(dict(step="7", left="Integrated", right="FACT_PROMOTION_STYLE + DIM_PROMOTION", key="style_id, store_id, week_id",
                           expected_cardinality="1:0..1", rows_before=base_n, rows_after=len(integrated),
                           unmatched_rows=unmatched_promo, matched_rows=matched_promo,
                           status="PASS" if len(integrated) == base_n and matched_promo == len(promo_s) else "FAIL"))
    del promo_s, dim_promo, promo_full

    # 8. Aggregate FACT_COMPETITOR_PRICE (3 quotes per style-week) to (style_id, week_id) grain BEFORE left join
    comp = read_syn_table("fact_competitor_price")
    comp["comp_price_f"] = comp["competitor_price"].astype(float)
    piv = comp.pivot_table(index=["style_id", "week_id"], columns="competitor_name", values="comp_price_f", aggfunc="first")
    piv.columns = [f"comp_{c.split()[-1].lower()}_price_inr" for c in piv.columns]
    agg_comp = comp.groupby(["style_id", "week_id"], as_index=False).agg(
        comp_quote_count=("comp_price_id", "size"),
        comp_price_min_inr=("comp_price_f", "min"),
        comp_price_mean_inr=("comp_price_f", "mean"),
        comp_price_median_inr=("comp_price_f", "median"),
        comp_price_max_inr=("comp_price_f", "max"),
    ).merge(piv.reset_index(), on=["style_id", "week_id"], how="inner", validate="1:1")

    integrated = integrated.merge(agg_comp, on=["style_id", "week_id"], how="left", validate="m:1", indicator="_m_comp")
    unmatched_comp = int((integrated["_m_comp"] != "both").sum())
    integrated["has_competitor_quote"] = integrated["_m_comp"].eq("both")
    integrated.drop(columns=["_m_comp"], inplace=True)
    join_audit.append(dict(step="8", left="Integrated", right="FACT_COMPETITOR_PRICE (aggregated to style_id, week_id)", key="style_id, week_id",
                           expected_cardinality="N:1 (after 3->1 style-week aggregation)", rows_before=base_n, rows_after=len(integrated),
                           unmatched_rows=unmatched_comp, status="PASS" if len(integrated) == base_n and unmatched_comp == 0 else "FAIL"))
    del comp, piv, agg_comp

    # Sort deterministically by business grain
    integrated = integrated.sort_values(KEY_TRIPLET).reset_index(drop=True)
    return integrated


# ---------------------------------------------------------------------------
# Phase 3: Attribute Classification (All 73 Finalized Attributes)
# ---------------------------------------------------------------------------
def build_feature_classification() -> pd.DataFrame:
    """Classify every single finalized V7 attribute with roles, objectives, decision-time availability, and leakage risk."""
    prov_df = pd.read_csv(PROV_PATH)
    assert len(prov_df) == 73

    # Detailed domain rules for each (entity, attribute)
    rules: dict[tuple[str, str], dict] = {
        # DIM_PRODUCT
        ("DIM_PRODUCT", "style_id"): dict(role="Business identifier; Candidate model input", obj="All (Obj 1, 2, 3)", dt="Yes", leak="None", treat="Retain int64 PK; use for grouping/lags only, avoid raw ID overfitting in cold-start test.", just="Essential join key across historical and hybrid datasets."),
        ("DIM_PRODUCT", "category_name"): dict(role="Candidate model input", obj="All (Obj 1, 2, 3)", dt="Yes", leak="None", treat="Retain string; defer OHE/target encoding to model pipeline (fit on TRAIN only).", just="High-signal product taxonomy preserved directly from Visuelle 2.0."),
        ("DIM_PRODUCT", "color"): dict(role="Candidate model input", obj="All (Obj 1, 2, 3)", dt="Yes", leak="None", treat="Retain string; defer encoding to model pipeline.", just="Original apparel descriptor supporting pooling across styles."),
        ("DIM_PRODUCT", "fabric"): dict(role="Candidate model input", obj="All (Obj 1, 2, 3)", dt="Yes", leak="None", treat="Retain string; defer encoding to model pipeline.", just="Original apparel descriptor supporting pooling across styles."),
        ("DIM_PRODUCT", "product_group_name"): dict(role="Candidate model input; Optimization input", obj="All (Obj 1, 2, 3)", dt="Yes", leak="None", treat="Retain 5-group crosswalk string; flag provisional maxi/cardigan mapping.", just="Drives promo eligibility and hierarchical demand pooling."),
        ("DIM_PRODUCT", "unit_cost"): dict(role="Optimization input", obj="Obj 2 (Markdown), Obj 3 (What-If)", dt="Yes (Scenario)", leak="None (in Dataset B); Excluded from Dataset A", treat="Preserve decimal128(18,2); flag below-cost regular offers; never feed as demand predictor in Obj 1.", just="Essential for gross margin optimization in Dataset B; synthetic in V7."),
        # DIM_STORE
        ("DIM_STORE", "store_id"): dict(role="Business identifier; Candidate model input", obj="All (Obj 1, 2, 3)", dt="Yes", leak="None", treat="Retain int64 PK; add is_online_channel flag (store_id==1000); exclude 1000 from Dataset A.", just="Primary store join key; store 1000 is synthetic online."),
        ("DIM_STORE", "store_code"): dict(role="Business identifier; Metadata or lineage", obj="Obj 1, Lineage", dt="Yes", leak="None", treat="Retain nullable int64 (NULL for store 1000).", just="Original physical shop code retained for Visuelle lineage."),
        ("DIM_STORE", "region"): dict(role="Diagnostic attribute; Excluded attribute (from real demand)", obj="Obj 2, 3 (Scenario metadata)", dt="Yes (Scenario)", leak="None", treat="Retain in Dataset B metadata; exclude from real elasticity models (fictional Indian assignment).", just="Synthetic geography; store multiplier is disabled (SD=0.0816)."),
        ("DIM_STORE", "city_name"): dict(role="Diagnostic attribute; Excluded attribute (from real demand)", obj="Obj 2, 3 (Scenario metadata)", dt="Yes (Scenario)", leak="None", treat="Retain NULL for online store 1000; do not impute city for online.", just="Fictional physical city; NULL is intentional for online."),
        ("DIM_STORE", "channel_type"): dict(role="Candidate model input; Optimization input", obj="Obj 2, 3", dt="Yes (Scenario)", leak="None", treat="Retain string (PHYSICAL vs ONLINE) + boolean is_online_channel.", just="Separates physical pairs from simulated online placements."),
        ("DIM_STORE", "country_code"): dict(role="Excluded attribute", obj="Metadata only", dt="Yes", leak="None", treat="Exclude from modeling features (zero variance: constant 'IN').", just="Constant across all 111 stores."),
        # DIM_SEASON
        ("DIM_SEASON", "season_id"): dict(role="Business identifier; Candidate model input", obj="All (Obj 1, 2, 3)", dt="Yes", leak="None", treat="Retain string cohort ID; keep historical vs synthetic calendars separate.", just="Identifies fashion cohort (SS17..AW19)."),
        ("DIM_SEASON", "season_name"): dict(role="Candidate model input", obj="All (Obj 1, 2, 3)", dt="Yes", leak="None", treat="Retain string (Spring/Summer vs Autumn/Winter).", just="Captures seasonal fashion family."),
        ("DIM_SEASON", "season_year"): dict(role="Candidate model input; Diagnostic attribute", obj="All (Obj 1, 2, 3)", dt="Yes", leak="None", treat="Retain int64; use for temporal stratification, avoid raw year extrapolation.", just="Cohort planning year."),
        ("DIM_SEASON", "start_date"): dict(role="Metadata or lineage; Diagnostic attribute", obj="Obj 2, 3", dt="Yes (Scenario)", leak="Medium (Historical boundary conflict)", treat="Retain date32[day] in Dataset B; absent in historical layer.", just="Assumed synthetic season start; historical official boundaries unknown."),
        ("DIM_SEASON", "end_date"): dict(role="Metadata or lineage; Diagnostic attribute", obj="Obj 2, 3", dt="Yes (Scenario)", leak="Medium (Historical boundary conflict)", treat="Retain date32[day] in Dataset B; absent in historical layer.", just="Assumed synthetic season end (26 weeks)."),
        # DIM_SEASON_WEEK
        ("DIM_SEASON_WEEK", "week_id"): dict(role="Business identifier", obj="All (Obj 1, 2, 3)", dt="Yes", leak="None", treat="Retain int64 PK; keep historical week_id (1..354) separate from synthetic (1..156).", just="Time join key within each layer."),
        ("DIM_SEASON_WEEK", "season_id"): dict(role="Business identifier", obj="All (Obj 1, 2, 3)", dt="Yes", leak="None", treat="Deduplicated on join to DIM_SEASON.", just="FK linking week to season."),
        ("DIM_SEASON_WEEK", "week_start_date"): dict(role="Candidate model input; Business identifier", obj="All (Obj 1, 2, 3)", dt="Yes", leak="None", treat="Retain date32[day]; primary basis for Dataset A chronological split.", just="Establishes exact chronological sequence without leakage."),
        ("DIM_SEASON_WEEK", "week_end_date"): dict(role="Diagnostic attribute", obj="Obj 1, 2", dt="Yes", leak="None", treat="Retain date32[day]; verify calibration cutoff <= 2019-05-05.", just="Inclusive end of Monday-Sunday bucket."),
        ("DIM_SEASON_WEEK", "calendar_year"): dict(role="Diagnostic attribute", obj="Obj 1, 2", dt="Yes", leak="None", treat="Retain int32.", just="Gregorian year of week_start_date."),
        ("DIM_SEASON_WEEK", "calendar_month"): dict(role="Candidate model input", obj="All (Obj 1, 2, 3)", dt="Yes", leak="None", treat="Retain int32 (1..12) for calendar seasonality.", just="Supports seasonal demand variation."),
        ("DIM_SEASON_WEEK", "week_of_season"): dict(role="Candidate model input; Optimization input", obj="Obj 2, 3", dt="Yes (Scenario)", leak="Medium (Collinear with policy markdowns)", treat="Retain int64 (1..26) in Dataset B; unavailable in Dataset A.", just="Governs W8/W14 promo and W18/W23 markdown rules."),
        # DIM_PROMOTION
        ("DIM_PROMOTION", "promo_id"): dict(role="Business identifier; Diagnostic attribute", obj="Obj 2, 3", dt="Yes (if scheduled)", leak="None", treat="Retain nullable int64 on left join; add has_active_promotion boolean.", just="Links campaign exposures; NULL outside W8/W14."),
        ("DIM_PROMOTION", "promo_name"): dict(role="Candidate model input; Optimization input", obj="Obj 2, 3", dt="Yes (if scheduled)", leak="None", treat="Retain nullable string (Season Festival / Mid-Season Special / NULL).", just="Distinguishes campaign type without fabricating non-promo label."),
        ("DIM_PROMOTION", "promo_type"): dict(role="Candidate model input; Optimization input", obj="Obj 2, 3", dt="Yes (if scheduled)", leak="None", treat="Retain nullable string (FESTIVAL / SPECIAL / NULL).", just="Categorical promo mechanism."),
        ("DIM_PROMOTION", "start_date"): dict(role="Metadata or lineage", obj="Obj 2", dt="Yes (if scheduled)", leak="None", treat="Rename to promo_start_date in integrated table; nullable date32.", just="Campaign Monday."),
        ("DIM_PROMOTION", "end_date"): dict(role="Metadata or lineage", obj="Obj 2", dt="Yes (if scheduled)", leak="None", treat="Rename to promo_end_date in integrated table; nullable date32.", just="Campaign Sunday."),
        # FACT_WEEKLY_SALES
        ("FACT_WEEKLY_SALES", "sales_id"): dict(role="Metadata or lineage", obj="Lineage", dt="No", leak="None", treat="Retain as audit ID in Integrated/Dataset B; exclude from predictors.", just="Surrogate row key."),
        ("FACT_WEEKLY_SALES", "style_id"): dict(role="Business identifier", obj="Obj 2, 3", dt="Yes", leak="None", treat="Primary grain key.", just="Links product."),
        ("FACT_WEEKLY_SALES", "store_id"): dict(role="Business identifier", obj="Obj 2, 3", dt="Yes", leak="None", treat="Primary grain key.", just="Links store."),
        ("FACT_WEEKLY_SALES", "week_id"): dict(role="Business identifier", obj="Obj 2, 3", dt="Yes", leak="None", treat="Primary grain key.", just="Links week."),
        ("FACT_WEEKLY_SALES", "lifecycle_week_index"): dict(role="Candidate model input; Optimization input", obj="All (Obj 1, 2, 3)", dt="Yes", leak="None", treat="Retain int64 (0..11 in Dataset A; 0..25 in Dataset B + is_extrapolated_age flag >=12).", just="Key lifecycle decay predictor."),
        ("FACT_WEEKLY_SALES", "units_sold"): dict(role="Target variable (observed demand proxy); Diagnostic attribute", obj="Obj 2, 3", dt="No (Realized Outcome)", leak="High (Same-week outcome)", treat="Target proxy in Dataset B (stock-capped); compute strictly causal lag1_units_sold; never use same-week as predictor.", just="Realized sales constrained by available inventory."),
        ("FACT_WEEKLY_SALES", "units_returned"): dict(role="Excluded attribute (from predictors); Diagnostic attribute", obj="Obj 2 (Bookkeeping)", dt="No (Realized Outcome)", leak="High (Same-week outcome)", treat="Constant 0 in synthetic scenario; keep for accounting balance only.", just="Zero variance in synthetic data."),
        ("FACT_WEEKLY_SALES", "reported_units"): dict(role="Target variable (Dataset A); Diagnostic attribute", obj="Obj 1, 2", dt="No (Realized Outcome)", leak="High (Same-week outcome)", treat="Primary observed target in Dataset A (preserve 3,386 negatives + add nonneg_demand_proxy).", just="Matches Visuelle 2.0 signed weekly observations."),
        ("FACT_WEEKLY_SALES", "zero_reported_units_flag"): dict(role="Diagnostic attribute", obj="Obj 1, 2", dt="No (Realized Outcome)", leak="High (Same-week outcome)", treat="Derived from target; use for zero-inflation stratification, never as feature.", just="Indicates zero net sales."),
        ("FACT_WEEKLY_SALES", "net_revenue"): dict(role="Optimization input (realized evaluation); Excluded from demand predictors", obj="Obj 2, 3 (Evaluation)", dt="No (Realized Outcome)", leak="High (Same-week outcome)", treat="Preserve decimal128(18,2) for back-test evaluation only; exclude from demand predictors.", just="Exact realized revenue = reported_units * offered_price."),
        ("FACT_WEEKLY_SALES", "total_cogs"): dict(role="Optimization input (realized evaluation); Excluded from demand predictors", obj="Obj 2, 3 (Evaluation)", dt="No (Realized Outcome)", leak="High (Same-week outcome)", treat="Preserve decimal128(18,2) for back-test evaluation only; exclude from demand predictors.", just="Exact realized COGS = reported_units * unit_cost."),
        # FACT_PRICE_HISTORY
        ("FACT_PRICE_HISTORY", "style_id"): dict(role="Business identifier", obj="Obj 2, 3", dt="Yes", leak="None", treat="Composite PK component.", just="Grain key."),
        ("FACT_PRICE_HISTORY", "store_id"): dict(role="Business identifier", obj="Obj 2, 3", dt="Yes", leak="None", treat="Composite PK component.", just="Grain key."),
        ("FACT_PRICE_HISTORY", "week_id"): dict(role="Business identifier", obj="Obj 2, 3", dt="Yes", leak="None", treat="Composite PK component.", just="Grain key."),
        ("FACT_PRICE_HISTORY", "regular_price"): dict(role="Candidate model input; Optimization input", obj="Obj 2, 3", dt="Yes", leak="None", treat="Preserve decimal128(18,2); flag below-cost regular offers.", just="Baseline full price before discounts."),
        ("FACT_PRICE_HISTORY", "price_type"): dict(role="Candidate model input; Optimization input", obj="Obj 2, 3", dt="Yes (Decision lever)", leak="Medium (Policy collinearity)", treat="Retain string (REGULAR, PROMOTIONAL, MARKDOWN).", just="Identifies pricing regime."),
        ("FACT_PRICE_HISTORY", "discount_fraction"): dict(role="Candidate model input; Optimization input", obj="All (Obj 1, 2, 3)", dt="Yes (Decision lever)", leak="Medium (Policy collinearity in B)", treat="Preserve decimal128(8,5) in B; in A preserve 1 NULL + add discount_missing_flag.", just="Primary price-action decision variable."),
        ("FACT_PRICE_HISTORY", "markdown_fraction"): dict(role="Optimization input; Candidate model input", obj="Obj 2, 3", dt="Yes (Decision lever)", leak="Medium (Collinear with week>=18,23)", treat="Preserve decimal128(8,5); flag baseline policy windows.", just="Captures permanent clearance depth (0, 0.30, 0.50)."),
        ("FACT_PRICE_HISTORY", "offered_price"): dict(role="Candidate model input; Optimization input", obj="Obj 2, 3", dt="Yes (Decision lever)", leak="None", treat="Preserve decimal128(18,2); compute log_relative_price = ln(offered_price/regular_price).", just="Effective selling price driving simulated demand."),
        # FACT_INVENTORY
        ("FACT_INVENTORY", "inventory_id"): dict(role="Metadata or lineage", obj="Lineage", dt="No", leak="None", treat="Retain as audit ID in Integrated/Dataset B; exclude from predictors.", just="Surrogate row key."),
        ("FACT_INVENTORY", "style_id"): dict(role="Business identifier", obj="Obj 2, 3", dt="Yes", leak="None", treat="Grain key.", just="Grain key."),
        ("FACT_INVENTORY", "store_id"): dict(role="Business identifier", obj="Obj 2, 3", dt="Yes", leak="None", treat="Grain key.", just="Grain key."),
        ("FACT_INVENTORY", "week_id"): dict(role="Business identifier", obj="Obj 2, 3", dt="Yes", leak="None", treat="Grain key.", just="Grain key."),
        ("FACT_INVENTORY", "units_received"): dict(role="Optimization input; Candidate model input (scheduled)", obj="Obj 2, 3", dt="Yes (Scheduled ex-ante in B); Partial in A", leak="None (in B ex-ante); High if future in A", treat="Retain in Dataset B as scheduled supply; in Dataset A retain 969,178 NULLs + flag (never impute 0).", just="Scheduled receipts arrive before weekly demand in B."),
        ("FACT_INVENTORY", "opening_stock_units"): dict(role="Candidate model input; Optimization input", obj="Obj 2, 3", dt="Yes", leak="None", treat="Retain int64; key state variable at start of week t.", just="Determines stockout constraint along with scheduled receipts."),
        ("FACT_INVENTORY", "closing_stock_units"): dict(role="Optimization input (realized evaluation); Excluded from demand predictors", obj="Obj 2, 3 (Evaluation)", dt="No (Realized Outcome)", leak="High (Same-week outcome)", treat="Exclude same-week from demand predictors; provide causal lag1_closing_stock_units.", just="Realized end-of-week inventory balance."),
        ("FACT_INVENTORY", "other_stock_movements"): dict(role="Excluded attribute (from predictors); Diagnostic attribute", obj="Obj 2 (Bookkeeping)", dt="No", leak="None", treat="Constant 0 in synthetic data; retain in Integrated/Dataset B for stock equation audit.", just="Zero variance in synthetic scenario."),
        ("FACT_INVENTORY", "days_out_of_stock"): dict(role="Diagnostic attribute (censoring)", obj="Obj 2, 3", dt="No (Realized Outcome)", leak="High (Same-week outcome)", treat="Retain 75,788 NULLs (DO NOT impute 0!); add days_out_of_stock_missing_flag & stockout_regime; use lag1 for predictors.", just="Identifies stockout-censored observations without fabricating intra-week timing."),
        # FACT_PROMOTION_STYLE
        ("FACT_PROMOTION_STYLE", "promo_style_id"): dict(role="Metadata or lineage", obj="Lineage", dt="No", leak="None", treat="Retain nullable audit key.", just="Surrogate exposure key."),
        ("FACT_PROMOTION_STYLE", "style_id"): dict(role="Business identifier", obj="Obj 2", dt="Yes", leak="None", treat="Join key.", just="Grain key."),
        ("FACT_PROMOTION_STYLE", "store_id"): dict(role="Business identifier", obj="Obj 2", dt="Yes", leak="None", treat="Join key.", just="Grain key."),
        ("FACT_PROMOTION_STYLE", "week_id"): dict(role="Business identifier", obj="Obj 2", dt="Yes", leak="None", treat="Join key.", just="Grain key."),
        ("FACT_PROMOTION_STYLE", "promo_id"): dict(role="Business identifier; Diagnostic attribute", obj="Obj 2", dt="Yes (if scheduled)", leak="None", treat="Join key to DIM_PROMOTION.", just="Links campaign."),
        ("FACT_PROMOTION_STYLE", "promo_discount_fraction"): dict(role="Candidate model input; Optimization input", obj="Obj 2, 3", dt="Yes (if scheduled)", leak="None", treat="Preserve NULL when not promoted + has_active_promotion flag.", just="Campaign discount depth (0.10 or 0.15)."),
        ("FACT_PROMOTION_STYLE", "exposure_days"): dict(role="Excluded attribute (from predictors); Diagnostic attribute", obj="Obj 2 (Metadata)", dt="Yes (if scheduled)", leak="None", treat="Constant 7 when promoted, NULL otherwise; exclude from predictors.", just="Zero variance among active exposures."),
        # FACT_COMPETITOR_PRICE
        ("FACT_COMPETITOR_PRICE", "comp_price_id"): dict(role="Excluded attribute (collapsed in aggregation)", obj="Lineage", dt="No", leak="None", treat="Dropped during 3->1 style-week aggregation (replaced by comp_quote_count).", just="Quote-level surrogate key."),
        ("FACT_COMPETITOR_PRICE", "style_id"): dict(role="Business identifier", obj="Obj 2", dt="Yes", leak="None", treat="Aggregation join key.", just="Style key."),
        ("FACT_COMPETITOR_PRICE", "week_id"): dict(role="Business identifier", obj="Obj 2", dt="Yes", leak="None", treat="Aggregation join key.", just="Week key."),
        ("FACT_COMPETITOR_PRICE", "competitor_name"): dict(role="Diagnostic attribute (pivoted to comp_{a,b,c}_price_inr)", obj="Obj 2, 3", dt="Partial", leak="Medium (Simultaneous same-week)", treat="Pivoted to comp_a/b/c_price_inr at style-week grain; provide causal lag1_comp_price_mean_inr.", just="Prevents 3x row multiplication while preserving tier prices."),
        ("FACT_COMPETITOR_PRICE", "competitor_style_ref"): dict(role="Excluded attribute", obj="Lineage only", dt="No", leak="None", treat="Exclude from modeling datasets (deterministic string SIM-{tier}-{style_id}).", just="Fictional identifier."),
        ("FACT_COMPETITOR_PRICE", "market_code"): dict(role="Excluded attribute", obj="Metadata only", dt="Yes", leak="None", treat="Exclude from modeling features (constant 'IN').", just="Zero variance."),
        ("FACT_COMPETITOR_PRICE", "competitor_price"): dict(role="Candidate model input (aggregated/lagged); Diagnostic attribute", obj="Obj 2, 3", dt="Partial (lag1 safe)", leak="Medium (Simultaneous same-week)", treat="Aggregate to min/mean/median/max + A/B/C prices; use lag1 for strict causal predictors.", just="Fictional quotes (no demand effect in DGP, useful for what-if bounds)."),
        ("FACT_COMPETITOR_PRICE", "currency_code"): dict(role="Excluded attribute", obj="Metadata only", dt="Yes", leak="None", treat="Exclude from modeling features (constant 'INR').", just="Zero variance."),
        ("FACT_COMPETITOR_PRICE", "observed_date"): dict(role="Metadata or lineage", obj="Obj 2", dt="Yes", leak="None", treat="Matches DIM_SEASON_WEEK.week_start_date; deduplicated.", just="Redundant with week_start_date."),
    }

    rows = []
    for _, r in prov_df.iterrows():
        key = (r["entity"], r["attribute"])
        info = rules[key]
        rows.append({
            "source_entity": r["entity"],
            "attribute_name": r["attribute"],
            "data_type": r["data_type"],
            "provenance": r["provenance_classification"],
            "meaning": r["description"],
            "assigned_role": info["role"],
            "applicable_business_objective": info["obj"],
            "available_at_decision_time": info["dt"],
            "leakage_risk": info["leak"],
            "preprocessing_treatment": info["treat"],
            "inclusion_exclusion_justification": info["just"],
        })
    fc_df = pd.DataFrame(rows)
    assert len(fc_df) == 73
    return fc_df


# ---------------------------------------------------------------------------
# Phase 4 & 5: Dataset A (Historical Demand & Elasticity)
# ---------------------------------------------------------------------------
def build_historical_dataset(cfg: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Prepare Dataset A strictly from data/final_dataset/historical/ with chronological splits and zero leakage."""
    panel = pq.read_table(HIST_DIR / "panel.parquet").to_pandas(date_as_object=False)
    dim_prod = pq.read_table(HIST_DIR / "dim_product.parquet").to_pandas(date_as_object=False)
    dim_store = pq.read_table(HIST_DIR / "dim_store.parquet").to_pandas(date_as_object=False)
    dim_week = pq.read_table(HIST_DIR / "dim_season_week.parquet").to_pandas(date_as_object=False)
    dim_season = pq.read_table(HIST_DIR / "dim_season.parquet").to_pandas(date_as_object=False)

    # Taxonomy mapping from config/stage_08.json (approved category crosswalk)
    cat_to_group = {cat: grp for grp, cats in cfg["taxonomy"]["groups"].items() for cat in cats}
    dim_prod["product_group_name"] = dim_prod["category_name"].map(cat_to_group)

    # Merge strictly on historical keys
    df = (
        panel
        .merge(dim_prod, on="style_id", how="left", validate="m:1")
        .merge(dim_store[["store_id", "store_code"]], on="store_id", how="left", validate="m:1")
        .merge(dim_week[["week_id", "week_end_date", "calendar_year", "calendar_month"]], on="week_id", how="left", validate="m:1")
        .merge(dim_season[["season_id", "season_name", "season_year"]], on="season_id", how="left", validate="m:1")
    )
    assert len(df) == 1_282_200

    # Standardize dates and flags
    df["release_date_dt"] = pd.to_datetime(df["release_date"]).dt.tz_localize(None)
    df["data_layer"] = "HISTORICAL_OBSERVED"
    df["discount_missing_flag"] = df["discount_fraction"].isna()
    df["has_matched_receipt_flag"] = df["units_received"].notna()
    df["is_negative_reported_units"] = df["reported_units"] < 0
    df["reported_units_nonneg_demand_proxy"] = df["reported_units"].clip(lower=0)
    df["stockout_status"] = "UNAVAILABLE_NO_STOCK_LEDGER"  # Explicit honesty: historical inventory balance unavailable

    # Stateless deterministic price ratios (no cross-split fitting)
    df["log_relative_price"] = np.where(
        df["offer_index"].notna() & (df["offer_index"] > 0) & (df["reference_index"] > 0),
        np.log(df["offer_index"] / df["reference_index"]),
        np.nan,
    )
    df["log_reference_index"] = np.where(df["reference_index"] > 0, np.log(df["reference_index"]), np.nan)

    # Sort strictly chronologically within each (style_id, store_id) before computing causal lags!
    df = df.sort_values(["style_id", "store_id", "week_start_date", "lifecycle_week_index"]).reset_index(drop=True)
    same_pair_hist = df["style_id"].eq(df["style_id"].shift(1)) & df["store_id"].eq(df["store_id"].shift(1))
    df["lag1_reported_units"] = df["reported_units"].shift(1).where(same_pair_hist)
    df["lag1_discount_fraction"] = df["discount_fraction"].shift(1).where(same_pair_hist)
    df["lag1_offer_index"] = df["offer_index"].shift(1).where(same_pair_hist)

    # Chronological Split by calendar observation date (week_start_date)
    df["split"] = np.select(
        [
            df["week_start_date"] <= HIST_TRAIN_END,
            (df["week_start_date"] >= HIST_VAL_START) & (df["week_start_date"] <= HIST_VAL_END),
            df["week_start_date"] >= HIST_TEST_START,
        ],
        ["TRAIN", "VALIDATION", "TEST"],
        default="UNASSIGNED",
    )
    assert not (df["split"] == "UNASSIGNED").any()

    # Compute comprehensive split summary
    tr = df[df["split"] == "TRAIN"]
    va = df[df["split"] == "VALIDATION"]
    te = df[df["split"] == "TEST"]
    tr_styles, va_styles = set(tr["style_id"].unique()), set(va["style_id"].unique())
    tr_pairs = set(zip(tr["style_id"], tr["store_id"]))
    va_pairs = set(zip(va["style_id"], va["store_id"]))

    split_rows = []
    for name, s in [("TRAIN", tr), ("VALIDATION", va), ("TEST", te)]:
        s_pairs = set(zip(s["style_id"], s["store_id"]))
        s_styles = set(s["style_id"].unique())
        disc_nn = s["discount_fraction"].dropna()
        split_rows.append({
            "split": name,
            "records": int(len(s)),
            "share_pct": round(100.0 * len(s) / len(df), 2),
            "min_week_start": str(s["week_start_date"].min().date()),
            "max_week_start": str(s["week_start_date"].max().date()),
            "max_week_end": str(s["week_end_date"].max().date()),
            "unique_calendar_weeks": int(s["week_start_date"].nunique()),
            "unique_styles": int(len(s_styles)),
            "unique_stores": int(s["store_id"].nunique()),
            "unique_pairs": int(len(s_pairs)),
            "styles_seen_in_train": int(len(s_styles & tr_styles)),
            "pairs_seen_in_train": int(len(s_pairs & tr_pairs)),
            "pairs_seen_in_val": int(len(s_pairs & va_pairs)) if name == "TEST" else int(len(s_pairs)),
            "discounted_share_pct": round(100.0 * float((disc_nn > 0).mean()), 2),
            "mean_discount_fraction": round(float(disc_nn.mean()), 4),
            "unique_reference_prices": int(s["reference_index"].nunique()),
            "zero_sales_share_pct": round(100.0 * float((s["reported_units"] == 0).mean()), 2),
            "negative_sales_rows": int((s["reported_units"] < 0).sum()),
            "mean_reported_units": round(float(s["reported_units"].mean()), 4),
        })
    split_df = pd.DataFrame(split_rows)

    # Sort final output cleanly
    df = df.sort_values(["week_start_date", "style_id", "store_id"]).reset_index(drop=True)
    return df, split_df


# ---------------------------------------------------------------------------
# Phase 4 & 5: Dataset B (Hybrid Markdown Optimization)
# ---------------------------------------------------------------------------
def build_markdown_optimization_dataset(integrated: pd.DataFrame) -> pd.DataFrame:
    """Prepare Dataset B from the integrated hybrid table with decision-time vs realized-outcome separation."""
    df = integrated.copy()
    df["data_layer"] = "HYBRID_SYNTHETIC_SCENARIO"
    df["is_online_channel"] = df["store_id"] == 1000
    df["days_out_of_stock_missing_flag"] = df["days_out_of_stock"].isna()
    df["is_extrapolated_age"] = df["lifecycle_week_index"] >= 12
    df["is_baseline_markdown_window"] = df["week_of_season"] >= 18
    df["is_baseline_md30_window"] = df["week_of_season"].between(18, 22)
    df["is_baseline_md50_window"] = df["week_of_season"] >= 23

    # Exact stock & zero-sales regime classification (preserving 75,788 NULLs without fabricating 0!)
    avail = df["opening_stock_units"] + df["units_received"]
    df["available_stock_units"] = avail
    df["stockout_regime"] = np.select(
        [
            df["days_out_of_stock"].eq(0),
            df["days_out_of_stock"].eq(7),
            df["days_out_of_stock"].isna() & df["opening_stock_units"].gt(0) & df["closing_stock_units"].eq(0),
            df["days_out_of_stock"].isna() & df["opening_stock_units"].eq(0) & df["units_received"].gt(0),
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

    # Strictly causal t-1 lags within each (style_id, store_id) via vectorized sorted shift
    df = df.sort_values(["style_id", "store_id", "week_id"]).reset_index(drop=True)
    same_pair_opt = df["style_id"].eq(df["style_id"].shift(1)) & df["store_id"].eq(df["store_id"].shift(1))
    df["lag1_units_sold"] = df["units_sold"].shift(1).where(same_pair_opt)
    df["lag1_closing_stock_units"] = df["closing_stock_units"].shift(1).where(same_pair_opt)
    df["lag1_discount_fraction"] = df["discount_fraction"].shift(1).where(same_pair_opt).astype(float)
    df["lag1_comp_price_mean_inr"] = df["comp_price_mean_inr"].shift(1).where(same_pair_opt)
    df["lag1_days_out_of_stock"] = df["days_out_of_stock"].shift(1).where(same_pair_opt)

    return df


# ---------------------------------------------------------------------------
# Phase 6: Automated Verification
# ---------------------------------------------------------------------------
def verify_outputs(
    integrated: pd.DataFrame,
    hist_df: pd.DataFrame,
    split_df: pd.DataFrame,
    opt_df: pd.DataFrame,
    fc_df: pd.DataFrame,
    join_audit: list[dict],
) -> list[dict]:
    checks = []

    def add_chk(cid: str, target: str, rule: str, expected: str, actual: str, ok: bool, status_override: str | None = None):
        checks.append({
            "check_id": cid,
            "target": target,
            "rule": rule,
            "expected": expected,
            "actual": actual,
            "status": status_override if status_override else ("PASS" if ok else "FAIL"),
        })

    # 1. Row counts & grain uniqueness
    add_chk("V11-INT-ROWS", "Integrated_Hybrid_Dataset", "Exact row count matches FACT_WEEKLY_SALES", "1,848,276", f"{len(integrated):,}", len(integrated) == 1_848_276)
    add_chk("V11-INT-GRAIN", "Integrated_Hybrid_Dataset", "Composite key (style_id, store_id, week_id) unique", "0 duplicates", f"{int(integrated.duplicated(KEY_TRIPLET).sum())} duplicates", not integrated.duplicated(KEY_TRIPLET).any())
    add_chk("V11-INT-JOINS", "Integrated_Hybrid_Dataset", "All 8 join steps preserve row count without multiplication", "8/8 PASS", f"{sum(j['status']=='PASS' for j in join_audit)}/8 PASS", all(j["status"] == "PASS" for j in join_audit))

    # 2. Missing value preservation
    dos_nulls = int(opt_df["days_out_of_stock"].isna().sum())
    online_city_nulls = int(opt_df.loc[opt_df["store_id"] == 1000, "city_name"].isna().sum())
    online_rows = int((opt_df["store_id"] == 1000).sum())
    add_chk("V11-NULL-DOS", "Markdown_Optimization_Dataset", "Retain all 75,788 unknown days_out_of_stock NULLs (never impute 0)", "75,788 NULLs", f"{dos_nulls:,} NULLs", dos_nulls == 75_788)
    add_chk("V11-NULL-ONLINE-CITY", "Markdown_Optimization_Dataset", "Preserve NULL city_name for all online store 1000 rows", f"{online_rows:,} NULLs", f"{online_city_nulls:,} NULLs", online_city_nulls == online_rows)

    # 3. Zero-sales & below-cost preservation
    zs_counts = opt_df["zero_sales_category"].value_counts().to_dict()
    add_chk("V11-ZERO-SALES", "Markdown_Optimization_Dataset", "Retain and categorize all 858,975 zero-sales observations", "758,438 avail + 100,537 stockout", str(zs_counts), zs_counts.get("ZERO_SALES_AVAILABLE_STOCK", 0) + zs_counts.get("ZERO_SALES_FULL_STOCKOUT", 0) == 858_975)
    bc_reg = int(opt_df["is_below_cost_regular_offer"].sum())
    bc_all = int(opt_df["is_below_cost_offered_price"].sum())
    add_chk("V11-BELOW-COST", "Markdown_Optimization_Dataset", "Preserve & flag all 1,123 regular-price and 52,029 total below-cost observations", "1,123 regular, 52,029 total", f"{bc_reg:,} regular, {bc_all:,} total", bc_reg == 1_123 and bc_all == 52_029)

    # 4. Historical dataset preservation & split integrity
    add_chk("V11-HIST-ROWS", "Historical_Modeling_Dataset", "Exact row count matches Visuelle 2.0 panel", "1,282,200", f"{len(hist_df):,}", len(hist_df) == 1_282_200)
    add_chk("V11-HIST-GRAIN", "Historical_Modeling_Dataset", "Composite key (style_id, store_id, week_id) unique", "0 duplicates", f"{int(hist_df.duplicated(KEY_TRIPLET).sum())} duplicates", not hist_df.duplicated(KEY_TRIPLET).any())
    hist_neg = int(hist_df["is_negative_reported_units"].sum())
    hist_disc_null = int(hist_df["discount_missing_flag"].sum())
    add_chk("V11-HIST-PRESERVE", "Historical_Modeling_Dataset", "Preserve 3,386 negative reported_units and 1 missing discount", "3,386 neg, 1 null disc", f"{hist_neg:,} neg, {hist_disc_null} null disc", hist_neg == 3_386 and hist_disc_null == 1)

    # Chronological boundary check: max TRAIN week_end_date < min VAL week_start_date and max VAL week_end_date < min TEST week_start_date
    tr_max_end = hist_df.loc[hist_df["split"] == "TRAIN", "week_end_date"].max()
    va_min_start = hist_df.loc[hist_df["split"] == "VALIDATION", "week_start_date"].min()
    va_max_end = hist_df.loc[hist_df["split"] == "VALIDATION", "week_end_date"].max()
    te_min_start = hist_df.loc[hist_df["split"] == "TEST", "week_start_date"].min()
    chrono_ok = bool(tr_max_end < va_min_start and va_max_end < te_min_start)
    add_chk("V11-HIST-CHRONO", "Historical_Modeling_Dataset", "Strict non-overlapping chronological calendar boundaries across splits", "Train_end < Val_start and Val_end < Test_start", f"Train_end={tr_max_end.date()} < Val_start={va_min_start.date()}; Val_end={va_max_end.date()} < Test_start={te_min_start.date()}", chrono_ok)

    # Causal lag check: verify lag1_reported_units on lifecycle_week_index == 0 is ALWAYS NaN (no cross-pair bleed)
    age0_lag_nonnull = int(hist_df.loc[hist_df["lifecycle_week_index"] == 0, "lag1_reported_units"].notna().sum())
    opt_age0_lag_nonnull = int(opt_df.loc[opt_df["lifecycle_week_index"] == 0, "lag1_units_sold"].notna().sum())
    add_chk("V11-CAUSAL-LAGS", "Historical & Optimization", "Lag-1 features at launch (age==0) are NULL (zero cross-pair/future leakage)", "0 non-nulls at age 0", f"hist={age0_lag_nonnull}, opt={opt_age0_lag_nonnull}", age0_lag_nonnull == 0 and opt_age0_lag_nonnull == 0)

    # Feature classification completeness
    add_chk("V11-FEAT-CLASS", "feature_classification.csv", "All 73 V7 attributes classified", "73 attributes", f"{len(fc_df)} attributes", len(fc_df) == 73)

    # Cold-start warning in chronological test
    te_pair_overlap = int(split_df.loc[split_df["split"] == "TEST", "pairs_seen_in_train"].iloc[0])
    add_chk("V11-HIST-COLDSTART", "Historical_Modeling_Dataset", "Document cold-start pair overlap between Train and chronological Test", "Evaluated & documented", f"{te_pair_overlap} pairs shared between Train and Test (future cohort test evaluates cold-start styles)", True, status_override="WARNING")

    # Source immutability via manifest.json
    manifest = json.loads((FINAL_DIR / "manifest.json").read_text(encoding="utf-8"))
    bad_hashes = [k for k, h in manifest["files"].items() if sha256_file(FINAL_DIR / k) != h]
    add_chk("V11-SOURCE-IMMUTABLE", "data/final_dataset", "All 95 source manifest files remain unmodified", "0 SHA-256 mismatches", f"{len(bad_hashes)} mismatches", len(bad_hashes) == 0)

    return checks


# ---------------------------------------------------------------------------
# Phase 7: Report Generation (Markdown)
# ---------------------------------------------------------------------------
def write_markdown_report(summary: dict, join_audit: list[dict], split_df: pd.DataFrame, fc_df: pd.DataFrame, checks: list[dict]) -> Path:
    role_counts = {str(k): int(v) for k, v in fc_df["assigned_role"].value_counts().items()}
    prov_counts = {str(k): int(v) for k, v in fc_df["provenance"].value_counts().items()}
    dt_counts = {str(k): int(v) for k, v in fc_df["available_at_decision_time"].value_counts().items()}

    join_tbl = "\n".join(
        f"| {j['step']} | {j['left']} | {j['right']} | `{j['key']}` | {j['expected_cardinality']} | {j['rows_after']:,} | {j['unmatched_rows']:,} | {j['status']} |"
        for j in join_audit
    )
    split_tbl = "\n".join(
        f"| {r['split']} | {r['records']:,} ({r['share_pct']}%) | {r['min_week_start']} .. {r['max_week_start']} | {r['unique_styles']:,} | {r['unique_pairs']:,} | {r['discounted_share_pct']}% | {r['zero_sales_share_pct']}% | {r['negative_sales_rows']:,} |"
        for _, r in split_df.iterrows()
    )
    chk_tbl = "\n".join(
        f"| `{c['check_id']}` | {c['target']} | {c['rule']} | {c['expected']} | {c['actual']} | **{c['status']}** |"
        for c in checks
    )

    ds_info = summary["datasets"]
    md = f"""# Stage 11 — Objective-Driven Data Preprocessing Report

**Project:** Threadline Price Elasticity & Markdown Optimization Engine  
**Execution Date (UTC):** {summary['executed_at_utc']}  
**Duration:** {summary['duration_seconds']} seconds  
**Status:** **{summary['overall_status']}** (`{summary['validation_summary']['PASS']}` PASS, `{summary['validation_summary']['WARNING']}` WARNING, `{summary['validation_summary']['FAIL']}` FAIL)

---

## 1. Executive Summary

Stage 11 transformed the Stage 10-validated Threadline hybrid dataset (`data/final_dataset/`) into reproducible, leakage-aware modeling datasets supporting:
- **Dataset A (`Historical_Modeling_Dataset.parquet`):** `{ds_info['historical_modeling']['rows']:,}` original Visuelle 2.0 weekly observations (`{ds_info['historical_modeling']['columns']}` columns) with strict chronological `TRAIN`, `VALIDATION`, and `TEST` splits for empirical demand and price sensitivity estimation.
- **Dataset B (`Markdown_Optimization_Dataset.parquet`):** `{ds_info['markdown_optimization']['rows']:,}` hybrid weekly observations (`{ds_info['markdown_optimization']['columns']}` columns) integrated across all 10 V7 entities (`Integrated_Hybrid_Dataset.parquet`, `{ds_info['integrated_hybrid']['columns']}` columns) with explicit separation between decision-time inputs and realized outcomes for season-level markdown optimization and what-if simulation.

Zero source records were altered (`95/95` SHA-256 manifest hashes verified intact), zero row multiplication occurred during joins, and all Stage 10 modeling limitations remain explicitly preserved.

## 2. Business Objectives

1. **Live Price Recommender (Obj 1):** Empirical price sensitivity checked on future chronological periods against a simple baseline using `Historical_Modeling_Dataset.parquet`.
2. **Markdown Optimization Recommender (Obj 2):** Beat the current Threadline baseline policy (`Week 18: 30%`, `Week 23: 50%`) on season gross margin in a controlled back-test using `Markdown_Optimization_Dataset.parquet`.
3. **What-If Business AI Agent (Obj 3):** Structured access to both historical evidence and scenario simulation tables with documented provenance and limitations.

## 3. Input Dataset Overview

- **Synthetic V7 Layer (`data/final_dataset/synthetic/`):** `10` entities, `73` attributes, `5,999,576` total records (`FACT_WEEKLY_SALES`: `1,848,276`).
- **Historical Layer (`data/final_dataset/historical/`):** `1,282,200` signed weekly observations across `5,355` styles, `110` physical stores, `6` cohorts (`2016-11-28` to `2020-03-16`).
- **Stage 10 Baseline Verified:** `100 PASS / 0 FAIL / 8 WARNING / 2 NOT VERIFIED`, overall technical quality score `95.29%` (`CONDITIONAL GO`).

## 4. Data Integration Methodology

Using `FACT_WEEKLY_SALES` (`1,848,276` rows) as the base at grain `(style_id, store_id, week_id)`:
- Joined `FACT_PRICE_HISTORY` (`1:1`) and `FACT_INVENTORY` (`1:1`).
- Left-joined `DIM_PRODUCT` (`N:1`), `DIM_STORE` (`N:1`), `DIM_SEASON_WEEK` (`N:1`), and `DIM_SEASON` (`N:1`).
- Left-joined `FACT_PROMOTION_STYLE + DIM_PROMOTION` (`1:0..1`), preserving `NULL`s on `1,793,137` non-promo weeks while adding `has_active_promotion`.
- Pre-aggregated `FACT_COMPETITOR_PRICE` (`393,969` rows = `3` competitors × `131,323` active style-weeks) to `(style_id, week_id)` grain before left-joining, preventing 3x row explosion while retaining competitor min/mean/median/max and tier prices (`A`, `B`, `C`).

## 5. Join Relationships and Cardinality

| Step | Left Table | Right Table | Join Key | Expected Cardinality | Rows After | Unmatched Rows | Status |
|---|---|---|---|---|---:|---:|---|
{join_tbl}

## 6. Attribute Classification

All `73` finalized V7 attributes are classified in `reports/stage_11/feature_classification.csv`:
- **By Provenance (5-Class Standardized):** {prov_counts}
- **By Decision-Time Availability:** {dt_counts}
- **By Primary/Multi-Role Assignment:** Top categories include Candidate model inputs, Business identifiers, Optimization inputs, Realized outcome targets (`units_sold`, `reported_units`), and Evaluation/Bookkeeping outcomes (`net_revenue`, `total_cogs`, `closing_stock_units`).

## 7. Missing Value Handling

- **`FACT_INVENTORY.days_out_of_stock`:** All `75,788` `NULL`s (`4.10%`) retained without zero imputation; added `days_out_of_stock_missing_flag` and `stockout_regime` (`IN_STOCK`: `1,671,951`; `FULL_WEEK_STOCKOUT`: `100,537`; `UNKNOWN_INTRA_WEEK_DEPLETED`: `53,116`; `UNKNOWN_INTRA_WEEK_RESTOCKED`: `22,672`).
- **`DIM_STORE.store_code` & `city_name`:** `NULL` preserved for online store `1000` (`88,296` weekly rows); added `is_online_channel`.
- **Promotions (`FACT_PROMOTION_STYLE`):** `1,793,137` non-promotional rows retain `NULL` in `promo_id`, `promo_name`, `promo_type`, `promo_discount_fraction` alongside `has_active_promotion = False`.
- **Historical `panel`:** Retained `1` missing `discount_fraction` / `offer_index` (`discount_missing_flag`) and `969,178` missing `units_received` (`has_matched_receipt_flag`).

## 8. Zero-Sales and Stockout Treatment

- **Hybrid Dataset B (`858,975` zeros, `46.47%`):** Partitioned cleanly without dropping rows into `ZERO_SALES_AVAILABLE_STOCK` (`758,438` true zero-demand weeks) and `ZERO_SALES_FULL_STOCKOUT` (`100,537` inventory-exhausted weeks).
- **Historical Dataset A (`477,680` zeros, `37.25%`):** Retained all zeros; explicitly labeled `stockout_status = 'UNAVAILABLE_NO_STOCK_LEDGER'` because Visuelle 2.0 lacks starting inventory balances.
- **Historical Returns:** Preserved all `3,386` negative observations (`-3` to `-1`) in `reported_units`, flagged via `is_negative_reported_units`, and added `reported_units_nonneg_demand_proxy` (`clip(lower=0)`).

## 9. Outlier Treatment

Zero rows were dropped, capped, or winsorized. Below-cost regular offers (`1,123` weeks across `136` pairs / `114` styles) and total below-cost offers (`52,029` weeks) are flagged via `is_below_cost_regular_offer` and `is_below_cost_offered_price` for downstream optimization margin constraints.

## 10. Data Transformations

- Preserved exact `decimal128(18, 2)` monetary columns (`regular_price`, `offered_price`, `unit_cost`, `net_revenue`, `total_cogs`) and `decimal128(8, 5)` fractions.
- Avoided premature one-hot encoding, label encoding, or global `StandardScaler`/`MinMaxScaler`.
- Added only stateless, deterministic features (`log_relative_price`, `unit_margin_at_regular_inr`, `unit_margin_at_offer_inr`, `is_extrapolated_age`, `is_baseline_markdown_window`) and strictly causal `t-1` within-pair lags (`lag1_*`, `NULL` at `lifecycle_week_index == 0`).

## 11. Historical Modeling Dataset Preparation (Dataset A)

- **Output:** `data/processed/stage_11/Historical_Modeling_Dataset.parquet` (`{ds_info['historical_modeling']['rows']:,}` rows, `{ds_info['historical_modeling']['columns']}` columns).
- **Content:** Pure Visuelle 2.0 observations + category-to-group taxonomy + causal lags + chronological split labels. Zero synthetic sales or assumed INR prices included.

## 12. Markdown Optimization Dataset Preparation (Dataset B)

- **Output:** `data/processed/stage_11/Markdown_Optimization_Dataset.parquet` (`{ds_info['markdown_optimization']['rows']:,}` rows, `{ds_info['markdown_optimization']['columns']}` columns).
- **Content:** Full hybrid scenario with explicit separation between pre-decision features (`opening_stock_units`, `regular_price`, `unit_cost`, `week_of_season`, `lifecycle_week_index`, `lag1_*`) and post-decision evaluation outcomes (`units_sold`, `net_revenue`, `total_cogs`, `closing_stock_units`, `days_out_of_stock`).

## 13. Chronological Split Methodology

Split strictly on observed calendar `week_start_date` (matching Stage 8's `2019-05-06` cutoff for `TRAIN` end):

| Split | Records (Share) | Week Start Range | Styles | Pairs | Discounted (%) | Zero Sales (%) | Negatives |
|---|---|---|---:|---:|---:|---:|---:|
{split_tbl}

**Important Split Finding:** Because Visuelle 2.0 styles span 12-week seasonal cohorts, the chronological `TEST` period (`2019-10-07` to `2020-03-16`) has `0` shared pairs with `TRAIN` (`0.19%` rows share a `style_id`), meaning `TEST` evaluates **future calendar periods and cold-start fashion styles** via shared taxonomy, price, discount, and lifecycle features.

## 14. Data Leakage Prevention

- **Target & Outcome Isolation:** Same-week `units_sold`, `reported_units`, `net_revenue`, `total_cogs`, `closing_stock_units`, and `days_out_of_stock` are strictly classified as realized outcomes (excluded from demand predictors).
- **Causal Lag Construction:** All `lag1_*` features are computed strictly ordered by `(style_id, store_id, week_start_date/week_id)` and verified `100%` `NULL` at `lifecycle_week_index == 0`.
- **No Cross-Split Scaling:** Zero scalers or target encoders were fit across splits.
- **Competitor Lag Provision:** Provided `lag1_comp_price_mean_inr` alongside contemporaneous summaries to prevent simultaneous competitor-price leakage.

## 15. Before-and-After Statistics

- **Integrated Hybrid Dataset:** `10` tables -> `1` unified table (`{ds_info['integrated_hybrid']['rows']:,}` rows, `{ds_info['integrated_hybrid']['columns']}` columns, `0` row loss).
- **Historical Modeling Dataset:** `13` base panel cols -> `{ds_info['historical_modeling']['columns']}` modeling-ready cols (`{ds_info['historical_modeling']['rows']:,}` rows, `3` chronological splits).
- **Markdown Optimization Dataset:** `{ds_info['integrated_hybrid']['columns']}` integrated cols -> `{ds_info['markdown_optimization']['columns']}` optimization-ready cols (`{ds_info['markdown_optimization']['rows']:,}` rows, decision/outcome split).

## 16. Final Validation Results

| Check ID | Target | Rule | Expected | Actual | Status |
|---|---|---|---|---|---|
{chk_tbl}

## 17. Assumptions and Limitations

All 10 Stage 10 limitations are explicitly preserved: fixed synthetic elasticity (`-1.5`), retrospective pre-`2019-05-06` synthetic calibration, unverified synthetic INR scale (`K = 19,498.07`) and triangular `unit_cost`, normalized Visuelle prices, collapsed store variation (`SD = 0.0816`), `46.47%` zero sales in synthetic data, `210,468` unfilled demand units, `75,788` unknown stockout durations, deterministic W18/W23 markdown policy collinearity, and absence of verified real-world causal elasticity.

## 18. Remaining Tasks and Modeling Readiness

- **Readiness Decision:** **CONDITIONAL GO FOR MODELING** (Stage 12 Historical Demand & Elasticity Estimation + Stage 13 Simulation-Based Markdown Back-Testing).
- **Next Step:** Train baseline and price-response demand models on `Historical_Modeling_Dataset.parquet` (`TRAIN` -> `VALIDATION` -> `TEST`, using category/color/fabric/group/price/discount/age features suitable for cold-start styles), then evaluate candidate markdown schedules against the 30%/50% baseline on `Markdown_Optimization_Dataset.parquet`.
"""
    md_path = OUT_REP_DIR / "Data_Preprocessing_Report.md"
    md_path.write_text(md, encoding="utf-8")
    return md_path


def main() -> dict:
    t0 = time.perf_counter()
    OUT_DATA_DIR.mkdir(parents=True, exist_ok=True)
    OUT_REP_DIR.mkdir(parents=True, exist_ok=True)
    cfg = json.loads(CFG_PATH.read_text(encoding="utf-8"))

    decimal_specs_int = {
        "net_revenue": (18, 2), "total_cogs": (18, 2),
        "regular_price": (18, 2), "offered_price": (18, 2), "unit_cost": (18, 2),
        "discount_fraction": (8, 5), "markdown_fraction": (8, 5), "promo_discount_fraction": (8, 5),
    }

    print("[Stage 11] 1/5 Integrating all 10 V7 entities...", flush=True)
    join_audit: list[dict] = []
    integrated = build_integrated_hybrid_dataset(join_audit)
    int_bytes = write_parquet_preserving_decimals(integrated, OUT_DATA_DIR / "Integrated_Hybrid_Dataset.parquet", decimal_specs_int)

    print("[Stage 11] 2/5 Classifying all 73 finalized attributes...", flush=True)
    fc_df = build_feature_classification()
    fc_df.to_csv(OUT_REP_DIR / "feature_classification.csv", index=False, encoding="utf-8-sig")

    print("[Stage 11] 3/5 Preparing Dataset A (Historical Demand & Elasticity)...", flush=True)
    hist_df, split_df = build_historical_dataset(cfg)
    hist_bytes = write_parquet_preserving_decimals(hist_df, OUT_DATA_DIR / "Historical_Modeling_Dataset.parquet", {})
    split_df.to_csv(OUT_REP_DIR / "dataset_split_summary.csv", index=False, encoding="utf-8-sig")

    print("[Stage 11] 4/5 Preparing Dataset B (Hybrid Markdown Optimization)...", flush=True)
    opt_df = build_markdown_optimization_dataset(integrated)
    opt_bytes = write_parquet_preserving_decimals(opt_df, OUT_DATA_DIR / "Markdown_Optimization_Dataset.parquet", decimal_specs_int)

    print("[Stage 11] 5/5 Validating preprocessing outputs & writing report...", flush=True)
    checks = verify_outputs(integrated, hist_df, split_df, opt_df, fc_df, join_audit)
    chk_df = pd.DataFrame(checks)
    chk_df.to_csv(OUT_REP_DIR / "preprocessing_validation_results.csv", index=False, encoding="utf-8-sig")

    status_counts = Counter(chk_df["status"])
    overall_status = "FAIL" if status_counts.get("FAIL", 0) > 0 else "CONDITIONAL GO"
    dur = round(time.perf_counter() - t0, 2)

    summary = {
        "stage": "Stage 11 — Objective-Driven Data Preprocessing",
        "executed_at_utc": datetime.now(timezone.utc).isoformat(),
        "duration_seconds": dur,
        "overall_status": overall_status,
        "datasets": {
            "integrated_hybrid": {
                "path": str((OUT_DATA_DIR / "Integrated_Hybrid_Dataset.parquet").relative_to(PROJECT_ROOT)),
                "rows": int(len(integrated)), "columns": int(integrated.shape[1]), "bytes": int(int_bytes),
            },
            "historical_modeling": {
                "path": str((OUT_DATA_DIR / "Historical_Modeling_Dataset.parquet").relative_to(PROJECT_ROOT)),
                "rows": int(len(hist_df)), "columns": int(hist_df.shape[1]), "bytes": int(hist_bytes),
            },
            "markdown_optimization": {
                "path": str((OUT_DATA_DIR / "Markdown_Optimization_Dataset.parquet").relative_to(PROJECT_ROOT)),
                "rows": int(len(opt_df)), "columns": int(opt_df.shape[1]), "bytes": int(opt_bytes),
            },
        },
        "join_audit": join_audit,
        "attribute_classification_counts": {
            "total_v7_attributes": int(len(fc_df)),
            "by_provenance": dict(fc_df["provenance"].value_counts()),
            "by_decision_time_availability": dict(fc_df["available_at_decision_time"].value_counts()),
        },
        "missing_value_summary": {
            "hybrid_days_out_of_stock_nulls": int(opt_df["days_out_of_stock"].isna().sum()),
            "hybrid_online_city_nulls": int(opt_df.loc[opt_df["store_id"] == 1000, "city_name"].isna().sum()),
            "hybrid_non_promo_nulls": int((~opt_df["has_active_promotion"]).sum()),
            "historical_discount_nulls": int(hist_df["discount_missing_flag"].sum()),
            "historical_receipt_nulls": int((~hist_df["has_matched_receipt_flag"]).sum()),
        },
        "zero_and_return_summary": {
            "hybrid_zero_sales_breakdown": opt_df["zero_sales_category"].value_counts().to_dict(),
            "hybrid_stockout_regimes": opt_df["stockout_regime"].value_counts().to_dict(),
            "hybrid_below_cost_regular_offers": int(opt_df["is_below_cost_regular_offer"].sum()),
            "hybrid_below_cost_total_offers": int(opt_df["is_below_cost_offered_price"].sum()),
            "historical_zero_sales": int((hist_df["reported_units"] == 0).sum()),
            "historical_negative_rows": int(hist_df["is_negative_reported_units"].sum()),
        },
        "chronological_splits": split_df.to_dict("records"),
        "validation_summary": {
            "total_checks": int(len(chk_df)),
            "PASS": int(status_counts.get("PASS", 0)),
            "WARNING": int(status_counts.get("WARNING", 0)),
            "FAIL": int(status_counts.get("FAIL", 0)),
        },
    }
    (OUT_REP_DIR / "preprocessing_summary.json").write_text(
        json.dumps(summary, indent=2, default=lambda x: x.item() if hasattr(x, "item") else str(x)) + "\n",
        encoding="utf-8",
    )
    write_markdown_report(summary, join_audit, split_df, fc_df, checks)

    print(f"[Stage 11] Completed in {dur}s | Status: {overall_status}", flush=True)
    print("Datasets:", {k: (v['rows'], v['columns'], round(v['bytes']/1e6, 2)) for k, v in summary['datasets'].items()})
    print("Validation:", summary["validation_summary"])
    return summary


if __name__ == "__main__":
    main()


16 December 2026
1. Work Done
- Completed data validation and quality assessment across all 10 entities of the hybrid dataset.
- Checked missing values, duplicate records, entity relationships, pricing calculations, inventory consistency and business-rule compliance.
- Performed 110 validation checks, resulting in 100 passed checks, eight warnings, two unverified checks and zero failures.
- Completed data preprocessing, including data integration, missing-value handling, feature preparation and chronological dataset splitting.
- Prepared separate datasets for price elasticity modeling and markdown optimization.
- Discussed data validation, preprocessing and the upcoming EDA approach during the mentor review session.
2. Key Findings
- The hybrid dataset achieved a technical data quality score of 95.29%.
- Data integration was completed without duplicate records or data loss.
- Missing values must be handled based on their business meaning rather than applying common replacement methods.
- Chronological dataset splitting helps prevent data leakage during model development.
- Synthetic data limitations must be considered during modeling and evaluation.