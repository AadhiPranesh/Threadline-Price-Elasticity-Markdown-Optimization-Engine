"""Read-only baseline checks and matched historical comparisons."""
from pathlib import Path
import json
import shutil
import sys
from importlib.metadata import version

import numpy as np
import pandas as pd
from scipy.stats import poisson

from stage05.common import KEY, PAIR, check, digest, rng, source_hashes, unique
from stage05.history import load_release
from stage05.integration import summary
from stage05.ledger import calibration
from stage05.validation import validate

ROOT = Path(__file__).resolve().parents[1]
AGE = "lifecycle_week_index"
GROUP = "product_group_name"
MATCH = PAIR + [GROUP, AGE]
METRICS = ["mean", "variance", "zero_share", "product_sd", "store_sd"]


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False, default=str) + "\n", encoding="utf-8")


def inputs():
    cfg = read(ROOT / "config/stage_07.json")
    original = read(ROOT / cfg["stage5"])
    original["source"]["root"] = str(ROOT / cfg["source"])
    return cfg, original


def integrity(cfg, original):
    records = read(ROOT / "reports/stage_07/consolidation.json")
    files = records["verified_files"]
    check(all(digest(ROOT / f) == value for f, value in files.items()), "Consolidated input changed")
    manifest = read(ROOT / "reports/stage_05/manifest.json")
    for key, value in manifest["artifacts"].items():
        if "smoke" not in key:
            check(digest(ROOT / key) == value, key)
    check(digest(ROOT / cfg["stage5"]) == manifest["config_sha256"], "Configuration changed")
    check(all(digest(ROOT / k) == v for k,v in manifest["code_sha256"].items()), "Stage 5 code")
    source = source_hashes(original)
    check(source == manifest["source_sha256"], "Source checksums differ")
    return dict(source_files=len(source), consolidated_files=len(files), differences=[])


def load(cfg, original):
    def tables(name):
        return {f.stem:pd.read_parquet(f) for f in (ROOT / cfg[name]).glob("*.parquet")}
    history, base = tables("historical"), tables("baseline")
    release = load_release(original)
    validate(original, "pilot", history, base, release)
    rates = calibration(release[0], release[1], release[3], original["simulation"])
    pd.testing.assert_frame_equal(rates, base["calibration"], check_exact=True)
    return history, base, release


def matched(history, base, original):
    mapping = {x:k for k,group in original["taxonomy"]["groups"].items() for x in group}
    hist = history["panel"].merge(history["dim_product"], on="style_id", validate="m:1")
    hist[GROUP] = hist.category_name.map(mapping)
    hist = hist.set_index(MATCH, verify_integrity=True)
    sim = base["shared_inputs"].merge(base["fact_price_history"][KEY+["discount_fraction"]],
                                      on=KEY, validate="1:1")
    sim = sim.merge(base["dim_product"][["style_id",GROUP]], on="style_id", validate="m:1")
    sim["position"] = np.arange(len(sim))
    sim = sim[sim.store_id != original["simulation"]["stores"]["online_id"]]
    sim = sim.set_index(MATCH, verify_integrity=True)
    both = hist.index.intersection(sim.index)
    left, right = hist.loc[both], sim.loc[both]
    same = left.discount_fraction.eq(right.discount_fraction)
    result = left[same].reset_index()
    result["position"] = right.loc[same, "position"].to_numpy()
    result["week_end"] = result.week_start_date + pd.Timedelta(days=6)
    check(len(result)==509 and result.discount_fraction.eq(0).sum()==438, "Stage 6 match")
    return result


def stats(values):
    v = np.asarray(values, dtype=float)
    return dict(n=len(v), mean=float(v.mean()), median=float(np.median(v)),
                variance=float(v.var()), sd=float(v.std()), zero_share=float((v==0).mean()),
                minimum=float(v.min()), p05=float(np.quantile(v,.05)), p95=float(np.quantile(v,.95)),
                p99=float(np.quantile(v,.99)), maximum=float(v.max()), tail_ge5=float((v>=5).mean()))


def variation(rows, threshold):
    delta = rows.units - rows.groupby([GROUP,AGE]).units.transform("mean")
    result = {}
    for entity, key in zip(["product","store"],PAIR):
        group = delta.groupby(rows[key]).agg(["size","mean"])
        enough = group.loc[group["size"]>=threshold,"mean"]
        result[entity+"_sd"] = float(enough.std(ddof=0))
        result[entity+"_n"] = len(enough)
        result[entity+"_all_sd"] = float(group["mean"].std(ddof=0))
    return result


def measured(match, sales, cfg):
    values = match.reported_units.to_numpy() if sales is None else sales.to_numpy()[match.position]
    rows = match[MATCH+["discount_fraction","week_end"]].assign(units=values)
    regular = rows[rows.discount_fraction.eq(0)]
    centered = regular.units - regular.groupby([GROUP,AGE]).units.transform("mean")
    return rows, dict(**stats(values), **variation(regular,cfg["comparison_minimum"]),
                       within_regular=float(np.mean(centered**2)))


def draws(seed, shared):
    return np.array([max(rng({"seed":seed},"demand",*k).random(), np.nextafter(0.,1.))
                     for k in shared[KEY].itertuples(index=False,name=None)])


def verify_baseline(cfg, original, history, base, release, hashes):
    sim = original["simulation"]
    match = matched(history,base,original)
    hrows, h = measured(match,None,cfg)
    _, b = measured(match,base["fact_weekly_sales"].units_sold,cfg)
    expected = read(ROOT / "reports/stage_06/eda_summary.json")
    check(all(x=="PASS" for x in expected["stages"].values()), "Stage 6")
    for name, m in [("Historical",h),("Synthetic",b)]:
        row = next(v for v in expected["comparison"]["scopes"]
                   if v["scope"]=="exact_depth" and v["source"]==name)
        for k in ["mean","variance","zero_share"]:
            check(np.isclose(m[k],row[k]), k)
    for key, values in {"product_sd":(.654,.366),"store_sd":(.466,.313)}.items():
        check((round(h[key],3),round(b[key],3))==values, key)
    shared = base["shared_inputs"]
    np.testing.assert_array_equal(shared.uniform,draws(sim["seed"],shared))
    prices = base["fact_price_history"].set_index(KEY).loc[pd.MultiIndex.from_frame(shared[KEY])]
    ratio = prices.offered_price.astype(float).to_numpy()/prices.regular_price.astype(float).to_numpy()
    expected_rate = shared.base_rate * shared.age_factor * ratio ** sim["demand"]["elasticity"]
    np.testing.assert_allclose(base["outcomes"].expected_demand, expected_rate,rtol=1e-13)
    np.testing.assert_array_equal(poisson.ppf(shared.uniform, expected_rate),base["outcomes"].demand_units)
    tail = shared[shared[AGE]>11]
    losses = base["outcomes"][base["outcomes"].below_cost].merge(base["fact_weekly_sales"],on=KEY)
    totals = summary(base)
    saved = read(ROOT/"reports/stage_05/pilot/validation.json")
    check(all(saved[k]==v for k,v in totals.items()),"Baseline totals")
    check((len(tail),tail.age_factor.eq(.2).sum(),len(losses),losses.style_id.nunique(),
           losses.units_sold.sum(),float(sum(losses.gross_profit)))==(559,478,72,17,68,-6591.10),"Baseline flags")
    sales, price, _, weeks, _ = release
    ratios = []
    for col in weeks:
        mask = price[col].eq(0) & sales[col].ge(0)
        observed = sales.loc[mask].groupby(GROUP)[col]
        ratios.extend((observed.var(ddof=0)/observed.mean()).tolist())
    check(sum(v>1 for v in ratios)==56 and round(float(np.median(ratios)),3)==1.749,"Dispersion")
    return dict(root=str(ROOT), paths={k:cfg[k] for k in ["source","historical","baseline","output","stage5"]},
                integrity=hashes, python=sys.version.split()[0], free_bytes=shutil.disk_usage(ROOT).free,
                versions={k:version(k) for k in ["numpy","pandas","scipy","pyarrow","matplotlib"]},
                baseline=totals,matched_history=h,matched_baseline=b,regular_matches=438,
                tail_rows=len(tail),floor_hits=int(tail.age_factor.eq(.2).sum()),
                overdispersed_cells=sum(v>1 for v in ratios),median_dispersion=float(np.median(ratios)),
                below_cost_styles=17,below_cost_units=68,below_cost_profit=-6591.10,
                seed_42="Saved draws, count quantiles, calibrated rates, stock and financial amounts verified",
                stage_06="Matched distributions and adjusted entity spreads reproduced")
