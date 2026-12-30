"""Run from the project root:  python -B api/test_api.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient  # noqa: E402

from api.main import CURRENT, app  # noqa: E402

c = TestClient(app)
assert c.get("/health").json() == {"status": "ok"}
assert len(c.get("/groups").json()) == 5

# Default settings must reproduce the table in Markdown_Plan_Search.md.
expected = {"Topwear": ("20% wk16-22, 40% wk23-24, 50% wk25-26", 10.8, 18.1),
            "Bottomwear": ("20% wk18-22, 40% wk23-24, 50% wk25-26", 19.6, 17.9),
            "Dresses": ("20% wk20-22, 50% wk23-26", 15.3, 16.4),
            "Outerwear": ("50% wk23-26", 41.3, 17.4), "One-piece wear": ("50% wk23-26", 26.2, 18.8)}
for group, (plan, profit, stock) in expected.items():
    r = c.get("/recommend", params={"group": group}).json()["recommended"]
    assert r["plan"].startswith(plan), (group, r["plan"])
    assert abs(r["profit_change_pct"] - profit) <= 0.1 and abs(r["leftover_units_change_pct"] - stock) <= 0.1, (group, r)
    print(f"{group:15s} {r['plan']:40s} profit {r['profit_change_pct']:+.1f}%  stock {r['leftover_units_change_pct']:+.1f}%")

# A zero stock limit still returns a plan, and the current rule scores zero.
r = c.get("/recommend", params={"group": "Topwear", "max_extra_stock_pct": 0, "regular_price": 1000}).json()["recommended"]
assert r["profit_change_pct"] >= 0 and all("price" in s for s in r["schedule"])
table = {p["plan"]: p for p in c.get("/plans", params={"group": "Topwear"}).json()["plans"]}
assert len(table) == 124 and table[CURRENT]["profit_change_pct"] == 0

w = c.get("/what-if/price", params={"group": "Topwear", "discount_pct": 10, "regular_price": 1000, "unit_cost": 450}).json()
assert w["price"] == 900 and abs(w["units_change_pct"] - 20.9) < 0.2, w
assert c.get("/what-if/price", params={"group": "Topwear", "discount_pct": 80, "regular_price": 1000, "unit_cost": 450}).status_code == 422
assert c.get("/recommend", params={"group": "Shoes"}).status_code == 422
assert "up 20.9%" in c.get("/ask", params={"q": "What if Topwear gets 10% off?"}).json()["answer"]
assert c.get("/ask").status_code == 422
print("what-if 10% off Topwear:", w["units_change_pct"], "units,", w["margin_change_pct"], "margin")
print("ALL CHECKS PASSED")
