# Threadline — Price Elasticity & Markdown Optimization Engine

Threadline is a fictional fashion retailer. This project estimates how demand changes with price and, in later stages, will recommend a markdown schedule that protects profit while clearing stock.

> **Important:** sales, prices in rupees, costs, stock and promotions are simulated. Elasticities here describe the simulator, not real customers.

## Status

| Stage | Status |
|---|---|
| Dataset release `TL-V7.2-FINAL-01` | Done |
| Preprocessing (Stage 11.1) and EDA (Stage 12) | Done |
| Baseline demand models (Stage 13) | Done |
| Poisson, log–log and LightGBM models (Stage 14) | Done |
| Full-season forecast test | Done; simulated leftover stock is still too high |
| Markdown plan comparison (ten fixed schedules) | Done; best plan depends on a clearance target not yet set |
| Markdown optimizer, API, dashboard, what-if agent | Not started |

## Current result

Official validation (6 May – 7 July 2019), one week ahead, trained without the atypical first season SS17:

| Model | WAPE | Bias |
|---|---:|---:|
| Baseline B (group average) | 82.67% | −28.1% |
| Rolling Poisson (used for elasticity and markdown plans) | 75.05% | +2.0% |
| **Rolling LightGBM (weekly forecasts only)** | **71.67%** | **+1.0%** |

LightGBM forecasts best but credits the week, not the price, for most of the markdown effect, so it is not used to choose discounts. The final test season has not been used. Scores with all seasons, and the reason for leaving out SS17, are in [`reports/elasticity_modeling/`](reports/elasticity_modeling/).

## Where things are

| Folder | Contents |
|---|---|
| `config/`, `stage05/`–`stage10/`, `dataset_release/` | Dataset generation, validation and release code |
| `reports/final_synthetic_refinement/` | Final generator scripts and their report |
| `stage11/`, `stage11_1/` | Preprocessing code |
| `stage13/`, `stage14/` | Baseline and elasticity models |
| `reports/` | Current results for each stage |
| `data/final_dataset/` | Data dictionary, provenance and file hashes (no data) |
| [`docs/MODEL_CARD.md`](docs/MODEL_CARD.md) | Model card: uses, scores, limits and risks |
| `docs/` | Methodology and ER diagram |
| `EDA/EDA_TL-V7.2-FINAL-01.ipynb`, `reports/eda/` | Current EDA |
| `preprocessing/`, other files in `EDA/` | Work on the **earlier release**, kept for history; numbers differ from the current one |
| Tag [`dataset-v1`](https://github.com/AadhiPranesh/Threadline-Price-Elasticity-Markdown-Optimization-Engine/tree/dataset-v1/dataset) | The earlier dataset itself, no longer on `main` |

## Running the models

The current data files are not in this repo. Place these in the same relative paths first:

- `data/processed/final_preprocessing/Hybrid_Demand_Modeling_Dataset.parquet`
- `data/processed/final_preprocessing/Hybrid_Markdown_Optimization_Dataset.parquet` (full-season test and plan comparison)
- `data/final_dataset/synthetic/dim_product.parquet`
- `data/final_dataset/supporting/outcomes/` (over-forecast diagnosis only)

```
pip install -r requirements.txt
python -B stage13/baseline_models.py
python -B stage14/elasticity_models.py
python -B stage14/lightgbm_model.py
python -B stage14/full_season_test.py
python -B stage14/compare_markdown_plans.py
```

The scripts check the demand file against the hash in its manifest. Some older dataset-generation scripts still contain local Windows paths and need editing before they run elsewhere.

## Source data

Based on [Visuelle 2.0](https://www.kaggle.com/datasets/dqhdqmcttdqx/visuelle2). Raw files are not included; check the source's licence before sharing data.
