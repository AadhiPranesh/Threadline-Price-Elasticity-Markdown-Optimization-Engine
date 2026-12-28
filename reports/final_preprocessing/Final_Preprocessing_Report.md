# Threadline preprocessing handoff

**GO for EDA regeneration** using the outputs derived from TL-V7.2-FINAL-01. All validation gates passed. The current EDA notebook contains assertions for the earlier campaign schedule. Its promotion diagnostics need the frozen release's exposure logic when EDA is regenerated.

## Outputs and splits

- Hybrid demand has 1,848,276 rows and 21 fields. It includes 14 allowlisted predictors and stock-constrained units sold as the target.
- Hybrid markdown has 1,848,276 rows and 82 fields. It retains pricing, stock, realized outcomes, planning constraints and diagnostics. Current-week realized columns serve evaluation and constraints only.
- The chronological splits contain 1,240,348 training rows, 181,712 validation rows and 426,216 test rows. All synthetic keys were retained. Validation starts May 6, 2019 and testing starts July 8, 2019.
- The separately published historical reference passes full observed-panel parity over 1,282,200 keys, so regeneration was unnecessary. Its signed reports, receipt nulls and missing discount remain intact.

## Feature treatment and verification

Campaign exposure uses one optional weekly join with exact inclusive overlap days. The weekly effective cut equals event depth times exposure days divided by seven. Calendar markdowns remain 30% and 50% from Weeks 18 and 23. The ledger checks reconcile frozen scenario requests, stock caps, unfilled units, dynamic deliveries, opening allocation and gross profit. Simulated elasticity, requests and realized demand diagnostics are outside the predictive projection. Current receipts are inventory context. Lagged features use the preceding week within the same style and store, with no first-week fill.

The output schemas and row counts match the prior published hybrid files. Preprocessing_Change_Summary.json lists columns with changed values from the frozen scenario. Ordered identifiers, lifecycle indices, dates, season membership and assigned splits are identical. CSV companion files round-trip exactly through the output Arrow schema. All canonical input payload hashes were checked again after processing.

## Interpretation

Validation counts are {'PASS': 53, 'WARNING': 4, 'NOT VERIFIED': 1}. Of 891,590 zero-sales weeks, 260,586 had no available supply. Sales were capped below simulated requests on 199,514 rows. Inventory duration is unknown on 151,925 rows. Missing promotion values identify weeks with no scheduled exposure. Offline geography, cost and INR prices are modeled. Clearances follow common merchant-week boundaries and store behaviour is synthetic. The historical and scenario calendars serve separate purposes. Historical observations and promotion references support descriptive EDA. They do not establish causal price elasticity or achieved campaign discounts.

The build ran Stage 11.1 and this handoff exporter in staging. The prior output directories and validator sources are retained in the project backup. EDA and model implementation remain separate stages.

## Reproduce and roll back

Run stage11_1/final_preprocessing.py for the validated Parquet build. Run stage11_1/complete_preprocessing.py with the new data directory, new reports directory and archived prior data directory to refresh CSV companions and handoff evidence. The comparison uses the archive only after the new Parquet files are built.

Before this release was installed, the previous data and reports were archived under backups/preprocessing-before-TL-V7.2-FINAL-01 as data and reports. The backup also includes the prior final_preprocessing.py. Restore those together if rolling back preprocessing independently of the frozen dataset. Archive verification tooling under stage11_1 continues to describe its original older release.
