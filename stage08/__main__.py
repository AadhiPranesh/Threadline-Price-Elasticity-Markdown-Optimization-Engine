"""Build, validate, atomically publish, or verify an existing Stage 8 release."""
import argparse
import gc
import shutil
import sys
import traceback
from decimal import Decimal

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from stage05.common import digest, check, unique, PAIR, KEY
from stage05.history import validate_history
from stage07.rivals import check_rivals
from .core import (CFG, S, REC, ROOT, FINAL, REPORT, BUILD, COHORTS, N, read, save, staged,
                   confirm_inputs, guard, get, release, prepare_history)
from .dimensions import prepare
from .season import generate, parents, PARTS, layer, validate
from .audit import inventory, schema_check
from .statistics import compare


def saved_checks():
    sales,prices,receipts,weeks,_=release()
    panel=pq.ParquetFile(BUILD/"historical/panel.parquet")
    start=0
    calendar=get("historical","dim_season_week").set_index("week_id")
    for i in range(panel.num_row_groups):
        block=panel.read_row_group(i).to_pandas(date_as_object=False)
        end=start+len(block)//len(weeks)
        validate_history(block,sales.iloc[start:end],prices.iloc[start:end],weeks)
        check(block.week_id.map(calendar.season_id).eq(block.season_id).all() and
              block.week_id.map(calendar.week_start_date).eq(block.week_start_date).all(),"Calendar links")
        start=end
    check(start==len(sales),"All historical rows")
    for unmatched,name in [(True,"unmatched_receipts"),(False,"receipt_events")]:
        saved=get("historical",name).sort_values("source_row").reset_index(drop=True)
        raw=receipts[receipts.alignment.eq("unmatched_pair")==unmatched].drop(columns="launch").reset_index(drop=True)
        raw.week_start_date=raw.week_start_date.astype(saved.week_start_date.dtype)
        pd.testing.assert_frame_equal(saved,raw,check_exact=True)
    del receipts,raw,saved,sales,prices
    parent=parents()
    master=get("synthetic","dim_promotion")
    accounts=read(REPORT/"seasons.json")
    for i,(_,season) in enumerate(COHORTS):
        t={name:get(layer(name),name,season) for name in PARTS}
        t["assortment"]=parent["assortment"].query("season_id==@season")
        t["dim_season_week"]=parent["dim_season_week"].query("season_id==@season")
        styles=t["assortment"].style_id
        t["cost_inputs"]=parent["cost_inputs"].loc[parent["cost_inputs"].style_id.isin(styles)]
        first=t["dim_season_week"].week_start_date.min()
        last=t["dim_season_week"].week_end_date.max()
        t["dim_promotion"]=master[master.start_date.between(first,last)]
        totals=validate(parent,i,t)
        check(all(accounts[season][k]==v for k,v in totals.items()),"Saved cohort totals")
        check_rivals(t["fact_competitor_price"],t["competitor_inputs"],t,REC,S)
        check(accounts[season]["replayed_weekly_rows"]>0,"Missing replay")
        del t
        gc.collect()
        print("Saved partition validated",season,flush=True)


def catalogue(folder):
    return {f.relative_to(folder).as_posix():digest(f) for f in sorted(folder.rglob("*"))
            if f.is_file() and f.name!="manifest.json" and f.relative_to(folder).parts[0]!="synthetic_csv"}


def verify(folder,inputs=True):
    guard()
    manifest=read(folder/"manifest.json")
    check(manifest["files"]==catalogue(folder),"Dataset file integrity")
    check(all(digest(ROOT/k)==v for k,v in manifest["implementation"].items()),"Implementation changed")
    if inputs:
        confirm_inputs()
    validation=read(folder/"validation.json")
    check(validation["status"]=="PASS","Release checks")
    summary=read(folder/"dataset_summary.json")
    counts=summary["inventory"]["rows"]
    seen=0
    for side,names in counts.items():
        for name,n in names.items():
            location=folder/side/name
            paths=sorted(location.glob("*.parquet")) if location.is_dir() else [location.with_suffix(".parquet")]
            rows=0
            for path in paths:
                data=pq.read_table(path)
                schema_check(side,name,data.schema)
                rows+=len(data)
                seen+=1
                del data
            check(rows==n,f"Read-back failure: {side}/{name}")
    check(seen==summary["inventory"]["files"],"File count")
    return dict(verified_files=len(manifest["files"]),parquet_files=seen,checks="PASS")


def finish():
    check(not FINAL.exists(),"Existing release protected")
    saved_checks()
    structure=inventory()
    stats=compare()
    before=read(REPORT/"preflight.json")
    source=confirm_inputs()
    source["stage5_and_7_intact"]=True
    source["source_sha256"]=read(ROOT/"reports/stage_05/manifest.json")["source_sha256"]
    save(REPORT/"source_integrity.json",source)
    seasons=read(REPORT/"seasons.json")
    history=read(REPORT/"history.json")
    dims=read(REPORT/"dimensions.json")
    check(stats["active_weeks"]==dims["weekly_expected"]==sum(x["rows"] for x in seasons.values()),
          "Actual versus expected coverage")
    check(stats["pairs"]==dims["pairs"]==sum(x["pairs"] for x in seasons.values()),"Assortments")
    check(Decimal(str(stats["revenue_inr"]))-Decimal(str(stats["cogs_inr"]))==
          Decimal(str(stats["gross_profit_inr"])),"Global finance")
    check(stats["promo_weeks"]==structure["rows"]["synthetic"]["fact_promotion_style"] and
          stats["supplied"]==stats["sold"]+stats["remaining"] and
          stats["demand"]==stats["sold"]+stats["unfilled"],"Campaign and unit reconciliation")
    checks=[
        "source SHA-256 and protected Stage 5–7 inputs",
        "historical sales, normalized prices, null discounts, signed counts, identifiers and release date round trip",
        "recorded receipt identity, ISO sums, unknown unmatched weeks and separate raw unmatched events",
        "six cohort mapping, consecutive Monday–Sunday weeks and valid launch eligibility",
        "physical pairs once, online distinct styles per cohort and stable seeded geography",
        "V7 attributes and data types, unique keys, all dimension and campaign references",
        "positive prices, valid discounts, half-up amounts, stable costs and promotion eligibility",
        "competitor style-market-week grain, tier bounds, stable references, dates and independent stream",
        "frozen original-age factors and pre-cutoff product support, product-adjusted planned supply",
        "Poisson launch and NB2 quantiles, fixed campaign multiplier and lifecycle floor",
        "nonnegative stock, weekly and season continuity, receipt timing and availability caps",
        "net quantities, revenue, cost, gross profit and below-cost flags",
        "same-seed replay with reversed, smaller whole-style batches in all seasons",
        "Parquet read-back, exact counts, field lineage and CSV samples"]
    warnings=["Synthetic prices, demand, profit, geography and rival quotes are assumptions.",
              "Store and style means have less spread at scale. Store effects are disabled.",
              "More extrapolated rows reach the age floor than in the recommended pilot.",
              "Some original shop references scale to regular prices below the assumed style cost.",
              "Missing receipts and daily availability remain unknown."]
    status=dict(status="PASS",stages={f"8.{i}":"PASS" for i in range(1,9)},
        mandatory={x:"PASS" for x in checks},seed=S["seed"],original_files=source["source_files"],
        protected_files=source["protected_files"],replay_weeks=sum(t["replayed_weekly_rows"] for t in seasons.values()),
        saved_partitions=seasons,statistical_warnings=warnings)
    summary=dict(scope="V7 full-scale seed 42",history=history,dimensions=dims,
                 inventory=structure,simulation=stats,stage_9="CONDITIONAL GO after review")
    for path in [REPORT,BUILD]:
        save(path/"validation.json",status)
    save(REPORT/"generation_summary.json",summary)
    save(BUILD/"dataset_summary.json",summary)
    (BUILD/"README.md").write_text(README,encoding="utf-8")
    impl=[ROOT/"config/stage_08.json",*sorted((ROOT/"stage08").glob("*.py"))]
    save(BUILD/"manifest.json",dict(algorithm="SHA-256",seed=S["seed"],files=catalogue(BUILD),
        implementation={p.relative_to(ROOT).as_posix():digest(p) for p in impl},
        versions=before["versions"],source_manifest="reports/stage_08/source_integrity.json"))
    validated=verify(BUILD,inputs=False)
    files=[f for f in BUILD.rglob("*") if f.is_file()]
    size=sum(f.stat().st_size for f in files)
    storage=dict(files=len(files),bytes=size,MiB=size/2**20,parquet_bytes=sum(
        f.stat().st_size for f in files if f.suffix==".parquet"),free_bytes=shutil.disk_usage(ROOT).free,
        memory_available_at_preflight=before["memory_available"],prepublish=validated)
    save(REPORT/"storage_summary.json",storage)
    check(BUILD.parent==FINAL.parent and not FINAL.exists(),"Unsafe publish")
    BUILD.rename(FINAL)
    print("Published",FINAL,storage,flush=True)


README="""# Threadline Stage 8 | Data guide

Historical contains the 12-week Visuelle release at signed style-shop-week grain. The receipt_events file retains all events for released pairs, including those outside their windows. unmatched_receipts retains events without a released pair. Missing event amounts are unknown. Source dates and price indices remain separate from the simulated calendar and INR amounts.

Synthetic contains the ten V7 tables. Supporting contains the season crosswalk, assortment, prices and costs used to derive values, historical calibration, product multipliers, pre-demand draws and supply, competitor inputs and outcomes. All simulation assumptions apply to this scenario only. The source evidence remains 30 of 73 mapped fields.

Read a table stored in a directory by passing the directory path to pandas.read_parquet. A file such as synthetic/fact_weekly_sales/SS17.parquet holds a complete cohort. Use style_id, store_id and week_id together across weekly facts. Use the historical layer alone for observed evaluation. Season codes and numeric keys have layer-local meaning. The simulated calendar is assumed and the scenario uses retrospective calibration. A week_id has meaning only within its layer. Join the competitor table by style and week after selecting one competitor and market. Aggregate before joining when using several competitors. Gross profit is in supporting/outcomes. Use dataset_summary.json for aggregate margin, defined only for positive revenue.

Samples contains small CSV previews by layer. Read dataset_dictionary.csv for field meanings, attribute_provenance.csv for dependencies and missing values, and validation.json for checks. Manifest paths are relative to this directory except for implementation and source manifest paths, which are relative to the project. The manifest excludes itself.

From the main project folder, verify with python -B -m stage08 --verify. Full generation with python -B -m stage08 is for an unpublished workspace with the approved inputs, scripts and preflight record. The command protects an existing release. No later project stage is invoked.
"""


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--verify",action="store_true")
    mode.add_argument("--finish-staging",action="store_true")
    args=parser.parse_args()
    guard()
    if args.verify:
        print(verify(FINAL))
        return
    check(not FINAL.exists(),"The existing release is protected")
    try:
        if not args.finish_staging:
            check(not BUILD.exists() or not any(BUILD.iterdir()),"An existing staging run needs review")
            confirm_inputs()
            staged("history",prepare_history)
            staged("dimensions",prepare)
            staged("seasons",generate)
        finish()
    except Exception:
        save(REPORT/"diagnostic.json",dict(status="FAILED",error=traceback.format_exc()))
        raise


if __name__=="__main__":
    main()
