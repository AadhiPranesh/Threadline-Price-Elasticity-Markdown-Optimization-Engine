# Stage 14 — Price Elasticity and Demand Models (`TL-V7.2-FINAL-01`)

Models: Poisson regression (log link) and log–log Ridge. LightGBM is compared separately in `LightGBM_Comparison.md`.
The test split (426,216 rows) was not used for fitting, scoring or model choice.

**Training versions.** Every forecast model and baseline is fitted twice: without SS17 (the working version) and on all seasons (for comparison). Both are scored on the same rows. SS17 is left out because its stock and clearance sales are not typical; see `Overforecast_Diagnosis.md`. The dataset itself is unchanged.

## 1. Main results

1. **Rolling Poisson is the best of the regression models.** Without SS17, its validation WAPE is **75.05%** with a bias of +2.0%. With all seasons it was 77.90% and +11.4%. It beats the other models in this report on all four splits in both versions. LightGBM forecasts better still (71.67%), but its price effect is not usable for choosing discounts.
2. **The fair score to beat is now 82.67%.** Baseline B also improves without SS17, from 86.15%. The gain over Baseline B is 7.6 points without SS17 and 8.2 points with all seasons.
3. **Static Poisson is only slightly better than Baseline B on validation:** 81.65% against 82.67% without SS17. It cannot see stock.
4. **Calendar controls decide the elasticity result.** Without them, four of five groups show sales rising with price. With them, all five groups are between −1.28 and −1.88.
5. **These are simulator results.** They show the method can recover a price effect built into the data. They are not evidence about real customers.

## 2. Forecast comparison (each split's full evaluation window)

WAPE (%), lower is better:

| Split | Training | Baseline A | Baseline B | Poisson static | Log–log static | Poisson rolling | Log–log rolling |
|---|---|---:|---:|---:|---:|---:|---:|
| `official_train_val` | **Without SS17** | 99.90 | 82.67 | 81.65 | 84.41 | **75.05** | 77.77 |
| | All seasons | 99.85 | 86.15 | 88.31 | 90.76 | 77.90 | 81.37 |
| `dev_65_35` | **Without SS17** | 99.96 | 85.69 | 82.32 | 84.31 | **77.35** | 79.62 |
| | All seasons | 99.99 | 89.64 | 86.42 | 87.69 | 79.01 | 80.96 |
| `dev_80_20` | **Without SS17** | 102.33 | 88.83 | 84.40 | 85.88 | **79.44** | 80.81 |
| | All seasons | 102.35 | 92.81 | 89.90 | 91.39 | 81.90 | 83.68 |
| `dev_85_15` | **Without SS17** | 101.12 | 85.54 | 83.24 | 85.76 | **77.25** | 80.33 |
| | All seasons | 101.09 | 89.47 | 89.57 | 91.92 | 80.04 | 83.02 |

Official validation in detail:

| Model | Training | MAE | WAPE | Bias | Poisson deviance |
|---|---|---:|---:|---:|---:|
| Baseline A | Without SS17 | 0.9880 | 99.90% | +5.57% | 4.187 |
| | All seasons | 0.9876 | 99.85% | +5.66% | 4.186 |
| Baseline B | Without SS17 | 0.8177 | 82.67% | −28.09% | 1.311 |
| | All seasons | 0.8521 | 86.15% | −19.92% | 1.321 |
| Poisson static | Without SS17 | 0.8075 | 81.65% | +2.40% | 1.172 |
| | All seasons | 0.8734 | 88.31% | +20.72% | 1.240 |
| Log–log static | Without SS17 | 0.8349 | 84.41% | −2.96% | 1.218 |
| | All seasons | 0.8976 | 90.76% | +16.37% | 1.299 |
| **Poisson rolling** | **Without SS17** | **0.7423** | **75.05%** | **+2.01%** | **1.026** |
| | All seasons | 0.7705 | 77.90% | +11.36% | 1.055 |
| Log–log rolling | Without SS17 | 0.7692 | 77.77% | −1.82% | 1.068 |
| | All seasons | 0.8048 | 81.37% | +10.08% | 1.117 |

The validation scores without SS17 are slightly favourable, because looking at validation helped show the SS17 problem. All four splits share the validation weeks, so they are not four independent confirmations. A check on SS18 clearance, which uses no validation data, supports the choice.

- **Static** uses price, product attributes, channel, region, season, age and week of season. It can be used for a whole-season plan.
- **Rolling** adds opening stock and last week's values. It is a one-week-ahead forecast. For a longer plan, those inputs must be replaced with simulated values week by week, and errors grow slightly. `Full_Season_Test.md` measures this: total season units were within 3% on AW18 and SS19, but leftover stock was too high.
- MAE and WAPE favour low forecasts when many weeks have zero sales. Poisson deviance judges the average forecast more fairly. On deviance, static Poisson beats Baseline B on all four splits in both versions.

### Rolling Poisson by segment

| Segment | Split | WAPE without SS17 | Bias without SS17 | WAPE all seasons | Bias all seasons | Baseline B WAPE without SS17 |
|---|---|---:|---:|---:|---:|---:|
| 30% markdown | official | 73.2% | +1.9% | 75.2% | +7.6% | 76.9% |
| 50% markdown | official | 78.0% | +2.2% | 82.3% | +17.4% | 91.9% |
| Regular price | `dev_65_35` | 82.6% | +0.1% | 83.6% | +1.6% | 92.0% |
| New launches | `dev_65_35` | 49.4% | +0.2% | 49.8% | +2.9% | 53.1% |
| Unseen styles | `dev_65_35` | 78.8% | +1.2% | 80.8% | +6.6% | 87.2% |
| Zero opening stock | official | 153.8% | +19.4% | 165.2% | +32.0% | 210.6% |

Two weak spots remain without SS17: products starting the week with no stock (+19.4%) and One-piece wear (+9.8% on official validation).

Unseen styles matter most for the test season, because all 1,054 test styles are new.

## 3. Elasticity by product group (Poisson, all TRAIN seasons)

These estimates still include SS17. Leaving it out changes each group's main estimate by less than 0.03.

An elasticity of −1.5 means a 1% higher price goes with about 1.5% fewer units.

| Group | No time controls | Main estimate (95% interval) | Promotion weeks only (95% interval) | Simulator setting |
|---|---:|---:|---:|---:|
| Topwear | −0.12 | −1.88 (−1.91, −1.85) | −1.95 (−2.19, −1.73) | −1.8 |
| Bottomwear | +0.24 | −1.46 (−1.49, −1.42) | −1.42 (−1.74, −1.13) | −1.4 |
| Dresses | +0.14 | −1.61 (−1.65, −1.58) | −1.32 (−1.63, −1.00) | −1.6 |
| Outerwear | +0.47 | −1.28 (−1.32, −1.23) | −1.60 (−2.12, −1.13) | −1.1 |
| One-piece wear | +0.27 | −1.35 (−1.48, −1.24) | −1.89 (−3.33, −1.15) | −1.3 |

- **Main estimate** controls for category, channel, season type, age, a smooth week-of-season curve and opening stock. It relies mostly on the sales jumps at weeks 18 and 23.
- **Promotion weeks only** compares promoted and non-promoted styles inside the same week, before any markdown. It avoids the markdown calendar, but has few discounted rows: 120 for One-piece wear and 1,341 for Outerwear.
- Simulator settings were used only for this comparison, after fitting. They were never a model input.

### How stable is it?

- Leaving out one season at a time moves each group's main estimate by no more than about 0.08.
- Using only rows with at least 5 units of opening stock gives −1.93, −1.46, −1.63, −1.26 and −1.32, in the table's order.
- **The main intervals are too narrow.** They resample styles, but every style is marked down in the same weeks. There are only five training seasons, one of them incomplete. The Topwear, Bottomwear and Outerwear main intervals all miss the simulator setting. Outerwear shows the largest gap.

### Log–log comparison

| Group | `log(1 + units)`, all rows | `log(units)`, sales above zero only |
|---|---:|---:|
| Topwear | −1.55 | −0.84 |
| Bottomwear | −1.28 | −0.64 |
| Dresses | −1.31 | −0.71 |
| Outerwear | −1.34 | −0.56 |
| One-piece wear | −1.25 | −0.58 |

Dropping zero-sales weeks roughly halves the measured response, because it hides customers moving from no purchase to a purchase. `log(1 + units)` does not have a constant elasticity, so its values are converted at each group's average sales. **Use Poisson for elasticity.**

## 4. What a mentor could challenge

1. **Price and time move together.** Every style is 30% off in weeks 18–22 and 50% off in weeks 23–26. The main estimate assumes underlying demand changes smoothly through those weeks.
2. **Validation cannot test elasticity.** It contains only the 30% and 50% markdown weeks.
3. **Sales are limited by stock.** The target is units sold, not full customer demand. Opening stock is a partial control because deliveries can arrive during the week.
4. **The validation over-forecast comes mainly from SS17.** That first season had unusually high stock and clearance sales. Without it, rolling Poisson bias falls from +11.4% to +2.0%. A mentor may ask if removing it was chosen to improve the score. The answer is the SS18 check in `Overforecast_Diagnosis.md` and showing both versions.
5. **Deep-discount response is assumed constant.** One slope per group covers every discount depth.

## 5. Checks

| Check | Result |
|---|---|
| Input hash matches manifest | Pass |
| Fitting and scoring rows are TRAIN and VALIDATION only (1,422,060) | Pass |
| No post-decision columns among the features | Pass |
| All-season baseline scores equal Stage 13 (16 rows) | Pass, zero difference |
| All-season scores unchanged by the SS17 update (48 rows) | Pass, largest difference below 1e-6 |
| Dataset files unchanged by the refit (size and modified time) | Pass |
| Poisson solver against scikit-learn (150,000-row sample) | Pass, largest coefficient gap below 1e-12 |
| Ridge solver against scikit-learn (same sample) | Pass, largest coefficient gap below 1e-9 |

Ridge strength was chosen on the last 9 weeks of each training window, never on evaluation weeks. Missing last-week values carry their own flags.

## 6. Recommendation

Use **rolling Poisson, trained without SS17,** for elasticity and markdown plans. Use LightGBM only for one-week-ahead forecasts under the current rule. Before building the optimizer:

1. Judge clearance only by comparing schedules, because simulated leftover stock is too high (see `Full_Season_Test.md`).
2. Run the optimizer across a range of elasticities, not a single value. A first comparison of ten fixed schedules is in `Markdown_Plan_Comparison.md`.

## 7. Files

- `stage14/elasticity_models.py` — run with `python -B stage14/elasticity_models.py`; add `forecasting` or `elasticity` to run one part (forecasting takes about 3.5 minutes)
- `model_metrics_overall.csv`, `model_metrics_segments.csv`, `model_settings.csv` — the `training_version` column is `without_ss17` or `all_seasons`
- `elasticity_estimates.csv`, `elasticity_leave_one_season_out.csv`
