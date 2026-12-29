"""Copy the few results the API serves into api/data. Run after the plan search:  python -B api/build_data.py"""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports" / "elasticity_modeling"
OUT = Path(__file__).resolve().parent / "data"
sys.path.insert(0, str(ROOT / "stage14"))
from compare_markdown_plans import CURRENT  # noqa: E402
from search_markdown_plans import make_plans  # noqa: E402

OUT.mkdir(exist_ok=True)
e = pd.read_csv(REPORTS / "level_validation_elasticity.csv")
e = e[(e["level"] == "product x store") & (e["training"] == "SS17 kept and flagged") & (e["method"] == "calendar controls")]
assert len(e) == 5
PLANS = make_plans()
results = pd.read_csv(REPORTS / "markdown_search_all.csv")
results = results[["season", "plan", "product_group", "gross_profit", "leftover_units", "units", "profit_recover_0"]]
assert set(results["plan"]) == set(PLANS)
results.to_csv(OUT / "plan_results.csv", index=False)
(OUT / "model.json").write_text(json.dumps({
    "elasticity": dict(zip(e["product_group"], e["elasticity"].round(3))),
    "current_plan": CURRENT,
    "plans": {name: [{"first_week": a, "last_week": b, "discount": d} for a, b, d in steps] for name, steps in PLANS.items()},
}, indent=2), encoding="utf-8")
print("wrote", *sorted(p.name for p in OUT.iterdir()))
