"""What-if agent: reads a plain question, picks a tool, and answers from the API's own results.

Fixed rules read the question. If GROQ_API_KEY is set, an AI model reads it instead (see llm.py), with the rules as backup.
Either way every number comes from the API. If it cannot answer, it says so.
"""
import re

from api import llm

GROUP_WORDS = {"Topwear": r"top\s*-?wear|\btops?\b", "Bottomwear": r"bottom\s*-?wear|\bbottoms?\b", "Dresses": r"\bdress(es)?\b",
               "Outerwear": r"outer\s*-?wear|jackets?|coats?", "One-piece wear": r"one[\s-]*piece"}
EXAMPLES = ["What is the best plan for Topwear?", "What if Dresses get 30% off?", "Compare plans for Outerwear",
            "Best plan for Bottomwear with 10% extra stock", "How price sensitive is One-piece wear?"]


def parse(question: str) -> dict:
    q = question.lower()
    found = {"groups": [g for g, pattern in GROUP_WORDS.items() if re.search(pattern, q)]}
    stock = (re.search(r"(\d+)\s*%\s*(?:extra|more)?\s*(?:left\s*over\s*)?stock", q)
             or re.search(r"stock(?:\s+limit)?\s*(?:of|at|is|=)?\s*(\d+)\s*%", q))
    if stock:
        found["stock_limit"] = float(stock.group(1))
        q = q[:stock.start()] + " " + q[stock.end():]
    for key, pattern in (("discount", r"(\d+(?:\.\d+)?)\s*(?:%|percent)"), ("week", r"week\s*(\d+)"),
                         ("price", r"price\s*(?:of|is|=)?\s*(?:₹|rs\.?\s*)?(\d+(?:\.\d+)?)(?![\d.]*\s*%)"),
                         ("cost", r"cost\s*(?:of|is|=)?\s*(?:₹|rs\.?\s*)?(\d+(?:\.\d+)?)")):
        m = re.search(pattern, q)
        if m:
            found[key] = float(m.group(1))
    if re.search(r"increase|raise|hike|mark\s*up", q):
        found["intent"] = "increase"
    elif re.search(r"compare|all plans|other plans", q):
        found["intent"] = "compare"
    elif re.search(r"sensitiv|elasticity", q):
        found["intent"] = "elasticity"
    elif "discount" in found:
        found["intent"] = "discount"
    elif re.search(r"best|recommend|which plan|markdown|plan", q):
        found["intent"] = "recommend"
    else:
        found["intent"] = "help"
    return found


def _schedule(plan: dict) -> str:
    return ", then ".join(f"{s['discount']:.0%} off in weeks {s['first_week']}-{s['last_week']}" for s in plan["schedule"]) or "no markdown"


def _numbers(p: dict) -> str:
    return (f"profit {p['profit_change_pct']:+.1f}%, units sold {p['units_change_pct']:+.1f}%, "
            f"leftover stock {p['leftover_units_change_pct']:+.1f}%")


def answer(question: str, api) -> dict:
    """`api` is the module holding the tool functions (api.main)."""
    f = parse(question)
    ai = llm.understand(question, list(api.MODEL["elasticity"]))
    if ai and f["intent"] != "increase":  # a price increase is refused even if the model misses it
        f = ai
    else:
        ai = None
    groups, intent = f["groups"], f["intent"]
    lines = []
    if intent == "help":
        lines.append("I can answer questions like: " + " | ".join(EXAMPLES))
    elif intent == "increase":
        lines.append("I cannot estimate a price increase. The data has no prices above the regular price.")
    elif not groups and intent != "recommend":
        lines.append("Which product group? " + ", ".join(api.MODEL["elasticity"]) + ".")
    for g in (groups or (list(api.MODEL["elasticity"]) if intent == "recommend" else [])):
        if intent in ("help", "increase"):
            break
        group = api.Group(g)
        if intent == "recommend":
            limit = f.get("stock_limit", 20.0)
            p = api.recommend(group, limit, 100.0, None)["recommended"]
            lines.append(f"{g}: best tested plan within {limit:.0f}% extra stock is '{p['plan'].split(':')[0]}' "
                         f"({_schedule(p)}). Against the current rule: {_numbers(p)}.")
        elif intent == "compare":
            top = api.plans(group, 100.0, None)["plans"][:5]
            lines.append(f"{g}, five most profitable tested plans: "
                         + " | ".join(f"{p['plan'].split(':')[0]}: {_numbers(p)}" for p in top))
        elif intent == "elasticity":
            e = api.MODEL["elasticity"][g]
            lines.append(f"{g}: elasticity {e:.2f}. A 1% lower price goes with about {abs(e):.1f}% more units sold.")
        else:
            d = f["discount"]
            if not 0 <= d <= 50:
                lines.append("I can only estimate discounts from 0% to 50%, the range seen in the data.")
                break
            price, cost = f.get("price", 1000.0), f.get("cost", 450.0)
            if price <= 0 or cost <= 0:
                lines.append("Price and cost must be above zero.")
                break
            w = api.what_if_price(group, d, price, cost)
            margin = "" if w["margin_change_pct"] is None else f" and margin {w['margin_change_pct']:+.1f}%"
            lines.append(f"{g} at {d:.0f}% off (₹{price:,.0f} to ₹{w['price']:,.0f}, cost ₹{cost:,.0f}): units about "
                         f"{w['units_change_pct']:+.1f}%{margin} for one week. Stock limits are not included.")
            if "week" in f:
                week = int(f["week"])
                match = [p for p in api.plans(group, 100.0, None)["plans"]
                         if any(s["first_week"] == week and abs(s["discount"] - d / 100) < 1e-9 for s in p["schedule"])]
                if match:
                    top = match[0]  # plans come most profitable first
                    lines.append(f"{len(match)} tested season plans start {d:.0f}% off in week {week}. The most profitable for {g} is "
                                 f"'{top['plan'].split(':')[0]}': {_numbers(top)}.")
                else:
                    lines.append(f"No tested season plan starts {d:.0f}% off in week {week}, so I have no season result for it.")
    if intent in ("recommend", "compare"):
        lines.append("These are simulated results for weeks 16-26.")
    return {"answer": "\n\n".join(lines), "understood": f, "read_by": "ai" if ai else "rules"}
