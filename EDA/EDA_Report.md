# Threadline exploratory data analysis

Use the hybrid data to study price sensitivity and markdown economics in simulation. Both verified datasets contain 1,848,276 rows. The demand view has 21 columns and the markdown ledger 82. Only training weeks from 2017-01-02 to 2019-04-29 enter findings.

One observation is a style, store and week. Training has 1,240,348 rows. Validation begins 2019-05-06 with 181,712 rows. Testing begins 2019-07-08 with 426,216. Holdout checks cover file integrity, dates, labels and keys only. Original product descriptors coexist with simulated prices, costs, campaigns, competitor quotes, inventory and sales. The assumed −1.5 elasticity enters the generator before the inventory cap.

## Sales and the decision to model

Conditional go for simulated sales forecasting. Both benchmark cuts coincide with more units and lower gross profit. At week 23, matched unit sales rose 35.7% while gross profit fell 66.0%.

Training covers 1,240,348 weeks of product-store activity, 4,300 styles, 102 stores and 83,418 pairs. Sales totaled 1,401,282 units. Mean 1.13, median 1, standard deviation 1.55 and skewness 2.23 describe a right tail reaching 23 units. Of 575,411 zeros, 62,125 had no supply and 513,286 had positive supply.

![Most zero-sale weeks still had stock](figures/01_sales.png)

Forecast units sold. Distinguish supply constraints from weak demand and assess gross profit alongside clearance. The generator assumes an elasticity of −1.5. These data cannot establish a causal response.

Evidence in tables/unit_frequency.csv, tables/zero_mechanisms.csv, tables/column_profiles.csv

## Price levels and commercial mix

Regular prices averaged INR 1,581.61 and offers INR 1,282.31. Median offer was INR 1,157.22. The mean offer-to-list ratio was 0.812.

Physical stores account for 94.9% of rows and averaged 1.14 units per active week versus 1.02 online. Physical and online gross profit were INR 818.15m and INR 37.76m. Culottes led volume with 274,640 units and INR 148.57m gross profit.

![Offers shift the price distribution below list](figures/02_prices.png)

Use channel and category as context. Store-level mean offers ranged from INR 743 to 1,555. Cost and monetary prices are scenario inputs. A high offer can reflect the products carried.

Evidence in tables/stores.csv, tables/channels.csv, tables/categories.csv, tables/relative_price_distribution.csv

## Where price variation is missing

7,498 of 83,418 pairs (9.0%) and 31 styles had just one discount depth. Printed Shirt had the highest single-depth pair share at 21.4%.

1,794 styles had multiple list prices across their observations. The raw correlation of offer with sales was 0.009. Style 4147 averaged 3.00 units per active week versus 0.33 for style 4093. These are descriptive extremes.

![Price differences across styles do not ensure within-pair variation](figures/03_support.png)

Use log relative price for a simulated sensitivity exercise. Pool information across comparable products, flag unsupported pairs and inspect overlap within age and season. A second depth alone does not identify elasticity.

Evidence in tables/pair_support.csv, tables/style_price_support.csv, tables/products.csv, tables/category_support.csv

## Price response and stock constraints

Discounts occurred on 50.5% of training rows. At 30% and 50% off, sales averaged 1.203 and 0.974 units. Restricting to positive supply gives 1.255 and 1.169.

No-supply shares rose from 4.2% to 16.7% across those bands. The gap in average sales narrowed from 0.229 to 0.087. Across 27 categories with both depths, 27 had lower average sales in the deeper band.

![No-supply weeks are concentrated at the deepest discount](figures/04_discount.png)

Read this together with the matched week comparisons. Sales can rise at a transition yet average less across the whole late window. Eligibility, age and prior depletion change which weeks contribute.

Evidence in tables/discounts.csv, tables/discounts_supply.csv, tables/category_contrasts.csv, tables/response_context.csv, tables/age_depth.csv

## Two clocks for demand

Launch averaged 1.95 units per pair versus 0.57 at age 11. Mean offers moved from INR 1,506 to 1,248. Ages beyond 11 account for 28.9% of rows.

Spring/Summer averaged 1.08 units with INR 634.04m revenue and 46.1% margin. Autumn/Winter averaged 1.15 units with INR 892.28m revenue and 45.0% margin. Total sales peaked in merchant week 23 at 87,129 units across complete cohorts.

![Sales fade with age and rise at clearance dates](figures/05_time.png)

Use lifecycle age for launch effects and merchant week for calendar effects. Staggered launches change the active count. Exclude the incomplete spring cohort from season comparisons.

Evidence in tables/lifecycle.csv, tables/complete_seasons.csv, tables/complete_trends.csv, tables/complete_timeline.csv

## Clearance and inventory exposure

Across 4 complete cohorts, 1,214,693 of 1,472,814 supplied units sold (82.5%), leaving 258,121 units. The last week had 24.4% no-supply rows.

Across training, mean opening and closing balances were 9.04 and 8.39 units. Receipts totaled 600,941 units across 11.9% of rows. Duration was unknown on 46,685 rows. Closing at zero can mean the last unit sold just before close.

![Stockouts rise while some inventory remains](figures/06_stock.png)

Measure season sell-through as total sold divided by launch opening plus all receipts. Sum week 26 closing stock once per pair. The processed files do not reveal exact lost demand. Never replace missing duration with zero.

Evidence in tables/season_clearance.csv, tables/stockout_regimes.csv, tables/cohorts.csv

## What changed at the markdown steps

Weeks 17 to 18 across 55,904 continuing pairs. Units moved from 48,362 to 72,924 (+50.8%), mean price from INR 1,593 to 1,115, and mean closing stock from 9.59 to 8.77. Revenue moved from INR 76.70m to INR 81.10m. Gross profit fell from INR 43.48m to INR 30.87m (-29.0%). Weekly sell-through rose from 8.3% to 13.0%.

Weeks 22 to 23 across 65,978 continuing pairs. Units moved from 64,194 to 87,129 (+35.7%), mean price from INR 1,114 to 796, and mean closing stock from 6.57 to 5.65. Revenue moved from INR 71.38m to INR 69.19m. Gross profit fell from INR 27.17m to INR 9.23m (-66.0%). Weekly sell-through rose from 12.9% to 18.9%.

![More sales at each price step coincide with lower gross profit](figures/07_policy.png)

All 583,579 training clearance rows followed the schedule. From week 18 the cut was 30%, then 50% from week 23. Evaluate alternative schedules only by rolling inventory forward in later back-tests.

Evidence in tables/policy_transitions.csv, tables/policy_windows.csv, tables/complete_timeline.csv

## Profitability and below-cost exposure

Training net revenue of INR 1,808.87m minus cost of goods sold of INR 952.95m yielded gross profit of INR 855.92m and margin of 47.3%.

Gross margin moved from 38.1% at 30% off to 13.3% at 50% off. Weekly sell-through was 13.5% versus 17.1%. Of 32,951 below-cost offers, 15,062 had sales. Their combined gross loss was INR 2.63m.

![The deepest markdown clears a larger share at thinner margins](figures/08_margin.png)

Check unit economics before allowing a deeper cut. Weekly sell-through divides total sales by summed weekly supply. This repeatedly counts carried stock and differs from cumulative season clearance.

Evidence in tables/discounts.csv, tables/products.csv, tables/categories.csv, tables/channels.csv

## Campaigns and competitor positioning

Campaigns covered 42,470 rows (3.4%), each with 7 days of exposure. Mean sales were 1.50 with exposure versus 1.12 without. No campaign overlapped markdowns.

Festival offers at 15% averaged 1.80 units and specials at 10% averaged 1.13. Three simulated quotes covered each of 97,662 distinct style-weeks. The mean rival quote was INR 1,517. Sales averaged 1.12 units in the cheapest relative band and 1.17 in the most expensive.

![Campaigns and rival prices reflect the assortment](figures/09_market.png)

The noncampaign group includes markdowns. Separate regular weeks when comparing offers. Quote timing is uncertain, so consider only prior quotes known at the decision point.

Evidence in tables/campaigns.csv, tables/exposure.csv, tables/price_types.csv, tables/competitor_distributions.csv, tables/positioning.csv

## Feature choices and readiness

The correlation of log relative price with depth was -0.996 and with season week -0.849. Start with one price representation. Include both clocks, category, season and channel. Test color, fabric and region for added information.

Opening stock is useful for realized sales. Test prior sales, prior discount, lagged stockout days and lagged rival mean only when available. Prior sales are missing on 83,418 launches. Exclude same-week closing stock, revenue, realized supply and current stockout indicators.

![Price and calendar signals overlap](figures/10_correlation.png)

Validation spans only the two markdown depths. All 1,054 test styles are unseen in training. Plan cold-start checks and keep the test sealed. Shared price anchors prevent a claim of independent empirical validation.

Evidence in tables/correlations.csv, tables/categorical_levels.csv, tables/split_coverage.csv, tables/column_profiles.csv