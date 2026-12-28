# Stage 8 | Full-scale data generation

## What the release contains

The [dataset](../data/final_dataset/) has three layers. Historical records describe the supplied Visuelle 2.0 release. Synthetic records describe one simulated retailer in India using seed 42. Supporting records explain how the scenario was made. Keep their week IDs and money measures separate.

| Step | Completed work | Check |
|---|---|---|
| 8.1 | Confirmed V7, source, earlier outputs, dependencies and [settings](../config/stage_08.json) | 5,373 source files and 436 protected files matched their SHA-256 values |
| 8.2 | Reshaped all 12 historical positions per pair | 1,282,200 observations round-tripped to source |
| 8.3 | Built products, stores, dates and demand inputs | 5,355 styles, 110 physical stores and one online store. Original pilot geography and style costs matched |
| 8.4 | Assigned launches and scaled prices for observed pairs and online styles | 112,205 pairs produced 1,848,276 active weeks |
| 8.5 | Assigned costs, campaigns and competitors | One cost per style, 12 campaigns and three quotes per active style-week |
| 8.6 | Fixed supply, drew demand and limited sales to availability | 210,468 units unfilled, 450,115 left |
| 8.7 | Linked V7 facts and calculated amounts | Quantities and money reconciled |
| 8.8 | Checked written data before publication, then verified the release | 65 Parquet files. Exact replay on 41,378 weekly rows in smaller, reversed batches across all seasons |

## Historical layer

The two wide files sales.csv and price_discount_series.csv match on external_code and retail. Each pair has 12 positions numbered 0 to 11. The panel retains release information, signed sales, price indices, dates and season codes. The offer index is the reference index multiplied by one minus the discount. The missing discount for style 4613 at store 102, age 0 leaves the offer unknown. There are 477,680 zero and 3,386 negative sales observations. A negative count alone does not identify a return.

| Historical table | Rows | Meaning |
|---|---:|---|
| dim_product | 5,355 | Source category, color and fabric by style |
| dim_store | 110 | Physical identifiers including 0 |
| dim_season | 6 | Source codes. Official boundaries unknown |
| dim_season_week | 354 | Observed calendar weeks within source cohorts |
| panel | 1,282,200 | One released style, store and lifecycle week |
| receipt_events | 412,793 | Recorded events on released pairs |
| unmatched_receipts | 536,973 | Events with no released pair. Retained separately |

Of 949,766 restock rows, 86,784 precede launch, 313,022 align within the window, 12,987 follow it and the rest have no matching pair. The assumed ISO week starts Monday. Only matched in-window quantities are summed into the panel. Missing receipts remain null in 969,178 weeks. Historical stock, daily availability, unit costs, INR amounts, campaigns and rival quotes cannot be inferred from these files.

## Scenario calendar and assortment

| Source | Scenario | Pairs including online | Active weekly rows |
|---|---|---:|---:|
| SS17 | SS17 | 13,849 | 227,926 |
| AW17 | AW17 | 16,594 | 271,891 |
| SS18 | SS18 | 16,732 | 275,060 |
| AW18 | AW18 | 18,803 | 309,289 |
| SS19 | SS19 | 20,530 | 337,894 |
| AW19 | AW19 | 25,697 | 426,216 |

Six assumed 26-week seasons use the original IDs from 2 January 2017 through 5 January 2020. The week beginning 31 December 2018 is outside the scenario. Each source style belongs to one cohort. We retained all 106,850 observed physical pairs once and added 5,355 style placements at online store 1000. The online store has no city or source code. Its demand multiplier is 1.0. Indian geography is fictional.

Each pair draws a launch week uniformly from 1 to 20. Only weeks from launch through Week 26 exist, giving 27 minus launch week rows per pair. A global week ID runs from 1 to 156. Merchant week resets to 1 each season. Lifecycle age starts at 0 when that pair launches. Online placements account for 88,296 weekly rows.

## Tables and joins

| V7 table | Rows | How to use it |
|---|---:|---|
| dim_product | 5,355 | Look up product group and unit cost by style_id |
| dim_store | 111 | Look up channel and location by store_id |
| dim_season | 6 | Scenario dates by season_id |
| dim_season_week | 156 | Map week_id to calendar dates and season_id |
| dim_promotion | 12 | Campaign names and dates by promo_id |
| fact_weekly_sales | 1,848,276 | Units and INR amounts per active pair-week |
| fact_price_history | 1,848,276 | Regular and offered prices per active pair-week |
| fact_inventory | 1,848,276 | Opening, movements and closing per active pair-week |
| fact_promotion_style | 55,139 | Eligible pair-weeks linked to promo_id |
| fact_competitor_price | 393,969 | One quote per style, week, competitor and market |

Join weekly sales, prices, inventory, shared_inputs and outcomes on **style_id, store_id, week_id** together. Left join campaign exposures to keep regular weeks. The 131,323 active style-weeks each have three competitor quotes. Select one competitor and market or aggregate by style and week before joining to sales. Joining all three directly would triple sales totals.

Supporting tables contain assortment (112,205), cost_inputs (5,355), product_demand_factors (5,355), calibration (60), season_mapping (6), shared_inputs and outcomes (1,848,276 each), and competitor_inputs (393,969). Link competitor inputs using comp_price_id. The [dictionary](../data/final_dataset/dataset_dictionary.csv) and [provenance](../data/final_dataset/attribute_provenance.csv) describe every field.

## How the numbers work

1. Multiply each physical price index by 19,498.07 and round half up to two decimals. Online uses the rounded median across that style's physical shop prices. Multiply the unrounded median of those two-decimal prices by one triangular cost ratio per style and round half up to get unit cost. The 27 categories map to five groups. Maxi under Dresses and cardigans under Outerwear remain provisional.
2. Use Week 8 for a 15% campaign on Topwear and Dresses, Week 14 for 10% on the other groups. Eligible active pairs in both channels receive seven days of exposure. Apply 30% in Weeks 18–22 and 50% in Weeks 23–26, including late launches. Apply a single discount to regular price and round half up.
3. Competitors A, B and C use stable style references in budget, mid-range and premium bands. Their discounts are independent of our schedule. These fictional quotes have no effect on demand.
4. Reuse the approved group rates and age factors for ages 0–11. Multiply base demand by the bounded style multiplier. There is no store adjustment. From age 12, multiply the prior age factor by 0.90 with a minimum of 0.10.
5. Before drawing demand, plan eight weeks of adjusted base demand at launch and two weeks at each of ages 4 and 8 if active. Round each quantity up. Expected demand is adjusted base × age factor × (offer / regular price) raised to −1.5 × campaign multiplier 1. Launch uses Poisson, later weeks use NB2. The price response is an assumption.
6. Receipts arrive before sales. Sell the smaller of demand and available units. Carry the balance into the next week. Unfilled units equal demand less sales. Returns and other movements are zero by assumption. Daily stockout duration stays unknown.
7. Net units are sold units less returns. Multiply net units by offered price for revenue and by unit cost for cost of goods sold (COGS). Gross profit equals revenue less COGS. Divide gross profit by revenue only where revenue is positive.

## Records you can check

The first [historical panel sample](../data/final_dataset/samples/historical/panel.csv) shows style 1 at store 3, SS17, on 5 December 2016. It reports three units, discount 0.17 and an offer index of about 0.045604. No receipt is recorded for that week.

| Scenario style / store / global week | Merchant week and age | Regular → offer (INR) | Opening + receipts − sold = close | Demand | Revenue − COGS = gross profit (INR) |
|---|---|---:|---|---:|---|
| 955 / 1 / 30 | AW17 W4, age 0 | 856.96 → 856.96 | 19 + 0 − 2 = 17 | 2 | 1,713.92 − 524.52 = 1,189.40 |
| 1998 / 55 / 77 | SS18 W25, age 12 | 1,500 → 750 | 9 + 0 − 2 = 7 | 2 | 1,500 − 1,081.74 = 418.26 |
| 4 / 6 / 7 | SS17 W7, age 0 | 321.09 → 321.09 | 12 + 0 − 0 = 12 | 0 | 0 − 0 = 0 |

Style 4 illustrates why an offer below cost may produce no realized loss. The regular price is below the assumed cost of INR 417.84, but no units sold that week. A separate [competitor sample](../data/final_dataset/samples/synthetic/fact_competitor_price.csv) shows competitor A quoting INR 742.38 for style 955 on 10 July 2017 in market IN.

## Checks and interpretation

- Supply balances at 1,662,909 initial units + 879,981 receipts = 2,092,775 sold + 450,115 remaining. Total demand of 2,303,243 equals sales plus 210,468 unfilled. Sell-through is 82.30%.
- INR 2,673,537,116.94 revenue less INR 1,451,872,807.52 COGS gives INR 1,221,664,309.42 gross profit and 45.69% gross margin. These are scenario results. They exclude operating expenses and any end-of-season write-down.
- Across 171 table columns, 42 are original, 22 derived, 19 synthetic, 85 synthetic-dependent and three unknown. The count includes repeated keys across tables. The earlier evidence assessment remains 30 of 73 mapped business attributes. The three unknown fields are historical season start and end dates and simulated days out of stock.

The [comparison](../reports/stage_08/statistical_comparison.csv) uses all 1,774 active weeks of the recommended Stage 7 seed-42 pilot and all 1,848,276 active weeks here. Each row receives equal weight for weekly measures. Standard deviations across entities give each entity equal weight. Dispersion uses population denominators.

| Measure | Stage 7 | Stage 8 |
|---|---:|---:|
| Mean weekly sales / variance | 1.138 / 2.573 | 1.132 / 2.408 |
| Zero sales | 47.29% | 46.47% |
| Mean demand / variance / maximum | 1.237 / 3.001 / 15 | 1.246 / 2.922 / 34 |
| Standard deviation of style means / store means | 0.713 / 0.658 | 0.288 / 0.082 |
| Extrapolated weeks at floor | 124 of 559 | 169,491 of 587,247 |
| Mean discount | 21.33% | 21.35% |
| Regular price range, INR | 642.61–5,572.59 | 213.92–11,141.75 |
| Competitor price mean / standard deviation, INR | 1,880.11 / 1,091.87 | 1,548.40 / 740.10 |
| Mean opening / closing stock | 9.176 / 8.518 | 8.872 / 8.216 |
| Unfilled share / sell-through | 8.02% / 81.31% | 9.14% / 82.30% |
| Remaining units per pair | 4.296 | 4.012 |

The larger assortment includes a wider range of shop references. A different mix of styles and more observations per store can reduce the spread of averages. No explicit store effect was applied. The floor affects 28.86% of extrapolated weeks, up from 22.18%. Demand after the first 12 ages has no direct historical validation.

There are 52,029 below-cost offers across 1,301 styles. The 50,685 units sold below cost generated a gross loss of INR 3,965,299.77, included in the overall profit. Of these offers, 48,036 were at 50% off, 2,730 at 30%, 57 at 15%, 83 at 10% and 1,123 at regular prices. No prices or costs were changed to hide losses.

**Recommendation for Stage 9 — CONDITIONAL GO pending review.** Review the low regular prices versus style costs, later-age floor, variation between stores and styles, and the coexistence of unsold stock with unmet demand. Keep the scenario separate from evidence about actual shoppers. No further stage is running.

## Inspection and reproduction

The [25 CSV previews](../data/final_dataset/samples/) and [entity counts](../reports/stage_08/entity_row_counts.csv) are the quickest way to inspect values. Each large table has one file per season. For example, in Python use `pandas.read_parquet("data/final_dataset/synthetic/fact_weekly_sales/SS17.parquet")` to load the first cohort.

Run commands from the main project folder on A. The recorded environment used Python 3.13.7, NumPy 2.2.6, pandas 2.3.2, SciPy 1.16.0, PyArrow 25.0.1 and psutil 7.2.2.

| Purpose | Command |
|---|---|
| Read-only verification of the current release | `python -B -X utf8 -m stage08 --verify` |
| Fresh generation in an unpublished workspace only | `python -B -X utf8 -m stage08` |

A fresh build needs identical source data, Stage 5–7 inputs and reports, Stage 8 code, settings and the [preflight record](../reports/stage_08/preflight.json). Preserve line endings. Verify after generation. The build protects an existing release. It stages under data/.stage_08_build and renames that directory after checks pass.

The [validation report](../reports/stage_08/validation.json) records the build checks. Verification checks source and implementation hashes, published files, schema and row counts. The [storage report](../reports/stage_08/storage_summary.json) records 96 files occupying 53,644,573 bytes (51.16 MiB), including 53,540,231 bytes of Parquet. Allow extra space for reports and memory for one cohort. Compressed disk size does not predict RAM use.
