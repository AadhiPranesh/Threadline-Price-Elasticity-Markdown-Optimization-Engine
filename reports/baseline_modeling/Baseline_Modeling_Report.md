# Stage 13 — Baseline Demand Modeling Report (`TL-V7.2-FINAL-01`)

## 1. Executive Summary

Both leak-free baseline benchmarks were trained and evaluated strictly on development data (`TRAIN` + `VALIDATION`, `1,422,060` rows across `130` Monday-aligned calendar weeks). **The official `TEST` split (`426,216` rows; `1,054` unseen styles) remained completely sealed and was never loaded.**

- **Dataset integrity verified:** SHA-256 of `Hybrid_Demand_Modeling_Dataset.parquet` matches `dataset_manifest.json` (`8b36a1966dd3d491ae49a530fdfb99cc0c166afb7fc88ea6ebc67bae252fad44`).
- **Note on column naming:** The actual column name in the frozen parquet is **`lag1_units_sold`** (without an underscore between `lag` and `1`).
- **Official Validation Winner (`2019-05-06` to `2019-07-01`, `181,712` rows):** **`Baseline B (Training-Only Group-Mean Benchmark)`** is the tougher benchmark to beat overall:
  - **Baseline A (Lag-1 + Fallback):** MAE = **`0.9876`**, WAPE = **`99.85%`**, Unit Bias = **`+0.0560`**, % Bias = **`+5.66%`**
  - **Baseline B (Group-Mean Backoff):** MAE = **`0.8521`**, WAPE = **`86.15%`**, Unit Bias = **`-0.1970`**, % Bias = **`-19.92%`**
- **Does `lag1_units_sold` help or hurt on continuing pairs?** Compare Baseline A vs Baseline B on `continuing_pair` in official validation:
  - **Baseline A:** MAE = **`0.9778`**, WAPE = **`102.79%`**, % Bias = **`+8.14%`**
  - **Baseline B:** MAE = **`0.8399`**, WAPE = **`88.30%`**, % Bias = **`-18.92%`**
- **Common-Window Comparison (`2019-05-06` to `2019-07-01`, `9` weeks, `181,712` rows):** Baseline A beat Baseline B in **`0/4`** splits on WAPE.
- **Stage 14 Recommendation: `GO` — Proceed to Stage 14 Elasticity & Demand Modeling**, benchmarking all candidate models directly against **both** Baseline B (for static / cold-start horizon) and Baseline A (for 1-step rolling horizon), with mandatory segmentation by `continuing` vs `cold-start / unseen styles` and `zero_opening_stock` vs `in_stock`.

---

## 2. Integrity, Scope & Leakage Audit

| Check | Result |
|---|---|
| Source release | `TL-V7.2-FINAL-01` |
| Input file | `data/processed/final_preprocessing/Hybrid_Demand_Modeling_Dataset.parquet` (`1,848,276` rows × `21` cols) |
| SHA-256 expected vs actual | **MATCH** (`8b36a1966dd3d491...`) |
| Split counts verified | `TRAIN`: `1,240,348` / `VALIDATION`: `181,712` / `TEST`: `426,216` (sealed) |
| Duplicate `(style_id, store_id, week_id)` in Dev | `0` |
| Forbidden post-decision columns present | `0` |
| Causal check: `lag1_units_sold == prior-week units_sold` | **PASS** (100% exact match within `(style_id, store_id)`) |
| Zero-actual-sum guard | All evaluated overall and segment slices had `sum(units_sold) > 0` (zero undefined WAPE/% Bias flags). |

*Schema & join note:* `product_group_name` is static metadata not stored in the 21-column demand parquet; it was left-joined ONLY from `data/final_dataset/synthetic/dim_product.parquet` on `style_id` (row count invariant, `0` nulls). The exact 21-column physical schema and Dev null counts are exported in `reports/baseline_modeling/demand_schema_check.csv`.

---

## 3. Chronological Evaluation Windows (Complete Calendar Weeks)

All four splits end on `2019-07-01` (the final week of official `VALIDATION`). Every cutoff is an exact Monday boundary with zero overlap between train and evaluation weeks.

| Split | Train Window | Eval Window | Train Rows (%) | Eval Rows (%) | Launch Rows | Unseen Styles |
|---|---|---|---|---|---:|---:|
| `official_train_val` | 2017-01-02 to 2019-04-29 (121 wks) | 2019-05-06 to 2019-07-01 (9 wks) | 1,240,348 (87.22%) | 181,712 (12.78%) | 3,090 | 1 |
| `dev_65_35` | 2017-01-02 to 2018-10-22 (95 wks) | 2018-10-29 to 2019-07-01 (35 wks) | 917,867 (64.54%) | 504,193 (35.46%) | 23,421 | 846 |
| `dev_80_20` | 2017-01-02 to 2019-03-11 (114 wks) | 2019-03-18 to 2019-07-01 (16 wks) | 1,140,110 (80.17%) | 281,950 (19.83%) | 10,349 | 18 |
| `dev_85_15` | 2017-01-02 to 2019-04-15 (119 wks) | 2019-04-22 to 2019-07-01 (11 wks) | 1,206,562 (84.85%) | 215,498 (15.15%) | 5,161 | 5 |

---

## 4. Overall Model Comparison

### A. Full Evaluation Window (Each Split's Own Horizon)

| Split | Model | Eval Rows | Actual Units | MAE | WAPE | Unit Bias | % Bias |
|---|---|---:|---:|---:|---:|---:|---:|
| `official_train_val` | Baseline A (Lag-1 + Fallback) | 181,712 | 179,724 | 0.9876 | 99.85% | +0.0560 | +5.66% |
| `official_train_val` | Baseline B (Group Mean) | 181,712 | 179,724 | 0.8521 | 86.15% | -0.1970 | -19.92% |
| `dev_65_35` | Baseline A (Lag-1 + Fallback) | 504,193 | 509,696 | 1.0109 | 99.99% | +0.0810 | +8.01% |
| `dev_65_35` | Baseline B (Group Mean) | 504,193 | 509,696 | 0.9062 | 89.64% | -0.0379 | -3.75% |
| `dev_80_20` | Baseline A (Lag-1 + Fallback) | 281,950 | 270,791 | 0.9830 | 102.35% | +0.0824 | +8.58% |
| `dev_80_20` | Baseline B (Group Mean) | 281,950 | 270,791 | 0.8914 | 92.81% | +0.0053 | +0.56% |
| `dev_85_15` | Baseline A (Lag-1 + Fallback) | 215,498 | 206,673 | 0.9695 | 101.09% | +0.0650 | +6.78% |
| `dev_85_15` | Baseline B (Group Mean) | 215,498 | 206,673 | 0.8581 | 89.47% | -0.1117 | -11.65% |

### B. Common-Window Comparison (`2019-05-06` to `2019-07-01`, `9` wks, `181,712` rows)

Evaluating all four splits on the **exact same 9-week overlap** removes horizon/seasonality differences and isolates training-window length & staleness:

| Split | Model | MAE | WAPE | Unit Bias | % Bias |
|---|---|---:|---:|---:|---:|
| `official_train_val` | Baseline A (Lag-1 + Fallback) | 0.9876 | 99.85% | +0.0560 | +5.66% |
| `official_train_val` | Baseline B (Group Mean) | 0.8521 | 86.15% | -0.1970 | -19.92% |
| `dev_65_35` | Baseline A (Lag-1 + Fallback) | 0.9875 | 99.85% | +0.0563 | +5.69% |
| `dev_65_35` | Baseline B (Group Mean) | 0.8657 | 87.53% | -0.1732 | -17.51% |
| `dev_80_20` | Baseline A (Lag-1 + Fallback) | 0.9874 | 99.83% | +0.0564 | +5.71% |
| `dev_80_20` | Baseline B (Group Mean) | 0.8557 | 86.51% | -0.1706 | -17.25% |
| `dev_85_15` | Baseline A (Lag-1 + Fallback) | 0.9875 | 99.84% | +0.0562 | +5.68% |
| `dev_85_15` | Baseline B (Group Mean) | 0.8539 | 86.33% | -0.1880 | -19.01% |

---

## 5. Key Diagnostic Breakdowns (Official Validation, Full Eval)

### Continuing Pairs vs Cold-Start Launches & Unseen Styles

| Segment | Rows | Actual Units | A: MAE | A: WAPE | A: % Bias | B: MAE | B: WAPE | B: % Bias |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `continuing_pair` | 178,622 | 169,917 | 0.9778 | 102.79% | +8.14% | 0.8399 | 88.30% | -18.92% |
| `cold_start_launch` | 3,090 | 9,807 | 1.5538 | 48.96% | -37.15% | 1.5538 | 48.96% | -37.15% |
| `seen_style` (Official Val) | 181,696 | 179,687 | 0.9875 | 99.85% | +5.66% | 0.8520 | 86.15% | -19.91% |
| `unseen_style` (Official Val) | 16 | 37 | 2.1273 | 91.99% | +5.31% | 1.5323 | 66.26% | -34.55% |
| `unseen_style` (`dev_65_35` ref.) | 337,894 | 345,314 | 1.0226 | 100.06% | +9.16% | 0.9322 | 91.22% | +4.32% |

### Stock Status & Channel (`official_train_val`, Full Eval)

| Segment | Rows | Actual Units | A: MAE | A: WAPE | A: % Bias | B: MAE | B: WAPE | B: % Bias |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `in_stock` (`opening_stock > 0`) | 130,342 | 166,482 | 1.0871 | 85.11% | -8.53% | 0.9403 | 73.62% | -32.86% |
| `zero_opening_stock` (`== 0`) | 51,370 | 13,242 | 0.7349 | 285.11% | +184.17% | 0.6282 | 243.71% | +142.74% |
| `PHYSICAL` | 174,233 | 172,169 | 0.9866 | 99.84% | +5.69% | 0.8518 | 86.20% | -19.89% |
| `ONLINE` (1 synthetic store) | 7,479 | 7,555 | 1.0113 | 100.11% | +5.08% | 0.8583 | 84.96% | -20.65% |

### Product Group Breakdown (`official_train_val`, Full Eval)

| Product Group | Rows | Actual Units | A: MAE | A: WAPE | A: % Bias | B: MAE | B: WAPE | B: % Bias |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `Topwear` | 89,581 | 90,199 | 0.9955 | 98.86% | +4.85% | 0.8715 | 86.56% | -19.73% |
| `Bottomwear` | 45,199 | 39,871 | 0.9091 | 103.06% | +6.65% | 0.7750 | 87.85% | -16.48% |
| `Dresses` | 39,771 | 44,004 | 1.0843 | 98.00% | +6.24% | 0.9201 | 83.16% | -24.05% |
| `One-piece wear` | 4,155 | 3,416 | 0.8545 | 103.93% | +6.98% | 0.7316 | 88.98% | -12.46% |
| `Outerwear` | 3,006 | 2,234 | 0.8365 | 112.55% | +7.50% | 0.6984 | 93.98% | -18.75% |

### Price-Regime Breakdown (Derived from Pre-Decision `log_relative_price` & `week_of_season`)

| Split | Price Regime | Rows | Actual Units | A: MAE | A: WAPE | A: % Bias | B: MAE | B: WAPE | B: % Bias |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `official_train_val` | `markdown_30` | 99,592 | 110,822 | 1.0505 | 94.40% | +1.91% | 0.8882 | 79.82% | -16.72% |
| `official_train_val` | `markdown_50` | 82,120 | 68,902 | 0.9113 | 108.61% | +11.71% | 0.8082 | 96.33% | -25.06% |
| `dev_65_35` | `regular_price` | 155,563 | 164,900 | 1.0636 | 100.33% | +12.99% | 1.0099 | 95.27% | +28.09% |
| `dev_65_35` | `promo_or_mid_discount` | 619 | 690 | 1.0259 | 92.04% | -0.83% | 0.9337 | 83.76% | +10.25% |
| `dev_65_35` | `markdown_30` | 190,679 | 211,799 | 1.0499 | 94.52% | +1.82% | 0.8948 | 80.56% | -16.07% |
| `dev_65_35` | `markdown_50` | 157,332 | 132,307 | 0.9114 | 108.38% | +11.77% | 0.8173 | 97.18% | -23.78% |

*(Official Validation spans only `markdown_30` and `markdown_50`; `dev_65_35` is shown alongside to cover `regular_price` and `promo_or_mid_discount`.)*

### Five Highest-WAPE Categories for Baseline B (`official_train_val`, Full Eval)

| Category | Rows | Actual Units | A: MAE | A: WAPE | B: MAE | B: WAPE |
|---|---:|---:|---:|---:|---:|---:|
| `short cardigan` | 142 | 100 | 0.8326 | 118.23% | 0.7680 | 109.05% |
| `short coat` | 354 | 264 | 0.8695 | 116.59% | 0.7627 | 102.27% |
| `medium coat` | 698 | 463 | 0.7761 | 117.01% | 0.6643 | 100.14% |
| `capris` | 2,476 | 1,932 | 0.8668 | 111.08% | 0.7561 | 96.90% |
| `printed shirt` | 7,846 | 7,032 | 0.8941 | 99.76% | 0.8503 | 94.87% |

*(All 27 categories across all 4 splits, both windows, and both baselines are saved in `baseline_metrics_segments.csv`.)*

---

## 6. Fallback Tier Usage (`official_train_val`, Baseline A)

| Tier | Rows | Share (%) |
|---|---:|---:|
| `lag1_units_sold` | 178,622 | 98.30% |
| `tier1_category_channel_lifecycle` | 3,090 | 1.70% |
| `tier2_category_channel` | 0 | 0.00% |
| `tier3_global_train_mean` | 0 | 0.00% |

*(Complete fallback counts for all 4 splits × 2 windows × 2 baselines are in `baseline_fallback_usage.csv`.)*

---

## 7. Key Findings & Interpretation

1. **Why Baseline B beats Baseline A dramatically on Official Validation (and on continuing pairs):** Weekly store–SKU sales are sparse count data (`units_sold` is mostly `0`, `1`, or `2`). Copying last week's single noisy count (`lag1_units_sold`) roughly **doubles the error variance** relative to a smoothed category–channel–age mean — even though `lag1_units_sold` has positive correlation (`+0.20`) with `units_sold`.
2. **Stock-status distortion:** On `zero_opening_stock` rows (`opening_stock_units == 0`), **both** baselines severely over-forecast because neither conditions on inventory availability (`16.33%` of Dev rows have `opening_stock_units == 0`, yet only `13.25%` of those sold `>0` units via scheduled mid-week replenishment). Incorporating `opening_stock_units` in Stage 14 should yield massive MAE/WAPE and bias improvements on stock-constrained SKUs.
3. **Horizon & Regime Bias in Official Validation:** Official Validation (`2019-05-06` to `2019-07-01`) contains **only the clearance markdown weeks** (30% and 50% off of `SS19`), whereas training means blend regular, promotional, and markdown weeks at each lifecycle age. Consequently, Baseline B **under-forecasts by `-19.92%`** (`-0.1970` units/row) on Official Validation and by **`-37.15%`** on the `3,090` launch rows entering directly into clearance — compared to `+0.56%` on `dev_80_20` (mixed regular + clearance) and `-11.65%` on `dev_85_15`. On the **common 9-week window**, Baseline B consistently under-forecasts across all four cutoffs (`-17.51%` to `-19.92%`), confirming this is a **clearance-regime effect**, not merely cutoff noise. Note also the offsetting bias across stock status (`in_stock`: **`-32.86%`** vs `zero_opening_stock`: **`+142.74%`**).

---

## 8. Limitations & Methodological Caveats

1. **Realized vs Latent Demand:** Target `units_sold` is capped by available inventory (`opening_stock_units + units_received`). Errors measure realized sales prediction accuracy, not uncensored latent demand.
2. **Pre-decision `opening_stock_units == 0` proxy:** Because `units_received` and `days_out_of_stock` are excluded from the demand parquet, `zero_opening_stock` contains **`30,771`** rows (`13.25%` of zero-opening rows) that still recorded sales (`66,745` units) due to scheduled replenishment arriving before weekly demand.
3. **1-step Rolling vs Multi-Week Static Horizon:** Baseline A uses realized `lag1_units_sold` inside each eval week. In production, predicting `2+` weeks ahead statically cannot use future realized `lag1_units_sold` — it must roll forward recursively. Baseline B requires no future lags and represents a true static horizon benchmark.
4. **Cold-start coverage inside Official Validation:** Official Validation has only **`1`** unseen style (it continues `SS19` into clearance!). The **`dev_65_35`** split captures hundreds of unseen styles and is essential for cold-start sanity checks prior to opening the sealed `1,054`-style `TEST` set.
5. **Synthetic Data Boundary:** All pricing, inventory, and sales quantities come from `TL-V7.2-FINAL-01` simulation (assumed elasticity `−1.5`, fixed W18/W23 markdown schedule). Baseline numbers establish *internal benchmark gates*, not real-world retail performance.

---

## 9. Recommendation for Stage 14 (Elasticity & Demand Modeling)

### **Verdict: `GO` for Stage 14 Development**

- **Primary benchmark to beat (static / cold-start & overall):** **`Baseline B (Training-Only Group-Mean Benchmark)`** (Official Validation WAPE **`86.15%`**, MAE **`0.8521`**; `dev_65_35` unseen-style WAPE **`91.22%`**).
- **Secondary benchmark to report (1-step rolling):** **Baseline A** (Official Validation WAPE **`99.85%`**, MAE **`0.9876`**).
- **Stage 14 entry rules:**
  1. Keep `TEST` (`426,216` rows) sealed until final model selection is frozen.
  2. Report both **Official Validation** (clearance-regime stress test) and **`dev_65_35` / `dev_80_20`** (full-season & cold-start unseen-style test).
  3. Condition explicitly on `opening_stock_units`, `log_relative_price`, `week_of_season`, and `lifecycle_week_index` (avoid stacking redundant price encodings).
  4. Never claim causal real-world elasticity from a simulation whose generator embeds `−1.5` and fixed markdown dates.

---

## 10. Generated Artifacts

- `stage13/baseline_models.py` — reproducible end-to-end modeling script
- `reports/baseline_modeling/baseline_split_summary.csv`
- `reports/baseline_modeling/baseline_metrics_overall.csv`
- `reports/baseline_modeling/baseline_metrics_segments.csv`
- `reports/baseline_modeling/baseline_fallback_usage.csv`
- `reports/baseline_modeling/demand_schema_check.csv`
- `reports/baseline_modeling/Baseline_Modeling_Report.md`
