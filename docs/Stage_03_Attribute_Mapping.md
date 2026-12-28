# Stage 3 · Attribute mapping and data requirements

## Executive summary

The VISUELLE 2.0 release supports an observed-sales forecasting prototype with relative price and discount signals. It contains **106,850 matched product–shop pairs**, **5,355 product codes**, **110 shop codes**, and **1,282,200 aligned weekly sale and price positions**. The proposed weekly price key is unique within this release. Of **73 mapped fields** across ten entities, **30 (41.10%)** are direct or derivable from verified original inputs.

The benchmark cannot establish causal price response or tell Threadline whether the Week 18/23 rule beats another schedule on realized season margin. Its linked per-pair trajectories end at lifecycle Week 12. Monetary prices, COGS, authoritative stock balances, dated price reasons and the merchant policy calendar are absent. The supplied forecasting split also overlaps in launch dates, so Threadline needs independent temporal validation.

## Business problem and success criteria

Threadline describes approximately 180 physical stores, an online channel and two selling seasons per year. The present rule is a 30% discount at Week 18 and a 50% discount at Week 23. The planned product is a price and markdown recommender plus a what-if assistant.

Future acceptance requires price sensitivity checked on later periods with forecast errors compared with a simple baseline, and a season-margin back-test that compares the recommended schedule with the current rule using documented assumptions. Stage 3 assesses evidence for those requirements. Neither result has been demonstrated in this stage.

## Scope and schema authority

This audit covers the source release, the ten-entity V7 diagram supplied for Stage 3, the confirmed corrections in the brief and relevant prior workspace audits. The editable workspace diagram and Set C SQL model other schema scopes. This document records V7 mappings and review decisions. Source files were read in place. Stage 3 performed descriptive and reconciliation checks only.

The diagram has 72 distinct fields. The requested source alternate key, **DIM_STORE.store_code**, brings the documented total to 73. The two loose labels under the diagram repeat fields inside entities. **store_id** is the store PK and the fact FK. **FACT_PRICE_HISTORY** has no **price_id**, uses **(style_id, store_id, week_id)** as its PK and has a TEXT **price_type** with allowed values REGULAR, PROMOTIONAL and MARKDOWN. The release validates one row per price triplet. Future history must be checked for multiple effective prices in a week and retain finer source observations if a week contains several.

Product, store and season-week parent the weekly sales, pricing and inventory facts. Season parents season-week. Campaign, product, store and season-week parent promotion exposure. Product and season-week parent competitor observations. Keys for unavailable facts depend on actual fact rows.

## Dataset overview

The publisher describes observations from Italian fashion retailer Nuna Lie, with six fashion seasons, sizes aggregated in benchmark sales, and normalized prices for confidentiality. The paper and supplement describe the forecasting benchmark and discount semantics. The local evidence consists of sales, prices and discounts, receipts, loyalty purchases, train/test trajectories and their scalar, label dictionaries, shop-weather mapping, daily weather, weekly Google Trends and images. Auxiliary files do not establish store identity, inventory balances or prices paid. [Official release](https://humaticslab.github.io/forecasting/visuelle) · [Benchmark paper](https://openaccess.thecvf.com/content/CVPR2022W/CVFAD/papers/Skenderi_The_Multi-Modal_Universe_of_Fast-Fashion_The_Visuelle_2.0_Benchmark_CVPRW_2022_paper.pdf) · [Supplement](https://openaccess.thecvf.com/content/CVPR2022W/CVFAD/supplemental/Skenderi_The_Multi-Modal_Universe_of_Fast-Fashion_CVPRW_2022_supplemental.pdf)

The source anchors for the mapping are **S** = sales.csv, **P** = price_discount_series.csv and **R** = restocks.csv, all relative to the selected source directory. A prefix applies to its listed columns until the next prefix. The range **0–11** refers to the literal numbered column headers. **—** denotes an absent source or a field without a key constraint. Pair examples use **(external_code, retail)**. Registry examples describe key lookups and give no invented IDs.

## Classification methodology

- **D · Direct.** The source provides the target meaning at the required grain after representation changes such as unpivoting or a lossless cast. Preserve true source nulls.
- **E · Easy derivation.** A checked formula, key lookup or projection uses verified original inputs. Hold rows with invalid mandatory keys in staging.
- **C · Conditional.** The source or a future enrichment supplies part of the dependency chain. Leave the target unknown until the assumption, join or required observation can be verified.
- **M · Missing.** The release contains no verified target information. Leave unavailable measures null and unavailable source-backed entities empty. Diagnose missing mandatory keys before publication.

Provenance is independent. **Original** and **Derived from original** describe data usable in the benchmark. **Unresolved** marks a target with missing identity or semantics. **External** denotes a required future merchant or third-party feed, with no rows sourced for Stage 3. **Synthetic required** and **Derived from synthetic information** are reserved for approved simulation-only inputs and their descendants. No mapping relies on those two classes for historical verification.

## Entity-by-entity mapping

### DIM_PRODUCT

One row per released product code. This is a size-aggregated style proxy.


- **style_id** · INT · PK · **D** · Original
  - **Source and meaning.** S.external_code records released product identifier.
  - **Mapping and controls.** Use integer released code as benchmark style ID. Depends on product namespace, distinct by product. Non-null and unique in dimension. Example — 5.
  - **Business use.** Price elasticity — Essential, joins pooled style histories. Markdown — Defines pricing and action unit.
  - **Evidence and next action.** 5,355 codes, stable tags at style grain. Size and production style master absent. Confirm style crosswalk before deployment.

- **category_name** · TEXT · — · **D** · Original
  - **Source and meaning.** S.category records published category tag.
  - **Mapping and controls.** Project distinct label per style. Depends on style_id and category dictionary. Recognized category, one per style. Example — long sleeve for 5.
  - **Business use.** Price elasticity — High, segment or pool estimates. Markdown — Category constraints and reporting.
  - **Evidence and next action.** 27 labels and zero style conflicts. Publisher taxonomy. Preserve raw label and version taxonomy.

- **product_group_name** · TEXT · — · **C** · Unresolved
  - **Source and meaning.** S.category records published category tag.
  - **Mapping and controls.** Approved category-to-group crosswalk. Depends on merchant taxonomy and mapping version. One approved group per style at a point in time. Example — Unmapped in release.
  - **Business use.** Price elasticity — Useful for pooling. Markdown — Supports group budgets and rules.
  - **Evidence and next action.** Single category axis released. Category is finer than proposed group. Obtain approved crosswalk.

- **color** · TEXT · — · **D** · Original
  - **Source and meaning.** S.color records dominant color tag.
  - **Mapping and controls.** Project distinct label per style. Depends on style_id and color dictionary. Recognized controlled label. Example — grey for 5.
  - **Business use.** Price elasticity — Useful segmentation feature. Markdown — Color-level assortment comparisons.
  - **Evidence and next action.** 10 source labels and zero style conflicts. Single dominant color. Retain raw category spelling.

- **fabric** · TEXT · — · **D** · Original
  - **Source and meaning.** S.fabric records technical-sheet fabric tag.
  - **Mapping and controls.** Project distinct label per style. Depends on style_id and fabric dictionary. Recognized controlled label. Example — acrylic for 5.
  - **Business use.** Price elasticity — Useful demand covariate. Markdown — Assortment and clearance grouping.
  - **Evidence and next action.** 59 source labels and zero style conflicts. Released tag lacks blend percentages. Keep labels and dictionary IDs.

- **unit_cost** · DECIMAL · — · **M** · External feed required
  - **Source and meaning.** —.
  - **Mapping and controls.** Join effective-dated product cost or approved allocation. Depends on cost ledger, currency, cost scope. Non-negative, currency and cost basis agreed. Example — Would be monetary per unit.
  - **Business use.** Price elasticity — Indirect for price decisions. Markdown — Essential to gross margin.
  - **Evidence and next action.** No cost column in release. Static target column may miss temporal or store variation. Get cost history and resolve cost grain.

### DIM_STORE

One row per benchmark source shop. Retain the source identifier alongside the relational key.


- **store_id** · INT · PK · **E** · Derived from original
  - **Source and meaning.** S.retail records source shop identifier.
  - **Mapping and controls.** Allocate persistent integer by unique source code. Depends on source namespace and stable key registry. Unique non-null and stable across reloads. Example — Code 36 resolves to one registry ID.
  - **Business use.** Price elasticity — Essential for store effects. Markdown — Joins store decisions and constraints.
  - **Evidence and next action.** 110 distinct benchmark shops. Cross-source identity unverified. Register keys once and reuse.

- **store_code** · INT · UQ · **D** · Original
  - **Source and meaning.** S.retail records source shop identifier.
  - **Mapping and controls.** Retain exact benchmark code. Depends on source namespace if multi-retailer. Unique within the source. Example — 36.
  - **Business use.** Price elasticity — Essential for lineage and backchecks. Markdown — Joins store feeds by crosswalk.
  - **Evidence and next action.** 110 distinct source values in sales. May collide with other source systems. Keep as alternate key, as requested in the brief.

- **channel_type** · TEXT · — · **M** · External feed required
  - **Source and meaning.** —.
  - **Mapping and controls.** Join channel assigned by store master. Depends on store master and definitions. Controlled values such as PHYSICAL or ONLINE. Example — ONLINE is illustrative.
  - **Business use.** Price elasticity — High for channel-specific elasticity. Markdown — Channel-specific clearance rules.
  - **Evidence and next action.** Weather joins identify numeric localities only. Online inclusion unresolved. Obtain store-channel roster.

- **country_code** · TEXT · — · **M** · External feed required
  - **Source and meaning.** —.
  - **Mapping and controls.** Join approved store country. Depends on store master. Agreed country-code standard. Example — IT is illustrative.
  - **Business use.** Price elasticity — Market segmentation. Markdown — Market restrictions and currency linkage.
  - **Evidence and next action.** Publisher describes retailer as Italian. Store countries are not identified by that claim. Obtain geographic crosswalk.

- **region** · TEXT · — · **M** · External feed required
  - **Source and meaning.** —.
  - **Mapping and controls.** Join store region. Depends on store master and regional hierarchy. Valid within country and effective date. Example — Merchant region is illustrative.
  - **Business use.** Price elasticity — Optional market pooling. Markdown — Regional reporting and rules.
  - **Evidence and next action.** No regional field or locality names. Numeric weather locality alone is ambiguous. Obtain geographic crosswalk.

- **city_name** · TEXT · — · **M** · External feed required
  - **Source and meaning.** —.
  - **Mapping and controls.** Join verified store city. Depends on store master and locality crosswalk. Valid municipality in market. Example — A municipality label is illustrative.
  - **Business use.** Price elasticity — Optional local effects. Markdown — Local market reporting.
  - **Evidence and next action.** No city lookup shipped. Weather ID cannot be decoded to city here. Obtain store master.

### DIM_SEASON

One row per released season code.


- **season_id** · VARCHAR · PK · **D** · Original
  - **Source and meaning.** S.season records source fashion-season code.
  - **Mapping and controls.** Use source season code. Depends on source season namespace. Unique in dimension, recognized labels. Example — SS17.
  - **Business use.** Price elasticity — High, cohort splits. Markdown — Anchors merchant calendar.
  - **Evidence and next action.** Six observed season codes. Single retailer and short span. Retain original season ID.

- **season_name** · TEXT · UQ with season_year · **E** · Derived from original
  - **Source and meaning.** S.season records source fashion-season code.
  - **Mapping and controls.** Map SS to Spring/Summer and AW to Autumn/Winter. Depends on published season label prefixes. Recognized prefix. Example — Spring/Summer from SS17.
  - **Business use.** Price elasticity — Useful seasonal segmentation. Markdown — Season-level reporting.
  - **Evidence and next action.** Both prefixes present and documented. Merchant names may differ. Version the label mapping.

- **season_year** · INT · UQ with season_name · **E** · Derived from original
  - **Source and meaning.** S.season records season-label year suffix.
  - **Mapping and controls.** In this release, 2000 + final 2 digits. Depends on release era and label validation. Verified 2017–2019. Example — 2017 from SS17.
  - **Business use.** Price elasticity — Useful for chronological cohorts. Markdown — Identifies planning season.
  - **Evidence and next action.** Six released season IDs. Launch year sometimes differs. Keep separate from calendar_year.

- **start_date** · DATE · — · **M** · External feed required
  - **Source and meaning.** —.
  - **Mapping and controls.** Join official merchant season start. Depends on merchant calendar and jurisdiction. No later than end_date. Example — No verified season start.
  - **Business use.** Price elasticity — High for seasonal effects. Markdown — Required for week-of-season policy.
  - **Evidence and next action.** SS17 has launches in 2016. Observed launch minimum gives sample boundary only. Request signed season calendar.

- **end_date** · DATE · — · **M** · External feed required
  - **Source and meaning.** —.
  - **Mapping and controls.** Join official merchant season end. Depends on merchant calendar and jurisdiction. On or after start_date. Example — No verified season end.
  - **Business use.** Price elasticity — High for censoring and seasonal effects. Markdown — Required for terminal inventory and margin.
  - **Evidence and next action.** Derived 12-week horizons define sample coverage. Cannot infer official season end. Request signed season calendar.

### DIM_SEASON_WEEK

One row per released season and derived weekly start. Calendar weeks may appear in multiple seasons.


- **week_id** · INT · PK · **E** · Derived from original
  - **Source and meaning.** S.season, release_date, headers 0–11 records season and launch-week alignment.
  - **Mapping and controls.** Resolve stable ID from (season_id, week_start_date). Depends on derived dates and persistent registry. Unique, stable, one per season/date. Example — Registry ID for SS17 and 2016-11-28.
  - **Business use.** Price elasticity — Essential for time joins. Markdown — Joins schedule to weekly facts.
  - **Evidence and next action.** Season/date pairs verified distinct after deduping. Bare calendar date is shared across seasons. Keep composite alternate key.

- **season_id** · VARCHAR · FK, UQ with week_start_date · **E** · Derived from original
  - **Source and meaning.** S.season records source season code.
  - **Mapping and controls.** Carry code to season-week and validate parent. Depends on dIM_SEASON. Existing non-null parent. Example — SS17.
  - **Business use.** Price elasticity — Useful seasonal controls. Markdown — Links policy season.
  - **Evidence and next action.** All six IDs originate in sales. Season labels can overlap in time. Enforce FK.

- **week_start_date** · DATE · UQ with season_id · **E** · Derived from original
  - **Source and meaning.** S.release_date, headers 0–11 records pair launch Monday and zero-based offsets.
  - **Mapping and controls.** release_date + 7 × source index days. Depends on pair launch and aligned positions. Monday in benchmark, unique with season. Example — 2016-12-05 for (5,36), index 1.
  - **Business use.** Price elasticity — Essential for chronological validation. Markdown — Joins weekly eligibility and offers.
  - **Evidence and next action.** All launch dates are Mondays. Retail calendar requires confirmation. Use benchmark convention and validate business calendar separately.

- **week_end_date** · DATE · — · **E** · Derived from original
  - **Source and meaning.** S.release_date, headers 0–11 records launch date and weekly positions.
  - **Mapping and controls.** week_start_date + 6 days, inclusive. Depends on derived Monday. Sunday in benchmark. Example — 2016-12-11 for (5,36), index 1.
  - **Business use.** Price elasticity — Useful for as-of boundaries. Markdown — Defines inclusive schedule interval.
  - **Evidence and next action.** Seven-day benchmark buckets. Observation capture endpoint is unverified. Document inclusive boundary.

- **calendar_month** · INT · — · **E** · Derived from original
  - **Source and meaning.** S.release_date, headers 0–11 records inputs to week start date.
  - **Mapping and controls.** Month of week_start_date. Depends on week start. 1–12. Example — 12 on 2016-12-05.
  - **Business use.** Price elasticity — Useful seasonality feature. Markdown — Month reporting.
  - **Evidence and next action.** Derived from benchmark Mondays. Weeks can straddle months. Use start month expressly.

- **calendar_year** · INT · — · **E** · Derived from original
  - **Source and meaning.** S.release_date, headers 0–11 records inputs to week start date.
  - **Mapping and controls.** Gregorian year of week_start_date. Depends on week start. Calendar year, separate from ISO year. Example — 2016 on 2016-12-05.
  - **Business use.** Price elasticity — Useful time stratification. Markdown — Calendar reporting.
  - **Evidence and next action.** SS17 can appear during calendar 2016. ISO receipt year can differ. Record ISO year separately in staging.

- **week_of_season** · INT · — · **C** · Unresolved
  - **Source and meaning.** S.season, release_date, headers 0–11 records season label and observed weekly position.
  - **Mapping and controls.** 1 + (week_start_date − anchor_week_start) / 7 once aligned. Depends on official season anchor and week rules. Positive whole week within approved season. Example — Week 18 is a policy input.
  - **Business use.** Price elasticity — High controls for season timing. Markdown — Required for policy trigger.
  - **Evidence and next action.** Merchant anchor absent. Lifecycle week and season week have different origins. Confirm anchor, partial weeks, and policy clock.

### DIM_PROMOTION

One row per merchant campaign. No campaign rows are sourced from the benchmark.


- **promo_id** · INT · PK · **M** · External feed required
  - **Source and meaning.** —.
  - **Mapping and controls.** Register source campaign under stable ID. Depends on campaign master. Unique non-null and stable. Example — One ID per approved campaign.
  - **Business use.** Price elasticity — Essential to identify concurrent treatment. Markdown — Enables campaign exclusions.
  - **Evidence and next action.** No campaign identifier. Discount depth does not identify a campaign. Request campaign master.

- **promo_name** · TEXT · — · **M** · External feed required
  - **Source and meaning.** —.
  - **Mapping and controls.** Join campaign display label. Depends on campaign master. Non-empty within merchant scope. Example — Seasonal offer is illustrative.
  - **Business use.** Price elasticity — Indirect, interprets campaign effects. Markdown — Supports review and constraints.
  - **Evidence and next action.** No campaign labels. Name alone does not identify campaign. Request campaign master.

- **promo_type** · TEXT · — · **M** · External feed required
  - **Source and meaning.** —.
  - **Mapping and controls.** Map campaign mechanism to agreed taxonomy. Depends on campaign master and rules. Controlled values. Example — Coupon is illustrative.
  - **Business use.** Price elasticity — High, separates interventions. Markdown — Applies campaign restrictions.
  - **Evidence and next action.** No reason or mechanism code. Repeated percentage can span different reasons. Request campaign reason taxonomy.

- **start_date** · DATE · — · **M** · External feed required
  - **Source and meaning.** —.
  - **Mapping and controls.** Use campaign effective start. Depends on campaign calendar and local timezone. No later than end_date. Example — First effective day is illustrative.
  - **Business use.** Price elasticity — High, exposure timing. Markdown — Excludes unsafe markdown windows.
  - **Evidence and next action.** No campaign dates. First observed discount may reflect other action. Request campaign clock.

- **end_date** · DATE · — · **M** · External feed required
  - **Source and meaning.** —.
  - **Mapping and controls.** Use campaign effective end. Depends on campaign calendar and local timezone. On or after start_date. Example — Last effective day is illustrative.
  - **Business use.** Price elasticity — High, exposure duration. Markdown — Schedule constraints.
  - **Evidence and next action.** No campaign dates. End cannot be inferred from offer depth. Request campaign clock.

### FACT_WEEKLY_SALES

One row per style, shop, and season-week. The triplet is an alternate unique key.


- **sales_id** · BIGINT · PK · **E** · Derived from original
  - **Source and meaning.** S.external_code, retail, season, release_date, headers 0–11 records inputs identifying an observed sale position.
  - **Mapping and controls.** Allocate one stable ID per validated fact key. Depends on style, store and week dimensions. Unique non-null. Example — Registry ID for (5,36,SS17 launch week).
  - **Business use.** Price elasticity — Essential traceability. Markdown — Aligns decision outcomes.
  - **Evidence and next action.** Zero triplet collisions in the 12-week benchmark. No source sales transaction ID. Keep insert/update idempotent.

- **style_id** · INT · FK, UQ triplet · **E** · Derived from original
  - **Source and meaning.** S.external_code records released product code.
  - **Mapping and controls.** Resolve DIM_PRODUCT.style_id. Depends on product dimension. Existing parent, non-null. Example — 5.
  - **Business use.** Price elasticity — Essential pooling and controls. Markdown — Joins to priced item.
  - **Evidence and next action.** Every fact row originates in sales pair. Size detail absent. Enforce FK.

- **store_id** · INT · FK, UQ triplet · **E** · Derived from original
  - **Source and meaning.** S.retail records source shop code.
  - **Mapping and controls.** Resolve DIM_STORE by store_code. Depends on store dimension. Existing parent, non-null. Example — Source code 36 resolves to store_id.
  - **Business use.** Price elasticity — Essential store effects. Markdown — Store-specific outcomes.
  - **Evidence and next action.** Full benchmark parent coverage. Registry assignment needed. Enforce FK.

- **week_id** · INT · FK, UQ triplet · **E** · Derived from original
  - **Source and meaning.** S.season, release_date, headers 0–11 records season and pair launch position.
  - **Mapping and controls.** Resolve DIM_SEASON_WEEK via season and derived Monday. Depends on week dimension. Existing parent, non-null. Example — SS17 and 2016-11-28.
  - **Business use.** Price elasticity — Essential temporal alignment. Markdown — Joins observed sales to schedule.
  - **Evidence and next action.** Full benchmark parent coverage. Season overlap requires paired key. Enforce FK.

- **lifecycle_week_index** · INT · — · **D** · Original
  - **Source and meaning.** S.headers 0–11 records zero-based source lifecycle position.
  - **Mapping and controls.** Parse the source header as an integer and display 1 + index. Depends on the source header convention. Valid range 0–11 in the released panel. Example — 0 for 2016-11-28 on (5,36).
  - **Business use.** Price elasticity — Essential lifecycle control. Markdown — Scopes the observed horizon.
  - **Evidence and next action.** Every pair has 12 positions. Merchant ordinal may be one-based. Document both encodings.

- **reported_units** · INT · — · **D** · Original
  - **Source and meaning.** S.0–11 records size-aggregated signed weekly quantities.
  - **Mapping and controls.** Unpivot and cast after whole-value assertion. Depends on sales pair and lifecycle index. Signed integer, preserve zero and negatives. Example — 3 for (5,36), index 1.
  - **Business use.** Price elasticity — Essential observed-sales outcome. Markdown — Volume input with caveats.
  - **Evidence and next action.** Raw floats are whole-valued. Sales/adjustment accounting unresolved. Retain every original reported value.

- **zero_reported_units_flag** · BOOL · — · **E** · Derived from original
  - **Source and meaning.** S.0–11 records reported weekly values.
  - **Mapping and controls.** reported_units = 0 for observed row. Depends on reported_units. True or false on observed rows. Example — True for (2,51), index 11.
  - **Business use.** Price elasticity — High for censoring diagnostics. Markdown — Distinguishes reported inactivity.
  - **Evidence and next action.** 477,680 observed zeros. Zero does not establish availability. Do not coerce missing records to zero.

- **units_sold** · INT · — · **C** · Unresolved
  - **Source and meaning.** S.0–11 records reported signed quantities.
  - **Mapping and controls.** Map only after gross/net and correction accounting confirmed. Depends on pOS and returns reconciliation. Non-negative for gross unit sales. Example — Reported −1 for (6,27), index 10.
  - **Business use.** Price elasticity — Essential target if verified. Markdown — Essential for inventory and profit.
  - **Evidence and next action.** 3,386 negative reported observations. Unknown adjustment composition. Obtain POS sales definitions and reconcile.

- **units_returned** · INT · — · **M** · External feed required
  - **Source and meaning.** —.
  - **Mapping and controls.** Aggregate verified returns by approved attribution. Depends on return transaction feed. Non-negative, deduplicated, return clocks defined. Example — A returned quantity of 1 is illustrative.
  - **Business use.** Price elasticity — High for net outcome validation. Markdown — Essential for net revenue and stock.
  - **Evidence and next action.** No returns identifier or qty column in weekly source. Signed sales alone cannot split returns. Acquire POS return ledger.

- **net_revenue** · DECIMAL · — · **M** · External feed required
  - **Source and meaning.** —.
  - **Mapping and controls.** Sum paid sales net of approved returns and tax treatment. Depends on transaction amounts, refunds, currency. Currency consistency, can be negative for net refund weeks. Example — A monetary net amount is illustrative.
  - **Business use.** Price elasticity — High for monetary interpretation. Markdown — Essential margin numerator input.
  - **Evidence and next action.** No actual paid amounts. Offer index cannot produce currency. Acquire ticket amounts and refund conventions.

- **total_cogs** · DECIMAL · — · **M** · External feed required
  - **Source and meaning.** —.
  - **Mapping and controls.** Sum recognized unit costs over recognized sales with adjustments. Depends on cost postings, quantities, returns and valuation policy. Currency consistency and period reconciliation. Example — Monetary COGS by week is illustrative.
  - **Business use.** Price elasticity — Indirect for elasticity. Markdown — Essential margin calculation.
  - **Evidence and next action.** No unit cost or cost postings in release. Cost varies by accounting basis and time. Acquire finance-approved cost data.

### FACT_PRICE_HISTORY

One weekly record per style, shop, and season-week in the release. The three FKs are the composite PK. Preserve finer price changes if future source history exposes them.


- **style_id** · INT · FK, PK triplet · **E** · Derived from original
  - **Source and meaning.** P.external_code, S.external_code records released product identifier in both files.
  - **Mapping and controls.** Join P to S by source pair then resolve product. Depends on product dimension and one-to-one pair join. Existing parent, non-null. Example — 5.
  - **Business use.** Price elasticity — Essential within-style controls. Markdown — Joins price to actionable item.
  - **Evidence and next action.** Identical pair key sets. Size-level offers absent. Enforce FK.

- **store_id** · INT · FK, PK triplet · **E** · Derived from original
  - **Source and meaning.** P.retail, S.retail records shop code in both files.
  - **Mapping and controls.** Resolve validated source shop. Depends on store dimension and pair join. Existing parent, non-null. Example — Source code 36 resolves to store_id.
  - **Business use.** Price elasticity — Essential for shop-level response. Markdown — Shop-specific offers.
  - **Evidence and next action.** Full benchmark parent coverage. Shop namespace matters. Enforce FK.

- **week_id** · INT · FK, PK triplet · **E** · Derived from original
  - **Source and meaning.** P.headers 0–11, S.season, release_date records discount positions and release calendar anchor.
  - **Mapping and controls.** Match index and resolve season and derived Monday. Depends on week dimension and same index convention. Existing parent, non-null. Example — SS17 and 2016-11-28.
  - **Business use.** Price elasticity — Essential exposure alignment. Markdown — Dates price buckets.
  - **Evidence and next action.** No weekly triplet duplicates in release. Intraweek prices unavailable. Validate uniqueness before loading future feeds.

- **price_type** · TEXT · — · **M** · External feed required
  - **Source and meaning.** —.
  - **Mapping and controls.** Map governed price reason for effective offer. Depends on price action and campaign history. REGULAR, PROMOTIONAL, MARKDOWN. Example — MARKDOWN is illustrative.
  - **Business use.** Price elasticity — Essential to separate interventions. Markdown — Identifies merchant action type.
  - **Evidence and next action.** P provides depth only. Zero depth does not certify price-event reason. Request reasons and simultaneous-action rules.

- **discount_fraction** · DECIMAL · — · **D** · Original
  - **Source and meaning.** P.0–11 records weekly discount from initial shop/product reference.
  - **Mapping and controls.** Unpivot and keep source fraction. Depends on pair link and lifecycle header. 0–1, release 0–0.92. Example — 0.20 for (2,51), index 11.
  - **Business use.** Price elasticity — Essential depth/exposure proxy. Markdown — Supports depth and support checks.
  - **Evidence and next action.** One missing weekly value. Execution and price reason unavailable. Preserve blank as null.

- **offered_price** · DECIMAL · — · **M** · External feed required
  - **Source and meaning.** P.price, 0–11 (proxy inputs only) records normalized reference and weekly discount.
  - **Mapping and controls.** Need monetary offer feed. Diagnostic O = P × (1 − d). Depends on money denomination, reference basis, effective pricing. Non-negative with currency and date validity. Example — Proxy 0.043955 for (2,51), index 11.
  - **Business use.** Price elasticity — Essential monetary scenario input. Markdown — Essential for revenue at offered price.
  - **Evidence and next action.** Proxy observed for 1,282,199 weeks. Proxy carries no currency or paid-price semantics. Acquire offer history and keep index separate.

- **markdown_fraction** · DECIMAL · — · **M** · External feed required
  - **Source and meaning.** P.0–11 (depth only) records generic weekly discount fraction.
  - **Mapping and controls.** Derive from verified markdown event and reference. Depends on price_type, event stacking and baseline. 0–1 for confirmed markdown event. Example — 0.30 is policy depth only.
  - **Business use.** Price elasticity — High for separate markdown effect. Markdown — Essential policy treatment.
  - **Evidence and next action.** No markdown reason. Cannot attribute generic depth to markdown. Get price-event reason with effective dates.

- **regular_price** · DECIMAL · — · **M** · External feed required
  - **Source and meaning.** P.price (proxy only) records positive max-normalized reference by pair.
  - **Mapping and controls.** Need monetary regular price with currency and validity. Depends on regular price master, currency and reference definition. Positive for priced items. Example — 0.054944 reference index for (5,36).
  - **Business use.** Price elasticity — Essential for monetary elasticity inputs. Markdown — Sets price floors and markdown depth.
  - **Evidence and next action.** Released reference is normalized. Monetary scale and currency unavailable. Acquire regular price history.

### FACT_INVENTORY

One row per style, shop, and season-week in the benchmark-aligned inventory scaffold. Receipts and balances have separate evidence.


- **inventory_id** · BIGINT · PK · **E** · Derived from original
  - **Source and meaning.** S.external_code, retail, season, release_date, headers 0–11 records keys for the aligned weekly scaffold.
  - **Mapping and controls.** Allocate ID per unique benchmark fact triplet. Depends on dimension keys and distinct scaffold. Unique non-null. Example — Registry ID for (5,36,SS17 launch week).
  - **Business use.** Price elasticity — Essential for traceability. Markdown — Links stock and price decisions.
  - **Evidence and next action.** Weekly scaffold key verified. Row existence alone says nothing about stock. Build sparse or explicit-unknown scaffold.

- **style_id** · INT · FK, UQ triplet · **E** · Derived from original
  - **Source and meaning.** S.external_code, R.external_code records released product and receipt product codes.
  - **Mapping and controls.** Resolve benchmark parent then attach matched receipt rows. Depends on pair match and product dimension. Existing parent, non-null. Example — 5.
  - **Business use.** Price elasticity — High for availability controls. Markdown — Joins inventory for priced item.
  - **Evidence and next action.** Matched receipt rows checked by pair. Out-of-panel receipts exist. Keep unmatched rows in staging.

- **store_id** · INT · FK, UQ triplet · **E** · Derived from original
  - **Source and meaning.** S.retail, R.retail records source shop codes.
  - **Mapping and controls.** Resolve benchmark shop via source code. Depends on store key registry and pair match. Existing parent, non-null. Example — 36 resolves to a stable store ID.
  - **Business use.** Price elasticity — High for availability controls. Markdown — Store inventory feasibility.
  - **Evidence and next action.** Matched receipt rows checked by pair. Code without matched product pair gives no linked fact. Validate pair and shop.

- **week_id** · INT · FK, UQ triplet · **E** · Derived from original
  - **Source and meaning.** S.season, release_date and headers 0–11 supply the scaffold. R.year and week label the receipt period.
  - **Mapping and controls.** Resolve the sales scaffold Monday and use ISO receipt Monday for provisional alignment. Depends on the week dimension and receipt calendar convention. Existing parent, non-null. Example — SS17 launch Monday for (5,36).
  - **Business use.** Price elasticity — Essential to lag availability. Markdown — Aligns receipts and action weeks.
  - **Evidence and next action.** Verified scaffold keys, weekly event alignment tested. Receipt calendar still needs source confirmation. Keep observed event year/week and as-of timestamp when available.

- **units_received** · INT · — · **C** · Derived from original for observed events, with completeness unresolved
  - **Source and meaning.** R.qty, external_code, retail, year, week records recorded receipt-event quantities at source week.
  - **Mapping and controls.** SUM(qty) by pair and resolved week where source rows exist. Depends on receipt calendar, batch policy and feed completeness. Observed receipt quantities positive, zero only under completeness contract. Example — Source key (3642,30,2018,50) has a qty value 5.
  - **Business use.** Price elasticity — High, restock timing covariate. Markdown — Essential supply-flow input.
  - **Evidence and next action.** 313,022 aligned receipt positions under ISO interpretation. One weekly event key repeats, and unmatched weeks may be unknown. Confirm calendar and verify repeated-event and absence policy.

- **opening_stock_units** · INT · — · **M** · External feed required
  - **Source and meaning.** R.qty records receipt quantities. S.restock supplies the all-file receipt scalar for diagnostics.
  - **Mapping and controls.** Use inventory snapshot or prior close with full ledger. Depends on opening snapshot and movement continuity. Non-negative, agreed as-of instant. Example — An opening snapshot is required.
  - **Business use.** Price elasticity — Essential for demand censoring. Markdown — Essential capacity constraint.
  - **Evidence and next action.** Reconciliation tests produce negative balances. Receipt total can include later events. Acquire opening stock and snapshot clocks.

- **closing_stock_units** · INT · — · **M** · External feed required
  - **Source and meaning.** —.
  - **Mapping and controls.** Read snapshot or reconcile opening + receipts − stock depletion + net adjustments. Depends on opening, movements, sales/returns and shrinkage. Non-negative for sellable stock. Example — A closing observation is required.
  - **Business use.** Price elasticity — High for stockout diagnostics. Markdown — Essential terminal stock.
  - **Evidence and next action.** No snapshots or signed movements ledger. Sales definitions affect depletion. Acquire closing snapshots and reconcile.

- **other_stock_movements** · INT · — · **M** · External feed required
  - **Source and meaning.** —.
  - **Mapping and controls.** Sum signed transfer, return-to-stock and adjustment postings. Depends on movement type and posting timestamp. Signed with known sign conventions. Example — Transfer-out quantity −2 is illustrative.
  - **Business use.** Price elasticity — High for correct availability controls. Markdown — Essential flow continuity.
  - **Evidence and next action.** No separate movement types shipped. Scope and timing matter. Request movement ledger.

- **days_out_of_stock** · INT · — · **M** · External feed required
  - **Source and meaning.** —.
  - **Mapping and controls.** Count approved unavailable days from daily or intraday on-hand. Depends on availability snapshots, listing status and day definition. 0–7 inclusive weekly. Example — A duration of 2 days is illustrative.
  - **Business use.** Price elasticity — Essential for censoring analysis. Markdown — Essential to avoid infeasible forecasts.
  - **Evidence and next action.** No sellable-stock duration recorded. Zero sales does not measure availability. Request size/style availability and service definition.

### FACT_PROMOTION_STYLE

One row per campaign, style, shop, and season-week. Rows depend on exposure evidence.


- **promo_style_id** · INT · PK · **C** · Unresolved
  - **Source and meaning.** —.
  - **Mapping and controls.** Allocate stable ID after campaign exposure key exists. Depends on promo_id, style_id, store_id and week_id. Unique non-null. Example — Registry ID for a verified eligibility row.
  - **Business use.** Price elasticity — Supporting traceability. Markdown — Joins action constraints.
  - **Evidence and next action.** No exposure records in release. Surrogate cannot be populated independently. Wait for exposure feed.

- **promo_id** · INT · FK, UQ tuple · **M** · External feed required
  - **Source and meaning.** —.
  - **Mapping and controls.** Resolve campaign ID from exposure record. Depends on dIM_PROMOTION and eligibility feed. Existing campaign parent. Example — Campaign ID comes from merchant data.
  - **Business use.** Price elasticity — Essential treatment identity. Markdown — Links campaign exclusions.
  - **Evidence and next action.** No campaign identity shipped. Discount depth cannot create parent. Request exposure-to-campaign bridge.

- **style_id** · INT · FK, UQ tuple · **C** · Unresolved
  - **Source and meaning.** S.external_code (dimension only) records released product code.
  - **Mapping and controls.** Resolve style in exposure feed via crosswalk. Depends on campaign product eligibility and product dimension. Existing product parent. Example — 5 is an observed style, eligibility unknown.
  - **Business use.** Price elasticity — High for treatment assignment. Markdown — Applies offer to eligible item.
  - **Evidence and next action.** Style registry can be built. No eligible campaign styles. Request applicability codes.

- **store_id** · INT · FK, UQ tuple · **C** · Unresolved
  - **Source and meaning.** S.retail (dimension only) records source shop code.
  - **Mapping and controls.** Resolve exposed shop in campaign scope. Depends on store crosswalk and eligibility feed. Existing store parent. Example — 36 is an observed shop, eligibility unknown.
  - **Business use.** Price elasticity — High for treatment assignment. Markdown — Store restrictions.
  - **Evidence and next action.** Shop registry can be built. No campaign-shop exposures. Request applicable store/channel list.

- **week_id** · INT · FK, UQ tuple · **C** · Unresolved
  - **Source and meaning.** S.season, release_date, headers 0–11 (dimension only) records benchmark season and weekly anchors.
  - **Mapping and controls.** Link effective exposure week(s) using agreed calendar. Depends on campaign dates, season attribution and calendar. Valid season-week parent. Example — SS17 launch week exists, exposure unknown.
  - **Business use.** Price elasticity — Essential timing. Markdown — Campaign overlap constraints.
  - **Evidence and next action.** Calendar scaffold is available. Campaign effective dates missing. Use interval joins with exposure audit.

- **promo_discount_fraction** · DECIMAL · — · **M** · External feed required
  - **Source and meaning.** P.0–11 (generic discount only) records weekly discount depth, purpose unknown.
  - **Mapping and controls.** Take campaign-defined depth or attributed stack component. Depends on campaign offer terms and precedence. 0–1 with stacking policy. Example — 0.20 campaign depth is illustrative.
  - **Business use.** Price elasticity — Essential to isolate promotion treatment. Markdown — Applies concurrent campaign economics.
  - **Evidence and next action.** No promotion-specific depth. Generic depth may blend actions. Request campaign offer components.

- **exposure_days** · INT · — · **C** · Unresolved
  - **Source and meaning.** —.
  - **Mapping and controls.** Count eligible trading days in campaign/weekly intersection. Depends on dates, store/style eligibility and trading calendar. 0–7, merged intervals counted once. Example — Three eligible days is illustrative.
  - **Business use.** Price elasticity — High for partial exposure. Markdown — Prevents overstating discounts and sales.
  - **Evidence and next action.** No dated exposure intervals. Calendar overlap alone may overstate actual exposure. Request activation logs or eligible date ranges.

### FACT_COMPETITOR_PRICE

One row per matched style, season-week, competitor, and market. Define collapse rules before enforcing weekly uniqueness on a future feed.


- **comp_price_id** · BIGINT · PK · **C** · Unresolved
  - **Source and meaning.** —.
  - **Mapping and controls.** Allocate ID from validated competitor fact key. Depends on style_id, week_id, competitor and market. Unique non-null. Example — Registry ID after observation is matched.
  - **Business use.** Price elasticity — Supporting traceability. Markdown — Joins competitive constraint evidence.
  - **Evidence and next action.** No competitor records. Future multiple weekly offers possible. Define canonical weekly observation.

- **style_id** · INT · FK, UQ tuple · **C** · Unresolved
  - **Source and meaning.** S.external_code (dimension only) records released product code.
  - **Mapping and controls.** Apply verified competitor comparable-product mapping. Depends on external style reference, confidence and product dimension. Version mapping, exclude unresolved matches from fact. Example — 5 is a possible target style only.
  - **Business use.** Price elasticity — High for comparable-price covariate. Markdown — Adds competitor guardrail.
  - **Evidence and next action.** Benchmark product IDs available. No competitor matching bridge. Establish matching and review rules.

- **week_id** · INT · FK, UQ tuple · **C** · Unresolved
  - **Source and meaning.** S.season, release_date, headers 0–11 (dimension only) records benchmark calendar scaffold.
  - **Mapping and controls.** Bucket observation day into approved relevant season-week. Depends on observed_date, market timezone and season context. Valid season-week FK. Example — SS17 launch week exists, observation unknown.
  - **Business use.** Price elasticity — Controls timing and leakage. Markdown — Aligns competitor guardrails to decision date.
  - **Evidence and next action.** Calendar scaffold exists. Date alone can match multiple seasons. Define week and as-of match.

- **competitor_name** · TEXT · UQ tuple · **M** · External feed required
  - **Source and meaning.** —.
  - **Mapping and controls.** Use governed competitor identity in observation feed. Depends on competitor master and observation feed. Stable non-empty identity token. Example — Merchant name is illustrative.
  - **Business use.** Price elasticity — High for source-specific comparisons. Markdown — Competitor-specific pricing rule.
  - **Evidence and next action.** No competitor identifiers. Display names can change. Request authoritative competitor feed.

- **competitor_style_ref** · TEXT · — · **M** · External feed required
  - **Source and meaning.** —.
  - **Mapping and controls.** Capture retailer-specific product/variant reference. Depends on external observation feed. Non-empty and scoped by competitor. Example — Retailer item reference is illustrative.
  - **Business use.** Price elasticity — High for comparable item matching. Markdown — Prevents unrelated price comparison.
  - **Evidence and next action.** No competitor products. URL and variant management needed. Preserve original item ID and match provenance.

- **market_code** · TEXT · UQ tuple · **M** · External feed required
  - **Source and meaning.** —.
  - **Mapping and controls.** Map market in external price observation. Depends on market definition and store/online relationship. Controlled market identifier. Example — Market ID is illustrative.
  - **Business use.** Price elasticity — High for geographic comparison. Markdown — Enforces geographic constraints.
  - **Evidence and next action.** No competitor market information. Country, region and channel scope can differ. Agree market definition.

- **competitor_price** · DECIMAL · — · **M** · External feed required
  - **Source and meaning.** —.
  - **Mapping and controls.** Capture observed comparable offer and applicable terms. Depends on external offer, unit, tax and currency. Non-negative, comparable offer basis. Example — Monetary comparable offer is illustrative.
  - **Business use.** Price elasticity — High for cross-price response if identified. Markdown — Supports competitor constraints.
  - **Evidence and next action.** No competitor price data. Combination of comparability and endogeneity issues. Source observed offers and terms.

- **currency_code** · TEXT · — · **M** · External feed required
  - **Source and meaning.** —.
  - **Mapping and controls.** Read currency from external offer. Depends on offer feed and exchange-rate policy for conversions. Agreed currency code set. Example — EUR is illustrative.
  - **Business use.** Price elasticity — Supports comparability. Markdown — Essential FX normalization.
  - **Evidence and next action.** No competitor or internal monetary prices. Market alone need not establish currency. Require recorded currency.

- **observed_date** · DATE · — · **M** · External feed required
  - **Source and meaning.** —.
  - **Mapping and controls.** Preserve observation date and retain the raw timestamp in staging. Depends on a dated feed and local timezone. Require a valid as-of date. Example — A dated competitor capture is illustrative.
  - **Business use.** Price elasticity — Essential for as-of eligibility. Markdown — Ensures timely constraint.
  - **Evidence and next action.** No dated external observations. Multiple prices within day/week may occur. Request timestamped snapshots.

## Attribute availability

Direct **9**, easy derivation **21**, conditional **12**, missing **31**. Verified attribute availability is **(9 + 21) ÷ 73 × 100 = 41.10%**. This is a count of fields with usable verified source semantics or derivations. It measures neither row completeness nor business readiness. A direct field can contain a null, as weekly discount does. The normalized reference and the calculated offer index are useful inputs outside the monetary field mappings. Promotion and competitor keys become usable after their corresponding observations exist.

- **Dimensions, verified fields / mapped fields.** Product 4/6, store 2/6, season 3/5, season-week 6/7, promotion 0/5.
- **Facts, verified fields / mapped fields.** Weekly sales 7/11, price history 4/8, inventory 4/9, promotion style 0/7, competitor price 0/9.

## Attribute dependencies

1. **Identity.** Validate the sales and pricing pair keys, retain source code namespaces, register store IDs and resolve parent IDs before minting fact IDs. Enforce the composite key after unpivoting and preserve the raw pair and lifecycle position in staging.
2. **Time.** Source launch Monday plus 7 × lifecycle index gives week start. The benchmark week ends six days later. Use (season_id, week_start_date) for season-week identity. Calendar month and year are based on the start date. Validate the receipt and merchant calendars independently.
3. **Price.** Index offer = reference index × (1 − discount fraction). For style 2, shop 51, lifecycle index 11, 0.0549442093112735 × 0.80 ≈ 0.04395537. A blank discount leaves the proxy blank. Monetary offer, actual paid price, action type and markdown depth require separately sourced histories.
4. **Inventory.** For a verified ledger, closing stock = opening stock + receipts − stock-depleting sales + signed other movements. Carry verified prior close forward only across a reconciled boundary. Return-to-stock appears once according to the accounting contract. Days out of stock require observations within the week.
5. **Finance.** Season gross margin amount = sum of net revenue less sum of COGS for the agreed scope. Margin rate divides that amount by net revenue when meaningful. If the policy objective includes clearance proceeds, holding or disposal, define those components separately and avoid double counting recognized COGS. A single static unit cost may require an effective-dated source at staging grain.
6. **Treatment and context.** Promotion exposure depends on campaign eligibility, dates and stacking. Competitor prices depend on comparable-product matching, observed timestamps, market and currency. As-of availability governs every optional covariate.

## Data quality findings

- Sales and pricing match one-to-one across every pair. After aligning columns 0–11, the 1,282,200 triplets have zero duplicates. There are 354 observed season–Monday combinations over 173 distinct Mondays, with 116 Mondays appearing in more than one season. Launch dates are 2016-11-28 through 2019-12-30. The final derived week starts 2020-03-16.
- Raw weekly quantities are signed whole values in a floating-point CSV. They range from −3 to 53 with 477,680 zeros (37.25%), 3,386 negatives (0.26%) and no blanks. Both shipped scalar files contain 53. Multiplication by 53 recovers raw quantities and the restock scalar in the forecast splits within floating-point tolerance. Sale sign alone cannot identify returns. [Official baseline code](https://github.com/HumaticsLAB/visuelle2.0-code/blob/main/forecast_stat.py)
- Discounts range from 0 to 0.92. One blank occurs for style 4613, shop 102, index 0. All zero-sales weeks have an offer index. At 12 decimal places, 80,167 pairs vary in observed offer index, 47,601 have at least three levels and 6,571 have at least five. The median is two. Lower demand later in the lifecycle coincides with deeper discounts and heavier discount exposure.
- Of 949,766 receipt rows, 412,793 match benchmark pairs. A provisional ISO week join aligns 313,022 positions (24.41%). The source receipt key repeats once outside that aligned subset. The sales restock scalar equals total matched receipt quantity for all 106,839 pairs with source events. Eleven pairs have a positive scalar without matching events. With pre-launch receipts carried in, receipt-only accounting still produces 7,003 negative diagnostic balances across 1,859 pairs.
- The published benchmark describes a recent-pair holdout. Locally, the latest train launch (2019-11-11) is later than the earliest test launch (2019-05-06), and 503 style codes occur in both. Use explicit observation cutoffs and keep data available after forecast origin out of features. [Benchmark paper, §3](https://openaccess.thecvf.com/content/CVPR2022W/CVFAD/papers/Skenderi_The_Multi-Modal_Universe_of_Fast-Fashion_The_Visuelle_2.0_Benchmark_CVPRW_2022_paper.pdf)

## Missing attribute priorities

1. **First for policy validation.** Obtain the merchant season/policy clock, complete executed price and sales histories through Week 23 and final clearance, monetary and refund data, time-valid costs, sellable stock snapshots, daily stock availability and movement ledgers. Agree policy eligibility, margin definition and terminal stock treatment.
2. **Next for price sensitivity.** Resolve gross/net and correction conventions, store channels, item and store identity bridges, campaign eligibility and price-event reasons. Seek independent price variation or a credible identification design before causal use.
3. **Optional controls.** Add competitor observations only with timestamped comparables and market/currency lineage. Merchant product grouping and geography can improve pooling if crosswalks are available.

## Objective coverage and limitations

Observed units and relative offer indices permit short-horizon association studies, especially with pooled groups. Review support at the level of a proposed action and flag extrapolation. Compare against a last-observation or training-only seasonal/lifecycle baseline on forward holdouts using MAE and WAPE with coverage and group breakdowns. Define handling of signed quantities and zero denominators before evaluation. Price assignments may respond to inventory, slow sales, season timing and promotions. Stock and campaign gaps limit causal or intervention claims even if the forecast improves.

The 12-week horizon contains neither lifecycle Week 18 nor Week 23. If the rule uses season weeks, the benchmark has no official season anchor or complete policy exposures. Loyalty records can reach later lifecycle weeks but lack all-shop outcome coverage, linked executed prices and costs. The benchmark therefore cannot validate the actual rule against an alternative on season margin. A what-if assistant can show bounded relative scenarios with provenance, confidence and support checks, pending a real decision dataset.

## Stage 3 conclusion and Stage 4 prerequisites

Use the verified weekly panel for a short-horizon benchmark track. Before policy work, request a Threadline data contract covering launch and season calendars, price events, paid and returned quantities, monetary sales and COGS, inventory availability and full-season endpoints. Reconcile one sampled season end to end before expanding the pipeline. Seek the applicable dataset terms before commercial use or redistribution. [Publisher download page](https://humaticslab.github.io/forecasting/visuelle) · [Source-code repository license](https://github.com/HumaticsLAB/visuelle2.0-code/blob/main/LICENSE.txt)

If an approved simulation precedes real data access, preserve original observations, connect added inputs to original style/shop/week identifiers, document dependencies and assumptions, and test realistic bounds, variation and ledger consistency. Label synthetic inputs and every downstream metric that uses them. Simulated results can exercise the workflow and quantify sensitivity to assumptions. Historical margin validation requires merchant evidence.
