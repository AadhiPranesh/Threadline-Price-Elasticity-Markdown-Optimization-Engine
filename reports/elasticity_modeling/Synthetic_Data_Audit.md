# Audit of the simulated sales

Release `TL-V7.2-FINAL-01`. Read-only: no dataset was changed. The sealed test season was not used.

## Answer

The generator has real weaknesses, but they do not explain most of the error. Sales of one product in one store in one week are mostly chance. No fix to the data can bring that error near 15%.

## Simulated against real (Visuelle), same product–store pairs, weeks 0–11 after launch

| Measure | Real | Simulated |
|---|---:|---:|
| Same product in other stores sells similarly (correlation) | 0.91 | 0.02 |
| This week resembles last week (correlation, after ordinary effects) | 0.40 | 0.11 |
| This week resembles 4 weeks ago | 0.26 | 0.03 |
| Difference between stores (standard deviation) | 0.27 | 0.16 |
| Error of one simple model with no sales history | 86.5% | 79.2% |
| Error of the same model with history and other stores | 76.6% | 78.3% |

History improves the forecast by about 10 points on real data and about 1 point on the simulated data. Even on real data the error is about 77%.

## Weaknesses found

| # | Weakness | Evidence | Possible fix (not done) |
|---|---|---|---|
| 1 | No product popularity. Demand depends on category, age and store, not on the product | `reports/final_synthetic_refinement/generate.py`; correlation 0.02 against 0.91 | Give each product its own level, learned only from earlier seasons |
| 2 | Weak memory from week to week | 0.11 against 0.40. An earlier audit (`reports/realism_audit`) had reported this | Stronger shared weekly shocks. The likely cause, not tested, is that the correlation was estimated from small counts with ties broken at random |
| 3 | SS17 ages 4–11 repeat one value (0.78 units) because no earlier history existed | `synthetic_audit_demand_by_age.csv` | Treat SS17 as a warm-up season |

## Lowest error possible on the current data

One product, one store, one week, May–July 2019.

| Forecaster | Error (WAPE) |
|---|---:|
| Knows the simulator's expected demand and stock | 64% |
| Same, guessing the middle value (21% too low) | 59% |

## Gains available without changing the data

A boosted-tree model trained without SS17.

| Inputs | Error |
|---|---:|
| Current inputs | 71.5% |
| Add longer sales history | 70.7% |
| Also add deliveries due this week | **64.5%** |

The delivery quantity is valid only if it is known before the week starts. In the simulator it is ordered one or two weeks earlier. The project's forecasting inputs do not include it yet. These figures come from a quick check, not a tuned model.

## Caution

Changing the data to lower the error changes the question being tested. Change it only to match measured real behaviour, as a new release, with mentor approval, and report before and after. The EDA and every model would then need to be rerun.

## Reproduce

`python -B stage14/audit_synthetic_data.py compare` (then `limit`, `features`). Outputs are the `synthetic_audit_*.csv` files in this folder.
