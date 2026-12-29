# Price sensitivity checked on later periods

Script: `stage14/price_later_test.py`. Data: `TL-V7.2-FINAL-01`, TRAIN and VALIDATION only. The AW19 test season was not loaded.

## Method
For SS18, AW18 and SS19, elasticity was learned from earlier weeks only (Poisson; category, channel, season, age, week curve, opening stock, SS17 flag). It was then re-estimated from the later season alone, and used to predict that season against two baselines: the same model without price, and the similar-product average.

## Elasticity: earlier estimate against later estimate

| Later season | Mean gap, earlier vs later | Earlier gap from simulator | Later-only gap from simulator |
|---|---:|---:|---:|
| SS18 | 0.06 | 0.05 | 0.09 |
| AW18 | 0.10 | 0.05 | 0.07 |
| SS19 | 0.11 | 0.04 | 0.13 |

The largest single difference is Outerwear in SS19: −1.21 earlier, −1.51 later (simulator −1.1).

## Error on the later season, weeks 18–26 (WAPE %, lower is better)

| Level | Model | SS18 | AW18 | SS19 |
|---|---|---:|---:|---:|
| Product group total per week | With price effect | 12.3 | 6.7 | 4.8 |
| | No price effect | 39.1 | 15.7 | 15.0 |
| | Similar-product average | 16.6 | 18.5 | 18.1 |
| Product × store | With price effect | 80.9 | 76.5 | 77.1 |
| | No price effect | 80.0 | 77.6 | 77.6 |
| | Similar-product average | 91.1 | 86.6 | 86.3 |

When each forecast is first scaled to the season's weeks 1–17, the group-total error with price is 19.1, 3.4 and 4.8. In SS18 the scaled product × store forecast with price (83.5) is worse than without price (78.9), with a bias of +19%.

## What it shows
- Elasticity learned earlier stays close to the later estimate.
- On group totals, the price effect cuts error clearly.
- On single product × store weeks, the price effect makes little difference; noise dominates.

## Limits
- Every season uses the same markdown weeks, so price and time move together. The result depends on the week curve being smooth.
- Opening stock is the actual stock at the start of each week, so this is not a whole-season-ahead forecast.
- These seasons were seen while the model was being designed. AW19 is the only untouched season.
- The data is simulated.
- "Product group total" sums all stores. It is not comparable with the group × store figures in the level validation.
