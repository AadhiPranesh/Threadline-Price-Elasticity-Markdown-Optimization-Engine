# Markdown plan comparison

Stage 14, release `TL-V7.2-FINAL-01`. Nine alternatives against the current rule on AW18 and SS19, weeks 16–26. The sealed test season (AW19) was not used.

This version keeps SS17 with a flag in the sales model, and each season uses elasticities learned **only from earlier seasons**.

## Answer

**Recommended: three steps (20% in weeks 18–20, 30% in 21–23, 50% in 24–26).**

| | AW18 | SS19 |
|---|---:|---:|
| Gross profit against current rule | +12.9% (₹9.5 million) | +11.9% (₹9.5 million) |
| Leftover stock against current rule | +14.6% (about 5,200 units) | +15.2% (about 4,900 units) |
| Sell-through (current rule 84.0% / 86.5%) | 81.1% | 84.0% |

It earns more but **clears less stock** than the current rule. No plan tested does better on both.

"Early and gentle" (20% from week 16, 30% from 20, 40% from 24) earns a little more (+13.5% / +12.9%) but leaves about 24% more stock.

## All plans, change against the current rule (AW18 / SS19)

| Plan | Gross profit | Leftover stock | Profit if unsold stock is worth nothing |
|---|---:|---:|---:|
| Three steps | +12.9 / +11.9% | +14.6 / +15.2% | +12.4 / +10.9% |
| Early and gentle | +13.5 / +12.9% | +23.7 / +24.1% | +8.6 / +9.1% |
| Shorter 50% (weeks 25–26) | +11.1 / +10.5% | +18.4 / +18.7% | +7.5 / +7.8% |
| 2 weeks later | +21.4 / +19.7% | +27.0 / +27.7% | +19.1 / +17.0% |
| Gentler (20% then 40%) | +22.1 / +20.4% | +33.2 / +34.8% | +17.0 / +15.6% |
| 30% only | +19.0 / +17.9% | +39.6 / +41.8% | +8.7 / +9.8% |
| No markdown | +63.1 / +59.9% | +109.0 / +121.6% | +41.1 / +39.4% |
| 2 weeks earlier | −22.2 / −20.0% | −23.8 / −25.9% | −22.0 / −18.1% |
| 40% flat | −5.1 / −4.9% | +4.2 / +3.4% | −10.4 / −7.7% |

Plans with higher profit than "three steps" leave much more stock.

## If customers react more or less strongly

Three steps, profit with unsold stock worth nothing, change against the current rule. The elasticities are multiplied by each factor.

| Season | ×0.5 | ×0.75 | ×1.0 | ×1.25 | ×1.5 | ×2.0 |
|---|---:|---:|---:|---:|---:|---:|
| AW18 | +25.2% | +18.6% | +12.4% | +6.6% | +1.2% | −8.6% |
| SS19 | +20.8% | +15.7% | +10.9% | +6.3% | +2.1% | −5.6% |

If the model is also allowed to react to each plan's stock, three steps still beats the current rule (profit after write-off +9.2% / +8.1%), with 19–21% more leftover stock.

By product group, three steps beats the current rule in all five groups in both seasons. Outerwear percentages are large because its starting profit is small.

## Changes from the earlier version
The earlier run dropped SS17 and used elasticities that included the compared seasons. Three steps gave +12.7% / +11.7% profit and about +13% leftover stock. Now it gives +12.9% / +11.9% and about +15%. The choice of plan did not change. "Early and gentle" now leaves more stock (+24%, was +19%) and no longer wins at ×2.0 in AW18.

## Limits
1. These schedules never happened in the data, so results depend on the elasticity assumption.
2. Prices, costs and customers are simulated. This is not evidence about a real retailer.
3. Simulated leftover stock is too high (see `Full_Season_Test.md`). Use differences between plans, not unit counts.
4. One schedule for all products, and one elasticity per product group at every discount depth.
5. Not modelled: customers waiting for sales, switching between products, storage costs, extra delivery costs.
6. Ten fixed schedules were compared. This is not a search for the best possible schedule.

## Checks
| Check | Result |
|---|---|
| Current rule, simulated against actual units | −1.2% (AW18), +0.6% (SS19) |
| Elasticities learned only from earlier seasons | Pass |
| No test rows loaded | Pass |

## Decisions needed from the mentor
1. What share of stock must be sold by week 26?
2. What is an unsold unit worth after the season?
3. Are sales below cost acceptable?

## Files
- `stage14/compare_markdown_plans.py` — run `python -B stage14/compare_markdown_plans.py flagged` (about 3 minutes)
- `markdown_plan_comparison_flagged.csv`, `markdown_plan_by_group_flagged.csv` (this version)
- `markdown_plan_comparison.csv`, `markdown_plan_by_group.csv` (earlier version)

## Plan by product group

Rule used here: the highest gross profit among the plans that leave **at most 20% more stock** than the current rule, in both seasons. The 20% limit is an assumption, not a mentor decision.

| Product group | Plan | Gross profit | Leftover stock |
|---|---|---:|---:|
| Topwear | Three steps | +9.5% | +17.6% |
| Bottomwear | Three steps | +14.6% | +12.5% |
| Dresses | Three steps | +12.9% | +15.2% |
| Outerwear | 2 weeks later | +33.9% | +18.3% |
| One-piece wear | 2 weeks later | +22.3% | +19.5% |

Averages of AW18 and SS19, against the current rule, in simulation. With a 15% limit, Topwear and Dresses keep the current rule. With 25%, Bottomwear moves to "2 weeks later" and Dresses to "early and gentle". The groups were chosen and scored on the same two seasons; AW19 has not been used.
