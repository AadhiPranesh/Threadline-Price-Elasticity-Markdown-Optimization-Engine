# How the Threadline dataset was completed

## Observed layer

Match sales.csv to price_discount_series.csv using external_code and retail, then read columns 0–11 as lifecycle ages. Preserve signed quantities, original dates, cohort labels, the reference index and discounts. Multiply the reference index by one minus discount for a relative offer. A missing discount leaves the discount and offer index unknown. The reference index itself remains available.

Treat restocks.csv year and week as provisional ISO weeks starting Monday. Group recorded quantities by style, shop and week. Keep absent quantities null. Split unmatched pairs into a separate event log and retain original row numbers. Observed receipt events cannot establish starting inventory.

## Simulation inputs

Use [the approved settings](../config/stage_08.json). Seed 42 controls launches, costs, geography, competitor draws and demand. Keep all physical pairs once and add one online placement per eligible style at store 1000. A source style has only one cohort in this release.

Use the original SS17 through AW19 IDs. For each season year, SS starts on the first Monday of January and AW starts 26 weeks later. Each runs for 26 weeks. The week of 31 December 2018 falls outside the scenario. These dates are assumed boundaries for a retrospective simulation. A pair starts in a uniformly selected merchant week from 1 to 20. Age 0 is that launch. Weekly rows continue to Week 26.

## Price, cost and exposure

Multiply the normalized reference by 19,498.07 and round half up to two decimals. Use the physical style median for online. Preserve half-paise precision in the median before applying a triangular cost fraction keyed by style. The 27 categories map to five groups.

| Group | Minimum | Most likely | Maximum |
|---|---:|---:|---:|
| Topwear | 30% | 40% | 50% |
| Bottomwear | 35% | 45% | 55% |
| Dresses and One-piece wear | 30% | 45% | 55% |
| Outerwear | 40% | 50% | 60% |

Apply 15% in Week 8 for Topwear and Dresses and 10% in Week 14 for remaining groups. Both channels qualify for seven days when active. Do not stack cuts. Apply 30% in Weeks 18–22 and 50% from Week 23, even for late arrivals. Multiply regular price by one minus the applicable cut and round half up.

Each active style-week has three market IN quotes. A, B and C have stable reference ratios of 0.75–0.95, 0.90–1.10 and 1.05–1.30 against the style median. Each quote has a 10% chance of a 5%, 10%, 15% or 20% cut. Competitors never drive demand here.

## Demand, stock and financial calculations

1. Use nonnegative full-price observations ending before 6 May 2019. Divide the group-age mean by the group launch mean, with a 0.20 minimum for the first 12 factors. From age 12 onward multiply the preceding factor by 0.90, with a 0.10 minimum.
2. For a style with at least 12 eligible rows and positive expected units, calculate observed units divided by the sum of its group-age means. Move that ratio toward one using weight n/(n+30). Bound the result to 0.55–1.80. Use one for insufficient support. Multiply the group launch mean by the resulting style factor. No store effect is applied. The online factor is one.
3. Allocate eight weeks of adjusted base rate initially and two weeks at ages 4 and 8 if active. Round each delivery up. Supply is fixed before demand.
4. Expected units equal adjusted rate × age factor × (offer/regular) raised to −1.5. Extra campaign lift is one. Use Poisson at launch and NB2 thereafter, with variance equal to mean plus 0.42851515343534535 times mean squared. The stored uniform for each style, store and global week selects the count.
5. Sell the smaller of demand and opening stock plus deliveries. Carry the remainder to the next week. Subtract sales from demand for unfilled units. Returns and other movements are assumed zero. Daily availability remains unknown.
6. Multiply net units by offer for revenue and by style cost for cost of goods sold. Their difference is gross profit. Calculate margin only for positive revenue. No operating costs or terminal write-downs are included.

All simulated money is in INR. Only the historical layer describes released observations. The simulation is a reproducible example of the assumed rules.