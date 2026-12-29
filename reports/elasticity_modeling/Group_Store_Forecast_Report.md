# Group × store forecast report

Script: `stage14/level_validation.py`. Simulated data; TEST (AW19) not used.

## Modelling levels
| Use | Level |
|---|---|
| Forecast reporting | Product group × store × week |
| Price elasticity and markdown simulation | Product × store × week |
| Store totals | Benchmark only |

## Forecast model
A Poisson model trained directly on weekly sales per product group and store, using only facts known
before the week starts. SS17 is kept with its own flag. Scored on May to July 2019 (4,191 group-store weeks,
about 43 units each), trained on earlier weeks only.

## Error (May to July 2019)
WAPE: total size of the errors as a share of total sales. Bias: forecast total against real total.

| Forecast at group × store | WAPE | Bias |
|---|---:|---:|
| Direct group × store model | **14.3%** | +3.3% |
| Product-store model, summed up | 16.0% | +2.8% |
| Baseline: similar-product average, summed up | 25.5% | -19.9% |

Over the longer period October 2018 to July 2019 the direct model has 15.3% and the baseline 28.5%.

## Effect of SS17 (direct model, May to July 2019)
| SS17 | WAPE |
|---|---:|
| Kept with no flag | 15.3% |
| Kept and flagged (used) | 14.3% |
| Removed | 13.1% |

Removing SS17 gives a lower error. It is kept and flagged so that no season is dropped from the history.

## Benchmark only
Store totals have a lower error (9.2% with a direct store model) because adding more sales together
cancels more noise. They say nothing about a product group, so they are not used for any decision.

## Limits
- Sales are simulated, so this is not evidence about real stores.
- The period was used to compare levels and options, so it is not an untouched final test.
- The lower error at group level does not mean one product in one store is predicted well: there the
  error is 76.0% (baseline 86.1%).
- This report is not part of the API or dashboard.
