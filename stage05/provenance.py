"""Field-level lineage. Fail on any output field without a rule."""
from .common import check

ORIGINAL = "Original"
DERIVED = "Derived from original"
UNKNOWN = "Unresolved"
SYNTHETIC = "Synthetic generated"
DEPENDENT = "Derived from synthetic information"


def provenance(history, tables):
    rows = []
    for layer, frames in [("historical", history), ("simulation", tables)]:
        for name, frame in frames.items():
            rules = {}

            def assign(columns, label, explanation):
                for field in columns.split():
                    rules[field] = (label, explanation)

            assign("style_id category_name color fabric", ORIGINAL,
                   "sales.csv external_code and stable product tags")
            assign("store_id store_code", ORIGINAL, "sales.csv retail including zero")
            if layer == "historical":
                assign("release_date season_id reported_units lifecycle_week_index", ORIGINAL,
                       "sales.csv pair, season, signed weekly value and numeric header")
                assign("reference_index discount_fraction", ORIGINAL,
                       "price_discount_series.csv price and aligned weekly fraction, preserving nulls")
                assign("zero_reported_units_flag", DERIVED, "Exact equality of signed units to zero")
                assign("offer_index", DERIVED, "Reference index times one minus discount, null propagates")
                assign("season_year season_name", DERIVED, "SS/AW prefix and 2000 plus source suffix")
                assign("start_date end_date", UNKNOWN, "No verified merchant boundaries")
                assign("week_id week_start_date week_end_date calendar_month calendar_year", DERIVED,
                       "Release Monday plus seven days per index. Key from sorted season and Monday")
                assign("units_received", DERIVED,
                       "Provisional ISO event sum by pair and Monday. Absence unknown, coverage unresolved")
                if name == "receipt_events":
                    assign("style_id store_id year week qty", ORIGINAL,
                           "restocks.csv external_code, retail, year, week and qty")
                    assign("source_row week_start_date alignment", DERIVED,
                           "Zero-based source data row, provisional ISO Monday and pair-window classification")
            else:
                assign("style_id store_id", DEPENDENT,
                       "Scenario assortment references source styles and stores or configured online ID")
                if name == "dim_product":
                    assign("style_id", ORIGINAL, "sales.csv external_code selected for pilot")
                if name == "dim_store":
                    assign("store_id", SYNTHETIC, "Online ID only",)
                    assign("store_code", ORIGINAL, "Physical retail code. Online has no source code")
                    rules["store_id"] = ("Original / Synthetic generated",
                                         "Physical retail preserved. Only ONLINE uses configured ID")
                assign("channel_type city_name region country_code", SYNTHETIC,
                       "Configured India allocation shuffled by seed. Nationwide online city unknown")
                assign("season_id season_year season_name start_date end_date week_of_season", SYNTHETIC,
                       "Scenario calendar or campaign windows from config")
                assign("week_id week_start_date week_end_date calendar_month calendar_year", DEPENDENT,
                       "Scenario Monday to Sunday, sequential key local to the scenario")
                assign("product_group_name", DEPENDENT,
                       "Versioned source-category mapping, including provisional maxi and cardigans")
                assign("launch_week", SYNTHETIC, "Seeded pair launch within configured bounds")
                assign("regular_price style_median_inr", DEPENDENT,
                       "Scale source reference by K. Median across all original shops for style and online")
                assign("cost_ratio", SYNTHETIC, "One triangular draw per style from product group bounds")
                assign("unit_cost", DEPENDENT, "Style median times cost ratio, rounded half up")
                assign("promo_id promo_name promo_type promo_discount_fraction", SYNTHETIC,
                       "Configured campaign ordinal, name, type and depth")
                assign("promo_style_id exposure_days", DEPENDENT,
                       "Eligible active style and store during a whole campaign week")
                assign("price_type markdown_fraction discount_fraction offered_price", DEPENDENT,
                       "Active policy or campaign reason and effective depth applied once to regular price")
                assign("group_count global_fallback observed_mean latest_week_end base_rate age_factor",
                       DEPENDENT, "Pre-cutoff nonnegative zero-discount units by mapped group and age. "
                       "Configured fallback, normalized age tail and online multiplier where applicable")
                assign("lifecycle_week_index", DEPENDENT, "Merchant week minus launch week")
                if name == "calibration":
                    assign("lifecycle_week_index", ORIGINAL, "Historical sales header for descriptive pooling")
                assign("initial_stock planned_receipts", DEPENDENT,
                       "Ceiling of configured cover times base rate at launch and receipt ages")
                assign("uniform", SYNTHETIC, "Seeded by component, style, shop and week, excluding policy")
                assign("expected_demand demand_units", DEPENDENT,
                       "Rate times age, offer ratio to elasticity power and extra lift. Poisson inverse CDF")
                assign("inventory_id sales_id", DEPENDENT, "Ordinal of sorted active key within run")
                assign("units_received opening_stock_units closing_stock_units", DEPENDENT,
                       "Fixed receipts, opening from launch or prior close, deduct constrained sales")
                assign("units_sold unfilled_units", DEPENDENT,
                       "Sales capped at available stock. Unfilled equals demand less sales")
                assign("other_stock_movements units_returned", SYNTHETIC, "Pilot assumption of zero")
                assign("days_out_of_stock", UNKNOWN, "No daily timing available")
                assign("reported_units zero_reported_units_flag", DEPENDENT,
                       "Simulated net units and equality to zero, with no historical observation implied")
                assign("net_revenue total_cogs gross_profit below_cost", DEPENDENT,
                       "Net units times offer or unit cost, difference for profit, offer below unit cost")
            check(set(frame) <= set(rules), f"Missing provenance for {name}: {set(frame) - set(rules)}")
            for field in frame:
                label, description = rules[field]
                rows.append(dict(layer=layer, table=name, attribute=field,
                                 provenance=label, rule=description))
    return rows
