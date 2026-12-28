# Stage 04 — Synthetic Data Generation Strategy

**Project:** Threadline Price Elasticity & Markdown Optimization Engine  
**Date:** 13 December 2026  
**Status:** Planning specification complete; assumptions proposed for review; implementation pending (Stage 05).

## 1. Purpose and scope

Develop a reproducible, business-constrained data generation pipeline for an internship-scale price and markdown recommendation prototype. Visuelle 2.0 remains the primary source for historical observed-sales modeling. Synthetic data supplies missing commercial and operational context for a separate policy simulator. No data generation or model training is performed in Stage 04.

Threadline's brief describes approximately 180 physical stores, one online channel, two seasons per year, and markdowns of 30% at Week 18 and 50% at Week 23. The prototype will use the released 110 store identities plus one simulated online store; it does not claim to reproduce the full merchant network. The simulated market is India (INR), not the actual market of the Italian source retailer.

## 2. Evidence and limitations

Stage 03 documented 73 attributes across ten entities (including `store_code` as an added alternate key): 9 direct, 21 easy derivations, 12 conditional and 31 missing. Verified availability was 41.10%; synthetic completion does not increase this evidence score. The source has 5,355 product codes, 110 shop codes, 106,850 matched pairs and 1,282,200 weekly observations, with 12 lifecycle weeks per pair. Monetary price denominators, campaign reasons, inventory snapshots, stockouts, cost, and the merchant calendar are not established. A receipts-only reconstruction produced 7,003 negative diagnostic balances. The published forecast split overlaps in launch dates.

Reference: `docs/Stage_03_Attribute_Mapping.md` and the Stage 03 dataset knowledge base. Dataset: [official Visuelle 2.0 release](https://humaticslab.github.io/forecasting/visuelle). Check applicable dataset terms before redistribution or commercial use.

## 3. Architecture and provenance

| Layer | Purpose | Contents |
|---|---|---|
| Raw | Immutable evidence | Original CSVs and source manifest |
| Historical analytical | Observed-sales modeling | Validated pair/week panel, raw signed quantities, normalized price/discount and derived offer index, verified joins |
| Reconstructed scenario | Optional accounting diagnostic | Synthetic monetary fields and feasible inventory reconstructions linked to original observations |
| Full-season simulation | Policy comparison | Separate calendar, generated campaigns, inventory, demand, sales, returns and financials |

The historical track must not receive synthetic promotion, geography, competitor, inventory or demand as if they were observed controls. Unknown fields remain null or absent in source-backed tables. Preserve original missingness. Store lineage in a manifest/sidecar keyed by table, scenario and primary key (or field-level rule plus exceptions). Label Original, Derived from original, Unresolved, External, Synthetic required/generated, and Derived from synthetic information. Carry synthetic dependency labels into downstream metrics. Use separate directories and scenario/key namespaces rather than adding fields to the agreed ten-entity ER diagram without approval.

## 4. Stage 4.1–4.14 decisions

| Stage | Method | Status |
|---|---|---|
| 4.1 Business assumptions | 26-week merchant season, INR, persistent 30% then 50% baseline markdown | Proposed calendar and persistence |
| 4.2 Architecture | Immutable raw; historical vs scenario tracks; Python, NumPy, pandas | Selected design |
| 4.3 Product/store | Preserve source identities; five apparel groups; 110 assumed physical + one online | India and direct store IDs selected; crosswalk and geography proposed |
| 4.4 Calendar | Preserve historical dates; separately generate merchant season clock | Proposed anchor rule |
| 4.5 Price | Common positive scale for normalized reference index; calculate offer | Factor pending descriptive calibration |
| 4.6 Cost | One style-level cost; triangular ratio times median regular price | Proposed ratio ranges |
| 4.7 Promotion | Calendar campaigns, bounded discounts, no stacking | Proposed eligibility/frequency |
| 4.8 Inventory | Feasible historical reconstruction; forward simulation ledger | Proposed receipt/return/timing assumptions |
| 4.9 Sales/returns | Preserve signed raw values; scenario accounting split; calculated financials | Proposed return/refund conventions |
| 4.10 Competitor | Optional fictional comparables, stable price ratios, independent promotions | Proposed |
| 4.11 Full season | Constant-elasticity count simulator with inventory constraints | Proposed demand parameters; not causal evidence |
| 4.12 Noise | Triangular, uniform, Poisson; fixed seed; multi-seed evaluation | Proposed defaults |
| 4.13 Validation | Automated hard checks and statistical diagnostics | Planned, not executed |
| 4.14 Specification | Documentation and Stage 05 implementation handoff | Complete as a planning draft |

## 5. Entity-level generation contract

| Entity | Contract |
|---|---|
| DIM_PRODUCT | Preserve external_code, category, color, fabric; add versioned category-to-group mapping and synthetic style-level unit cost in scenario only. |
| DIM_STORE | Use released retail code directly as store_id (Stage 04 decision); retain store_code as lineage in staging until schema update is reviewed. Historical channel/location unknown where unverified. Scenario: 110 PHYSICAL, one ONLINE with collision-free ID; assign IN and consistent city/region. |
| DIM_SEASON | Preserve six source season codes and derived year/name. Historical merchant boundaries unknown. Simulated boundaries defined by scenario calendar. |
| DIM_SEASON_WEEK | Historical Monday = pair launch + 7 × zero-based lifecycle index; end = Monday + 6. Key by (season_id, week_start_date). Simulated weeks numbered 1–26; separate merchant clock and lifecycle. |
| DIM_PROMOTION | Deterministic campaign IDs; names, types and inclusive start/end dates from configured synthetic calendar. No historical campaign inference from discount alone. |
| FACT_WEEKLY_SALES | Preserve signed reported units, original lifecycle index and zero flag. Scenario-only gross/return reconstruction and financials; new simulated sales generated from demand and inventory. |
| FACT_PRICE_HISTORY | Composite PK (style_id, store_id, week_id); no price_id. Historical discount and normalized indices preserved. Scenario monetary regular/offer prices and REGULAR/PROMOTIONAL/MARKDOWN types. |
| FACT_INVENTORY | Align original receipts provisionally; missing receipt completeness documented. Scenario opening, movements and stockouts assumed; closing and carry-forward calculated. |
| FACT_PROMOTION_STYLE | Campaign/product/store/week foreign keys; exposure is exact inclusive day overlap for eligible products and stores. |
| FACT_COMPETITOR_PRICE | Optional simulated competitor comparables by style/week/market, synthetic reference, price, currency and observed date. |

## 6. Generation rules and formulas

### Product, store and calendar

Use the 27 observed categories and five groups (Topwear, Bottomwear, Dresses, Outerwear, One-piece wear). Do not add accessory products to the original assortment. Store identity is fixed across weeks. Proposed physical geography allocation: South 33, North 28, West 22, East 16, Central 11; city lookup drives region. Online: IN, Nationwide, city null. Do not treat simulated geography as historical fact.

Proposed calendar: first Monday of January for SS, 26 weeks later for AW; each season spans 182 inclusive days. Any extra calendar days between annual seasons are outside the simulation. Generate scenario launch weeks separately; products cannot sell before launch. Baseline markdown fraction is 0 for weeks 1–17, 0.30 for weeks 18–22, 0.50 for weeks 23–26; promotions may occur before markdown periods, with no stacking. Do not overwrite observed discounts or map lifecycle weeks to season weeks by equality.

### Monetary prices and cost

Historical offer index = reference index × (1 − discount fraction). Missing discount stays missing. Scenario regular price = normalized reference × common scale K; offered price = regular price × (1 − effective discount). K is an assumption, not recovery of actual currency. Profile category distributions before selecting K; a proposed initial median target is INR 1,500 (K approximately 19,498 using the reported source median 0.076931). Report tails rather than silently clipping values. Do not use the benchmark sales normalization scalar as a price multiplier.

Unit cost = median scenario regular price across original stores for a style × sampled cost ratio. One fixed cost per style across stores and weeks; sample once using a triangular distribution. Proposed (minimum, mode, maximum) ratios: Topwear (0.30, 0.40, 0.50); Bottomwear (0.35, 0.45, 0.55); Dresses (0.30, 0.45, 0.55); Outerwear (0.40, 0.50, 0.60); One-piece wear (0.30, 0.45, 0.55). Monetary fields use a consistent two-decimal rounding contract. Flag below-cost offers, do not rewrite original observations.

### Promotions and competitor prices

Use a few simulated campaign windows with bounded eligibility and discounts. Proposed discount ranges: festival 10–25%, weekend 5–15%, special 10–30%. For weekly price grain, prefer whole-week campaigns for policy comparison; if a partial-week campaign is modeled, retain exposure_days and document the weekly representative offer assumption. Campaign dates and exposures must reconcile. No overlapping campaign discounts or promotion/markdown stacking in MVP. Price_type is generated from scenario action reasons, not discount depth.

Optional competitor prices use stable style-level median regular price × a sampled competitor ratio: Budget 0.75–0.95, Mid-range 0.90–1.10, Premium 1.05–1.30. Use fictional names and occasional independent discounts. Competitor fields are not required for core simulator and are not evidence of cross-price response.

### Inventory, returns and finance

Historical-linked reconstruction is diagnostic only. Assume stock-depleting sales = max(reported_units,0), returns = max(−reported_units,0), and documented return-to-stock movements; these are not verified gross sales. Compute the minimum opening stock needed to avoid negative prefix balances plus a bounded buffer, with assumed receipts timing and completeness stated explicitly. Do not use a future-informed reconstruction as a historical forecasting feature.

For a forward simulation, set initial stock and future receipts before generating demand. Available stock = opening + receipts + applicable signed movements before sales. Sales = min(demand, available stock); closing = opening + receipts − sales + signed other movements. Carry closing forward. Account for return-to-stock once only. For MVP, full-season simulated returns/other movements may be zero by explicit assumption. Generate daily availability only if daily demand and receipt timing are modeled; otherwise leave days_out_of_stock unknown, not zero. Zero observed sales never proves a stockout.

Net revenue = (sales − returns) × offered price; COGS = (sales − returns) × unit cost; gross profit = net revenue − COGS. These scenario formulas assume current-price refund and fully recoverable returns. Gross margin rate = gross profit/net revenue when net revenue > 0. Actual historical transactions and profit remain unknown.

### Full-season demand and evaluation

Expected demand = base demand × (offered price / regular price)^elasticity × lifecycle factor × promotion factor. Calibrate base demand and descriptive age profile using historical data available before the relevant cutoff, pool sparse groups, and document that observed sales are not unconstrained demand. Proposed MVP elasticity scenarios −0.5, −1.0, −1.5, −2.0; central −1.5 is an assumption. Promotion multiplier 1.0 initially (avoid double counting price effect); extra lift is optional sensitivity. Poisson demand initially; assess overdispersion before considering negative binomial. Separate simulated launch/assortment, store/online and policy inputs from original rows.

Compare current and candidate schedules with identical costs, starting inventory, receipts, assortment, launch timing, campaign rules and shared random uniforms for demand draws. Do not reuse sales generated under one price as outcomes at another price. Test multiple seeds and elasticity/cost/stock assumptions. Optimize on development scenarios and evaluate on held-out scenario seeds/parameters later. Report gross profit amount, margin rate, revenue, COGS, sell-through and remaining inventory separately. Terminal inventory treatment and merchant clearance targets require approval; MVP may report residual inventory without claiming economic value, and add salvage sensitivity separately. No guaranteed profit improvement.

## 7. Validation and delivery gates

Hard checks: unchanged source hashes; no duplicate keys, invalid FKs, impossible dates, nonpositive prices, out-of-range fractions, negative simulated stock, ledger or financial formula violations; preserved raw negative and zero observations; explicit provenance; reproducible seed/config; no future information in historical features. Allow documented historical missing values. Statistical diagnostics: compare source and generated profiles, price ratios and tails, group distributions, weekly demand means/variance/zeros and stock/clearance distributions. Flag unusual results for investigation rather than force-fit them.

## 8. Stage 05 implementation boundary

Use Python, pandas, NumPy, optional SciPy for paired count draws, Pytest and Parquet. Put assumptions in a YAML or JSON configuration. Start with a small reproducible pilot (one season, a stratified sample of about 100 existing pairs, plus a small online assortment), validate, then expand only when the pilot passes. Preserve original assortments instead of creating all style × store combinations. Generate a manifest, automated test output, validation report, and reproducible run instructions. Keep raw/generated large files and private notes out of Git unless explicitly authorized. Stage 05 is generation and validation, not model training or optimizer tuning.

## 9. Acceptance and open decisions

Stage 04 planning deliverable is complete; no synthetic records or validation results exist yet. Stage 05 cannot claim full real-data completeness. Confirm monetary scale and cost assumptions, category crosswalk, calendar anchor and promotion eligibility, receipt completeness, inventory policy, elasticity scenario ranges, return semantics and terminal stock treatment. Mentor permission to use synthetic data does not constitute approval of these values. Real-world causal elasticity and realized season margin improvement require additional merchant evidence.
