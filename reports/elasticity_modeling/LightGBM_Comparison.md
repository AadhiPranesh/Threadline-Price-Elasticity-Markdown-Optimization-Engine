# LightGBM against Poisson

Stage 14, release `TL-V7.2-FINAL-01`. Same rows, inputs, splits and training versions as the Poisson models. The sealed test season was not used.

## Answer

**LightGBM is the better one-week-ahead forecaster, but it should not be used to choose discounts.** Without SS17, its validation WAPE is 71.67%, against 75.05% for rolling Poisson and 82.67% for Baseline B. But it learned a price effect only about a fifth to a third as strong as Poisson's, because it credits the week of the season for most of the markdown jump.

| Use | Model |
|---|---|
| Forecast next week's sales under the current rule | LightGBM (rolling) |
| Estimate elasticity, compare or optimize markdown plans | Poisson |

## Forecast accuracy

WAPE (%), trained without SS17, full evaluation windows:

| Split | Baseline B | Poisson static | LightGBM static | Poisson rolling | LightGBM rolling |
|---|---:|---:|---:|---:|---:|
| `official_train_val` | 82.67 | 81.65 | 81.33 | 75.05 | **71.67** |
| `dev_65_35` | 85.69 | 82.32 | 82.17 | 77.35 | **74.98** |
| `dev_80_20` | 88.83 | 84.40 | 84.32 | 79.44 | **77.01** |
| `dev_85_15` | 85.54 | 83.24 | 82.94 | 77.25 | **74.16** |

- **Rolling:** LightGBM is 2.4 to 3.4 points better on every split, with bias between −0.3% and +1.1%.
- **Static:** the two are almost equal (0.1 to 0.3 points apart), so LightGBM adds nearly nothing for a season plan made in advance.
- **With all seasons,** rolling LightGBM scores 74.78% on validation (bias +7.7%), against 77.90% for Poisson (+11.4%). Leaving out SS17 helps both.

Where rolling LightGBM gains most, official validation, without SS17:

| Segment | Poisson WAPE | LightGBM WAPE | Poisson bias | LightGBM bias |
|---|---:|---:|---:|---:|
| 50% markdown | 78.0% | 72.0% | +2.2% | +1.3% |
| No opening stock | 153.8% | 125.1% | +19.4% | +9.5% |
| 30% markdown | 73.2% | 71.5% | +1.9% | +0.9% |
| Outerwear (3,006 rows) | 86.2% | 86.8% | −5.4% | +4.3% |
| One-piece wear (4,155 rows) | 83.4% | 82.1% | +9.8% | +11.8% |

## Why it must not choose discounts

The table changes only the price, from full price to 30% off, on the same training rows (weeks 18–22), and reads off the elasticity each model implies:

| Group | Poisson estimate | LightGBM static | LightGBM rolling |
|---|---:|---:|---:|
| Topwear | −1.88 | −0.62 | −0.38 |
| Bottomwear | −1.46 | −0.48 | −0.30 |
| Dresses | −1.61 | −0.53 | −0.33 |
| Outerwear | −1.28 | −0.47 | −0.32 |
| One-piece wear | −1.35 | −0.46 | −0.31 |

- In training, every style moves to 30% off in week 18 and to 50% off in week 23. A tree model can split on the week instead of the price and forecast equally well.
- Poisson uses a smooth curve for the week, so a sudden jump at week 18 or 23 has to be explained by price.
- The simulator's own settings (−1.1 to −1.8), used only for this check, agree with Poisson and not with LightGBM.
- With LightGBM's price effect, almost any discount would look like a loss.

The price constraint does not fix this. It only guarantees that a lower price never reduces predicted demand. It does not make the size of the effect right.

## Set-up

- Poisson objective, learning rate 0.05, with 15 or 63 leaves.
- Tree size and number of trees were chosen on nine weeks ending 22 October 2018, before any scoring window starts.
- LightGBM's "advanced" constraint setting broke the price rule on about 0.01% of rows in a test. The "basic" setting is used instead; it had no violations.

## Checks

| Check | Result |
|---|---|
| Same scored rows and actual units as every other model | Pass |
| A deeper discount never lowers predicted demand | Pass on every row tested |
| Training weeks earlier than scoring weeks; no test rows | Pass |
| Missing launch values stay missing | Pass |

## Limits

1. Only two tree sizes were tried, so a small further gain is possible.
2. LightGBM was not run inside the full-season simulator.
3. Validation has now been used to compare several models, so its scores are slightly favourable. The final test season is still unused.
4. All data is simulated.

## Files

- `stage14/lightgbm_model.py` — run with `python -B stage14/lightgbm_model.py` (about 3 minutes; needs `lightgbm` 4.7.0)
- `lightgbm_metrics_overall.csv`, `lightgbm_metrics_segments.csv`, `lightgbm_tuning.csv`, `lightgbm_price_response.csv`
