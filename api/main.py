"""Threadline price and markdown recommender API.

Serves results of the season simulation (AW18 and SS19, weeks 16-26) and a quick price what-if.
Run from the project root:  python -m uvicorn api.main:app --port 8000   then open /docs
"""
import json
import sys
from enum import Enum
from pathlib import Path

import pandas as pd
from fastapi import FastAPI, Query
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from api.agent import answer

DATA = Path(__file__).resolve().parent / "data"
MODEL = json.loads((DATA / "model.json").read_text(encoding="utf-8"))
RESULTS = pd.read_csv(DATA / "plan_results.csv")
CURRENT = MODEL["current_plan"]
Group = Enum("Group", {g: g for g in MODEL["elasticity"]}, type=str)
NOTE = ("Simulated data. Percentages compare weeks 16-26 with the current rule (30% off week 18, "
        "50% off week 23), averaged over the AW18 and SS19 back-tests.")

app = FastAPI(title="Threadline price and markdown recommender", description=NOTE)


def compare(group: str, recovery_pct: float) -> pd.DataFrame:
    """Every plan for one group against the current rule. recovery_pct = share of cost an unsold unit is still worth."""
    d = RESULTS[RESULTS["product_group"] == group].copy()
    r = recovery_pct / 100
    d["profit"] = r * d["gross_profit"] + (1 - r) * d["profit_recover_0"]
    base = d[d["plan"] == CURRENT].set_index("season")
    for col in ["profit", "units", "leftover_units"]:
        d[col + "_change_pct"] = 100 * (d[col] - d["season"].map(base[col])) / d["season"].map(base[col]).abs()
    cols = ["profit_change_pct", "units_change_pct", "leftover_units_change_pct"]
    out = d.groupby("plan")[cols].mean()
    out["worst_season_extra_stock_pct"] = d.groupby("plan")["leftover_units_change_pct"].max()
    return out


def steps(plan: str, regular_price: float | None) -> list[dict]:
    rows = [dict(s) for s in MODEL["plans"][plan]]
    for row in rows:
        if regular_price:
            row["price"] = round(regular_price * (1 - row["discount"]), 2)
    return rows


def describe(plan: str, row: pd.Series, regular_price: float | None) -> dict:
    return {"plan": plan, "schedule": steps(plan, regular_price), **{k: round(float(v), 1) for k, v in row.items()}}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/groups")
def groups():
    """Price elasticity per product group."""
    return [{"product_group": g, "elasticity": e} for g, e in MODEL["elasticity"].items()]


@app.get("/recommend")
def recommend(group: Group,
              max_extra_stock_pct: float = Query(20, ge=0, le=200, description="Allowed rise in leftover stock, in both seasons"),
              recovery_pct: float = Query(100, ge=0, le=100, description="Value of an unsold unit, % of cost. 100 = plain gross profit"),
              regular_price: float | None = Query(None, gt=0)):
    """Best tested markdown plan: most profit within the stock limit. The current rule always qualifies."""
    table = compare(group.value, recovery_pct)
    allowed = table[table["worst_season_extra_stock_pct"] <= max_extra_stock_pct + 1e-9]
    plan = allowed["profit_change_pct"].idxmax()
    return {"product_group": group.value, "recommended": describe(plan, allowed.loc[plan], regular_price), "note": NOTE}


@app.get("/plans")
def plans(group: Group, recovery_pct: float = Query(100, ge=0, le=100), regular_price: float | None = Query(None, gt=0)):
    """What if a different tested plan were used? All plans, best profit first."""
    table = compare(group.value, recovery_pct).sort_values("profit_change_pct", ascending=False)
    return {"product_group": group.value, "plans": [describe(p, row, regular_price) for p, row in table.iterrows()], "note": NOTE}


@app.get("/what-if/price")
def what_if_price(group: Group, discount_pct: float = Query(..., ge=0, le=50, description="Discount from regular price"),
                  regular_price: float = Query(..., gt=0), unit_cost: float = Query(..., gt=0)):
    """Quick one-week estimate: units and margin at a discount. Ignores stock limits; not the season simulation."""
    price = regular_price * (1 - discount_pct / 100)
    units = (price / regular_price) ** MODEL["elasticity"][group.value]
    base_margin = regular_price - unit_cost
    return {"product_group": group.value, "price": round(price, 2), "units_change_pct": round(100 * (units - 1), 1),
            "margin_change_pct": round(100 * ((price - unit_cost) * units / base_margin - 1), 1) if base_margin > 0 else None,
            "note": "Estimate from price elasticity only. Stock limits are not included."}


@app.get("/ask")
def ask(q: str = Query(..., min_length=2, max_length=300, description="A what-if question in plain words"),
        context: str | None = Query(None, max_length=400, description="The 'understood' value of the last answer, for follow-ups")):
    """What-if agent. Answers only from the results and elasticities above."""
    return answer(q, sys.modules[__name__], context)


class Turn(BaseModel):
    q: str = Field(max_length=300)
    a: str = Field(max_length=1500)


class Message(BaseModel):
    q: str = Field(min_length=2, max_length=300)
    context: str | None = Field(None, max_length=400)
    memory: dict[str, str] = {}
    history: list[Turn] = Field(default=[], max_length=8)


@app.post("/ask")
def chat(message: Message):
    """The website's chat. Same agent as GET /ask, with the user's name, need and earlier messages in the body, not the address."""
    return answer(message.q, sys.modules[__name__], message.context, message.memory,
                  [turn.model_dump() for turn in message.history])


# The website. Mounted last so that the routes above are matched first.
app.mount("/", StaticFiles(directory=DATA.parents[1] / "web", html=True), name="web")
