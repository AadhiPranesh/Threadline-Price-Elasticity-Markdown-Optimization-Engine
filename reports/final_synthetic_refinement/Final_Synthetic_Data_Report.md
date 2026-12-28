# Final promotion and elasticity refinement

**Decision. GO for controlled integration of the verified CSV release. Hold full-project cutover until the Parquet mirror and downstream modeling tables have been rebuilt and compared with these CSVs.** The existing calendar assigns all 1,848,276 rows to the same splits. Week 18–22 and 23–26 markdowns have priority on every active key. Three dated clearance events have zero incremental exposures because their calendar windows fall within those rules.

## Measured effects
Rupee amounts sum over the full scenario. Demand diagnostics average six cohort metrics on matched physical-store ages 0–11. The previous row replays the exact prior seed-42 release. The uniform row changes the calendar alone. The final row then changes the group response. Alternative sensitivities scale all five group parameters together. GP is simulated revenue less COGS.

| scenario | rows | units | revenue | gross_profit | lag | weekly_change | zero | zero_after_zero |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| final | 1848276 | 1944236 | 2,464,454,531.82 | 1,137,376,143.85 | 0.2404 | 1.3282 | 0.3581 | 0.5417 |
| less sensitive | 1848276 | 1792080 | 2,322,231,863.39 | 1,094,458,082.95 | 0.2153 | 1.2655 | 0.3719 | 0.5443 |
| more sensitive | 1848276 | 2100462 | 2,611,974,260.27 | 1,182,643,766.12 | 0.2685 | 1.4007 | 0.3503 | 0.5443 |
| new calendar fixed | 1848276 | 1902414 | 2,439,462,105.5 | 1,125,225,117.54 | 0.2298 | 1.3109 | 0.3605 | 0.5408 |
| previous | 1848276 | 1906570 | 2,440,419,298.42 | 1,123,984,079.18 | 0.2286 | 1.3147 | 0.3591 | 0.5388 |

## Evidence and implementation
The seven external campaign references and their directly supported details are in Real_World_Retail_References.csv. Observed external dates mapped to Threadline merchant weeks as follows.

| retailer | start | merchant weeks |
| --- | --- | --- |
| Myntra | 2017-06-24 | SS17 week 25, SS17 week 26 |
| Brand Factory | 2017-08-11 | AW17 week 6, AW17 week 7 |
| Shoppers Stop | 2017-12-23 | AW17 week 25 |
| Myntra | 2018-06-22 | SS18 week 25, SS18 week 26 |
| Shoppers Stop | 2019-11-29 | AW19 week 21 |

The spring online previews, recurring national-brand events, Pujo and Diwali offer windows are simulated plans. Their dates are in dim_promotion.csv. Kolkata is a synthetic store geography. Published Pujo/Diwali creative and store activity support the theme. Their discounts and membership assumptions are simulation choices. Shoppers Stop announced a December 23 start and up to 51% off. Only its start week is mapped because the end date is unknown. The online previews move earlier than the June clearance references so that Threadline can offer a distinct spring event. External observations do not enter fitted demand parameters or model features.

Realized exposure by active campaign:

| promo_id | exposures | stores | styles | min_days | max_days | min_depth | max_depth | promo_name |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 358 | 1 | 358 | 4 | 4 | 0.15 | 0.35 | Threadline spring preview 2017 |
| 2 | 5609 | 59 | 525 | 2 | 3 | 0.2 | 0.5 | Threadline national brands 2017 |
| 3 | 665 | 1 | 343 | 1 | 3 | 0.15 | 0.35 | Threadline spring preview 2018 |
| 4 | 5703 | 70 | 517 | 2 | 3 | 0.2 | 0.5 | Threadline national brands 2018 |
| 5 | 619 | 1 | 317 | 1 | 3 | 0.15 | 0.35 | Threadline spring preview 2019 |
| 6 | 7225 | 82 | 609 | 1 | 4 | 0.2 | 0.5 | Threadline national brands 2019 |
| 7 | 1708 | 9 | 421 | 1 | 7 | 0.1 | 0.2 | Threadline Pujo edit |
| 8 | 18099 | 86 | 602 | 3 | 6 | 0.1 | 0.25 | Threadline Diwali edit |

An independent seeded store and style gate determines participation per campaign. The same participating style receives the same event depth across stores. Advertised reference ceilings are context. Weekly effective depth weights simulated event depth by eligible days divided by seven, assuming equal exposure per day. Duration, item depth, group sensitivity, store demand and stock constraints jointly determine realized effectiveness. There is no extra event-specific conversion coefficient. This weekly price is a modeled average and cannot recover daily basket prices.

Group elasticities are Topwear −1.8, Bottomwear −1.4, Dresses −1.6, Outerwear −1.1 and One-piece wear −1.3. This modest spread brackets the earlier −1.5 control. Values and their ordering are explicit assumptions. Full-history Visuelle summaries below describe confounding and price support only. Discounted weeks often occur later in the lifecycle. One historical discount is missing. No slope was fitted to these summaries.

| group | discounted share | mean positive depth | regular units | discounted units |
| --- | --- | --- | --- | --- |
| Topwear | 0.2938 | 0.3315 | 1.111 | 1.2446 |
| Bottomwear | 0.3103 | 0.3136 | 1.1615 | 1.3878 |
| Outerwear | 0.4341 | 0.2984 | 1.0296 | 1.0958 |
| Dresses | 0.3085 | 0.3154 | 1.4196 | 1.7229 |
| One-piece wear | 0.4074 | 0.3538 | 1.1939 | 1.5037 |

The generator uses the prior seasonal origin cutoffs, correlated shocks, marginal distributions, seed, lifecycle decay, opening allocation and inventory review. It replays the original incremental Poisson count at each key. A smaller expected lift thins that original count, while a larger lift adds only the difference in expected counts. Common baseline counts isolate effects of price. The supply forecast incorporates the known offer calendar. Only changed demand, future known offers or their ledger consequences affect realized outcomes. Elasticity settings reside exclusively in the generation implementation. Weekly outcomes and generated profit are excluded from pre-week pricing inputs.

## Reproduction and integration
Run generate.py then finish.py using the project Python environment. Final_Validation_Results.csv records release checks and interpretation limits. The backup is a ZIP of the existing working synthetic_csv directory with member-level byte verification. To stage integration, unpack the candidate to a new sibling release, compare schemas, keys and splits, then rebuild corresponding Parquet and preprocessing outputs against that staged release. Require row/column parity, decimal precision, nullable duration and cent-level financial reconciliation before switching the consuming path. To roll back, switch consumers to the prior release. If the working CSV directory needs restoration, extract the verified archive into an empty sibling directory, compare each file hash to the backup manifest and switch the configured CSV path to that directory. Retain version-matched downstream artifacts during rollback. No working pointer was switched.

![Pricing and demand comparison](Pricing_and_Retail_Realism.png)

## Weekly participation and scenario interpretation

| version | exposed pair-weeks | event depth levels | mean exposure days | mean event depth |
| --- | --- | --- | --- | --- |
| Final | 39986 | 8 | 3.5167 | 0.262 |
| Previous | 55139 | 2 | 7 | 0.128 |

At a common 30% markdown, the assumed demand multipliers range from 1.48 for Outerwear to 1.90 for Topwear before stock constraints. The 14 configured demand predictors pass the existing feature allowlist check. Model-ready tables must be regenerated from the staged facts.

## Campaign sources

- [Myntra • End of Reason Sale • 2017-06](https://www.youtube.com/watch?v=Pc7BDkeyuGI)
- [Brand Factory • National Brand Week • 2017-08-10](https://retail.economictimes.indiatimes.com/amp/news/apparel-fashion/apparel/brand-factory-celebrates-independence-day-sale-with-flat-50-off/60004561)
- [Shoppers Stop • Christmas and year-end • December 2017](https://retail.economictimes.indiatimes.com/amp/news/e-commerce/e-tailing/these-online-offline-retailers-offering-40-80-christmas-and-new-year-sale/62160758)
- [Myntra • End of Reason Sale • 2018-06-19](https://www.indianretailer.com/article/whats-hot/news-feature/Myntra-Amazon-announce-discount-war-with-50-80-off.a6094)
- [Pantaloons • Hello Pujo Rockstars • reported 2019-09-20](https://brandequity.economictimes.indiatimes.com/news/research/advertising/pantaloons-celebrates-the-pujo-rockstars-with-its-new-campaign/71218405)
- [Pantaloons • Doston Wali Diwali • public video 2019-10-01 and press statement 2019-10-15](https://www.abfrl.com/wp-content/uploads/2023/10/Pantaloons-Celebrates-Diwali-with-%E2%80%98Doston-Wali-Diwali-Campaign.pdf)
- [Shoppers Stop • Black Friday • Q3 FY20](https://nsearchives.nseindia.com/corporate/SHOPERSTOP_31012020180254_InvestorpresentationQ3FY20.pdf#page=25)

## Verified release

97 PASS, 3 WARN, 0 FAIL. Reproduction matched all 38 candidate files and the comparison table. The working backup restored all 38 files with matching SHA-256 hashes. Archive SHA-256: ae9a0467325592e3d0674755e3e6dd752bafebc504bb2767575c35039014b3c2.
