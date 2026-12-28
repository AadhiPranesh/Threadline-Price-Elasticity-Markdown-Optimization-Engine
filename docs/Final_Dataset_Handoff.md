# Threadline | Final dataset handoff

**Decision — CONDITIONAL GO for simulation review and dataset handoff.** The records are internally consistent. Actual price response, competitive conditions and profit remain unverified. Do not use the simulated outcomes to approve live prices or estimate real elasticity.

## What the project delivers

Threadline wants to understand how discounts affect sales, inventory and gross profit. Visuelle 2.0 was selected because it supplies fashion product attributes, store identifiers and aligned weekly sales and discount histories. Its 106,850 observed style–shop pairs support 1,282,200 historical weeks. The benchmark covers 110 shop codes, fewer than the approximately 180 in the brief.

The [V7 diagram](../er%20diagram/final1.drawio.png) links five dimensions and five facts. The physical source code is retained as store_code. The [independent review](Stage_09_Final_Dataset_Validation.md) covers the keys, sources and limits of all 25 tables.

| Layer | Contents |
|---|---|
| Historical | 5,355 styles, 110 shops, six cohorts, 354 cohort weeks, 1,282,200 signed sales observations, 412,793 matched and 536,973 unmatched receipt events |
| Synthetic dimensions | 5,355 products, 111 stores including online 1000, six seasons, 156 merchant weeks and 12 campaigns |
| Synthetic facts | 1,848,276 rows each for sales, prices and inventory, 55,139 promotion exposures and 393,969 fictional quotes |
| Supporting | Eight tables for assortment, costs, demand rates and factors, season mapping, shared inputs, competitor inputs and outcomes |

Only 30 of 73 business fields have verified original support. The [field audit](../reports/stage_09/attribute_validation.csv) covers 171 table columns including repeated keys. Under v1.0 (pre-stockout enrichment), 159 were complete, nine partially populated and three entirely unavailable; under **v1.1 (current post-`prepare_stockout.py` release)**, **159 are complete, 10 partially populated (`FACT_INVENTORY.days_out_of_stock` has `1,772,488` [95.90%] populated and `75,788` [4.10%] `NULL`) and two entirely unavailable** (historical `dim_season.start_date` and `end_date`). Official historical season boundaries and intra-week daily stockout timing on transition weeks remain unknown.

## How to review the records

The main copy is under data/final_dataset in the A: project. Extract the ZIP to a separate folder for inspection. Keep its relative structure. Start with [CSV previews](../data/final_dataset/samples/), the [dictionary](../data/final_dataset/dataset_dictionary.csv) and [reviewed field notes](../reports/stage_09/attribute_validation.csv). CSV previews are excerpts. The Parquet tables hold all rows.

From the extracted project root, read one season with Python and pandas.

`pd.read_parquet("data/final_dataset/synthetic/fact_weekly_sales/SS17.parquet")` returns 227,926 sales records when pandas is imported as pd. Join the matching price and inventory files on style_id, store_id and week_id within the synthetic layer. Historical and synthetic season labels now coincide. Include layer in keys if combining layers for inspection, and use only historical records for observed model training and evaluation. The assumed merchant dates label a retrospective scenario calibrated using some later observations.

Pass the table directory to read all six partitions. Join campaign exposures with a left join. Select one competitor and market before joining by style and week to avoid multiplying sales. Keep historical and scenario week IDs separate.

## What was checked

The [methodology](Dataset_Generation_Methodology.md) explains the seed-42 scenario. It combines scaled prices, style costs, two campaigns, late markdowns, planned supply and random demand. All 5,373 source files matched. Inventory and demand balances differ by zero units. Synthetic gross profit of INR 1,221,664,309.42 reconciles to the paise.

Read the [limitations](../reports/stage_09/known_issues_review.md) before interpreting that profit. In particular, 136 pairs have some regular offers below assumed cost. Demand after age 11 is extrapolated. Store averages show little variation. [Ten examples](../reports/stage_09/record_traceability.csv) and the [acceptance checklist](../reports/stage_09/final_acceptance_checklist.md) provide a short review path.