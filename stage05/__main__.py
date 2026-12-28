"""Run the smoke case first and publish a validated pilot only on success."""
import argparse
import json
import os
import platform
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from .common import CONFIG, ROOT, check, digest, profile, read_config, source_hashes
from .dimensions import dimensions
from .history import historical, load_release, select_pairs
from .integration import integrate, summary
from .ledger import calibration, shared_inputs, simulate
from .pricing import price_inputs, price_review, price_schedule
from .provenance import provenance
from .validation import validate


def build(config, release, size):
    sales, prices, receipts, weeks, _ = release
    sim = config["simulation"]
    indices = select_pairs(sales, sim, size)
    history = historical(sales, prices, receipts, weeks, indices)
    tables, active = dimensions(config, history, size)
    price_inputs(tables, prices, sim)
    price_schedule(tables, active, sim)
    rates = calibration(sales, prices, weeks, sim)
    tables["calibration"] = rates
    tables["shared_inputs"] = shared_inputs(tables, active, rates, sim)
    plan = simulate(tables["shared_inputs"], tables["fact_price_history"], sim)
    integrate(tables, plan)
    validate(config, size, history, tables, release)
    return {"historical": history, "simulation": tables}


def paths(config, size):
    result = {k: Path(path) / size for k, path in config["outputs"].items()}
    result["simulation"] /= "baseline"
    return result


def save_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def replay(config, size, release, folder, write=False):
    expected = build(config, release, size)
    locations = paths(config, size)
    loaded = {}
    for layer, frames in expected.items():
        target = folder / locations[layer]
        if write:
            target.mkdir(parents=True, exist_ok=True)
        loaded[layer] = {}
        for name, frame in frames.items():
            path = target / f"{name}.parquet"
            if write:
                frame.to_parquet(path, engine="pyarrow", index=False)
            actual = pd.read_parquet(path, engine="pyarrow")
            pd.testing.assert_frame_equal(actual, frame.reset_index(drop=True), check_exact=True)
            loaded[layer][name] = actual
    validate(config, size, loaded["historical"], loaded["simulation"], release)
    return loaded


def scope_report(config, size, layers):
    history, tables = layers["historical"], layers["simulation"]
    stats = summary(tables)
    profile_fields = {
        "historical_signed_units": history["panel"].reported_units,
        "regular_price": tables["assortment"].regular_price,
        "offered_price": tables["fact_price_history"].offered_price,
        "unit_cost": tables["dim_product"].unit_cost,
        "demand": tables["outcomes"].demand_units,
        "units_sold": tables["fact_weekly_sales"].units_sold,
        "closing_stock": tables["fact_inventory"].closing_stock_units}
    quantiles = config["simulation"]["price"]["profile_quantiles"]
    stats["profiles"] = {k: profile(values, quantiles) for k, values in profile_fields.items()}
    stats["rows"] = {k: {n: len(frame) for n, frame in frames.items()} for k, frames in layers.items()}
    stats["group_counts"] = tables["assortment"].merge(tables["dim_product"], on="style_id").groupby(
        "product_group_name").size().to_dict()
    stats["late_launches"] = int(tables["assortment"].launch_week.ge(
        config["simulation"]["policies"]["baseline"]["markdown_steps"][0]["from_week"]).sum())
    stats["warnings"] = []
    if stats["below_cost_weeks"]:
        stats["warnings"].append("Below-cost offers retained. No price floor applied.")
    if stats["profiles"]["demand"]["variance"] > stats["profiles"]["demand"]["mean"]:
        stats["warnings"].append("Pooled demand variance exceeds its mean. Rates vary across rows.")
    if stats["unfilled"]:
        stats["warnings"].append("Stock constrained sales. Weekly balances do not establish stockout days.")
    stats["checks"] = ["source round-trip", "receipt alignment", "calendar and launch eligibility",
                       "keys and foreign keys", "cost and pricing", "campaign exposure", "calibration cutoff",
                       "demand draws", "weekly and season stock ledger", "finance", "field provenance",
                       "Parquet round-trip", "independent same-seed replay"]
    return stats


def code_hashes():
    files = sorted((ROOT / "stage05").glob("*.py"))
    return {str(path.relative_to(ROOT).as_posix()): digest(path) for path in files}


def compare_sources(before, after):
    differences = sorted(name for name in before.keys() | after.keys()
                         if before.get(name) != after.get(name))
    check(not differences, f"Source files changed: {differences}")


def run(config, smoke_only, verify):
    reports = Path(config["outputs"]["reports"])
    manifest_path = reports / ("smoke_manifest.json" if smoke_only else "manifest.json")
    sizes = ["smoke"] if smoke_only else ["smoke", "pilot"]
    config_hash, code = digest(CONFIG), code_hashes()
    before = source_hashes(config)
    if verify:
        manifest = json.loads((ROOT / manifest_path).read_text(encoding="utf-8"))
        check(manifest["config_sha256"] == config_hash and manifest["code_sha256"] == code,
              "Code or configuration differs from published run")
        for path, checksum in manifest["artifacts"].items():
            check(digest(ROOT / path) == checksum, f"Changed artifact: {path}")
        compare_sources(manifest["source_sha256"], before)
    release = load_release(config)
    review = price_review(release[0], release[1], config["simulation"])
    print("Release verified", release[-1]["counts"], flush=True)
    if verify:
        for size in sizes:
            replay(config, size, release, ROOT)
        compare_sources(before, source_hashes(config))
        print("PASS saved artifacts, source checksums and independent replay", sizes)
        return
    # Write to an isolated directory first. The checksum manifest is the final completion marker.
    (ROOT / reports).mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=ROOT / reports) as temporary:
        folder = Path(temporary)
        for size in sizes:
            layers = replay(config, size, release, folder, write=True)
            replay(config, size, release, folder)
            report = folder / paths(config, size)["reports"]
            report.mkdir(parents=True)
            rules = provenance(layers["historical"], layers["simulation"])
            pd.DataFrame(rules).to_csv(report / "attribute_provenance.csv", index=False)
            stats = scope_report(config, size, layers)
            save_json(report / "validation.json", stats)
            print("PASS", size, summary(layers["simulation"]), flush=True)
        save_json(folder / reports / "source_audit.json", release[-1])
        save_json(folder / reports / "price_review.json", review)
        after = source_hashes(config)
        compare_sources(before, after)
        check(config_hash == digest(CONFIG) and code == code_hashes(), "Code or config changed during run")
        files = sorted(f for f in folder.rglob("*") if f.is_file())
        artifacts = {f.relative_to(folder).as_posix(): digest(f) for f in files}
        save_json(folder / manifest_path, dict(
            schema=config["schema"], seed=config["simulation"]["seed"], policy="baseline",
            scopes=sizes, config_sha256=config_hash, code_sha256=code, python=platform.python_version(),
            packages={p: version(p) for p in ("pandas", "numpy", "scipy", "pyarrow")},
            source_root=config["source"]["root"], source_sha256=before,
            source_matches_after=len(after), differences=[], artifacts=artifacts))
        for file in files + [folder / manifest_path]:
            target = ROOT / file.relative_to(folder)
            target.parent.mkdir(parents=True, exist_ok=True)
            os.replace(file, target)
    print("PASS source SHA-256 before and after", len(before), "files. Manifest", manifest_path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--smoke-only", action="store_true")
    parser.add_argument("--verify", action="store_true", help="Verify existing outputs without writing")
    args = parser.parse_args()
    run(read_config(), args.smoke_only, args.verify)
