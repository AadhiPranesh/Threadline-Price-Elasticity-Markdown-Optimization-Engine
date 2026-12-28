# Threadline | Stage 7 synthetic data refinement

**Stage 8 decision — CONDITIONAL GO, pending approval.** The proposed generator better represents unusually high sales and differences across products. It also produces too many zeros and leaves more stock. All ten V7 entities are available at pilot scale. The recommendation concerns data quality. Actual customer response, policy performance and retailer profit remain unverified.

[Configuration](../config/stage_07.json) · [Recommended settings](../reports/stage_07/recommended_configuration.json) · [Candidate results](../reports/stage_07/candidate_comparison.csv) · [Validation](../reports/stage_07/validation.json)

## 7.1 | Verified starting point

The primary project is A:\Threadline-Price-Elasticity-Markdown-Optimization-Engine. The 42 files in the extracted Stage 5 review package matched the implementation workspace. The small working set was copied into missing root-relative paths with SHA-256 checks and no conflicts. Stage 6 retains access to its original package. Stage 7 uses relative paths and reads visuelle2 as a source only.

All 5,373 source files and 42 consolidated files matched their checksums before and after the run. The original Stage 5 pilot was read directly. Recomputing the calibration statistics, seed-42 uniforms, demand quantiles and ledger identities confirmed the saved results. The pilot has 1,774 active weeks across 100 physical pairs and eight synthetic online pairs, 93 styles and a 111-row store roster. It supplied 2,451 units, sold 2,134, left 317 and missed 163. There were 72 below-cost offers across 17 styles. Their 68 sales lost INR 6,591.10.

## 7.2–7.3 | Which demand differences help?

Use only nonnegative, undiscounted historical observations for weeks ending before 6 May 2019. For each eligible observation find the mean for the same group and age. Divide total observed product units by the sum of these comparable means. With n eligible observations and prior strength k, use 1 + n/(n+k) × (ratio − 1). Bound the result and assign 1 when evidence is insufficient.

| Decision | Why |
|---|---|
| Retain product multipliers | Minimum 12 observations, k = 30, limits 0.55–1.80. Of 93 styles, 65 qualified and four reached a bound. Of the 28 neutral styles, 25 had no eligible history. |
| Reject the additional store multiplier in this version | Store totals were compared with product-adjusted expected totals. Minimum 100 observations, k = 500, limits 0.80–1.20. Of 57 active physical stores, 53 qualified and 17 reached a bound. Adding the effect moved adjusted shop spread from 0.429 to 0.405, farther from the historical 0.466. Online remains at 1. |
| Retain the commercial setup | All scenarios share assortment, dates, simulated Indian geography, normalized reference prices, K of 19,498.07, triangular costs, campaigns and the markdown schedule. Geography supplies no demand input. |

The comparison below matches 509 physical pair-weeks on style, shop, group, age and exact discount. The saved seed-42 baseline is shown separately. The other scenario rows average three seed-level statistics.

| Series | Mean units | Population variance | Zero share | Style spread | Shop spread |
|---|---:|---:|---:|---:|---:|
| Historical | 1.391 | 2.635 | 31.63% | 0.654 | 0.466 |
| Original Stage 5, seed 42 | 1.369 | 1.514 | 26.92% | 0.366 | 0.313 |
| Control, three seeds | 1.354 | 1.536 | 28.68% | 0.403 | 0.318 |
| Product only, fixed supply | 1.363 | 1.697 | 29.99% | 0.514 | 0.429 |
| Product and shop, fixed supply | 1.334 | 1.677 | 30.84% | 0.510 | 0.405 |
| Combined, Poisson | 1.404 | 1.759 | 28.75% | 0.548 | 0.457 |
| Recommended, post-launch negative binomial | 1.377 | 2.369 | 36.02% | 0.618 | 0.481 |

Spread is the population standard deviation of entity averages after subtracting comparable group-age means on 438 matched full-price rows. A five-row minimum retains 41 styles and 31 stores. Including all sparse stores raises proposed spread to 0.853 versus 0.648 historical. The conclusion depends on sample support.

![Matched sales](../reports/stage_07/figures/matched_sales.png)

## 7.4 | Late-age sensitivity

Keep the age 0–11 curve fixed. After age 11 use the larger of the candidate floor and the age-11 factor multiplied by decay for every extra week. Zero floor means no positive minimum. The grid isolates the tail under original demand and supply assumptions. Each cell gives floor hits out of 559 and then average ending stock in units.

| Floor | 0.85 decay | 0.90 decay | 0.95 decay |
|---|---:|---:|---:|
| 0.20 | 504 / 302.7 | 478 / 297.7 | 383 / 284.7 |
| 0.10 | 238 / 422.3 | 124 / 390.3 | 3 / 331.7 |
| 0.00 | 0 / 459.3 | 0 / 404.7 | 0 / 331.7 |

**Retain 0.90 decay and propose 0.10 as the scenario minimum.** This changes one rule and allows more late-age variation while keeping a positive lower bound. Floor hits fall from 85.51% to 22.18%. In isolation, Weeks 23–26 sales fall from 525.7 to 466.0, unfilled units from 167.7 to 136.0, sell-through from 87.86% to 84.07% and mean gross profit from INR 1,348,153 to 1,329,714. Lower unmet demand partly reflects lower assumed demand. The actual late curve requires further evidence because linked observations end at age 11.

[All nine combinations](../reports/stage_07/lifecycle_sensitivity.csv) · [Demand and sales by age](../reports/stage_07/lifecycle_by_age.csv)

![Floor sensitivity](../reports/stage_07/figures/lifecycle.png)

## 7.5 | Count distribution and stock

**Retain Poisson at launch and use negative binomial (NB2) after launch as the proposed scenario.** Stage 6 found historical variance above the mean in 56 of 60 comparable cells. After product adjustment, the average squared deviation divided by expected units was 1.424 for 524,797 eligible post-launch observations. It was still 1.342 after shop adjustment. A Poisson benchmark would be near 1. At launch the product-adjusted figure was 0.716. Extra variance there was unwarranted.

The post-launch test uses variance = mean + 0.428515 × mean². We estimated the multiplier of the squared mean from pre-cutoff regular-price counts only. Holding supply, product effects and tail fixed, switching from combined Poisson to NB2 increased matched variance from 1.759 to 2.369 and the share selling at least five units from 2.75% to 4.85%, close to 5.11% historical. The median remained one. Mean per-seed P99 rose from 5.31 to 6.28 versus 7 historically. Matched maxima were 8, 10 and 10 versus 13.

**Trade-off.** Zero frequency reached 36.02%, 4.39 percentage points above the historical share. Full-price variance within group-age cells rose to 1.966 versus 1.707 historical. Across the 197 exact matches ending on or after the cutoff, proposed variance was only 2.105 versus 3.240 historical. Poisson remains a useful lower-variation alternative. The proposal gives more weight to representing unusually strong weeks and variation between products. All results use signed observed sales as a proxy. No verified unconstrained demand is available.

### Inventory experiments

Cover is expressed in weeks of baseline demand. Receipts are planned at ages 4 and 8 before demand, when those ages occur within the season. The following tests have identical demand draws within each seed. Round each allocation up to whole units.

| Launch + receipts | Mean unfilled | Mean left | Sell-through | Decision |
|---|---:|---:|---:|---|
| 8 + 2 + 2 | 167.7 | 297.7 | 87.86% | Retain cover structure |
| 6 + 2 + 2 | 358.0 | 122.0 | 94.15% | Reject, high unmet demand |
| 10 + 2 + 2 | 55.3 | 574.3 | 79.78% | Reject, high residual stock |
| 10 + 1 + 1 | 159.7 | 272.7 | 88.80% | Optional, earlier supply also changes rounding and late receipts |

**Retain product-based allocation.** Keep 8 + 2 + 2 but apply it to the adjusted base rate. Under the product-only Poisson experiment, this reduced both average unmet demand (291.3 to 185.0) and residual stock (363.3 to 289.0) with 32 more supply units. Under the separate NB2 test at the original floor, shortages fell from 326.3 to 236.3 and excess stock from 407.0 to 349.0. Supply is fixed before demand. These are scenario comparisons without a merchant budget constraint.

[Stock experiments](../reports/stage_07/inventory_sensitivity.csv) · [Distribution detail](../reports/stage_07/distribution_comparison.csv)

![Supply and shortages](../reports/stage_07/figures/stock_balance.png)

## 7.6 | Fictional competitors

**Retain the independent price table.** Each seed covers 1,584 distinct active style-weeks with three fictional quotes each. This gives 4,752 rows per seed and 14,256 across the three alternative datasets. Stores sharing a style-week use the same market quote. Each competitor-style draws one stable ratio against the style median. A separate 10% weekly discount chance selects 5%, 10%, 15% or 20% off. The fictional competitor names are used only for testing.

| Competitor | Tier | Regular price ratio |
|---|---|---:|
| Competitor A | Budget | 0.75–0.95 |
| Competitor B | Mid-range | 0.90–1.10 |
| Competitor C | Premium | 1.05–1.30 |

The quotes use INR, market IN and the simulated Monday. Seeds 42, 123 and 2026 had 445, 477 and 498 discounted quotes. During Threadline's 50% step, the rival discount shares were 8.96%, 11.11% and 10.48%. Demand has no competitor input. Actual cross-price effects require further evidence.

## 7.7 | Recommended combined case

The 19 configurations were evaluated on seeds 42, 123 and 2026. The control for 42 points to the original saved data. The other 56 cases use separate files. Every seed reuses identical demand uniforms across scenarios. The combination keeps the price policy, product effect, adjusted supply, lower tail floor, Poisson launch and NB2 after launch. It excludes shop effects.

| Full-season measure | Original seed 42 | Proposed seed 42 | Control average | Proposed average |
|---|---:|---:|---:|---:|
| Supply | 2,451 | 2,483 | 2,451 | 2,483 |
| Sold | 2,134 | 2,019 | 2,153.3 | 2,040.7 |
| Left | 317 | 464 | 297.7 | 442.3 |
| Unfilled | 163 | 176 | 167.7 | 197.7 |
| Sell-through | 87.07% | 81.31% | 87.86% | 82.19% |
| Revenue, INR | 3,124,529 | 2,910,184 | 3,198,468 | 2,971,063 |
| Gross profit, INR | 1,307,089 | 1,239,954 | 1,348,153 | 1,273,181 |

The combined case has lower simulated profit, more unfilled demand and more ending stock. Its 72 below-cost offers remain flagged across 17 styles, with average losses of INR 4,245.16 on 56 sales. Costs were never changed. This recommendation addresses distribution quality and tail sensitivity. It is not a claim of business improvement.

## 7.8 | Acceptance and storage

All 57 cases passed. Checks cover ten V7 entities with retained store_code, six supporting tables, 110 field-level rules, keys and references, launch eligibility, promotion windows, commercial formulas, competitor consistency, planned receipts, nonnegative stock, sale limits and carry-forward. Original history remains separate. Days out of stock remain unknown. Only 509 rows per side supported exact comparisons. Just 15 matched 50% off. All 93 populated group-age-depth combinations had fewer than 30 observations.

[Baseline verification](../reports/stage_07/baseline_verification.json) · [Seed means](../reports/stage_07/seed_means.csv) · [Competitor checks](../reports/stage_07/competitor_price_validation.json) · [Field origins](../reports/stage_07/attribute_provenance.csv)

**Planning estimate.** Assigning each of the 106,850 observed physical pairs once across its source cohorts with uniform launch weeks 1–20 gives an expected 16.5 active weeks per pair, about 1,763,025 weekly positions per main fact, and a maximum 2,778,100. Three competitors imply at most 417,690 style-week quotes if each style has one season. The historical panel would have 1,282,200 rows. Online expansion remains a separate decision.

Pilot Parquet sizes imply about 124 MiB per scenario and 18 MiB for historical weekly rows. Budget about 371 MiB per scenario with a threefold cushion. Allow 2–3 GiB for three seeds, staging and reports. Actual compression and assortment will affect size. About 70 GiB was available on A: when checked. No full-scale data were produced.

### Reproduction and approval

From the main project folder, use Python 3.13.7 and the packages recorded in baseline_verification.json. Matplotlib and Pillow are also used for charts.

- Verify the saved pilot with `python -B -m stage07.verify`.
- To repeat the experiment under a new ID, use `python -B -m stage07 --run-id repeat_01`, then `python -B -m stage07.verify --run-id repeat_01`. Choose an unused name. Reports for reruns are under reports/stage_07/runs.
- Inspect [the seed-42 table map](../data/processed/simulation/stage_07_candidates/pilot_v1/42/recommended/tables.json). Resolve the paths from the main project root. The four changing files are local to each candidate. Competitor data is shared by seed. Fixed dimensions and weekly prices come from the verified baseline.

Approval is needed for the proposed distribution and its higher zero rate, the assumed late curve, product-based stock allocation, full-scale cohort mapping, seed count and online assortment. Keep the original baseline as the audit reference. No approval for expansion is implied by passing these checks.
