# Model card: Threadline demand, price elasticity and markdown plan

Author: Aadhi Pranesh S S, Tailwyndz Propel. Data release `TL-V7.2-FINAL-01` (simulated). Status: development; demo hosted on Render. Final test season (AW19) not yet used.

> All sales, prices, costs, stock and promotions are simulated. These models describe the simulator, not real shoppers.

## Models and their use
| Task | Model | Level |
|---|---|---|
| Forecast reporting | Poisson regression | Product group x store x week |
| Price elasticity | Poisson regression, one price slope per product group | Product x store x week |
| Markdown comparison | Poisson sales and delivery models inside a season simulator | Product x store x week |
| Comparison | Similar-product average (baseline); log-log ridge and LightGBM were also tried | |

SS17, the first season, is kept in training with its own flag.

## Inputs
Price relative to regular price, product group and category, channel, region, season type, week of season, product age,
opening stock, and last week's sales, discount, days out of stock and competitor price. Values known only after the
week ends are not inputs.

## Forecast error, May to July 2019 (WAPE, lower is better)
| Level | Model | Baseline |
|---|---:|---:|
| Product group x store | 14.3% | 25.5% |
| Product x store | 76.0% | 86.1% |

## Price elasticity
| Product group | Estimate | Simulator setting |
|---|---:|---:|
| Topwear | -1.80 | -1.8 |
| Bottomwear | -1.39 | -1.4 |
| Dresses | -1.56 | -1.6 |
| Outerwear | -1.22 | -1.1 |
| One-piece wear | -1.28 | -1.3 |

Season, week and stock are controlled. Adding a promotion flag does not change the estimates. Using promotion weeks
only, with far fewer rows, Dresses, Outerwear and One-piece wear move to -1.32, -1.60 and -1.89.

## Markdown plan
124 schedules were simulated over weeks 16 to 26 of AW18 and SS19. The plan for each product group has the most gross
profit with no more than 20% extra leftover stock (our assumption). Profit is 10.8% to 41.3% above the current rule.

## Limits
- One product in one store cannot be forecast precisely.
- Price and calendar move together, because every style was marked down in the same weeks.
- Plans were chosen and scored on the same two seasons. If the price effect is twice as strong, gains shrink and Dresses loses.
- Sales are limited by stock, so they are not full customer demand.
- Not for setting prices in a real business.

## Reproduce
```
python -B stage14/level_validation.py
python -B stage14/price_later_test.py
python -B stage14/compare_markdown_plans.py flagged
python -B stage14/search_markdown_plans.py
python -B api/build_data.py
```
Random seed: 42.
