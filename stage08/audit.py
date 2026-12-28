"""Validate exact published shapes and types, and generate one dictionary per dataset."""
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from stage05.common import check, unique, KEY, PAIR, digest
from .core import ROOT, CFG, S, PILOT, COHORTS, N, AGE, ONLINE, SPEC, BUILD, REPORT, REC, get, read
from .season import PARTS, WEEKLY, layer
from .metadata import GRAINS, field


def schema_check(side,name,schema):
    if side=="historical":
        original = "receipt_events" if name=="unmatched_receipts" else name
        expected=pq.read_schema(ROOT/"data/processed/historical/pilot"/(original+".parquet"))
        columns=set(expected.names)
    elif name=="season_mapping":
        columns={"source_season_id","season_id"}
    elif name=="product_demand_factors":
        columns=set(pd.read_csv(ROOT/"reports/stage_07/product_demand_factors.csv",nrows=0))
    else:
        columns=set(pq.read_schema(ROOT/PILOT[name]).names)
        if name=="assortment":
            columns.update(["season_id","pair_rank"])
    check(set(schema.names)==columns, (name,set(schema.names)^columns))
    dates={"week_start_date","week_end_date","start_date","end_date","observed_date","latest_end","latest_week_end"}
    strings={"season_id","source_season_id","season_name","category_name","product_group_name",
             "color","fabric","country_code","region","city_name","channel_type","promo_name",
             "promo_type","price_type","competitor_name","competitor_style_ref","market_code",
             "currency_code","tier","alignment","release_date"}
    boolean={"zero_reported_units_flag","below_cost","clipped","eligible","global_fallback"}
    real={"reference_index","offer_index","ratio","discount","cost_ratio","observed","expected",
          "raw_ratio","weight","multiplier","observed_mean","age_factor","base_rate","expected_demand","uniform"}
    amounts={"regular_price","offered_price","unit_cost","net_revenue","total_cogs","gross_profit",
             "competitor_price","reference_inr","style_median_inr"}
    for col in schema:
        c,t=col.name,col.type
        if c in dates:
            ok=pa.types.is_date32(t)
        elif c in strings:
            ok=pa.types.is_string(t) or pa.types.is_large_string(t)
        elif c in boolean:
            ok=pa.types.is_boolean(t)
        elif c in real or (side=="historical" and c=="discount_fraction"):
            ok=pa.types.is_floating(t)
        elif c in amounts or c.endswith("_fraction"):
            ok=pa.types.is_decimal(t) and t.scale==({"style_median_inr":3}.get(c,5 if c.endswith("_fraction") else 2))
        else:
            ok=pa.types.is_integer(t)
        check(ok,f"{side}/{name} invalid type for {c}: {t}")


def inventory():
    summary=[]
    provenance=[]
    samples=BUILD/"samples"
    refs=get("synthetic","dim_season_week")
    unique(refs,["week_id"])
    master=get("synthetic","dim_promotion")
    unique(master,["promo_id"])
    dim=get("synthetic","dim_product")
    roster=get("synthetic","dim_store")
    mix=get("supporting","assortment")
    unique(mix,PAIR)
    unique(mix,["pair_rank"])
    check(mix.style_id.isin(dim.style_id).all() and mix.store_id.isin(roster.store_id).all(),"Pair parents")
    mapped=get("supporting","season_mapping")
    check(set(mapped.season_id)==set(refs.season_id)==set(get("synthetic","dim_season").season_id)
          and set(mapped.source_season_id)==set(get("historical","dim_season").season_id),"Season parents")
    source=pd.read_csv(ROOT/CFG["source"]["root"]/CFG["source"]["files"]["sales"],
                       usecols=["external_code","retail","season"]).rename(
                           columns={"external_code":"style_id","retail":"store_id"})
    physical=mix[mix.store_id!=ONLINE]
    actual=physical[PAIR+["season_id"]].merge(source,on=PAIR,validate="1:1")
    check(len(source)==len(actual)==len(physical) and actual.season.map(CFG["cohorts"]).eq(actual.season_id).all(),
          "Physical cohort assignment")
    online=mix[mix.store_id==ONLINE]
    distinct=actual[["style_id","season_id"]].drop_duplicates()
    check(len(online.merge(distinct,on=["style_id","season_id"],validate="1:1"))==len(online)==len(distinct),
          "Online assignment")
    check(roster.loc[roster.store_id==ONLINE,["store_code","city_name"]].isna().all().all(),"Online identity")
    check(mix.launch_week.between(S["calendar"]["launch_week_min"],S["calendar"]["launch_week_max"]).all(),
          "Launch range")
    null_allowed={"units_received","start_date","end_date","discount_fraction","offer_index","store_code",
                  "city_name","days_out_of_stock","observed","expected","raw_ratio","latest_end"}
    for side in ["historical","synthetic","supporting"]:
        (samples/side).mkdir(exist_ok=True,parents=True)
        for entry in sorted((BUILD/side).iterdir()):
            name=entry.stem
            parts=sorted(entry.glob("*.parquet")) if entry.is_dir() else [entry]
            if name in PARTS:
                check({p.stem for p in parts}==set(refs.season_id),"Partition set")
            schema=pq.read_schema(parts[0])
            schema_check(side,name,schema)
            missing={k:0 for k in schema.names}
            count=0
            examples=[]
            for file in parts:
                data=pq.read_table(file)
                check(data.schema.equals(schema) and data.num_rows>0,str(file))
                count+=data.num_rows
                for c in schema.names:
                    missing[c]+=data[c].null_count
                indices=np.linspace(0,data.num_rows-1,min(data.num_rows,CFG["samples_per_table"]),dtype=int)
                examples.append(data.take(pa.array(indices)).to_pandas())
                if name in PARTS:
                    season=file.stem
                    eligible=mix[mix.season_id==season]
                    valid_weeks=refs.loc[refs.season_id==season,"week_id"]
                    if "week_id" in data.column_names:
                        check(np.isin(data["week_id"].to_numpy(),valid_weeks).all(),"Cross-season row")
                    if name in WEEKLY:
                        check(len(data)==int((N+1-eligible.launch_week).sum()),"Weekly partition")
                    if name in ["fact_competitor_price","competitor_inputs"]:
                        size=int((N+1-eligible.groupby("style_id").launch_week.min()).sum())*len(REC["competitors"])
                        check(len(data)==size,"Competitor grain")
                        ids=data["comp_price_id"].to_numpy()
                        check(len(np.unique(ids))==len(ids) and np.isin(
                            (ids-1)//(len(dim)*len(REC["competitors"]))+1,valid_weeks).all(),"Quote ID scope")
                    if name=="fact_promotion_style":
                        check(np.isin(data["promo_id"].to_numpy(),master.promo_id).all(),"Campaign reference")
                del data
            sample=pd.concat(examples,ignore_index=True)
            sample=sample.iloc[np.linspace(0,len(sample)-1,min(len(sample),CFG["samples_per_table"]),dtype=int)]
            sample.to_csv(samples/side/(name+".csv"),index=False,na_rep="NULL")
            for col in schema:
                check(not missing[col.name] or col.name in null_allowed, f"Unexpected null {name}.{col.name}")
                rule=field(side,name,col.name,col.type,missing[col.name])
                check(not missing[col.name] or rule["missing_handling"]!="Required", "Unexplained null")
                provenance.append(rule)
            summary.append(dict(layer=side,entity=name,rows=count,columns=len(schema),
                          files=len(parts),key=GRAINS[name],bytes=sum(p.stat().st_size for p in parts)))
    info=pd.DataFrame(summary)
    lineage=pd.DataFrame(provenance)
    unique(lineage,["layer","entity","attribute"])
    check(set(info.entity)==set(GRAINS) and len(info.query("layer=='synthetic'"))==10,"Missing entities")
    check(len(lineage)==info["columns"].sum() and lineage.notna().all().all(),"Incomplete metadata")
    coverage=lineage.groupby(["layer","origin"]).size().rename("attributes").reset_index()
    coverage.to_csv(REPORT/"attribute_coverage.csv",index=False)
    info.to_csv(REPORT/"entity_row_counts.csv",index=False)
    lineage.to_csv(BUILD/"attribute_provenance.csv",index=False)
    lineage[["layer","entity","attribute","data_type","key_component","method","missing_handling"]].to_csv(
        BUILD/"dataset_dictionary.csv",index=False)
    return dict(tables=len(info),files=int(info.files.sum()),rows={s:dict(zip(t.entity,t.rows))
                for s,t in info.groupby("layer")},field_count=len(lineage),coverage=coverage.to_dict("records"))
