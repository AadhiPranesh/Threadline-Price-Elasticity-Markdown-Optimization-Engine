"""Check an already published pilot without generating a new scenario."""
import argparse
import json
from pathlib import Path

import pandas as pd

from stage05.common import KEY, check, digest, unique
from .checks import ROOT, inputs, integrity, read
from .rivals import FIELDS


def verify(tag=None):
    cfg, original = inputs()
    name = tag or cfg["run_id"]
    data = ROOT/cfg["output"]/name
    reports = ROOT/"reports/stage_07"
    if name != cfg["run_id"]:
        reports = reports/"runs"/name
    integrity(cfg,original)
    expected = read(reports/"candidate_sha256.json")
    check(all(digest(data/k)==v for k,v in expected.items()),"Candidate checksum mismatch")
    manifest = read(data/"configuration.json")
    comparison = pd.read_csv(reports/"candidate_comparison.csv")
    unique(comparison,["seed","candidate"])
    records = comparison.set_index(["seed","candidate"])
    settings = manifest["candidates"]
    files = list(data.glob("*/*/tables.json"))
    check(len(files)==len(records)==len(settings)*len(manifest["settings"]["seeds"]),"Missing case")
    rules = pd.read_csv(reports/"attribute_provenance.csv")
    schemas = {n:set(t.attribute) for n,t in rules.groupby("table")}
    cases = []
    for file in files:
        item = read(file)
        name, seed = item["candidate"],item["seed"]
        check(file.parent.name==name and file.parent.parent.name==str(seed),"Case path")
        check(item["settings"]==settings[name],"Case spec")
        paths = item["tables"]
        check(set(paths)==set(schemas),"Missing table")
        tables = {n:pd.read_parquet(ROOT/path) for n,path in paths.items()}
        for n,t in tables.items():
            check(set(t)==schemas[n],"Field lineage mismatch")
        quotes=tables["fact_competitor_price"]
        check(list(quotes)==FIELDS and "store_id" not in quotes,"Quote grain")
        unique(quotes,["style_id","week_id","competitor_name","market_code"])
        check(tables["dim_store"].store_id.nunique()==111 and
              tables["dim_product"].style_id.nunique()==93,"Parents")
        row=records.loc[(seed,name)]
        sales=tables["fact_weekly_sales"]
        inv=tables["fact_inventory"]
        outcomes=tables["outcomes"]
        for fact in [sales,inv,outcomes,tables["fact_price_history"],tables["shared_inputs"]]:
            unique(fact,KEY)
            check(len(fact)==1774,"Weekly grain")
        check(sales.units_sold.sum()==row.sold and
              inv.loc[inv.week_id==26,"closing_stock_units"].sum()==row.remaining and
              outcomes.unfilled_units.sum()==row.unfilled and
              float(sum(outcomes.gross_profit))==row.gross_profit_inr and
              float(sum(sales.net_revenue))==row.revenue_inr,"Summary differs")
        check(outcomes.below_cost.sum()==72 and row.below_cost_styles==17,"Cost flags")
        cases.append((seed,name))
    check(len(set(cases))==len(records) and read(reports/"validation.json")["status"]=="PASS",
          "Incomplete validation")
    print(json.dumps(dict(published_files=len(expected),case_count=len(cases),
                          resolved_table_links=len(cases)*len(schemas),fields=len(rules),status="PASS")))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id")
    verify(parser.parse_args().run_id)
