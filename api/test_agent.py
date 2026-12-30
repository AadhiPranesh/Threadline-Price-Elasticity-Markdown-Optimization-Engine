"""Run from the project root:  python -X utf8 -B api/test_agent.py"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from api import llm, main  # noqa: E402
from api.agent import EXAMPLES, answer, parse  # noqa: E402

os.environ.pop("GROQ_API_KEY", None)  # the checks below are for the fixed rules

ask = lambda q: answer(q, main)["answer"]  # noqa: E731

assert "20% off in weeks 16-22" in ask("What is the best plan for Topwear?") and "up 10.8%" in ask("best plan for tops")
assert "50% off in weeks 23-26" in ask("recommend for jackets")
tight = main.recommend(main.Group("Topwear"), 0.0, 100.0, None)["recommended"]
assert tight["worst_season_extra_stock_pct"] <= 0 and tight["profit_change_pct"] >= 0
assert parse("best plan for Bottomwear with 10% extra stock") == {"groups": ["Bottomwear"], "stock_limit": 10.0, "intent": "recommend"}
assert "up 20.9%" in ask("What if Topwear gets 10% off?")
week = ask("What if Topwear gets 30% off in week 20?")
assert "₹700" in week and "tested season plans start 30% off in week 20" in week
assert "No tested season plan" in ask("What if Dresses get 35% off in week 12?")
assert "0% to 50%" in ask("What if Dresses get 80% off?")
assert "cannot estimate a price increase" in ask("What if I raise Topwear price by 10%?")
assert "Which product group" in ask("What if I give 20% off?")
assert "-1.56" in ask("How price sensitive are dresses?")
for bad in ["Topwear 10% off, price -100", "Topwear 10% off, cost is ₹-5", "What if Topwear gets -10% off?"]:
    assert "cannot be negative" in ask(bad), bad
assert "cannot be negative" not in ask("Topwear 10% off, price 900, cost 400")
assert "I can answer questions like" in ask("hello")
assert ask("Which markdown plan is best?").count("best tested plan") == 5
assert all(ask(q) for q in EXAMPLES)


def chat(*questions):
    """Ask in turn, sending back what was understood, as the website does."""
    context, out = None, []
    for q in questions:
        r = answer(q, main, context)
        out.append(r["answer"])
        if r["understood"]["intent"] not in ("help", "increase"):
            context = json.dumps(r["understood"])
    return out


a = chat("What if Dresses get 30% off?", "and 40%?", "what about jackets?", "what is the best plan?", "compare them")
assert "Dresses at 40% off" in a[1] and "Outerwear at 40% off" in a[2], a
assert "Outerwear: best tested plan" in a[3] and "Outerwear, five most profitable" in a[4], a
a = chat("Best plan for Topwear", "with 0% extra stock", "for all groups", "how price sensitive is it?")
assert "within 0% extra stock" in a[1] and a[2].count("best tested plan") == 5 and "Which product group" in a[3], a
a = chat("What if I give 20% off?", "Dresses")
assert "Dresses at 20% off" in a[1], a
a = chat("Best plan for Dresses", "hello", "raise it by 10%", "-10%", "and 30%?")
assert "I can answer" in a[1] and "cannot estimate a price increase" in a[2] and "cannot be negative" in a[3], a
assert "Dresses at 30% off" in a[4], a
assert "Which product group" in answer("and 40%?", main, "not json")["answer"]
for q in ["What if Topwear gets 30% off in week 20?", "Best plan for Outerwear"]:
    print(q, "->", ask(q), "\n")
# With a key, the model's reading is used; its reply is stubbed, so nothing is sent anywhere.
os.environ["GROQ_API_KEY"] = "test-only"
llm._send = lambda body, key: '{"intent": "discount", "groups": ["Topwear", "Shoes"], "discount": 10}'
r = answer("tops ten percent cheaper, then?", main)
assert r["read_by"] == "ai" and "up 20.9%" in r["answer"] and r["understood"]["groups"] == ["Topwear"]
assert answer("raise topwear price by 10%", main)["read_by"] == "rules"
for bad in ["not json", '{"intent": "delete"}', "[]"]:
    llm._send = lambda body, key, bad=bad: bad
    assert answer("best plan for tops", main)["read_by"] == "rules", bad
assert llm.clean('{"intent": "recommend", "week": 99, "discount": true}', ["Topwear"]) == {"intent": "recommend", "groups": []}
os.environ.pop("GROQ_API_KEY")
# Project questions, and what the chat remembers.
for q, expected in [("What is the business objective?", "gross profit"), ("which product is most price sensitive?", "Most price sensitive: Topwear"),
                    ("What is the current rule?", "week 18"), ("What is WAPE?", "14.3%"), ("what data do you use", "simulated"),
                    ("half price on jackets", "Outerwear at 50% off"), ("when should I start the discount for Dresses?", "weeks 20-22"),
                    ("How many units will be left over for Dresses?", "Leftover stock"), ("why?", "earns more"),
                    ("How much profit do we get compared to current rule?", "Topwear: best tested plan"),
                    ("tell me a joke", "only answer questions about this pricing project")]:
    assert expected in ask(q), (q, ask(q))
first = answer("my name is aadhi and i need the best discount week", main)
assert first["memory"]["name"] == "Aadhi" and "need" in first["memory"], first
assert answer("what is my name?", main, memory=first["memory"])["answer"] == "Your name is Aadhi."
assert "best discount week" in answer("what is my need", main, memory=first["memory"])["answer"]
assert "not told me your name" in ask("what is my name?")
assert "Best plan for Dresses" in answer("what did I ask?", main, history=[{"q": "Best plan for Dresses", "a": "x"}])["answer"]
# A free AI answer is used only if its numbers are in the facts, and the name is never sent.
os.environ["GROQ_API_KEY"] = "test-only"
sent = []
llm.understand = lambda q, groups: None
llm._send = lambda body, key: sent.append(body) or "The plans were tested over weeks 16 to 26."
r = answer("tell me more about that", main, memory={"name": "Zed"}, history=[{"q": "my name is Zed", "a": "hi Zed"}])
assert r["read_by"] == "ai" and "Zed" not in json.dumps(sent), r
llm._send = lambda body, key: "Profit rises 99.9%."
assert "99.9" not in answer("tell me more about that", main)["answer"]
print("ALL CHECKS PASSED")
