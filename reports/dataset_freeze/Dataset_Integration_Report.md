# Threadline dataset integration and freeze

Release **TL-V7.2-FINAL-01** is canonical at `data/final_dataset`. CSV business data lives in `synthetic_csv`. Typed Parquet lives in `synthetic`. The existing V7 business schema and partition layout are retained. The two pricing markdown steps remain 30% in weeks 18–22 and 50% in weeks 23–26.

- 10 business entities, 73 attributes and 5,984,422 records across the entities.
- 1,848,276 weekly keys each in sales, inventory and price history. Physical weeks total 1,759,980. Online weeks total 88,296.
- 5,355 styles, 111 stores, 156 merchant weeks and 6 seasons. The final schedule has 11 campaign definitions including three suppressed by markdown precedence, 39,986 active promotion rows and 393,969 competitor quotes.
- The split dates are unchanged. Train / validation / test counts are 1,240,348 / 181,712 / 426,216. The boundaries are May 6 and July 8, 2019.
- All 35 business file pairs pass exact Arrow equality. The converter from stage08/prepare_stockout.py applies each existing logical schema. Decimal prices and money reconcile exactly at the schema precision. Nullable inventory durations remain nullable.
- Original panels, receipt tables, historical CSVs, previews and archive match the rollback release by SHA-256. Stage 9 reconciled 1,282,200 signed weekly records, 106,850 pairs and 949,766 receipt rows.

## Verification

The candidate entered staging with 97 PASS, 3 WARN and 0 FAIL. The complete replay produced all 38 original candidate CSV and documentation files byte-for-byte. It also exported the 12 current weekly supporting partitions for demand, profits, supply and random-state diagnostics. The draw and replenishment policies were used as approved. The legacy calibration and style-factor tables remain as historical baseline diagnostics. Business Parquet, sample previews, synthetic.zip, dictionaries and manifest were synchronized.

The freeze gates recorded 200 PASS, 9 warnings, two externally unverifiable quantities and one inapplicable legacy diagnostic, with zero failures. Stage 10 checks ran against staged data. Its old fixed age receipts, two-promotion template, uniform elasticity and independent NB quantile rules were replaced in the validation adapter by the approved campaign, inventory and demand contracts. Exact replay verified dynamic deliveries and demand. The previous report's deployment warning is resolved at the dataset layer. Causal elasticity and incomplete external offer coverage remain documented limitations. Other cautions include synthetic costs, below-cost prices, the modeled merchant calendar, extrapolated ages, zero-sales levels and 151,925 unknown stockout durations.

## Consumers and reproduction

Stage 11 and Stage 11.1 read the canonical facts and metadata. The two Stage 11.1 validation entry points accept the new manifest and check partial-week effective discounts and event overlap. The configured predictor allowlist and split definitions are unchanged. Only the read-only input contract was run. Existing artifacts under data/processed and reports/final_preprocessing are derived from prior data and are superseded for this release. The EDA notebook, the lifecycle notebook, Stage 8 exports, Stage 9 and 10 reports and packages, and experiment scripts under reports also reference or describe earlier releases. Archived reports and scripts with fixed benchmark expectations stay version-specific. Earlier synthetic_lifecycle, dynamic_replenishment, production_integration and retail_realism_revision candidates are superseded. The final_synthetic_refinement candidate remains the frozen replay reference.

From the project root, use `python -B -m dataset_release.rebuild <new-stage-directory>`. It invokes the final validated generator with an export-only hook, preserves the original history, reconstructs the current support, and runs the release validation. The frozen inputs include the prior retail_realism_revision candidate and production_integration historical and assortment references. The business outputs reproduced exactly in staging. See Dataset_Manifest.csv for the shipped byte hashes.

## Rollback

The full previous directory is at `backups/before-TL-V7.2-FINAL-01/final_dataset` with its SHA-256 manifest beside it. Stop readers, move the current canonical folder to an empty sibling, and move this full backup back to data/final_dataset. Restore the two saved Stage 11.1 validator files from the same backup folder if rolling back the whole integration. Verify the restored hashes against previous_manifest.csv. The original CSV-only backup at reports/final_synthetic_refinement/integration_backup also passed all 38 member hashes. Keep CSVs and Parquet together when restoring.

Ready for preprocessing.
