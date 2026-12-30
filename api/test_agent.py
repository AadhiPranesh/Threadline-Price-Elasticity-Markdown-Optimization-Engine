"""Run from the project root:  python -X utf8 -B api/test_agent.py"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from api import llm, main  # noqa: E402
from api.agent import EXAMPLES, answer, parse  # noqa: E402

os.environ.pop("GROQ_API_KEY", None)  # the checks below are for the fixed rules

ask = lambda q: answer(q, main)["answer"]  # noqa: E731

assert "20% off in weeks 16-22" in ask("What is the best plan for Topwear?") and "+10.8%" in ask("best plan for tops")
assert "50% off in weeks 23-26" in ask("recommend for jackets")
tight = main.recommend(main.Group("Topwear"), 0.0, 100.0, None)["recommended"]
assert tight["worst_season_extra_stock_pct"] <= 0 and tight["profit_change_pct"] >= 0
assert parse("best plan for Bottomwear with 10% extra stock") == {"groups": ["Bottomwear"], "stock_limit": 10.0, "intent": "recommend"}
assert "+20.9%" in ask("What if Topwear gets 10% off?")
week = ask("What if Topwear gets 30% off in week 20?")
assert "₹700" in week and "tested season plans start 30% off in week 20" in week
assert "No tested season plan" in ask("What if Dresses get 35% off in week 12?")
assert "0% to 50%" in ask("What if Dresses get 80% off?")
assert "cannot estimate a price increase" in ask("What if I raise Topwear price by 10%?")
assert "Which product group" in ask("What if I give 20% off?")
assert "-1.56" in ask("How price sensitive are dresses?")
assert "I can answer questions like" in ask("hello")
assert ask("Which markdown plan is best?").count("best tested plan") == 5
assert all(ask(q) for q in EXAMPLES)
for q in ["What if Topwear gets 30% off in week 20?", "Best plan for Outerwear"]:
    print(q, "->", ask(q), "\n")
# With a key, the model's reading is used; its reply is stubbed, so nothing is sent anywhere.
os.environ["GROQ_API_KEY"] = "test-only"
llm._send = lambda body, key: '{"intent": "discount", "groups": ["Topwear", "Shoes"], "discount": 10}'
r = answer("tops ten percent cheaper, then?", main)
assert r["read_by"] == "ai" and "+20.9%" in r["answer"] and r["understood"]["groups"] == ["Topwear"]
assert answer("raise topwear price by 10%", main)["read_by"] == "rules"
for bad in ["not json", '{"intent": "delete"}', "[]"]:
    llm._send = lambda body, key, bad=bad: bad
    assert answer("best plan for tops", main)["read_by"] == "rules", bad
assert llm.clean('{"intent": "recommend", "week": 99, "discount": true}', ["Topwear"]) == {"intent": "recommend", "groups": []}
print("ALL CHECKS PASSED")
