# Threadline | Stage 6 exploratory data analysis

**Decision.** Prepare the full historical panel. Historical forecasting and pooled price sensitivity receive a **CONDITIONAL GO**. Expansion of the synthetic simulation receives a **NO-GO** until the lifecycle, allocation and clearance assumptions have been reviewed. The current pilot is usable for checking the workflow.

The practical finding is that matching average sales is too easy a test. At the same physical pair, age and discount, the historical and simulated means were 1.391 and 1.369 units, but their variances were 2.635 and 1.514. A simulator that smooths away unusually strong or weak sellers can misstate both clearance risk and the value of waiting to mark down.

[Executed notebook](../notebooks/Stage_06_EDA.ipynb) · [Results in JSON](../reports/stage_06/eda_summary.json) · [Improvement assessment](../reports/stage_06/improvement_recommendations.md)

## 6.1 | What was reviewed

| Evidence | Coverage | Interpretation |
|---|---|---|
| Visuelle 2.0 commercial history | 5,355 styles, 110 shops, 106,850 pairs, 1,282,200 weeks | Twelve observations per observed assortment pair. This is the main historical analysis. |
| Historical pilot | 100 pairs, 93 styles, 57 shops active, 1,200 rows | Twenty pairs per provisional product group. The roster retains all 110 shops. |
| Synthetic baseline | 100 physical pairs plus eight online, 1,774 active weeks | One 26-week season, seed 42, assumed elasticity −1.5. The 111-row roster includes online ID 1000. |

The review checked 20 pilot tables and the three full commercial input tables. It found no exact duplicate rows or invalid pilot references. One repeated receipt key has distinct events. The 134 pilot field entries comprise 27 original, 15 derived from source, 23 generated, 65 dependent on simulation, one mixed store ID and three unresolved fields. The group labels are a project crosswalk, including provisional assignments of maxi and cardigans.

Missing data carry information. Historical season boundaries are unknown. The pilot has 876 unknown receipt amounts, two blank online location or identity fields and 1,774 unknown daily stockout counts. Store 0 is valid. Original signed quantities and blank discounts remain intact.

[Table counts](../reports/stage_06/table_summary.csv) · [Field types and distributions](../reports/stage_06/data_profile.csv) · [Category frequencies](../reports/stage_06/categorical_counts.csv) · [Origins](../reports/stage_06/field_origins.csv)

## 6.2 | Reported sales

Across the release, mean weekly reported units were **1.247**, median **1**, population variance **2.657** and standard deviation **1.630**. The range was −3 to 53. The 95th and 99th percentiles were 4 and 7. Zero reports occurred 477,680 times (37.25%). The 3,386 negative reports (0.26%) could include corrections. The source cannot resolve gross sales, returns or lost demand.

| Product group | Pair-weeks | Mean | Zero share | Mean at age 0 → age 11 |
|---|---:|---:|---:|---:|
| Dresses | 299,436 | 1.513 | 34.50% | 2.089 → 0.769 |
| One-piece wear | 18,516 | 1.320 | 36.84% | 1.896 → 0.473 |
| Bottomwear | 272,124 | 1.232 | 36.96% | 1.791 → 0.667 |
| Topwear | 586,212 | 1.150 | 38.42% | 1.752 → 0.585 |
| Outerwear | 105,912 | 1.058 | 39.42% | 1.565 → 0.649 |

Across 27 categories, shorts averaged 0.872 units and maxi 1.921. Shop means ranged from 0.651 to 2.022. Among 3,410 styles carried by at least ten shops, style 2476 (long dress, 69 shops) averaged 5.780 units and style 2206 (sleeveless, 14 shops) 0.565. Ranking by units per observed week reduces the advantage of wider distribution. Assortment and availability still affect rankings.

![Historical distribution](../reports/stage_06/figures/01_units.png)

[Group chart](../reports/stage_06/figures/04_groups.png) · [Shop chart](../reports/stage_06/figures/05_shops.png) · [Category detail](../reports/stage_06/historical_analysis/sales_by_category.csv) · [High and low examples](../reports/stage_06/historical_analysis/style_examples.csv)

## 6.3 | Does the price data support sensitivity analysis?

Reference indices across pairs have median 0.076931 and range 0.010971–0.571429. Weekly offer index = reference × (1 − discount). The 1,282,199 known offers have median 0.065937 and minimum 0.009650. Style 4613 at shop 102 has a blank discount at launch. Discounts span 0–92% with a 10.07% mean. These indices have no verified currency conversion.

| Discount | Weeks | Raw units | Units with common age and group mix |
|---|---:|---:|---:|
| 0% | 879,608 | 1.190 | 1.094 |
| Above 0–10% | 38,674 | 2.130 | 1.987 |
| Above 10–20% | 76,666 | 1.440 | 1.454 |
| Above 20–30% | 171,830 | 1.357 | 1.546 |
| Above 30–40% | 18,373 | 1.366 | 1.528 |
| Above 40–50% | 58,210 | 1.031 | 1.139 |
| Above 50% | 38,838 | 1.065 | 1.425 |

Each band excludes the lower endpoint and includes the upper one. The last column applies the same full-release weights to 60 group-by-age means in every band. In the 40–50% band the raw comparison with full price reverses after adjustment. Requiring at least 30 observations per band leaves 39 cells and gives 1.137 versus 1.023 full price. This is a descriptive comparison. Slow sales may trigger discounts, and shopper mix, product quality, campaign timing and inventory remain uncontrolled.

![Discount comparison](../reports/stage_06/figures/03_adjustment.png)

**Support is uneven.** At 12 decimal places, 80,167 pairs have multiple offers, 47,601 have three or more, and only 6,571 have five or more. Of 5,113 styles in multiple stores, 2,212 show distinct reference values at source precision. Rounding to 12 places removes one difference, style 4950. Across shops, other local conditions may also change.

Exactly 30% appears in 155,768 weeks across 43,290 pairs. Exactly 50% appears in 51,597 weeks across 20,719 pairs. The average ages are 8.14 and 8.56. Support pooled predictive analysis within observed ranges. Flag weak age and group combinations. Independent per-pair elasticities would be unreliable. The historical sample cannot establish a causal response.

[Discount counts](../reports/stage_06/figures/02_discounts.png) · [Offer scatter](../reports/stage_06/figures/06_price_scatter.png) · [Exact depth support](../reports/stage_06/historical_analysis/exact_depth_support.csv) · [Group and price detail](../reports/stage_06/historical_analysis/group_sales_by_discount.csv)

## 6.4 | Two different clocks

Historical age starts at 0 on the pair’s own launch Monday. **4,922 styles** have more than one launch date across stores. Average sales fall from 1.825 at age 0 to 0.649 at age 11 as average discounts rise from 2.20% to 23.94%. Season-code means are SS17 1.253, AW17 1.291, SS18 1.336, AW18 1.226, SS19 1.288 and AW19 1.141. The assortment changes, and 116 calendar Mondays occur in more than one season. These are cohort comparisons.

![Historical lifecycle](../reports/stage_06/figures/07_age.png)

SS21 is a separate simulated season. A pair launching in Week 20 enters at age 0 with 30% off. All 16 launches in Weeks 18–20 follow the prevailing rule. The active rows cover 26 calendar weeks. For ages above 11 the generator applies the larger of 0.20 and the age-11 factor multiplied by 0.90 for each extra week.

| Group | Age-11 factor | First extrapolated age at floor | Weeks at floor / extrapolated |
|---|---:|---:|---:|
| Dresses | 0.2072 | 12 | 117 / 117 |
| Topwear | 0.2022 | 12 | 121 / 121 |
| One-piece wear | 0.2000 | 12 | 81 / 81 |
| Bottomwear | 0.2351 | 13 | 74 / 86 |
| Outerwear | 0.3353 | 16 | 85 / 154 |

The first three groups alone account for 319 weeks at the floor. The total is **478 of 559 (85.51%)**. The floor largely determines the late sales profile. Stress-test the floor with the decay rate before expansion. Historical data stop too early to choose a replacement.

![Floor analysis](../reports/stage_06/figures/08_floor.png)

[Season coverage](../reports/stage_06/historical_analysis/season_summary.csv) · [All 26 weeks](../reports/stage_06/synthetic_analysis/merchant_weeks.csv)

## 6.5 | Promotions, inventory and money

**Historical receipts.** Of 949,766 events, 536,973 lack a matching benchmark pair. Under provisional ISO-week alignment, 86,784 occurred before launch, 313,022 within the observation window and 12,987 afterward. Only 24.41% of weekly positions have a corresponding receipt. Neither a missing event nor a zero sale establishes stock availability. Do not use the full-file restock total as launch inventory.

**Simulated baseline.** The Week 8 festival covered 17 of 43 active pairs at 15% off. Week 14 covered 44 of 77 at 10% off. Both were whole-week offers. Differences between eligible groups and launch dates prevent interpreting these sales as incremental campaign lift.

| Price action | Pair-weeks | Sold | Unfilled | Gross profit (INR) | Gross margin |
|---|---:|---:|---:|---:|---:|
| Regular | 763 | 884 | 0 | 906,893.77 | 54.28% |
| Promotion 10% | 44 | 50 | 0 | 40,829.94 | 45.73% |
| Promotion 15% | 17 | 32 | 0 | 19,596.81 | 49.06% |
| Markdown 30% | 518 | 640 | 15 | 294,007.90 | 35.09% |
| Markdown 50% | 432 | 528 | 148 | 45,760.65 | 9.40% |

Launch allocations of 1,595 plus 856 receipts supplied 2,451 units. Demand of 2,297 led to 2,134 sales and 163 unfilled units across 83 pair-weeks. Sales are capped at opening stock plus receipts. The pilot ended with 317 unsold units even though 41 pairs had none left. All 163 unfilled units were in physical shops. Week 26 alone had demand of 127, sales of 77 and unfilled demand of 50.

![Inventory](../reports/stage_06/figures/09_inventory.png)

Sell-through was **87.07%**. Revenue of INR 3,124,529.12 less COGS of INR 1,817,440.05 yielded **INR 1,307,089.07 gross profit** and a **41.83% margin**. These totals use simulated costs, no returns and no assigned terminal inventory value.

| Group | Sold | Left | Sell-through | Gross margin | Below-cost weeks |
|---|---:|---:|---:|---:|---:|
| Bottomwear | 381 | 55 | 87.39% | 40.49% | 12 |
| Dresses | 528 | 66 | 88.89% | 47.51% | 4 |
| One-piece wear | 380 | 68 | 84.82% | 39.51% | 4 |
| Outerwear | 404 | 79 | 83.64% | 36.47% | 52 |
| Topwear | 441 | 49 | 90.00% | 47.81% | 0 |

**Why 72 offers fell below cost.** Every one occurred during Weeks 23–26. At half price, 18 pairs across 17 styles were below cost for four weeks each. All 17 styles had sampled cost ratios above 0.50. Outerwear allows ratios up to 0.60 and accounts for 52 exposures across 12 styles. These 72 offers sold 68 units at a combined loss of INR 6,591.10, including INR 5,955.88 in Outerwear. The 50% step remained positive in aggregate. A fixed minimum margin could leave more unsold stock. Its merits depend on terminal value and clearance objectives.

[Profit by action](../reports/stage_06/figures/10_profit.png) · [Below-cost styles](../reports/stage_06/synthetic_analysis/below_cost_styles.csv) · [Group financials](../reports/stage_06/synthetic_analysis/group_finance.csv)

## 6.6 | Does the variance gap survive matching?

The historical and simulated frames stay separate. Intersect their physical style, shop, mapped product group and age keys, then compare the distributions under the same discount condition. The first row describes the two original pilots. Each later row gives the sample size per side. Variance uses the population denominator.

| Scope | Rows | Mean H / S | Variance H / S | Zero share H / S |
|---|---:|---:|---:|---:|
| Whole pilots | 1,200 / 1,774 | 1.424 / 1.203 | 3.104 / 1.695 | 34.50% / 36.58% |
| Common physical pair and age | 1,124 | 1.408 / 1.465 | 2.966 / 1.982 | 33.99% / 29.27% |
| Also same discount band | 518 | 1.375 / 1.375 | 2.613 / 1.524 | 32.24% / 26.83% |
| Also identical discount | 509 | 1.391 / 1.369 | 2.635 / 1.514 | 31.63% / 26.92% |
| Both full price | 438 | 1.365 / 1.402 | 2.118 / 1.537 | 30.37% / 26.03% |

H means historical signed reports. S means simulated units sold. Both medians are one throughout. For the exact matches, historical P99 and maximum were 7 and 13 compared with 5 and 7 simulated. Exact matches include 438 at full price, one at 10%, 55 at 30% and 15 at 50%. This is a weak basis for validating deep markdown response.

![Matched sales](../reports/stage_06/figures/11_matched.png)

**What explains the gap?** No simulated full-price match was stock constrained. After subtracting each source’s own group-age mean, the count-weighted within-cell variance was 1.707 historical versus 1.211 simulated across 59 cells. Some cells have only one record. Differences vary across groups. At full price, Dresses had variance 3.532 versus 1.965 over 93 rows each. Outerwear had 1.148 versus 1.165 over 96.

Among entities with at least five such observations, the standard deviation of age- and group-adjusted average sales fell from 0.654 to 0.366 for 41 styles and from 0.466 to 0.313 for 31 shops. Including single-observation shops reverses the shop result. On the broader nonnegative full-price release, early and late average deviations correlate at 0.385 for styles and 0.904 for shops with enough observations. Persistent differences merit investigation. Selection and assortment still matter.

**Count distribution.** In 877,245 nonnegative full-price historical records, 56 of 60 group-age cells have variance above mean. The median ratio is 1.749. At launch four of five cells instead show variance below mean. The pilot Poisson rule is a useful baseline but understates spread in several segments. Test conservative product and store variation first. Consider negative binomial only if excess dispersion remains. A single dispersion parameter cannot explain the anomalously low launch zero rate.

![Dispersion](../reports/stage_06/figures/12_dispersion.png)

[Matched quantiles](../reports/stage_06/comparison/matched_distributions.csv) · [Entity comparisons](../reports/stage_06/comparison/entity_variation.csv) · [Full-price dispersion](../reports/stage_06/historical_analysis/regular_nonnegative_dispersion.csv)

## 6.7 | Which improvements matter first?

Before relying on expansion, agree on floor and decay sensitivity checks, below-cost and terminal inventory rules, and acceptable dispersion by segment across seeds. Review the launch anchor, separate product and store variation, and inventory allocation. Keep K and the single price-based promotion response for the pilot. See the [ten recommendations with effort, risks and expected benefits](../reports/stage_06/improvement_recommendations.md).

## 6.8 | Decisions and feature boundaries

| Question | Decision and reason |
|---|---|
| 1. Historical forecasting | **CONDITIONAL GO.** Forecast reported units over supported ages. Agree signed target handling and forecast horizon first. |
| 2. Predictive sensitivity | **CONDITIONAL GO.** Pool comparable groups, test later dates against a simple baseline, and flag prices outside support. No causal identification. |
| 3. Candidate variables | Use known tags, shop, season label, pair age, calendar fields and lagged outcomes. Use reference prices and planned offers only if available at the forecast origin. |
| 4. Leakage | Exclude future sales, full-horizon restock, future receipts, realized future offers, same-week zero flags, revenue, COGS, stock reconstructions and simulation outputs. Fit any aggregate or transform inside each training window. |
| 5. Pilot use | **GO** for mechanics and scenario diagnostics. The assumed −1.5 response cannot validate real customer behaviour. |
| 6. Assumptions to challenge | Tail, assortment and shop differences, stock cover, costs, clearance and return treatment. |
| 7. Full historical panel | **GO** for preparation. The full in-memory weekly transformation and composite keys passed. Only analysis summaries were saved. |
| 8. Synthetic expansion | **NO-GO** pending sensitivity checks and the decisions above. |
| 9. Unsupported requirements | Real price effects, a verified Week 18/23 comparison, realized margin lift, actual online and 180-store coverage, live recommendations and a validated what-if service remain unsupported. |
| 10. Stage 7 | **CONDITIONAL GO** for historical feature preparation after explicit approval. No modeling or policy search was performed. |

The supplied split has a last training launch of 11 November 2019, a first test launch of 6 May 2019 and 503 shared styles. Use expanding observation-time cutoffs with all training labels complete before the forecast origin. Evaluate later sales against last-value and training-only group-age baselines, report MAE and coverage, and define the denominator for signed-unit WAPE in advance. Keep a separate cold-start check.

## Reproduction

From the main Threadline folder on A:, run the following in the existing Python environment.

`python -B -X utf8 notebooks/stage06.py`

The [script](../notebooks/stage06.py) and notebook use the extracted Threadline_Stage_05_Review_Package and sibling visuelle2 folder. Python 3.13.7, pandas 2.3.2, NumPy 2.2.6, PyArrow 25.0.1, Matplotlib 3.11.2, Seaborn 0.13.2 and Pillow 11.3.0 were used. For the notebook use a Jupyter Python kernel with IPython. Run all cells in order from the root or notebooks folder. A rerun refreshes the Stage 6 CSVs, PNGs, recommendations and JSON. The two narrative documents describe this approved snapshot.

The script checks 40 input hashes before and after execution, including the five original files used, Stage 5 pilot outputs, settings and source modules. It writes only Stage 6 reports and figures. Each substage must pass before the next one runs.
