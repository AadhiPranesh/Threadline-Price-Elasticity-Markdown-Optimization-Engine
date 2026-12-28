# Model card: Threadline demand and price elasticity models

| | |
|---|---|
| Project | Threadline Price Elasticity & Markdown Optimization Engine |
| Author | Aadhi Pranesh S S, Tailwyndz Propel |
| Card date | 28 December 2026 |
| Data release | `TL-V7.2-FINAL-01` (simulated) |
| Status | Development. Not deployed. Final test season not yet used. |

> **All sales, rupee prices, costs, stock and promotions are simulated.** These models describe the simulator. They are not evidence about real shoppers.

## Which model to use

| Task | Model |
|---|---|
| Forecast next week's sales under the current markdown rule | **Rolling LightGBM** |
| Estimate price elasticity by product group | **Poisson** |
| Compare markdown schedules | **Rolling Poisson** inside the season simulator |
| Comparison only, not recommended for use | Log–log Ridge, Baseline A, Baseline B |

## Models

All models predict `units_sold` for one style in one store in one week.

| Model | Description |
|---|---|
| Baseline A | Last week's sales; a group average for new launches |
| Baseline B | Training average by category, channel and product age |
| Poisson | Poisson regression with a log link and one price slope per product group |
| Log–log Ridge | Ridge regression on `log(1 + units)`, converted back to units |
| LightGBM | Boosted trees with a Poisson objective; a lower price can never reduce predicted sales |

Poisson, Ridge and LightGBM each have two versions:

- **Static:** price, category, channel, color, fabric, region, season type, product age and week of season. LightGBM also receives product group as an input.
- **Rolling:** the static inputs plus opening stock and last week's sales, discount, days out of stock and competitor price. It forecasts one week ahead.

Values known only after the week ends (closing stock, revenue, returns, deliveries) are never inputs. Neither are the simulator's own demand or elasticity settings.

## Data

| Split | Weeks starting | Rows | Use |
|---|---|---:|---|
| Training | 2 Jan 2017 – 29 Apr 2019 | 1,240,348 | Fitting |
| Validation | 6 May – 1 Jul 2019 | 181,712 | Comparing models |
| Test | 8 Jul – 30 Dec 2019 | 426,216 | Sealed; not used |

- Forecast models leave out SS17, the first simulated season, because its stock and clearance sales are not typical. That leaves 1,012,422 training rows. Scores with SS17 are also published.
- Elasticity estimates use all training seasons. Leaving out SS17 changes them by less than 0.03.
- Product identities and price anchors come from [Visuelle 2.0](https://www.kaggle.com/datasets/dqhdqmcttdqx/visuelle2). Its licence terms still need to be confirmed.

## Forecast results

Validation, trained without SS17. WAPE is total absolute error divided by total sales; lower is better.

| Model | MAE | WAPE | Bias |
|---|---:|---:|---:|
| Baseline A | 0.9880 | 99.90% | +5.6% |
| Baseline B | 0.8177 | 82.67% | −28.1% |
| Log–log Ridge, static | 0.8349 | 84.41% | −3.0% |
| Poisson, static | 0.8075 | 81.65% | +2.4% |
| LightGBM, static | 0.8044 | 81.33% | +1.5% |
| Log–log Ridge, rolling | 0.7692 | 77.77% | −1.8% |
| Poisson, rolling | 0.7423 | 75.05% | +2.0% |
| **LightGBM, rolling** | **0.7088** | **71.67%** | **+1.0%** |

The order of the rolling models is the same on three other time splits.

### By segment (rolling models)

| Segment | Rows | Poisson WAPE | Poisson bias | LightGBM WAPE | LightGBM bias |
|---|---:|---:|---:|---:|---:|
| Topwear | 89,581 | 74.0% | +2.5% | 69.9% | +0.2% |
| Bottomwear | 45,199 | 78.2% | +1.0% | 75.7% | +1.3% |
| Dresses | 39,771 | 73.2% | +1.7% | 70.0% | +1.3% |
| One-piece wear | 4,155 | 83.4% | +9.8% | 82.1% | +11.8% |
| Outerwear | 3,006 | 86.2% | −5.4% | 86.8% | +4.3% |
| 30% markdown | 99,592 | 73.2% | +1.9% | 71.5% | +0.9% |
| 50% markdown | 82,120 | 78.0% | +2.2% | 72.0% | +1.3% |
| No opening stock | 51,370 | 153.8% | +19.4% | 125.1% | +9.5% |
| Styles not seen in training* | 337,894 | 78.8% | +1.2% | 76.7% | +0.8% |

*From the 65/35 development split, because validation has only one unseen style. All 1,054 test styles are unseen.

### Full season

Rolling Poisson was also run for 26 weeks on its own simulated sales and stock:

| Error | AW18 | SS19 |
|---|---:|---:|
| Total units | −2.2% | −0.6% |
| Gross profit | −2.1% | −0.1% |
| Leftover stock | +50% | +25% |

## Elasticity results

An elasticity of −1.5 means a 1% higher price goes with about 1.5% fewer units.

| Group | Main estimate (95% interval) | Promotion weeks only (95% interval) | Simulator setting |
|---|---:|---:|---:|
| Topwear | −1.88 (−1.91, −1.85) | −1.95 (−2.19, −1.73) | −1.8 |
| Bottomwear | −1.46 (−1.49, −1.42) | −1.42 (−1.74, −1.13) | −1.4 |
| Dresses | −1.61 (−1.65, −1.58) | −1.32 (−1.63, −1.00) | −1.6 |
| Outerwear | −1.28 (−1.32, −1.23) | −1.60 (−2.12, −1.13) | −1.1 |
| One-piece wear | −1.35 (−1.48, −1.24) | −1.89 (−3.33, −1.15) | −1.3 |

The simulator setting was used only as a check after fitting. The main intervals are too narrow, because every style is marked down in the same weeks and there are only five training seasons.

## Assessment success criteria

| Criterion | Status |
|---|---|
| Price sensitivity checked on later periods, with error against a simple baseline | **Met for forecast error.** Validation WAPE is 75.05% for rolling Poisson against 82.67% for Baseline B. The elasticities themselves cannot be tested on validation, which has only two discount levels. |
| Recommended markdown plan beats the current rule on season margin in a back-test | **Partly met.** In the simulator, several gentler plans earn more gross profit: for example, a three-step plan earns 12–13% more but leaves about 13% more stock. No plan is recommended yet, because the clearance target is not set. |

## Do not use these models to

- set prices for a real business;
- choose discounts with LightGBM. It gives the week, not the price, most of the credit for markdown sales, and its price effect is only about a fifth to a third of Poisson's;
- forecast one style in one store precisely. WAPE at that level is above 70%;
- predict exact leftover stock. The simulator overstates it;
- measure full customer demand. The target is sales, which stock limits.

## Main risks

1. **Price and time move together.** Every style is 30% off in weeks 18–22 and 50% off in weeks 23–26. The main estimate assumes demand would otherwise change smoothly through those weeks.
2. **Other markdown schedules never occurred in the data,** so plan comparisons depend on the elasticity estimates. They were tested from half to double those estimates.
3. **Validation was used many times,** both to compare models and to find the SS17 problem. Its scores are slightly favourable. Only the sealed test season can give a clean final score.
4. **Small groups are uncertain.** Outerwear and One-piece wear have few rows.
5. **Fairness:** the data has no customer information. Results by region or store should not be used, because the geography is simulated.

## Before any deployment

- Agree the clearance target, the value of unsold stock and the lowest price.
- Freeze the method, then score it once on the test season.
- Refit and check bias by product group and discount level after each new season.
- Replace simulated prices, costs and stock with real records.

## Reproduce

```
pip install -r requirements.txt
python -B stage13/baseline_models.py
python -B stage14/elasticity_models.py
python -B stage14/lightgbm_model.py
python -B stage14/full_season_test.py
python -B stage14/compare_markdown_plans.py
```

The data files are not in the repository. Random seed: 42. Detailed reports are in `reports/elasticity_modeling/`.
