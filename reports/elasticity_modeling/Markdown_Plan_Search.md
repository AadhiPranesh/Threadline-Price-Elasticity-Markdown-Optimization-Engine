# Markdown plan search (wider set of plans)

Script: `stage14/search_markdown_plans.py`. Simulated data; TEST (AW19) not used.

## What was searched
124 plans: discounts of 0, 20, 30, 40 or 50%, never going back up, at most three discount levels,
changes at weeks 18, 20, 23 and 25, plus the ten earlier plans. The ten earlier plans give the same
numbers as before (checked, no gap).

## Result
Most gross profit against the current rule, with leftover stock up no more than 20% in either season.
The last three columns show the profit change if the true price effect is 0.5, 1.5 or 2 times ours.

| Product group | Plan | Profit | Extra stock (worst season) | x0.5 | x1.5 | x2.0 |
|---|---|---:|---:|---:|---:|---:|
| Bottomwear | 20% wk18-22, 40% wk23-24, 50% wk25-26 | +19.6% | +18.1% | +25.6% | +14.0% | +8.7% |
| Dresses | 20% wk20-22, 50% wk23-26 | +15.3% | +16.4% | +27.4% | +5.3% | -3.0% |
| One-piece wear | 50% wk23-26 | +26.2% | +18.9% | +42.5% | +12.8% | +0.7% |
| Outerwear | 50% wk23-26 | +41.3% | +17.7% | +60.8% | +25.1% | +10.2% |
| Topwear | 20% wk16-22, 40% wk23-24, 50% wk25-26 | +10.8% | +19.0% | +14.2% | +8.5% | +7.5% |

## Season check
Choosing on AW18 and scoring on SS19, and the reverse, picked the same plan for every group.

## Limits
- Both seasons use the same model and method, so the season check does not prove the price effect is right.
- Every chosen plan is close to the 20% stock limit, which is our own assumption.
- If the price effect is stronger than estimated, the gain shrinks; Dresses then loses against the current rule.
- With many plans, small differences between the top plans should not be trusted.
- The API and dashboard use these results. They show the average extra stock of the two seasons,
  which is a little lower than the worst season in the table (Bottomwear 17.8% and 18.1%).
- With no stock limit, "no markdown" shows the most profit, so the limit decides which plan wins.
