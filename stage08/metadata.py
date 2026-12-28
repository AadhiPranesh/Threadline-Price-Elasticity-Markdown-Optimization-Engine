"""Field definitions and provenance rules for each stored column."""
from .core import AGE,GROUP

GRAINS = {
    "dim_product":"style_id", "dim_store":"store_id", "dim_season":"season_id",
    "dim_season_week":"week_id", "dim_promotion":"promo_id", "fact_inventory":"inventory_id",
    "fact_price_history":"style_id store_id week_id", "fact_promotion_style":"promo_style_id",
    "fact_weekly_sales":"sales_id","fact_competitor_price":"comp_price_id",
    "panel":"style_id store_id week_id","receipt_events":"source_row","unmatched_receipts":"source_row",
    "assortment":"style_id store_id season_id","calibration":"product_group_name lifecycle_week_index",
    "season_mapping":"source_season_id","cost_inputs":"style_id","product_demand_factors":"style_id",
    "shared_inputs":"style_id store_id week_id","outcomes":"style_id store_id week_id",
    "competitor_inputs":"comp_price_id"
}

# Formula text names the inputs explicitly. Imported values keep the original column names.
BASE = {
 "style_id":"Source style key | external_code",
 "store_id":"Shop join key | retail for physical records, configured 1000 for online",
 "store_code":"Original shop identifier | retail for physical stores only",
 "category_name":"Apparel label | category",
 "color":"Dominant colour | color",
 "fabric":"Fabric tag | fabric",
 "season_id":"Scenario season key | cohorts[source season]",
 "source_season_id":"Original cohort key | season",
 "season_name":"Season family | SS = Spring/Summer, AW = Autumn/Winter",
 "season_year":"Label year | 2000 + last two digits",
 "start_date":"First season Monday | scenario start + 182 days per preceding cohort",
 "end_date":"Last season Sunday | season start + 181 days",
 "week_id":"Global scenario week key | 26 × zero-based cohort number + week_of_season",
 "week_start_date":"Monday | First Monday of January + (26 weeks for AW) + 7 × (week_of_season − 1) days",
 "week_end_date":"Sunday | week_start_date + 6 days",
 "calendar_month":"Month number | month of Monday",
 "calendar_year":"Gregorian year | year of Monday",
 "week_of_season":"Merchant policy clock | 1 + (week_id − 1) modulo 26",
 "release_date":"Source launch text | release_date",
 AGE:"Pair age | week_of_season − launch_week",
 "reported_units":"Scenario net units | units_sold − units_returned",
 "zero_reported_units_flag":"Zero report indicator | reported_units equals zero",
 "reference_index":"Normalized reference | price",
 "discount_fraction":"Effective cut | campaign depth or markdown depth, otherwise 0",
 "offer_index":"Relative offer | reference_index × (1 − discount_fraction)",
 "units_received":"Scheduled quantity | planned_receipts",
 "source_row":"Source event locator | zero-based data row in restocks.csv",
 "week":"Receipt week label | week",
 "year":"Receipt year label | year",
 "qty":"Receipt units | qty",
 "alignment":"Event timing | compare ISO Monday to launch through launch + 11 weeks, flag missing pair",
 GROUP:"Apparel family | versioned crosswalk[category]",
 "unit_cost":"Fixed INR unit cost | half-up(style_median_inr × cost_ratio, 2)",
 "channel_type":"Scenario channel | ONLINE for 1000, PHYSICAL otherwise",
 "country_code":"Market | configured IN",
 "region":"Synthetic region | city lookup or Nationwide online",
 "city_name":"Synthetic city | seeded shuffle of physical city quotas",
 "promo_id":"Campaign key | cohort offset + campaign ordinal",
 "promo_name":"Campaign label | configured name",
 "promo_type":"Campaign type | configured mechanism",
 "sales_id":"Sales row key | (week_id − 1) × pair count + pair_rank",
 "inventory_id":"Stock row key | (week_id − 1) × pair count + pair_rank",
 "promo_style_id":"Exposure key | (week_id − 1) × pair count + pair_rank",
 "promo_discount_fraction":"Campaign depth | discount for eligible active pair-week",
 "exposure_days":"Covered days | seven days for a fully eligible week",
 "regular_price":"Regular INR | half-up(price × K, 2) or rounded style median online",
 "price_type":"Offer reason | regular, eligible promotion, or prevailing markdown",
 "markdown_fraction":"Persistent markdown | 0 before week 18, 0.30 through 22, 0.50 thereafter",
 "offered_price":"Offer INR | half-up(regular_price × (1 − discount_fraction), 2)",
 "opening_stock_units":"Opening units | initial allocation or prior week closing units",
 "closing_stock_units":"Closing units | opening + receipts − sold + other movements",
 "other_stock_movements":"Signed adjustments | zero assumed",
 "days_out_of_stock":"Daily unavailable count | unknown without daily timing",
 "units_sold":"Realized units | minimum of demand and opening + receipts",
 "units_returned":"Returned units | zero assumed",
 "net_revenue":"Net sales INR | (sold − returned) × offered_price",
 "total_cogs":"Cost of goods sold INR | (sold − returned) × unit_cost",
 "comp_price_id":"Market observation key | zero-based week and style offsets plus competitor ordinal",
 "competitor_name":"Fictional seller | configured competitor label",
 "competitor_style_ref":"Fictional item | SIM plus competitor suffix and style_id",
 "market_code":"Quote market | configured IN",
 "currency_code":"Quote currency | configured INR",
 "observed_date":"Assumed quote date | simulated Monday",
 "competitor_price":"Rival offer INR | half-up(reference_inr × (1 − discount), 2)",
 "tier":"Rival segment | competitor configuration",
 "ratio":"Rival regular-price factor | uniform within tier per style and competitor",
 "discount":"Rival cut | 10% event probability, uniform configured discount on event, else zero",
 "reference_inr":"Rival regular INR | half-up(style_median_inr × ratio, 2)",
 "style_median_inr":"Reference INR | median rounded physical regular prices for style, before online rounding",
 "cost_ratio":"Cost fraction | triangular draw by group, keyed by style",
 "pair_rank":"Stable ordinal | 1-based sorted style and shop pair including online",
 "launch_week":"Scenario launch | keyed uniform integer 1 through 20",
 "group_count":"Calibration support | eligible count by group and age",
 "global_fallback":"Insufficient group support | group_count below 30",
 "observed_mean":"Calibration proxy | mean eligible units by group and age or same-age fallback",
 "latest_week_end":"Cutoff control | latest eligible Sunday for this age across groups",
 "base_rate":"Adjusted launch rate | group launch mean × product multiplier, channel factor 1",
 "age_factor":"Lifecycle multiplier | approved ages 0–11, then max(0.10, age-11 factor × 0.90^(age−11))",
 "evidence":"Number of eligible observations | count of pre-cutoff nonnegative zero-discount positions",
 "observed":"Eligible signed-unit subtotal | sum by style over eligible positions",
 "expected":"Comparable subtotal | sum of observed_mean over the same group-age positions",
 "latest_end":"Product cutoff | latest eligible Sunday for style",
 "raw_ratio":"Relative volume | observed / expected if supported",
 "weight":"Shrinkage weight | evidence / (evidence + 30) if eligible, else zero",
 "multiplier":"Style effect | clip(1 + weight × (raw_ratio − 1), 0.55, 1.80), else 1",
 "clipped":"Limit flag | multiplier differs from unbounded shrunken estimate",
 "eligible":"Enough evidence | count ≥ 12 and positive expected units",
 "initial_stock":"Launch allocation | ceiling(8 × adjusted rate) at age 0, else zero",
 "planned_receipts":"Ex ante delivery | ceiling(2 × adjusted rate) at ages 4 and 8, else zero",
 "uniform":"Shared demand quantile | seed 42 plus style, store and global week",
 "expected_demand":"Expected units | base_rate × age_factor × (offered_price / regular_price)^−1.5 × 1",
 "demand_units":"Latent units | inverse CDF at uniform using Poisson at launch and NB2 afterward",
 "unfilled_units":"Unmet units | demand_units − units_sold",
 "gross_profit":"Gross profit INR | net_revenue − total_cogs",
 "below_cost":"Loss-price indicator | offered_price < unit_cost"
}

HISTORY={
 "store_id":"Source shop | retail",
 "season_id":"Original seasonal cohort | season",
 "week_id":"Historical week key | ordinal of sorted distinct season and Monday",
 "week_start_date":"Observed week Monday | release_date + 7 × original index days",
 "start_date":"Official season start | unknown",
 "end_date":"Official season end | unknown",
 AGE:"Original position | integer weekly column header 0–11",
 "reported_units":"Signed weekly observations | sales.csv numeric header value",
 "discount_fraction":"Source weekly fraction | price_discount_series.csv numeric header value",
 "units_received":"Observed receipt quantity | sum(qty) for matched pair and ISO week with events"
}
SPECIAL={
 ("dim_promotion","start_date"):"First campaign day | Monday of first eligible week",
 ("dim_promotion","end_date"):"Last campaign day | Sunday of last eligible week",
 ("calibration",AGE):HISTORY[AGE],
 ("calibration","base_rate"):"Group launch proxy | observed_mean at index zero",
 ("calibration","age_factor"):"Approved observed-age factor | max(0.20, observed_mean / group launch mean)"
}

SOURCES={
 "style_id":"sales.csv.external_code","store_id":"sales.csv.retail (physical only)",
 "store_code":"sales.csv.retail","category_name":"sales.csv.category","color":"sales.csv.color",
 "fabric":"sales.csv.fabric","season_id":"sales.csv.season","source_season_id":"sales.csv.season",
 "release_date":"sales.csv.release_date","reference_index":"price_discount_series.csv.price",
 "regular_price":"price_discount_series.csv.price","style_median_inr":"price_discount_series.csv.price",
 GROUP:"sales.csv.category"
}
DEPENDENCIES={
 "panel":"sales and price pair + original position, season calendar, aligned receipts",
 "receipt_events":"restocks event, pair and ISO calendar",
 "unmatched_receipts":"restocks event and absent source pair",
 "dim_product":"source style tags, group crosswalk, cost inputs",
 "dim_store":"source shops, scenario roster and geography",
 "dim_season":"cohort map and calendar",
 "dim_season_week":"season and calendar",
 "dim_promotion":"campaign schedule and merchant weeks",
 "fact_weekly_sales":"assortment, age, demand, available stock, price and unit cost",
 "fact_inventory":"launch allocation, receipts and weekly sales",
 "fact_price_history":"assortment, week, campaign eligibility and policy",
 "fact_promotion_style":"campaign, active assortment, product group and channel",
 "fact_competitor_price":"competitor inputs, active style-weeks and market",
 "competitor_inputs":"style median, competitor tier and independent seeded stream",
 "assortment":"source pairs, season mapping, online eligibility and scaled prices",
 "season_mapping":"source cohort and configured synthetic code",
 "cost_inputs":"physical price references, category group and style seed",
 "calibration":"saved Stage 5 group-age means and cutoff",
 "product_demand_factors":"eligible signed units, calibration and product thresholds",
 "shared_inputs":"calibration, assortment, product factors and adjusted cover",
 "outcomes":"shared quantile, expected units, inventory, cost and offer"
}
CONFIG={
 "dim_product":"taxonomy, simulation.cost","dim_store":"simulation.stores",
 "dim_season":"cohorts, simulation.calendar","dim_season_week":"simulation.calendar, id_rules",
 "dim_promotion":"simulation.promotions","fact_weekly_sales":"simulation.inventory, id_rules",
 "fact_inventory":"recommended.applied_settings.cover, simulation.inventory",
 "fact_price_history":"simulation.price, simulation.policies, simulation.promotions",
 "fact_promotion_style":"simulation.promotions, id_rules",
 "fact_competitor_price":"recommended.competitors, id_rules","competitor_inputs":"recommended.competitors, recommended.rival_discounts, recommended.rival_probability",
 "assortment":"simulation.calendar, online_rule, simulation.price","season_mapping":"cohorts",
 "cost_inputs":"simulation.cost, simulation.price","calibration":"calibration, simulation.demand",
 "product_demand_factors":"recommended.factor_settings.product, simulation.demand.calibration_cutoff_exclusive",
 "shared_inputs":"recommended.applied_settings, simulation.seed","outcomes":"recommended.applied_settings, simulation.demand"
}


def field(layer,name,col,dtype,missing):
    formula=BASE[col]
    source=SOURCES.get(col,"No direct source column")
    config=CONFIG.get(name,"source")
    limitation="Scenario only. Monetary amounts are assumed INR."
    deps=DEPENDENCIES[name]
    nulls="Required"
    if layer=="historical":
        formula=HISTORY.get(col,formula)
        config="source, receipt_calendar"
        deps="Observed identities, pair dates and original fields" if name.startswith("dim") else deps
        limitation="Benchmark data. Gross sales, availability and monetary amounts are unverified."
        origin="Original" if col in SOURCES or col in [AGE,"reported_units","discount_fraction"] else "Derived"
        if col in ["start_date","end_date"]:
            origin="Unknown"
            nulls="Official merchant boundaries unavailable"
        if col in ["reported_units",AGE,"zero_reported_units_flag"]:
            source="sales.csv.0–11"
        if col in ["discount_fraction","offer_index"]:
            source="price_discount_series.csv.price and 0–11"
            nulls="Retain original blank and propagate to offer index"
        if col=="units_received":
            source="restocks.csv.qty, year, week, external_code, retail"
            nulls="Unknown without a matched receipt"
        if name in ("receipt_events","unmatched_receipts"):
            raw={"style_id":"external_code","store_id":"retail","week":"week","year":"year","qty":"qty"}
            origin="Original" if col in raw else "Derived"
            source="restocks.csv."+raw.get(col,"year, week and row position")
            limitation="Provisional ISO calendar. Repeated keys retained. Unmatched events can lack parents."
            if col=="week_start_date":
                formula="Provisional Monday | ISO year and week"
        if source=="No direct source column":
            source="sales.csv.season, release_date and 0–11"
    else:
        origin="Synthetic-dependent"
        if col in ["style_id","store_code","color","category_name","fabric","source_season_id"]:
            origin="Original"
        if col in ["channel_type","country_code","region","city_name","launch_week","promo_name",
                   "promo_type","promo_discount_fraction","units_returned","other_stock_movements",
                   "ratio","discount","tier","market_code","currency_code","competitor_name",
                   "cost_ratio","uniform","season_id"] and not (col=="season_id" and name!="dim_season"):
            origin="Synthetic"
        if col=="store_id":
            limitation="Original physical retail code. Only store 1000 is synthetic."
            config="simulation.stores.online_id"
        if col in ["store_code","city_name"]:
            nulls="Null only for synthetic online store 1000"
        if col=="days_out_of_stock":
            origin="Unknown"
            nulls="All null. No daily timing."
        if name in ["calibration","product_demand_factors"]:
            source="sales.csv.category, release_date, external_code, 0–11 and price_discount_series.csv.0–11"
            limitation="Pre-cutoff reported sales proxy. Product grouping and shrinkage are assumptions."
            if col==AGE:
                origin="Original"
            if col in ["evidence","observed","latest_end","latest_week_end"]:
                origin="Derived"
            if col in ["observed","latest_end","expected","raw_ratio"]:
                nulls="No eligible evidence. Use neutral multiplier."
        if name in ["fact_competitor_price","competitor_inputs"]:
            if col=="style_id":
                origin="Synthetic-dependent"
            limitation="Fictional market quote. No competitor effect in demand."
        if col==GROUP:
            limitation="Provisional grouping. Review maxi and cardigans."
    purpose,rule=formula.split(" | ")
    return dict(layer=layer,entity=name,attribute=col,data_type=str(dtype),origin=origin,
        source=source,method=purpose,formula=rule,dependencies=deps,configuration=config,
        missing_handling=nulls,missing_count=missing,limitation=limitation,
        key_component=col in GRAINS[name].split())
