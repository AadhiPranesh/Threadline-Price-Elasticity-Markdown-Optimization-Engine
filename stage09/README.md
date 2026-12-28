# Threadline | Dataset handoff

**CONDITIONAL GO for simulation and inspection.** All money, demand, stock, campaigns, competitor offers and Indian locations in the synthetic layer describe an assumed scenario. The supplied historical layer preserves signed observations. No real price-response estimate is provided.

1. Extract this archive into its own directory. Keep all paths together. Open docs/Final_Dataset_Handoff.md first.
2. Browse data/final_dataset/samples and reports/stage_09/record_traceability.csv in a spreadsheet viewer. The full tables are Parquet.
3. Read docs/Dataset_Generation_Methodology.md and reports/stage_09/known_issues_review.md. For campaign dates and calibration formulas, prefer reports/stage_09/attribute_validation.csv over the preserved Stage 8 metadata.
4. From the extracted root, run `python -B stage09/verify_package.py` to check the archive contents after extraction. This uses the standard library. It does not need Visuelle or the old pilot. For a ZIP check, pass the archive path as an additional argument. Compare the ZIP digest with the separate SHA-256 supplied by the sender.

## Full project requirements

The compact package is sufficient to inspect the release and check the bundled hashes. The full source audit and fresh generation use additional project files. Keep the following available separately at the main A: project root.

- Original visuelle2 tree matching reports/stage_08/source_integrity.json. Do not copy it into the handoff ZIP.
- Byte-identical earlier stage files listed in reports/stage_08/preflight.json under protected, including the historical and simulation pilots, the Stage 7 candidate tree and older reports. The approved Stage 7 seed-42 table references are specified by config/stage_08.json under pilot. Earlier smoke datasets were absent and are optional.
- Python 3.13.7, numpy 2.2.6, pandas 2.3.2, scipy 1.16.0 and pyarrow 25.0.1. The preflight environment also contained psutil 7.2.2. No C: worktree is needed.

From the complete project, run `python -B -X utf8 -m stage09` for independent validation, writing only Stage 9 reports. The saved Stage 8 verifier is `python -B -X utf8 -m stage08 --verify`. A full build command, `python -B -X utf8 -m stage08`, is for a fresh unpublished workspace with the protected inputs only. It is unnecessary for inspection. Do not run a build over this release.

The dataset manifest covers the release except itself. HANDOFF_SHA256.json covers every other ZIP member. Private study notes, other pilots and original source files are intentionally omitted.
