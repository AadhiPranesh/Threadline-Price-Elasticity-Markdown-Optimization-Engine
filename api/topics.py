"""Fixed answers about the project, and what the chat remembers. Used by agent.py.

Forecast errors and limits come from docs/MODEL_CARD.md. Plan and elasticity numbers are read from the API.
"""
import re

FIXED = {
    "goal": "Business goal\n• Find the best week and discount for each product group.\n• Earn more gross profit than the current rule.\n"
            "• Give a live recommender and an agent for what-if questions.\n"
            "Why it matters: discounting too early loses money on pieces that would have sold at full price. Discounting too late leaves stock unsold.",
    "current_rule": "The current rule\n• 30% off from week 18.\n• 50% off from week 23.\n"
                    "It is the same for every product. It does not look at how each product group reacts to price, so this project tests better weeks and discounts.",
    "markdown": "Markdown\nA markdown is a price cut on stock during the season, so it sells before the season ends. "
                "For example, a ₹1,000 shirt with a 30% markdown sells at ₹700.",
    "elasticity_meaning": "Price elasticity\nIt says how much sales change when the price changes. -1.5 means a 1% lower price goes with about 1.5% more units sold.\n"
                          "The bigger the number, the more shoppers react to a discount. The minus sign only says that sales go up when the price goes down.",
    "error": "Forecast error (WAPE, lower is better), May to July 2019\n• Product group and store: 14.3%, baseline 25.5%.\n"
             "• Product and store: 76.0%, baseline 86.1%.\n"
             "What this means: WAPE is how far the forecast is from real sales. The baseline is a simple average of similar products, and the model does better. "
             "One product in one store sells very few pieces, so it is hard to forecast.",
    "data": "The data\nAll sales, prices, costs, stock and promotions are simulated, not from a real shop. "
            "So the results show how the method works. They should not be used to set real prices.",
    "model": "The model\nPoisson regression predicts how many units sell in a week. It suits small counts such as 0, 1, 2 and 3.\n"
             "• It uses price, product group, store, week of season and stock.\n• It also uses last week's facts.\n"
             "It was compared with a similar-product average, log-log ridge and LightGBM.",
    "test": "How it was tested\n• 124 discount schedules were simulated over weeks 16 to 26.\n• The seasons used are AW18 and SS19.\n"
            "• Models learn from earlier weeks only.\nThe final test season, AW19, has not been used yet, so it can give an honest last check.",
    "seasons": "Seasons\nSS is spring and summer, AW is autumn and winter. The work uses SS17 to SS19 to learn and check.\n"
               "• Plans are tested on AW18 and SS19.\n• AW19 is kept closed for the final test.",
    "stock_limit": "The 20% stock limit\nThe chosen plan may leave at most 20% more unsold stock than the current rule. This is our assumption. "
                   "Without a limit, the most profitable plan would often give almost no discount and leave much more stock.",
    "limits": "Main limits\n• The data is simulated.\n• One product in one store cannot be forecast precisely.\n• Price and calendar move together.\n"
              "• Plans were chosen and scored on the same two seasons.\n• Sales are limited by stock.\nDo not use it to set real prices.",
    "tools": "Tools used\n• Python and FastAPI for the agent and results.\n• JavaScript and Three.js for the website.\n"
             "• Docker and Render for hosting.\nAn optional AI model can help to read questions.",
    "pending": "Still to do\n• The business readout.\n• The slides.\n• The one-time final test on AW19.",
    "future": "I cannot forecast a future season. I only have tested results for past seasons in simulated data.",
}
# First match wins, so the narrow patterns come first.
PATTERNS = [
    ("sensitive_rank", r"(most|least|which|rank|highest|lowest).{0,40}(sensiti|elastic)"),
    ("why", r"^\s*why\s*\??$|\bwhy\b.{0,40}(better|plan|profit|discount)"),
    ("stock_limit", r"\bwhy\s*20|what.{0,15}stock limit"),
    ("elasticity_meaning", r"(what is|what's|meaning of|what does|explain)\s+(the\s+)?(price\s+)?elasticity(?!.*\b(of|for)\b)"),
    ("markdown", r"(what is|what's|meaning of|explain)\s+(a\s+)?mark\s*-?\s*down\s*\??$"),
    ("current_rule", r"(what|which|explain|tell).{0,20}current (rule|plan)\s*\??$|^\s*current rule\s*\??$"),
    ("goal", r"(business|project|our|my|main)\s+(goal|objective|aim|busi?ness)|objective|about (this|the|my) project|what is (this|the) project|problem statement"),
    ("error", r"\bwape\b|forecast(ing)? error|accura|baseline|how (good|correct).{0,20}(model|forecast)"),
    ("future", r"next (season|year|month)|future"),
    ("test", r"back\s*-?test|validat|how.{0,20}(test|check)"),
    ("limits", r"(?<!stock )\blimit(s|ation|ations)\b|assumption|weakness|can (we|i) trust|\brisks?\b"),
    ("seasons", r"\b(ss|aw)\s?1[6-9]\b|which seasons?|what seasons?"),
    ("data", r"\bdata(set)?\b|simulated|real sales"),
    ("model", r"(which|what) model|how.{0,20}(model|forecast)\w* work|poisson|algorithm|machine learning"),
    ("tools", r"tech(nology|nologies)?\b|tech stack|built with|which tools|what tools"),
    ("pending", r"(not|yet).{0,10}done|pending|what remains|left to do"),
]

NAME = re.compile(r"\b(?:my name is|call me|^\s*(?:hi\s+|hello\s+)?myself)\s+([A-Za-z]{2,20}(?-i:\s+[A-Z][A-Za-z]{0,19})?)", re.I)
NEED = re.compile(r"\b(?:my need is|my requirement is|i need|i want)\s+(?:to\s+)?(.{3,150})", re.I)


def change(x: float) -> str:
    """Words, not signs, as in agent.py."""
    return "same" if abs(x) < 0.05 else f"{'up' if x > 0 else 'down'} {abs(x):.1f}%"


def topic(question: str) -> str | None:
    q = question.lower()
    return next((name for name, pattern in PATTERNS if re.search(pattern, q)), None)


def answer_topic(name: str, api, group: str | None) -> str:
    if name == "sensitive_rank":
        ranked = sorted(api.MODEL["elasticity"].items(), key=lambda item: item[1])
        return (f"Most price sensitive: {ranked[0][0]} ({ranked[0][1]:.2f}). Least: {ranked[-1][0]} ({ranked[-1][1]:.2f}).\n"
                + "\n".join(f"{n}. {g} {e:.2f}" for n, (g, e) in enumerate(ranked, 1))
                + f"\nWhat this means: a discount lifts sales the most for {ranked[0][0]} and the least for {ranked[-1][0]}.")
    if name == "why":
        text = ("Why the plan is better\n• It mostly uses a later or smaller first discount than the current rule.\n"
                "• So each piece sold earns more.\n• Each product group gets a plan picked for it, not one rule for all.\n"
                "The cost: fewer units are sold and more stock is left over.")
        if group:
            p = api.recommend(api.Group(group), 20.0, 100.0, None)["recommended"]
            text += (f"\nFor {group}: profit {change(p['profit_change_pct'])}, units sold {change(p['units_change_pct'])}, "
                     f"leftover stock {change(p['leftover_units_change_pct'])}.")
        return text
    return FIXED[name]


def remember(question: str, memory: dict) -> str | None:
    """Store a name or a need said in the question. Returns a reply if the question was only about memory."""
    q = question.lower()
    if re.search(r"what.{0,10}\bmy name\b|who am i\b|(remember|know).{0,10}my name", q):
        return f"Your name is {memory['name']}." if memory.get("name") else "You have not told me your name yet."
    if re.search(r"what.{0,15}\bmy (need|requirement)|what (do|did) i (need|want)", q):
        return f"You told me you need: {memory['need']}" if memory.get("need") else "You have not told me your need yet."
    name, need = NAME.search(question), NEED.search(question)
    if name:
        memory["name"] = name.group(1).title()
    if need:
        memory["need"] = need.group(1).strip(" .!?")
    return None


def noted(memory: dict, question: str) -> str | None:
    """The reply when the question only told us a name or a need."""
    said = []
    if NAME.search(question):
        said.append(f"Nice to meet you, {memory['name']}. I will remember your name in this chat.")
    if NEED.search(question):
        said.append(f"Noted, you need: {memory['need']}.")
    return " ".join(said) or None


def facts(api) -> str:
    """Everything the AI model may use in a free answer."""
    lines = list(FIXED.values())
    lines.append(answer_topic("sensitive_rank", api, None))
    lines.append(answer_topic("why", api, None))
    for g in api.MODEL["elasticity"]:
        p = api.recommend(api.Group(g), 20.0, 100.0, None)["recommended"]
        steps = ", ".join(f"{s['discount']:.0%} off in weeks {s['first_week']}-{s['last_week']}" for s in p["schedule"])
        lines.append(f"{g} best plan: {steps}. Against the current rule: profit {change(p['profit_change_pct'])}, "
                     f"units sold {change(p['units_change_pct'])}, leftover stock {change(p['leftover_units_change_pct'])}.")
    return "\n".join(lines)
