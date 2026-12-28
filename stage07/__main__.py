"""Run a fresh, versioned Stage 7 pilot. Existing candidates are never replaced."""
import argparse
import re
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

from stage05.common import check, digest
from .checks import (ROOT, GROUP, AGE, inputs, save, integrity, load, matched, measured,
                     verify_baseline, stats)
from .effects import pilot_factors
from .experiments import scenarios, paired_uniforms, metrics, run_case, CHANGING
from .audit import validate_case, provenance
from .rivals import competitors, check_rivals
from .report import summarize


def parquet(frame,path):
    path.parent.mkdir(parents=True,exist_ok=True)
    frame.to_parquet(path,index=False)
    reread = pd.read_parquet(path)
    pd.testing.assert_frame_equal(frame.reset_index(drop=True),reread,check_exact=True)


def segment_stats(rows, identity, cfg, cutoff):
    result = []
    scopes = {"exact":rows,"regular":rows[rows.discount_fraction.eq(0)],
              "post_cutoff":rows[rows.week_end.ge(cutoff)]}
    for level,cols in [("depth",["discount_fraction"]),("group",[GROUP]),("age",[AGE]),
                       ("cell",[GROUP,AGE,"discount_fraction"])]:
        for key,subset in rows.groupby(cols):
            scopes[level+"|"+"|".join(map(str,key))] = subset
    for scope,subset in scopes.items():
        if len(subset):
            result.append(dict(**identity,scope=scope,**stats(subset.units),
                               sparse=len(subset)<cfg["cell_minimum"]))
    return result


def experiments(cfg, diagnostics):
    tests = scenarios(cfg)
    combined = cfg["combined"]
    tests["product_scaled"] = dict(product=True,cover=combined["cover"],adjust_supply=True)
    tests["combined_poisson"] = combined
    residual = diagnostics.query("effects=='product' and period=='later'").iloc[0]
    check(residual.pearson>cfg["dispersion"]["minimum_pearson"] and residual.alpha>0,
          "NB2 trial requires supported residual dispersion")
    tests["nb_fixed"] = dict(product=True,alpha=float(residual.alpha))
    tests["nb_scaled"] = dict(**tests["product_scaled"],alpha=float(residual.alpha))
    tests["recommended"] = dict(**combined,alpha=float(residual.alpha))
    return tests


def run(cfg, original, data, report):
    sim = original["simulation"]
    checks = integrity(cfg,original)
    history,base,release = load(cfg,original)
    verified = verify_baseline(cfg,original,history,base,release,checks)
    save(report/"baseline_verification.json",verified)
    print("7.1 PASS. Saved reference and source hashes verified",flush=True)
    product,store,diag = pilot_factors(release,base,cfg,original)
    perturbed = pilot_factors(release,base,cfg,original,True)
    for before,after in zip([product,store,diag],perturbed):
        pd.testing.assert_frame_equal(before,after,check_exact=True)
    product.to_csv(report/"product_demand_factors.csv")
    store.to_csv(report/"store_demand_factors.csv")
    diag.to_csv(report/"dispersion_check.csv",index=False)
    cutoff = pd.Timestamp(sim["demand"]["calibration_cutoff_exclusive"])
    check(all(t.latest_end.dropna().lt(cutoff).all() for t in [product,store]),"Cutoff")
    print("7.2–7.3 PASS. Product/store evidence and exclusion of future rows verified",flush=True)
    match = matched(history,base,original)
    observed,_ = measured(match,None,cfg)
    distribution = segment_stats(observed,dict(candidate="historical",seed=None),cfg,cutoff)
    totals, curves, results, rivals = [],[],[],{}
    tests = experiments(cfg,diag)
    data.mkdir()
    save(data/"configuration.json",dict(settings=cfg,candidates=tests))
    for seed in cfg["seeds"]:
        root = data/str(seed)
        root.mkdir()
        uniforms = paired_uniforms(seed,base,sim)
        repeated = paired_uniforms(seed,base,sim)
        np.testing.assert_array_equal(uniforms,repeated)
        fact,detail = competitors(base,cfg,sim,seed)
        for name,table,again in zip(["fact_competitor_price","competitor_inputs"],[fact,detail],
                                    competitors(base,cfg,sim,seed)):
            pd.testing.assert_frame_equal(table,again,check_exact=True)
            parquet(table,root/(name+".parquet"))
        rivals[seed] = check_rivals(fact,detail,base,cfg,sim)
        if seed==cfg["seeds"][0]:
            field_count = provenance(dict(base,fact_competitor_price=fact,competitor_inputs=detail),
                                      report,ROOT/"reports/stage_05/pilot/attribute_provenance.csv")
        for name,spec in tests.items():
            identity = dict(candidate=name,seed=seed)
            folder = root/name
            folder.mkdir()
            saved_case = name=="control" and seed==sim["seed"]
            if saved_case:
                tables = base
            else:
                tables = run_case(base,product,store,spec,sim,uniforms)
                again = run_case(base,product,store,spec,sim,repeated)
                for n in CHANGING:
                    pd.testing.assert_frame_equal(tables[n],again[n],check_exact=True)
                    parquet(tables[n],folder/(n+".parquet"))
            flags = validate_case(tables,base,spec,uniforms,sim,product,store)
            flags["repeatability"] = "saved reference checked against original seed and formulas" if saved_case else "exact replay"
            flags["shared_controls"] = all(tables[k] is base[k] for k in base if k not in CHANGING)
            check(flags["shared_controls"],"Shared dimensions changed")
            if name=="control":
                control_counts = tables["outcomes"].demand_units
            if name.startswith("stock_"):
                check(control_counts.equals(tables["outcomes"].demand_units),"Stock-only change altered demand")
            paths = {k:(cfg["baseline"]+"/"+k+".parquet") for k in base}
            case_root = Path(cfg["output"])/cfg["run_id"]/str(seed)
            if not saved_case:
                paths.update({k:(case_root/name/(k+".parquet")).as_posix() for k in CHANGING})
            for k in ["fact_competitor_price","competitor_inputs"]:
                paths[k]=(case_root/(k+".parquet")).as_posix()
            save(folder/"tables.json",dict(**identity,relative_to="project root",tables=paths,settings=spec))
            results.append(dict(**identity,**flags))
            rows,record = metrics(tables,match,cfg,spec)
            totals.append(dict(**identity,**record))
            distribution.extend(segment_stats(rows,identity,cfg,cutoff))
            timeline = tables["shared_inputs"][[AGE,"week_id","age_factor"]].copy()
            timeline["expected"]=tables["outcomes"].expected_demand
            timeline["demand"]=tables["outcomes"].demand_units
            timeline["sales"]=tables["fact_weekly_sales"].units_sold
            timeline["floor_hit"]=timeline[AGE].gt(11)&timeline.age_factor.eq(spec.get("floor",.2))
            curves.append(timeline.groupby(AGE).agg(n=("sales","size"),expected_mean=("expected","mean"),
                age_factor=("age_factor","mean"),demand_mean=("demand","mean"),sales_mean=("sales","mean"),
                floor_hits=("floor_hit","sum")).reset_index().assign(**identity))
        print("Candidate checks and replay passed for seed",seed,flush=True)

    comparison = pd.DataFrame(totals)
    for col in ["revenue_inr","cogs_inr","gross_profit_inr"]:
        comparison[col] = comparison[col].astype(float)
    check(len(comparison)==len(tests)*len(cfg["seeds"]),"Case count")
    comparison.to_csv(report/"candidate_comparison.csv",index=False)
    pd.DataFrame(distribution).to_csv(report/"distribution_comparison.csv",index=False)
    pd.concat(curves).to_csv(report/"lifecycle_by_age.csv",index=False)
    for file,prefix in [("lifecycle","tail_"),("inventory","stock_")]:
        subset = comparison[comparison.candidate.eq("control")|comparison.candidate.str.startswith(prefix)].copy()
        subset["opening_cover"] = subset.candidate.map(lambda n:tests[n].get("cover",[8,2])[0])
        subset["receipt_cover"] = subset.candidate.map(lambda n:tests[n].get("cover",[8,2])[1])
        subset.to_csv(report/(file+"_sensitivity.csv"),index=False)
    save(report/"competitor_price_validation.json",rivals)
    check(integrity(cfg,original)==checks,"Post-run checksums")
    validation = dict(status="PASS",before=checks,after=checks,checks_per_candidate=results,
        shared_checks=dict(schema="V7 and retained store_code",source_history_roundtrip=True,
          reference_dimensions_and_assortment=True,price_key_and_positive_amounts=True,
          date_launch_and_campaign_eligibility=True,regular_price_and_style_cost_consistency=True,
          competitor_reproduction_and_integrity=True,provenance_fields=field_count,
          original_attributes_unchanged=True,cutoff_perturbation=True,
          cutoff_exclusive=str(cutoff.date()),historical_outcomes_separate=True,
          parquet_roundtrip=True,stage_05_preserved=True))
    save(report/"validation.json",validation)
    summarize(comparison,cfg,verified,tests,data,report,distribution)
    print("7.4–7.8 PASS.",len(results),"cases including controls",flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id",help="New name for an independent run. Existing IDs are protected.")
    args=parser.parse_args()
    cfg,original=inputs()
    primary = cfg["run_id"]
    tag = args.run_id or primary
    check(re.fullmatch(r"[A-Za-z0-9_-]+",tag), "Invalid run ID")
    cfg["run_id"] = tag
    destination = ROOT / cfg["output"] / tag
    check(destination.resolve().parent==(ROOT/"data/processed/simulation/stage_07_candidates").resolve(),
          "Pilot output must stay in the designated candidate folder")
    reports = ROOT/"reports/stage_07"
    target = reports if tag==primary else reports/"runs"/tag
    check(not destination.exists() and not (target/"validation.json").exists(),"Use a new run ID")
    with tempfile.TemporaryDirectory(dir=reports) as tmp:
        staging=Path(tmp)
        run(cfg,original,staging/"datasets",staging)
        index={p.relative_to(staging/"datasets").as_posix():digest(p)
               for p in (staging/"datasets").rglob("*") if p.is_file()}
        save(staging/"candidate_sha256.json",index)
        target.mkdir(parents=True,exist_ok=True)
        pending=[p for p in staging.iterdir() if p.name!="datasets"]
        check(not any((target/p.name).exists() and p.name!="baseline_verification.json" for p in pending),
              "Existing reports. Use a new run ID")
        (staging/"datasets").rename(destination)
        for item in sorted(pending,key=lambda p:p.name=="validation.json"):
            item.replace(target/item.name)
        check(all(digest(destination/n)==v for n,v in index.items()),"Published hashes")
    print(destination,target)


if __name__=="__main__":
    main()
