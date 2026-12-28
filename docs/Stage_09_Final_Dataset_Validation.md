# Stage 9 | Independent final validation

> **Version v1.1 Correction Note (Stage 10 Closure — 2026-12-16):** Historical v1.0 outputs are preserved in `reports/stage_09/v1_pre_stockout/`. Active `reports/stage_09/` and `data/final_dataset/` metadata now reflect post-`prepare_stockout.py` stockout enrichment (`1,772,488` populated [`95.90%`], `75,788` `NULL` [`4.10%`]) and standardized 5-class provenance lineage (`Original`, `Derived`, `Mixed`, `Synthetic`, `Synthetic-dependent`).

**Technical checks passed. Handoff decision — CONDITIONAL GO for dataset inspection and simulation.** Read the [acceptance checklist](../reports/stage_09/final_acceptance_checklist.md) and [limitations](../reports/stage_09/known_issues_review.md) before relying on the scenario.

## Evidence and scope

The independent scripts in stage09 read the published tables, source CSVs, approval settings and reference manifests. They do not call the Stage 8 generator or change its release. The full command is `python -B -X utf8 -m stage09` from the A: project root. It writes only Stage 9 audit results. Python 3.13.7 with pandas 2.3.2, NumPy 2.2.6, PyArrow 25.0.1 and SciPy 1.16.0 was used.

| Step | Evidence and result |
|---|---|
| 9.1 | [Integrity](../reports/stage_09/source_integrity.json) confirms 5,373 original hashes, all 20 pilot Parquets, 288 Stage 7 files, 912 table links, 436 protected paths, nine implementation hashes and 95 published file hashes. All 65 Parquets decoded. |
| 9.2 | [Entities](../reports/stage_09/entity_validation.csv) and [21 relationships](../reports/stage_09/relationship_validation.csv) passed with zero duplicate keys or broken references. |
| 9.3 | [Field audit](../reports/stage_09/attribute_validation.csv) compares actual Arrow types and null counts to published metadata. Each field has an independent origin rule. |
| 9.4 | [History](../reports/stage_09/historical_reconciliation.json), [inventory](../reports/stage_09/inventory_reconciliation.json) and [finance](../reports/stage_09/financial_reconciliation.json) reconcile. |
| 9.5 | [Gap register](../reports/stage_09/business_requirement_gaps.csv) and descriptive profiles identify outstanding business evidence. |
| 9.6 | [Worked examples](../reports/stage_09/record_traceability.csv) include regular, promotional, both markdowns, zero sales, shortage, loss, online, competitor and historical cases. |
| 9.7 | [Handoff](Final_Dataset_Handoff.md) and [methodology](Dataset_Generation_Methodology.md) explain use and limitations. |
| 9.8 | [Technical result](../reports/stage_09/final_validation.json) and acceptance checklist distinguish release integrity from business readiness. |

The dataset occupies 53,644,820 bytes in 96 files, including the manifest and 25 CSV samples. The Stage 5 combined manifest also lists 20 smoke-test Parquets absent from the consolidated project. These are outside the approved pilot and full-scale dependencies. They could not be verified. The historical consolidation report mentions a C: worktree as its previous source. All required inputs resolve on A: and the audit ran there.

## Schema and documentation corrections

The V7 diagram contains 72 distinct business columns. The approved physical alternate key store_code brings the mapped total to 73. Two detached labels duplicate fields already inside entities. All ten entities and logical types matched. Physical integers use 32 or 64 bits, strings represent text and varchar, INR uses two decimal places, and discount fractions use five. The eight supporting tables preserve audit detail outside V7. Keys are validated by script because Parquet does not enforce relationships.

Stage 3 reports nine direct, 21 derivable, 12 conditional and 31 missing fields. Its reviewed mapping takes precedence over provisional diagram source labels. Examples include recorded receipts with incomplete coverage and a direct source discount whose simulated counterpart follows a policy. Original support remains 30/73, or 41.10%.

Across 171 table-specific columns, under the v1.0 baseline (archived in `reports/stage_09/v1_pre_stockout/`) there were 42 original, 22 derived, 19 synthetic, 85 synthetic-dependent and three unknown labels. Under the **v1.1 Stage 10 standardized lineage** (post-`prepare_stockout.py`), the 171 columns classify as **45 Original, 24 Derived, 8 Mixed, 18 Synthetic, 74 Synthetic-dependent, and 2 Unknown** (within the 73 synthetic V7 fields: `12 Original, 2 Derived, 5 Mixed, 12 Synthetic, 42 Synthetic-dependent`). Original style values in competitor rows identify a synthetic listing association. Mixed store IDs combine 110 original values with 1000. Column labels do not imply every row has the same evidence.

| Field | Missing observations | Explanation |
|---|---:|---|
| Historical season start and end | 6 each | Official boundaries unavailable |
| Panel discount and offer index | 1 each | Missing source discount propagates |
| Panel receipts | 969,178 | No matched record in that week |
| Online city and store_code | 1 each | Inapplicable to store 1000 |
| Product observed, expected, latest_end and raw_ratio | 1,214 each | No eligible evidence. Neutral factor retained |
| Scenario days_out_of_stock (v1.1 current) | 75,788 (4.10%) | 1,772,488 (95.90%) populated (1,671,951 = 0, 100,537 = 7); 75,788 NULL due to missing intra-week timing (was 1,848,276 in v1.0) |

Use the reviewed field audit for the following clarifications. The frozen Stage 8 metadata remains intact.

- Promotion dates are campaign Monday and Sunday, not season boundaries.
- Calibration ages come from source headers. The calibration base is the unadjusted launch mean. Only shared_inputs applies the style factor and late extrapolation.
- Historical identifiers and discounts refer to source values. Synthetic effective discount follows the merchant schedule. All synthetic sales measures are scenario outputs.
- The inventory and financial checks use integer paise after decimal half-up rounding. Only the supporting median retains a third decimal. The season totals file expresses monetary columns in paise.

## Record checks and balances

The [historical trace](../reports/stage_09/historical_trace.csv) follows style 5, store 36, SS17. CSV line 2 in each wide file provides columns 0–11. Column 0 reports one unit on 28 November 2016 with zero discount, so reference and offer index both equal 0.0549442093112735. Restocks line 73185 contributes six units. The following week has three reported units and no matched receipt. No opening stock is inferred.

In the separate scenario, style 2 at store 3 in merchant Week 8 qualifies for the 15% festival. INR 1,071.31 becomes INR 910.61. Opening 11 plus four receipts less two units sold leaves 13. Revenue of INR 1,821.22 less COGS of INR 666.28 gives INR 1,154.94 gross profit.

All 1,848,276 active weeks were checked for launch, calendar, eligibility, price rounding, stock continuity, sales caps and revenue. Count draws were checked against the stored uniform and theoretical distribution. All 393,969 rival quotes reconciled to the three independent tier inputs per active style-week. The 592,715 qualifying source positions reproduced the calibration means and style adjustments. Sorting by age then pair removed floating summation-order differences of at most 1.14 × 10⁻¹³ in expected units. No money tolerance was used.

Supply of 2,542,890 balances 2,092,775 sold and 450,115 remaining. Demand of 2,303,243 balances sales and 210,468 unfilled. Synthetic INR 2,673,537,116.94 revenue less INR 1,451,872,807.52 COGS gives INR 1,221,664,309.42 profit. Stage 9 checked saved values without regenerating the full scenario. Same-seed replay of 41,378 weeks is prior Stage 8 evidence.
