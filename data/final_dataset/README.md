# Threadline TL-V7.2-FINAL-01

Authoritative frozen CSV and Parquet business release. Ready for preprocessing. See reports/dataset_freeze/Dataset_Integration_Report.md from the project root. Preserved historical observations are in historical and historical_csv. Supporting calibration and product_demand_factors retain historical baseline diagnostics only. Rebuild to a new path with python -B -m dataset_release.rebuild <new-stage-directory>. The frozen generator, its archived inputs and the existing schema contract must be available.
