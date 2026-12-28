# Threadline final retail EDA

## Scope

TL-V7.2-FINAL-01. The demand and markdown Parquets match their preprocessing manifest hashes. Business evidence uses 1,240,348 rows ending 2019-04-29. Validation (181,712) and test (426,216) contributed key and date coverage only.

## Sales and target

Training contains 1,240,348 simulated active weeks, 1,335,117 units sold and 46.7% zero-sales weeks. Median weekly sales are 1 and the 95th percentile is 4. Sales are constrained by stock.

## Persistence

Across 763,279 matched physical pair–age records, historical versus simulated lag-one correlations are 0.435 and 0.237. Mean absolute weekly changes are 1.186 and 1.328 units. After a zero, the next week is zero 50.7% and 53.7% of the time. Historical reports include 1,819 negative observations. Persistence is present in both sources, with a remaining difference in strength.

## Style and store heterogeneity

The 10th–90th percentile range of mean realized sales is 0.82–1.45 units per week across styles and 0.89–1.19 across stores. These are unadjusted differences in sales and mix.

## Lifecycle and receipts

Active scenario rows fall from 83,418 at launch to 3,265 at age 25. Positive receipts occur at 24 of 26 ages. On matched ages 0–11, recorded positive deliveries average 5.42 units historically and 4.36 in simulation. 566,885 missing historical receipt quantities preclude a verified no-delivery rate. Beyond age 11, the sales curve has no observed counterpart. 1 plotted means exceed the approved 0–2 axis.

## Season and category

culottes accounts for 19.2% of training units. Seasonal movement includes changing active products, pricing and remaining stock. The season trend excludes the incomplete training season.

## Promotions

12,954 weeks (1.04%) have an active campaign. Exposure spans 1–4 days. Event depths span 15%–50% and effective weekly depths span 2.1%–21.4%. In 201 shared season/week/category/channel strata covering 12,921 exposed weeks, promoted sales average 1.598 units versus 1.256 for regular weeks standardized to exposed counts. Stock, style and store selection can explain part of the difference.

## Markdown and prices

For 65,978 continuing pairs, weekly units change from 0.933 at 30% off to 1.359 at 50% off. Gross profit per pair changes from INR 389.76 to INR 148.22. The policy and calendar shift together. The generator assigns Topwear −1.8, Bottomwear −1.4, Dresses −1.6, Outerwear −1.1 and One-piece wear −1.3. Differences in group sales provide no independent verification of these inputs.

## Inventory and clearance

11.9% of active weeks have no available stock, including 25.5% of zero-sales weeks. Across complete seasons 91.4% of supplied units sold and 109,527 units remained at the close.

## Profit and loss

Training gross profit totals INR 810,489,770.91 on INR 1,707,230,746.70 revenue. 646,396 weeks generated positive gross profit and 14,531 generated a gross loss totaling INR 2,605,287.02. Costs exclude operating expenses.

## Feature selection

The 14 pre-approved predictors include prior sales (training Pearson r = 0.307), opening stock and planned relative price. Preserve missing launch lags and fit transformations on training only. Exclude realized receipts, closing stock, same-week financial outcomes, unfilled requests and simulation elasticities.

## Preprocessing limitations

Lineage (WARNING). {'matched': 1200892, 'different_sales': 844557, 'different_discount': 638581}. Scenario sales and discounts differ on historically linked keys. Keep the historical series separately labelled.

Independent (NOT VERIFIED). Shared identities and price anchors. Shared identities and price anchors limit independent external validation. Use history for descriptive calibration checks.

Support (WARNING). Fixed week 18 and 23 transitions. Markdown depth is determined by season week. Limit price conclusions to scenario comparisons within supported exposure.

Overlap (WARNING). [(17440, 1), (0, 1054)]. Report future evaluation separately for cold launches and continuing pairs. Learn encodings on training rows only.

Target (WARNING). 199514 sales capped below scenario draw. Use realized units as the prediction target. Censored sales cannot directly recover lost demand.

## Decision

GO for baseline development targeting simulated, stock-constrained weekly sales. Reserve validation for model selection and test for the final chronological evaluation. Causal pricing and external forecast validity remain unverified.

## How to read the exhibits

### Weekly sales and individual trajectories

![Weekly sales and individual trajectories](figures/01_sales.png)

Right panel shows the 10th, 50th and 90th percentiles of pair mean sales among complete trajectories. Lines trace actual rows.

### Sales persistence against historical evidence

![Sales persistence against historical evidence](figures/02_persistence.png)

Historical units include signed adjustments. Both comparisons use the same physical pair–age keys at ages 0–11.

### Price support and realized sales

![Price support and realized sales](figures/03_price.png)

Group rates combine inventory, lifecycle and selection. The frozen generator assumes five group responses ranging from −1.8 to −1.1. These points do not estimate elasticity.

### Lifecycle sales and replenishment

![Lifecycle sales and replenishment](figures/05_time.png)

The sales denominator includes every active row, including zeros. Shading marks ages without observed sales. All scenario ages are simulated. The matched scenario launch mean is 2.00055 units, just above the fixed axis. Receipt rates use the active population at each age.

### Seasonal movement and category mix

![Seasonal movement and category mix](figures/06_seasons.png)

The seasonal panel excludes the incomplete season. Category shares use all training categories as the denominator.

### Promotion duration and realized exposure

![Promotion duration and realized exposure](figures/07_promotions.png)

Each bar uses active promotional weeks at its observed duration. Product mix, campaign timing and inventory vary across durations. Missing durations indicate no promotion.

### Clearance transitions for continuing pairs

![Clearance transitions for continuing pairs](figures/08_markdown.png)

Each segment follows the same pairs on either side of a policy step in complete seasons. Timing and stock jointly influence the change.

### Inventory availability and stockouts

![Inventory availability and stockouts](figures/09_inventory.png)

No available units means opening stock plus receipts was zero. A pair can also close at zero after selling its available stock. Unknown duration stays missing.

### Profitability and inventory clearance

![Profitability and inventory clearance](figures/10_margin.png)

Gross margin is revenue-weighted. Weekly movement uses repeated stock snapshots. Cumulative clearance uses initial stock plus receipts, counting each supplied unit once.

### Feature relationships and entity variation

![Feature relationships and entity variation](figures/11_features.png)

Each correlation uses available training observations. Each entity receives one vote in its percentile curve. Associations are descriptive.