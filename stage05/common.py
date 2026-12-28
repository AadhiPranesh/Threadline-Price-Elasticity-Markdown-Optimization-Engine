"""Shared configuration, identity and integrity checks."""
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config/stage_05.json"
PAIR = ["style_id", "store_id"]
KEY = [*PAIR, "week_id"]


def check(condition, message):
    if not condition:
        raise ValueError(message)


def read_config():
    config = json.loads(CONFIG.read_text(encoding="utf-8-sig"))
    sim = config["simulation"]
    calendar = sim["calendar"]
    source = Path(config["source"]["root"])
    check(config["schema"] == "Threadline V7", "Wrong schema")
    for name in config["source"]["files"].values():
        check((source / name).is_file(), f"Missing input: {name}")
    paths = [(ROOT / path).resolve() for path in config["outputs"].values()]
    for path in paths:
        check(path.is_relative_to(ROOT) and path != ROOT, "Output outside checkout")
        check(not path.is_relative_to(source) and not source.is_relative_to(path),
              "Output overlaps original data")
        check(all(not path.is_relative_to(other) for other in paths if other != path),
              "Nested outputs")
    check(len(set(paths)) == 3, "Output paths must be distinct")
    groups = config["taxonomy"]["groups"]
    labels = [label for group in groups.values() for label in group]
    check(len(labels) == len(set(labels)), "Overlapping taxonomy")
    check(set(groups) == set(sim["cost"]["triangular_cost_ratios"]), "Missing cost group")
    for low, mode, high in sim["cost"]["triangular_cost_ratios"].values():
        check(0 < low <= mode <= high < 1 and low < high, "Invalid triangular ratio")
    check(1 <= calendar["launch_week_min"] <= calendar["launch_week_max"] <= calendar["weeks"],
          "Invalid launch range")
    check(calendar["anchor"] == "first_monday_of_january" and
          calendar["season_type"] in ("SS", "AW") and
          calendar["late_launch_markdown"] == "prevailing", "Unsupported calendar")
    check(sim["price"]["rounding_mode"] == "half_up" and sim["price"]["scale_candidate"] > 0,
          "Invalid pricing")
    check(not sim["promotions"]["stacking"], "Stacking is disabled for the pilot")
    steps = sim["policies"]["baseline"]["markdown_steps"]
    starts = [step["from_week"] for step in steps]
    check(starts and starts == sorted(set(starts)) and 1 <= starts[0] <= starts[-1] <= calendar["weeks"],
          "Invalid policy weeks")
    check(all(0 <= step["discount_fraction"] < 1 for step in steps), "Invalid markdown")
    occupied = set()
    for campaign in sim["promotions"]["campaigns"]:
        first, last = campaign["first_week"], campaign["last_week"]
        check(1 <= first <= last < starts[0], "Campaign outside promotion window")
        check(0 < campaign["discount_fraction"] < 1, "Invalid promotional discount")
        check(set(campaign["eligible_groups"]) <= set(groups) and
              set(campaign["eligible_channels"]) <= {"PHYSICAL", "ONLINE"}, "Bad eligibility")
        weeks = set(range(first, last + 1))
        check(occupied.isdisjoint(weeks), "Overlapping campaigns")
        occupied.update(weeks)
    for size in ("smoke", "pilot"):
        sample = sim["samples"][size]
        check(len(groups) <= sample["physical_pairs"] <= 100 and
              0 < sample["online_styles"] <= sample["physical_pairs"], "Pilot scope exceeded")
    inv = sim["inventory"]
    check(inv["returns_units_per_week"] == inv["other_movements_units_per_week"] == 0
          and inv["days_out_of_stock"] is None and inv["receipt_timing"] == "before_weekly_demand",
          "Only the weekly, zero-return pilot is supported")
    check(inv["opening_stock_cover_weeks"] > 0 and all(
        r["lifecycle_index"] >= 0 and r["base_demand_cover_weeks"] >= 0 for r in inv["receipts"]),
        "Invalid cover")
    demand = sim["demand"]
    check(demand["distribution"] == "poisson" and 0 < demand["late_age_weekly_multiplier"] <= 1
          and 0 < demand["lifecycle_factor_floor"] <= 1, "Invalid demand settings")
    return config


def rng(sim, component, *keys):
    """Stream identity excludes policy so baseline and future alternatives can share shocks."""
    label = "|".join(map(str, (sim["seed"], component, *keys)))
    seed = int.from_bytes(sha256(label.encode()).digest()[:16], "big")
    return np.random.default_rng(seed)


def digest(path):
    checksum = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(block)
    return checksum.hexdigest()


def source_hashes(config):
    root = Path(config["source"]["root"])
    return {path.relative_to(root).as_posix(): digest(path)
            for path in sorted(root.rglob("*")) if path.is_file()}


def unique(frame, columns):
    check(not frame[columns].isna().any().any(), f"Null key in {columns}")
    check(not frame.duplicated(columns).any(), f"Duplicate key in {columns}")


def profile(values, quantiles):
    values = pd.Series(values, dtype=float).dropna()
    check(not values.empty and np.isfinite(values).all(), "Empty or invalid profile")
    return {"n": len(values), "mean": float(values.mean()), "variance": float(values.var(ddof=0)),
            "zero_fraction": float(values.eq(0).mean()),
            "quantiles": {str(q): float(values.quantile(q)) for q in quantiles}}
