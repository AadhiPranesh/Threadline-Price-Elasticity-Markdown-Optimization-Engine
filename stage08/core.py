"""Inputs, checkpoints and historical layer. All paths are relative to the project."""
from pathlib import Path
import json
import os
import shutil
import traceback

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from stage05.common import KEY, PAIR, check, digest, unique, source_hashes
from stage05.history import load_release, historical, validate_history
from stage07.checks import read, save, AGE, GROUP

ROOT = Path(__file__).resolve().parents[1]
CFG = read(ROOT / "config/stage_08.json")
S = CFG["simulation"]
# Stage 7 reads this legacy default before applying the explicit age-12+ override.
S["demand"]["lifecycle_factor_floor"] = S["demand"]["lifecycle_factor_floor_first_12"]
REC = CFG["recommended"]
SPEC = REC["applied_settings"]
REPORT = ROOT / CFG["reports"]
FINAL = ROOT / CFG["output"]
BUILD = ROOT / "data/.stage_08_build"
RAW = ROOT / CFG["source"]["root"]
ONLINE = S["stores"]["online_id"]
COHORTS = list(CFG["cohorts"].items())
N = S["calendar"]["weeks"]
PILOT = read(ROOT / CFG["pilot"])["tables"]
AMOUNTS = {"regular_price","unit_cost","offered_price","net_revenue","total_cogs","gross_profit",
           "competitor_price","reference_inr","style_median_inr"}
FRACTIONS = {"discount_fraction","markdown_fraction","promo_discount_fraction"}


def guard():
    check(FINAL.resolve()==ROOT/"data/final_dataset" and REPORT.resolve()==ROOT/"reports/stage_08",
          "Unexpected destination")
    check(RAW.resolve()==ROOT/"visuelle2" and BUILD.resolve()==ROOT/"data/.stage_08_build",
          "Unsafe source or staging location")
    check(REC==read(ROOT/"reports/stage_07/recommended_configuration.json"),"Approval differs")
    check(S["seed"]==42 and SPEC==read(ROOT / CFG["pilot"])["settings"],"Seed or settings")
    check(not REC["apply_store"] and SPEC["product"] and SPEC["adjust_supply"],"Rate controls")
    check(len(COHORTS)==6 and N==26 and len(set(CFG["cohorts"].values()))==6,"Calendar scope")


def confirm_inputs():
    guard()
    before = read(REPORT/"preflight.json")
    hashes = source_hashes(dict(source=dict(root=str(RAW))))
    original = read(ROOT/"reports/stage_05/manifest.json")["source_sha256"]
    changed = [f for f in hashes.keys()|original.keys() if hashes.get(f)!=original.get(f)]
    protected = [k for k,v in before["protected"].items() if not (ROOT/k).is_file() or digest(ROOT/k)!=v]
    record = dict(source_files=len(hashes),changed_source=changed,protected_files=len(before["protected"]),
                  changed_protected=protected)
    check(not changed and not protected, str(record))
    return record


def release():
    return load_release({**CFG,"source":{**CFG["source"],"root":str(RAW)}})


def staged(name, action):
    guard()
    check(not FINAL.exists(), "Published dataset exists. Use verify.")
    BUILD.mkdir(exist_ok=True)
    try:
        result = action()
        save(REPORT/(name+".json"),result)
        print(name, "PASS", result, flush=True)
    except Exception:
        save(REPORT/"diagnostic.json",dict(stage=name,trace=traceback.format_exc()))
        raise


def arrow(frame, layer):
    table = pa.Table.from_pandas(frame,preserve_index=False)
    for i,field in enumerate(table.schema):
        if field.name in AMOUNTS:
            precision = 3 if field.name=="style_median_inr" else 2
            typ = pa.decimal128(18,precision)
        elif field.name in FRACTIONS and layer=="synthetic":
            typ = pa.decimal128(8,5)
        elif field.name in {"week_start_date","week_end_date","start_date","end_date","observed_date",
                            "latest_end","latest_week_end"}:
            typ = pa.date32()
        else:
            continue
        table=table.set_column(i,field.name,table.column(i).cast(typ))
    return table.replace_schema_metadata(None)


def put(layer, name, frame, partition=None):
    path=BUILD/layer/name if partition else BUILD/layer
    path.mkdir(parents=True,exist_ok=True)
    path=path/((partition or name)+".parquet")
    data=arrow(frame,layer)
    pq.write_table(data,path,compression="zstd")
    check(pq.read_table(path).equals(data),f"Write check {path}")
    return len(frame)


def get(layer,name,partition=None,folder=BUILD):
    path=folder/layer/name/(partition+".parquet") if partition else folder/layer/(name+".parquet")
    return pq.read_table(path).to_pandas(date_as_object=False)


def prepare_history():
    sales,prices,receipts,weeks,report=release()
    check(set(sales.season)==set(CFG["cohorts"]),"Source cohorts")
    check(sales.groupby("style_id").season.nunique().eq(1).all(),"Check multi-cohort style identity")
    unique(sales,PAIR)
    matched=receipts[receipts.alignment!="unmatched_pair"].drop(columns="launch")
    missing=receipts[receipts.alignment=="unmatched_pair"].drop(columns="launch")
    put("historical","receipt_events",matched)
    put("historical","unmatched_receipts",missing)
    restored=pd.concat([matched,missing]).sort_values("source_row")
    unique(restored,["source_row"])
    raw=pd.read_csv(RAW/CFG["source"]["files"]["receipts"]).rename(
        columns={"external_code":"style_id","retail":"store_id"})
    pd.testing.assert_frame_equal(restored[raw.columns].reset_index(drop=True),raw)
    check(len(matched)+len(missing)==len(receipts),"Receipt rows lost")
    products=sales[["style_id","category","color","fabric"]].drop_duplicates().rename(
        columns={"category":"category_name"}).reset_index(drop=True)
    unique(products,["style_id"])
    put("historical","dim_product",products)
    n=CFG["history_batch_pairs"]
    total=zeros=negative=blank=aligned=0
    dest=BUILD/"historical/panel.parquet"
    writer=None
    try:
        for first in range(0,len(sales),n):
            indices=sales.index[first:first+n]
            batch=historical(sales,prices,receipts,weeks,indices)
            panel=batch["panel"]
            if writer is None:
                for name in ("dim_store","dim_season","dim_season_week"):
                    put("historical",name,batch[name])
                calendar=batch["dim_season_week"].set_index("week_id")
                writer=pq.ParquetWriter(dest,arrow(panel,"historical").schema,compression="zstd")
            check(panel.week_id.map(calendar.season_id).eq(panel.season_id).all() and
                  panel.week_id.map(calendar.week_start_date).eq(panel.week_start_date).all(),"Week keys")
            visits=matched[matched.alignment=="in_window"].groupby(PAIR+["week_start_date"]).qty.sum()
            expected=visits.reindex(pd.MultiIndex.from_frame(panel[PAIR+["week_start_date"]]))
            pd.testing.assert_series_equal(panel.units_received.reset_index(drop=True),
                expected.astype("Int64").reset_index(drop=True),check_names=False)
            writer.write_table(arrow(panel,"historical"))
            total+=len(panel)
            zeros+=int(panel.reported_units.eq(0).sum())
            negative+=int(panel.reported_units.lt(0).sum())
            blank+=int(panel.discount_fraction.isna().sum())
            aligned+=int(panel.units_received.notna().sum())
    finally:
        if writer is not None:
            writer.close()
    saved=pq.ParquetFile(dest)
    start=0
    for i in range(saved.num_row_groups):
        block=saved.read_row_group(i).to_pandas(date_as_object=False)
        end=start+len(block)//len(weeks)
        validate_history(block,sales.iloc[start:end],prices.iloc[start:end],weeks)
        start=end
    check(start==len(sales) and total==len(sales)*len(weeks) and
          (zeros,negative,blank)==(report["zeros"],report["negatives"],len(report["missing_discounts"])),
          "History count reconciliation")
    return dict(**report["counts"],historical_seasons=len(COHORTS),season_weeks=len(calendar),
                zeros=zeros,negatives=negative,missing_discounts=blank,aligned_receipt_weeks=aligned,
                matched_events=len(matched),unmatched_events=len(missing),receipt_timing=report["receipt_alignment"],
                exact_source_round_trip=True)
