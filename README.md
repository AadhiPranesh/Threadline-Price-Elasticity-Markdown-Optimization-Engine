# Threadline — Price Elasticity & Markdown Optimization Engine

Threadline is a fictional fashion retailer. This project estimates how demand changes with price and, in later stages, will recommend a markdown schedule that protects profit while clearing stock.

> **Important:** sales, prices in rupees, costs, stock and promotions are simulated. Elasticities here describe the simulator, not real customers.

**Live:** [website](https://threadline-km71.onrender.com) · [API docs](https://threadline-km71.onrender.com/docs). Free hosting: the first visit after a quiet spell takes about a minute.

## Status

| Stage | Status |
|---|---|
| Dataset release `TL-V7.2-FINAL-01` | Done |
| Preprocessing (Stage 11.1) and EDA (Stage 12) | Done |
| Baseline demand models (Stage 13) | Done |
| Poisson, log–log and LightGBM models (Stage 14) | Done |
| Full-season forecast test | Done; simulated leftover stock is still too high |
| Markdown plan comparison (ten fixed schedules) | Done; best plan depends on a clearance target not yet set |
| Price sensitivity checked on later seasons | Done; see `reports/elasticity_modeling/Price_Later_Period_Test.md` |
| Markdown plan per product group (back-test) and recommender API | Done; API and website hosted on Render |
| Wider markdown search (124 schedules), used by the API and dashboard | Done; see `reports/elasticity_modeling/Markdown_Plan_Search.md` |
| Streamlit dashboard | Done; runs locally (the hosted website shows the same results) |
| Website (Three.js): plan, data, model, optimisation, ER diagram, documents | Done; `web/`, served by the API at `/` |
| What-if agent (fixed rules, with an optional AI model to read the question) | Done; `GET /ask` and a box on the dashboard |
| Dockerfile | Done: API and dashboard run in Docker |
| Hosting | Not started |

## Current result

The latest plan comparison keeps SS17 with a flag; see `reports/elasticity_modeling/Markdown_Plan_Comparison.md`. The table below is the earlier model comparison.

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
| `docs/` | Methodology and ER diagram (current: `docs/er_diagram/Threadline_ER_Diagram_Fixed.png`) |
| `api/` | Price and markdown recommender API |
| `dashboard/` | Streamlit dashboard that reads the API |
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
python -B stage14/price_later_test.py
python -B stage14/compare_markdown_plans.py flagged
python -B stage14/search_markdown_plans.py
```

The scripts check the demand file against the hash in its manifest. Some older dataset-generation scripts still contain local Windows paths and need editing before they run elsewhere.

## Running the API

No data files are needed; the API reads the two small files in `api/data/`.

```
pip install -r api/requirements.txt
python -m uvicorn api.main:app --port 8000
```

Then open `http://localhost:8000/docs`.

## Website

Start the API, then open `http://localhost:8000/`. It loads Three.js and fonts from the internet. After the reports change, rebuild its numbers with `python -B web/build_site_data.py` (needs the data files above).

## What-if agent

`GET /ask?q=What if Topwear gets 30% off in week 20?` answers from the tested plans and elasticities only. It recognises set question types (best plan, compare plans, a discount, price sensitivity) and says when it cannot answer. If `GROQ_API_KEY` is set, an AI model (Groq) reads the question first and fixed rules are the backup; every number still comes from the saved results.

## Running the dashboard

Start the API first, then in a second terminal:

```
pip install -r dashboard/requirements.txt
streamlit run dashboard/app.py
```

Set `API_URL` if the API is not at `http://127.0.0.1:8000`.

## Running with Docker

```
docker compose up --build
```

API docs: http://localhost:8000/docs. Dashboard: http://localhost:8501. Stop with `docker compose down`.

## Source data

Based on [Visuelle 2.0](https://www.kaggle.com/datasets/dqhdqmcttdqx/visuelle2). Raw files are not included; check the source's licence before sharing data.
