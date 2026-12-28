# Full-season forecast test

Stage 14, release `TL-V7.2-FINAL-01`. Rolling Poisson, trained without SS17. The sealed test season (AW19) was not used.

## Answer

**Running on its own simulated sales and stock for 26 weeks, the model gets total season sales within 2.5%: −2.2% for AW18 and −0.6% for SS19.** Gross profit is within 2.5%. Leftover stock is still too high (+50% and +25%), so season sell-through is 3.9 and 1.9 percentage points too low.

## How the test works

- **Two seasons, each forecast from earlier seasons only.** AW18 uses AW17 and SS18. SS19 uses AW17, SS18 and AW18.
- **Known at the start:** products, launch weeks, launch stock and the full price plan.
- **Not known:** later sales, deliveries, stock and competitor prices. Sales and stock come from the simulation. Deliveries come from a rule fitted on past seasons, which makes them rarer and smaller at season end. Competitor prices use past averages.
- Each season is simulated 60 times and averaged.
- A second run starts at week 18 with real stock, because that is when the markdown decision is made.

## Results

Whole season, 26 weeks:

| Measure | Season | Full simulation | One week ahead (uses actuals) | Static Poisson | Baseline B |
|---|---|---:|---:|---:|---:|
| Total units error | AW18 | −2.2% | −3.3% | −1.7% | −1.1% |
| | SS19 | −0.6% | +1.1% | +1.3% | +1.3% |
| Gross profit error | AW18 | −2.1% | −3.1% | −2.4% | +12.5% |
| | SS19 | −0.1% | +0.4% | +0.6% | +14.6% |
| Weekly chain sales WAPE | AW18 | 2.4% | 3.7% | 3.6% | 25.3% |
| | SS19 | 2.3% | 2.3% | 3.2% | 26.3% |
| Season sales per style WAPE | AW18 | 8.5% | 8.5% | 8.3% | 9.0% |
| | SS19 | 7.2% | 7.5% | 7.4% | 8.3% |
| Product–store–week WAPE | AW18 | 82.7% | 77.9% | 82.2% | 87.8% |
| | SS19 | 83.0% | 78.7% | 82.8% | 88.3% |

Bias of the full simulation by period:

| Season | Weeks 1–9 | 10–17 | 18–22 (30% off) | 23–26 (50% off) |
|---|---:|---:|---:|---:|
| AW18 | −2.8% | −1.6% | −3.8% | +0.3% |
| SS19 | +1.4% | −0.2% | +0.3% | −4.3% |

Starting from week 18:

| Measure | AW18 | SS19 |
|---|---:|---:|
| Units error, weeks 18–26 | −2.6% | −1.1% |
| Gross profit error, weeks 18–26 | −3.5% | 0.0% |
| Leftover stock error | +31.5% | +13.7% |
| Sell-through, actual against simulated | 85.1% / 80.8% | 84.7% / 82.9% |

## What this means

1. **Errors do not build up badly.** Losing real weekly data raises product–store–week WAPE by about 4 to 5 points, but totals stay close.
2. **Use it for groups and totals, not single products in single stores.** Row-level WAPE is about 83%.
3. **It does not forecast sales better than static Poisson.** The two are about equal. The simulation is needed because it also tracks stock, which static Poisson cannot do.
4. **Baseline B's good total is misleading.** It is about 30% too high in weeks 10–17 and about 31% too low at 50% off. These errors cancel in units but not in profit.

## Two corrections made during this test

Both use **training seasons only**. Both were prompted by errors seen in AW18 and SS19, so the final scores are slightly favourable.

### 1. The stock limit was applied twice

The first simulator sold too little: −11.7% (AW18) and −14.7% (SS19) in weeks 23–26. The model learns from sales that were **already limited by stock**, and the simulator then limited them again. Demand is now scaled up so that, after the limit, average sales match past sales. The scale is set by opening stock and discount depth.

| Training sales gap (AW18 run, measured with the old delivery rule) | No fix | Fix by stock only | Fix by stock and discount |
|---|---:|---:|---:|
| Full price | −1.1% | +2.2% | +0.2% |
| 30% off | −3.6% | +1.9% | +0.3% |
| 50% off | −15.0% | −7.8% | −0.1% |

### 2. Deliveries did not slow down at season end

In AW17 and SS18, average delivery size fell from about 4.2 units to 2.0 by week 26, and the chance of a delivery fell to about 5%. Products that still had stock received almost nothing. The old rule kept sizes flat to week 25. The new rule sets the chance by week and opening stock, and the size by week.

Check on a **training season the rule had not seen**, error in units delivered:

| Weeks | AW17 → SS18, old | AW17 → SS18, new | AW17 + SS18 → AW18, old | AW17 + SS18 → AW18, new |
|---|---:|---:|---:|---:|
| 1–17 | +0.8% | +1.0% | +3.8% | +5.5% |
| 18–22 | −4.1% | +3.7% | −1.9% | +6.1% |
| 23–24 | −5.9% | +9.4% | −4.4% | +11.1% |
| 25–26 | **+88.6%** | **+23.2%** | **+83.3%** | **+16.1%** |

The last two weeks are much better. Weeks 18–24 are somewhat worse, and now slightly too high.

Effect on the season tests:

| Measure | AW18 old | AW18 new | SS19 old | SS19 new |
|---|---:|---:|---:|---:|
| Units delivered in week 26 (actual 1,870 and 2,075) | 5,109 | 2,117 | 4,860 | 2,100 |
| Total units error | −2.8% | −2.2% | −1.3% | −0.6% |
| Leftover stock error | +57.0% | +50.1% | +30.3% | +24.5% |

## Limits

1. **Leftover stock is still too high.** An earlier version of this report named season-end deliveries as a visible cause. Fixing them helped only a little, so they were not the main one. The remaining excess splits as follows:

   | Whole season | AW18 | SS19 |
   |---|---:|---:|
   | Extra units left | 14,466 | 7,943 |
   | from extra deliveries | 7,636 | 5,953 |
   | from units not sold | 6,830 | 1,990 |

   The extra deliveries (about 4% and 3% of the season's deliveries) come mostly from weeks 10–24. Leftover stock is small compared with sales, so small errors look large.
2. **Real deliveries do not fix this by themselves.** Feeding in actual deliveries lowers row-level WAPE (79.3% and 79.5%) but makes units 8.4% and 6.1% too low. Those deliveries reacted to real sales, not to the simulated ones.
3. **Only the existing markdown plan was tested.** Both seasons used 30% then 50% off in the same weeks. This does not show accuracy for a different schedule.
4. **The simulated range is too narrow to use as uncertainty.** Total units vary by only about 0.2% between runs, while the real error is 1% to 3%. Model error is not included.
5. **Only two seasons were tested,** and the data is simulated.

## Checks

| Check | Result |
|---|---|
| Latest week loaded is 1 July 2019; no test rows | Pass |
| Opening stock + deliveries − sales = closing stock, never negative | Pass |
| Changing all future sales, stock, deliveries and competitor prices leaves the forecast identical | Pass, from week 1 and week 18 |
| Old delivery rule still gives the previous scores | Pass, zero difference |
| Extra leftover stock = extra deliveries + unsold units | Pass |
| Every training week is earlier than the season being forecast | Pass |

## Recommendation

The simulator is good enough to start **comparing** markdown schedules on sales and profit. For clearance, compare schedules only with each other, because the simulated leftover stock is too high for all of them.

1. Do not tune the simulator further on AW18 and SS19. More changes would fit it to these two seasons.
2. Compare each schedule with the current rule inside the same simulator, not with actual results.
3. Repeat every comparison across a range of elasticities.

## Files

- `stage14/full_season_test.py` — run with `python -B stage14/full_season_test.py` (about 3 minutes)
- `full_season_detail.csv`, `full_season_totals.csv`, `full_season_weekly.csv`, `full_season_stock_limit_factors.csv`, `full_season_delivery_check.csv`
- The old delivery rule is kept in the CSV files as `full_simulation_old_deliveries`
