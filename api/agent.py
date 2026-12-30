"""What-if agent: reads a plain question, picks a tool, and answers from the API's own results.

Fixed rules read the question. If GROQ_API_KEY is set, an AI model reads it instead (see llm.py), with the rules as backup.
Either way every number comes from the API. If it cannot answer, it says so.
"""
import re

from api import llm, topics
from api.topics import change

GROUP_WORDS = {"Topwear": r"top\s*-?wear|\btops?\b", "Bottomwear": r"bottom\s*-?wear|\bbottoms?\b", "Dresses": r"\bdress(es)?\b",
               "Outerwear": r"outer\s*-?wear|jackets?|coats?", "One-piece wear": r"one[\s-]*piece"}
EXAMPLES = ["What is the best plan for Topwear?", "What if Dresses get 30% off?", "Compare plans for Outerwear",
            "Best plan for Bottomwear with 10% extra stock", "How price sensitive is One-piece wear?"]


def parse(question: str) -> dict:
    q = re.sub(r"half\s*(?:the\s*)?price", "50% off", question.lower())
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
    elif "discount" not in found and re.search(r"left\s*over|unsold|when\b.{0,40}(discount|mark\s*-?down|reduce|start|cut)"
                                             r"|(profit|money|gain|earn).{0,40}(current|we get|more)", q):
        found["intent"] = "recommend"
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
    return (f"profit {change(p['profit_change_pct'])}, units sold {change(p['units_change_pct'])}, "
            f"leftover stock {change(p['leftover_units_change_pct'])}")


# A minus sign on a price, cost or discount. "weeks 20-26" is not matched.
NEGATIVE = re.compile(r"(?:price|cost)\s*(?:of|is|=)?\s*(?:₹|rs\.?\s*)?[-−]\s*(?:₹|rs\.?\s*)?\d"
                      r"|(?<![\w])[-−]\d+(?:\.\d+)?\s*(?:%|percent)")


EVERY_GROUP = re.compile(r"\b(all|every|each)\s+(the\s+)?(product\s*)?(groups?|products?|categor\w*)")


def read_context(context: str | None, groups: list[str]) -> dict | None:
    """What the last question was about, as sent back by the page. Checked like any outside input."""
    try:
        previous = llm.clean(context or "", groups)
    except ValueError:
        return None
    return None if previous["intent"] in ("help", "increase") else previous


def follow_up(f: dict, question: str, previous: dict | None) -> dict:
    """Fill what a question leaves out from the question before it."""
    if not previous:
        return f
    said = parse(question)["intent"]  # did the words themselves ask for something?
    new = {k: v for k, v in f.items() if k not in ("intent", "groups")}
    every = bool(EVERY_GROUP.search(question.lower()))
    if said == "help":
        if not (new or f["groups"] or every):
            return f  # "hello" stays a greeting
        intent = "discount" if "discount" in new else "recommend" if "stock_limit" in new else previous["intent"]
    else:
        intent = said if f["intent"] == "help" else f["intent"]
    groups = f["groups"] or ([] if every else previous["groups"])
    return {**previous, **new, "intent": intent, "groups": groups}


def _meaning(p: dict) -> str:
    """What the three results mean together, in plain words."""
    money = "earns more gross profit" if p["profit_change_pct"] > 0.05 else "does not earn more gross profit"
    sold = "sells fewer pieces" if p["units_change_pct"] < -0.05 else "sells more pieces" if p["units_change_pct"] > 0.05 else "sells about the same number of pieces"
    left = "leaves more stock at the end" if p["leftover_units_change_pct"] > 0.05 else "leaves less stock at the end" if p["leftover_units_change_pct"] < -0.05 else "leaves about the same stock"
    text = f"What this means: compared with the current rule, this plan {money}, {sold} and {left}."
    if p["profit_change_pct"] > 0.05 and p["units_change_pct"] < -0.05:
        text += " Fewer pieces is not a loss here: each piece is sold at a better price, so the total profit is higher."
    return text


def _discount_meaning(d: float, price: float, cost: float, w: dict) -> str:
    before, after = price - cost, w["price"] - cost
    text = f"What this means: the price drops from ₹{price:,.0f} to ₹{w['price']:,.0f}, so each piece earns ₹{after:,.0f} instead of ₹{before:,.0f}."
    if w["margin_change_pct"] is None:
        return text
    if d == 0:
        return text + " With no discount nothing changes."
    if w["margin_change_pct"] < 0:
        return text + " More pieces sell, but not enough to make up for this, so the margin for that week is lower."
    return text + " The extra pieces sold make up for this, so the margin for that week is higher."


def tool_answer(question: str, api, context: str | None = None) -> dict:
    """`api` is the module holding the tool functions (api.main)."""
    f = parse(question)
    if NEGATIVE.search(question.lower()):  # checked first: the number patterns would drop the minus sign
        return {"answer": "Price, cost and discount cannot be negative. Please ask again with a value above zero.",
                "understood": {"intent": "help", "groups": []}, "read_by": "rules"}
    ai = llm.understand(question, list(api.MODEL["elasticity"]))
    if ai and f["intent"] != "increase":  # a price increase is refused even if the model misses it
        f = ai
    else:
        ai = None
    f = follow_up(f, question, read_context(context, list(api.MODEL["elasticity"])))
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
            lines.append(f"{g}: best tested plan within {limit:.0f}% extra stock\n• When to discount: {_schedule(p)}\n"
                         f"• Profit: {change(p['profit_change_pct'])}\n• Units sold: {change(p['units_change_pct'])}\n"
                         f"• Leftover stock: {change(p['leftover_units_change_pct'])}"
                         + (f"\n{_meaning(p)}" if len(groups) == 1 else ""))
        elif intent == "compare":
            top = api.plans(group, 100.0, None)["plans"][:5]
            lines.append(f"{g}, five most profitable tested plans:\n"
                         + "\n".join(f"{n}. {_schedule(p)}\n    {_numbers(p)}" for n, p in enumerate(top, 1)))
        elif intent == "elasticity":
            e = api.MODEL["elasticity"][g]
            ten = api.what_if_price(group, 10, 1000.0, 450.0)["units_change_pct"]
            rank = sorted(api.MODEL["elasticity"], key=api.MODEL["elasticity"].get).index(g) + 1
            lines.append(f"{g}: elasticity {e:.2f}\n• A 1% lower price goes with about {abs(e):.1f}% more units sold.\n"
                         f"• Example: 10% off sells about {ten:.1f}% more units.\n• It is number {rank} of 5 product groups, 1 being the most price sensitive.\n"
                         "What this means: the bigger this number, the more shoppers react to a discount. The minus sign only says that sales go up when the price goes down.")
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
            margin = "" if w["margin_change_pct"] is None else f", margin {change(w['margin_change_pct'])}"
            lines.append(f"{g} at {d:.0f}% off, for one week\n• Price: ₹{price:,.0f} to ₹{w['price']:,.0f} (cost ₹{cost:,.0f})\n"
                         f"• Units sold: {change(w['units_change_pct'])}"
                         + ("" if w["margin_change_pct"] is None else f"\n• Margin: {change(w['margin_change_pct'])}")
                         + f"\n{_discount_meaning(d, price, cost, w)}\n"
                         "This is a one-week estimate from price sensitivity only. Stock limits are not included."
                         + ("" if "price" in f else " ₹1,000 and ₹450 are example values; you can type your own price and cost."))
            if "week" in f:
                week = int(f["week"])
                match = [p for p in api.plans(group, 100.0, None)["plans"]
                         if any(s["first_week"] == week and abs(s["discount"] - d / 100) < 1e-9 for s in p["schedule"])]
                if match:
                    top = match[0]  # plans come most profitable first
                    lines.append(f"{len(match)} tested season plans start {d:.0f}% off in week {week}. The most profitable for {g}:\n"
                                 f"• {_schedule(top)}\n• {_numbers(top)}")
                else:
                    lines.append(f"No tested season plan starts {d:.0f}% off in week {week}, so I have no season result for it.")
    if intent == "compare":
        lines.append("What this means: the plans at the top discount late or very little, so they earn the most, but more stock is left unsold.")
        lines.append("Plans in this list may leave more stock than the 20% limit used for the best plan.")
    if intent == "recommend" and len(lines) > 1:
        lines.append("What this means: no plan here earns less than the current rule, which is always one of the choices. The units and stock lines show what each plan gives up.")
    if intent == "recommend":
        lines.append("How it was chosen: 124 discount schedules were tested on two past seasons, AW18 and SS19. "
                     "The plan with the most profit inside the stock limit was picked.")
    if intent in ("recommend", "compare"):
        lines.append("These are simulated results for weeks 16-26.")
    return {"answer": "\n\n".join(lines), "understood": f, "read_by": "ai" if ai else "rules"}


def answer(question: str, api, context: str | None = None, memory: dict | None = None,
           history: list[dict] | None = None) -> dict:
    """One turn of the chat. memory holds the user's name and need; history holds earlier questions and answers."""
    memory = {k: str(v)[:150] for k, v in (memory or {}).items() if k in ("name", "need") and v}
    history = (history or [])[-8:]

    def reply(text: str, understood: dict | None = None, read_by: str = "rules") -> dict:
        return {"answer": text, "understood": understood or {"intent": "help", "groups": []}, "read_by": read_by, "memory": memory}

    recalled = topics.remember(question, memory)
    if recalled:
        return reply(recalled)
    if re.search(r"what (did|have) (i|we) (ask|say|said|told|tell|discuss)|(previous|last|earlier) question", question.lower()):
        asked = [turn["q"] for turn in history]
        return reply("Earlier you asked: " + " | ".join(asked) if asked else "This is your first message in this chat.")
    words = parse(question)
    subject = topics.topic(question) if "discount" not in words or "why" in question.lower() else None
    if subject:
        previous = read_context(context, list(api.MODEL["elasticity"]))
        named = words["groups"] or (previous or {}).get("groups") or []
        return reply(topics.answer_topic(subject, api, named[0] if len(named) == 1 else None), previous)
    note = topics.noted(memory, question)
    if note and words["intent"] == "help" and not words["groups"]:
        return reply(note)
    if re.match(r"\s*(thanks|thank you|ok|okay)\b[\s.!]*$", question.lower()):
        return reply(f"You are welcome{', ' + memory['name'] if 'name' in memory else ''}.")
    result = tool_answer(question, api, context)
    result["memory"] = memory
    if result["understood"]["intent"] == "help" and "cannot be negative" not in result["answer"]:
        earlier = [t for t in history if not topics.NAME.search(t["q"])]  # the name stays on this server
        free = llm.chat(question, earlier, topics.facts(api))
        if free:
            result.update(answer=free, read_by="ai")
        elif re.match(r"\s*(hi|hello|hey)\b", question.lower()):
            result["answer"] = f"Hello{' ' + memory['name'] if 'name' in memory else ''}! " + result["answer"]
        else:
            result["answer"] = "I can only answer questions about this pricing project. " + result["answer"]
    elif note:
        result["answer"] = note + "\n\n" + result["answer"]
    return result
