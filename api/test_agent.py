"""Run from the project root:  python -X utf8 -B api/test_agent.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from api import main  # noqa: E402
from api.agent import EXAMPLES, answer, parse  # noqa: E402

ask = lambda q: answer(q, main)["answer"]  # noqa: E731

assert "three steps" in ask("What is the best plan for Topwear?") and "+9.5%" in ask("best plan for tops")
assert "2 weeks later" in ask("recommend for jackets")
assert "'current'" in ask("Best plan for Topwear with 0% extra stock")
assert parse("best plan for Bottomwear with 10% extra stock") == {"groups": ["Bottomwear"], "stock_limit": 10.0, "intent": "recommend"}
assert "+20.9%" in ask("What if Topwear gets 10% off?")
week = ask("What if Topwear gets 30% off in week 20?")
assert "₹700" in week and "2 weeks later" in week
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
print("ALL CHECKS PASSED")
