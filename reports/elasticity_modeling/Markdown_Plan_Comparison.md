# Markdown plan comparison

Stage 14, release `TL-V7.2-FINAL-01`. Nine alternatives against the current rule, on AW18 and SS19, weeks 16–26. The sealed test season (AW19) was not used.

## Answer

**In the simulator, the current rule discounts too deeply for profit, but it clears more stock than any plan that earns more.** No plan wins on both. Which one is best depends on a clearance target that has not been set.

Two plans are worth taking forward:

- **Three steps** (20% in weeks 18–20, 30% in 21–23, 50% in 24–26): gross profit +12.7% (AW18) and +11.7% (SS19), with the smallest rise in leftover stock, about +13%.
- **Early and gentle** (20% in weeks 16–19, 30% in 20–23, 40% in 24–26): gross profit +14.0% and +12.6%, leftover stock about +19%. It is the only plan that beats the current rule on profit in every case tested.

These are simulated prices, costs and customers. This is not evidence about a real retailer.

## Results at the estimated elasticities

Change against the current rule, AW18 / SS19:

| Plan | Units | Gross profit | Leftover stock | Profit if unsold stock is worth nothing |
|---|---:|---:|---:|---:|
| **Current: 30% wk 18–22, 50% wk 23–26** | – | – | – | – |
| Three steps: 20% / 30% / 50% | −6.8% / −6.5% | +12.7% / +11.7% | +12.7% / +13.4% | +13.2% / +11.1% |
| Shorter 50%: 30% wk 18–24, 50% wk 25–26 | −4.7% / −4.1% | +11.3% / +10.1% | +15.4% / +16.1% | +8.9% / +7.7% |
| Early and gentle: 20% / 30% / 40% | −4.6% / −3.8% | +14.0% / +12.6% | +19.1% / +19.6% | +11.3% / +9.8% |
| 2 weeks later: 30% wk 20–24, 50% wk 25–26 | −11.4% / −10.8% | +20.8% / +18.9% | +23.0% / +24.4% | +19.9% / +16.8% |
| Gentler: 20% wk 18–22, 40% wk 23–26 | −11.3% / −10.5% | +21.7% / +19.6% | +28.4% / +29.7% | +18.1% / +15.6% |
| 30% only, wk 18–26 | −8.8% / −7.6% | +19.0% / +16.7% | +33.9% / +35.0% | +10.2% / +9.3% |
| No markdown | −33.9% / −31.9% | +59.2% / +54.8% | +99.2% / +107.6% | +36.1% / +33.6% |
| 2 weeks earlier: 30% wk 16–20, 50% wk 21–26 | +13.6% / +13.0% | −21.4% / −19.5% | **−22.7% / −24.3%** | −21.2% / −17.6% |
| 40% flat, wk 18–26 | +4.5% / +4.8% | −4.8% / −5.5% | +2.3% / +1.1% | −9.5% / −8.2% |

- **Only "2 weeks earlier" clears clearly more stock,** and it costs about 20% of gross profit.
- **"40% flat" is worse than the current rule** on both profit and leftover stock.
- **"No markdown" earns the most here but fails the brief,** because leftover stock doubles.
- "Profit if unsold stock is worth nothing" subtracts the full cost of every unsold unit.

Current rule in these weeks: gross margin 35.2% and 37.9%; 4.1% and 2.5% of units sold below cost.

## How strong must customers' reaction be to change the answer?

Profit after writing off all unsold stock, change against the current rule. Elasticities are the Stage 14 estimates (−1.28 to −1.88) multiplied by each factor:

| Plan | ×0.5 | ×0.75 | ×1.0 | ×1.25 | ×1.5 | ×2.0 |
|---|---:|---:|---:|---:|---:|---:|
| Three steps, AW18 | +27.2% | +19.9% | +13.2% | +6.9% | +1.0% | −9.6% |
| Three steps, SS19 | +21.8% | +16.3% | +11.1% | +6.2% | +1.7% | −6.6% |
| Early and gentle, AW18 | +19.9% | +15.2% | +11.3% | +7.8% | +5.3% | +1.8% |
| Early and gentle, SS19 | +15.4% | +12.4% | +9.8% | +7.7% | +6.4% | +4.5% |
| 2 weeks later, AW18 | +47.9% | +33.2% | +19.9% | +7.9% | −2.8% | −20.5% |
| 2 weeks later, SS19 | +38.3% | +27.0% | +16.8% | +7.6% | −0.4% | −14.2% |
| Gentler, AW18 | +39.6% | +28.9% | +18.1% | +7.6% | −2.7% | −23.1% |
| Gentler, SS19 | +31.5% | +23.5% | +15.6% | +7.9% | +0.2% | −15.1% |

Against these four plans, the current rule starts to look better only when customers react about 1.5 to 2 times more strongly than estimated and unsold stock is worth little or nothing. "No markdown" loses sooner, at ×1.25. "Early and gentle" stays ahead throughout.

## Why gentler discounts earn more here

At full price, gross margin is about 56–58%. At 50% off, a typical item keeps only about 13% margin. With elasticities around −1.6, the extra units sold at 50% off do not make up for the margin lost on every unit.

Compared with the current rule, "three steps" earns about ₹9.3 million more gross profit in each season and leaves about 5,000 more units. That is roughly ₹1,870 gained per extra unsold unit, against an average cost of about ₹640–760.

## By product group

"Three steps" and "early and gentle" beat the current rule in all five groups in both seasons, even with unsold stock worth nothing. The gain is smallest for Topwear, which has the strongest price response. Outerwear shows very large percentages because its starting profit is small, so treat those with care. Full figures are in `markdown_plan_by_group.csv`.

## How the comparison works

- Each plan starts at week 16 with the real stock and changes only the discount.
- Demand under a plan = demand under the current rule × (plan price ÷ current price) ^ elasticity, by product group.
- Every plan meets the same shoppers and the same delivery luck. Sales can never exceed stock.
- Deliveries react to each plan's own stock.
- Last week's sales cannot make a discount look stronger than its elasticity.

## Limits

1. **These schedules never happened in the data.** Past seasons contain only the current rule, so results depend on the elasticity assumption. That is why a range is shown.
2. **The ranking depends on costs and prices, which are simulated.** A lower full-price margin would favour different plans.
3. **Simulated leftover stock is too high** (see `Full_Season_Test.md`). Use the differences between plans, not the unit counts.
4. **The size of the stock effect depends on the method.** If the model is instead allowed to react to each plan's stock, "early and gentle" leaves 26–29% more stock, not 19%, and its profit after write-off is +4 to +5%. "Three steps" leaves 17–20% more, with +8 to +9%. Their profit still beats the current rule. "No markdown" becomes a loser after write-off (−7% to −10%).
5. **Not modelled:** customers waiting for sales, shoppers switching between products, storage costs and the cost of extra deliveries.
6. **One elasticity per group** is used for every discount depth.

## Checks

| Check | Result |
|---|---|
| Current rule, simulated units against actual, weeks 16–26 | −2.2% (AW18), −0.7% (SS19) |
| The built-in current plan matches actual prices from week 18 | Pass |
| Reusing the shared shoppers reproduces the current rule | Pass |
| Stock never negative | Pass |
| 10 runs against 20 runs | Profit results within 0.7 points; leftover stock within 1.5 points |
| No test rows loaded | Pass |

## Decisions needed from the mentor

1. What share of stock must be cleared by week 26?
2. What is an unsold unit worth after the season: nothing, half its cost, or something else?
3. What is the lowest price allowed? Are sales below cost acceptable?

With a clearance target, the next step can search for the best schedule instead of comparing a fixed list.

## Files

- `stage14/compare_markdown_plans.py` — run with `python -B stage14/compare_markdown_plans.py` (about 3 minutes)
- `markdown_plan_comparison.csv`, `markdown_plan_by_group.csv`
