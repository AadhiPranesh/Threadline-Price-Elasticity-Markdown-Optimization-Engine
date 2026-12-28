"""Independent checks run on both in-memory tables and saved Parquet data."""
from decimal import Decimal
from statistics import median

import numpy as np
import pandas as pd
from scipy.stats import poisson

from .common import KEY, PAIR, check, unique
from .history import validate_history
from .pricing import money


def validate(config, size, history, tables, release):
    sales, prices, receipts, weeks, _ = release
    sim = config["simulation"]
    counts = sim["samples"][size]
    panel = history["panel"]
    stores = tables["dim_store"]
    styles = tables["dim_product"]
    calendar = tables["dim_season_week"]
    pairs = tables["assortment"]
    offers = tables["fact_price_history"]
    stock = tables["fact_inventory"]
    transactions = tables["fact_weekly_sales"]
    promos = tables["dim_promotion"]
    exposures = tables["fact_promotion_style"]
    shared = tables["shared_inputs"]
    outcomes = tables["outcomes"]
    physical = pairs.loc[pairs.store_id.ne(sim["stores"]["online_id"]), PAIR]
    unique(pairs, PAIR)
    check(len(physical) == counts["physical_pairs"] and
          len(pairs) - len(physical) == counts["online_styles"], "Sample size mismatch")
    match = pd.MultiIndex.from_frame(sales[PAIR]).isin(pd.MultiIndex.from_frame(physical))
    check(match.sum() == len(physical), "Unobserved physical combination")
    validate_history(panel, sales[match], prices[match], weeks)
    receipt_rows = history["receipt_events"]
    raw = receipts.merge(physical, on=PAIR, validate="m:1").drop(columns="launch")
    pd.testing.assert_frame_equal(raw.reset_index(drop=True), receipt_rows.reset_index(drop=True))
    totals = raw.groupby(PAIR + ["week_start_date"]).qty.sum()
    expected = totals.reindex(pd.MultiIndex.from_frame(panel[PAIR + ["week_start_date"]]))
    pd.testing.assert_series_equal(panel.units_received.reset_index(drop=True),
                                   expected.astype("Int64").reset_index(drop=True), check_names=False)
    for layer in (history, tables):
        for entity, key in [("dim_product", "style_id"), ("dim_store", "store_id"),
                            ("dim_season", "season_id"), ("dim_season_week", "week_id")]:
            unique(layer[entity], [key])
        dates = layer["dim_season_week"]
        unique(dates, ["season_id", "week_start_date"])
        check(dates.season_id.isin(layer["dim_season"].season_id).all() and
              dates.week_start_date.dt.weekday.eq(0).all() and
              (dates.week_end_date - dates.week_start_date).dt.days.eq(6).all(), "Invalid calendar")
        source_stores = layer["dim_store"].dropna(subset=["store_code"])
        check(set(source_stores.store_id) == set(sales.store_id) and
              source_stores.store_code.eq(source_stores.store_id).all(), "Incorrect store codes")
    h_dates = history["dim_season_week"].set_index("week_id")
    check(panel.style_id.isin(history["dim_product"].style_id).all() and
          panel.week_id.map(h_dates.week_start_date).eq(panel.week_start_date).all() and
          panel.week_id.map(h_dates.season_id).eq(panel.season_id).all(), "Historical key mismatch")
    check(len(stores) == sales.store_id.nunique() + 1 and
          stores.loc[stores.channel_type == "ONLINE", "store_id"].tolist() == [sim["stores"]["online_id"]]
          and pairs.store_id.isin(stores.store_id).all() and set(pairs.style_id) == set(styles.style_id),
          "Invalid assortment parents")
    check(len(calendar) == sim["calendar"]["weeks"] and
          calendar.week_of_season.tolist() == list(range(1, len(calendar) + 1)) and
          calendar.week_start_date.diff().dropna().dt.days.eq(7).all(), "Invalid merchant weeks")
    season = tables["dim_season"].iloc[0]
    check(calendar.week_start_date.min() == season.start_date and
          calendar.week_end_date.max() == season.end_date, "Invalid season boundaries")
    unique(promos, ["promo_id"])
    unique(exposures, ["promo_style_id"])
    unique(exposures, ["promo_id"] + KEY)
    unique(exposures, KEY)
    unique(transactions, ["sales_id"])
    unique(stock, ["inventory_id"])
    check("price_id" not in offers, "Unexpected price ID")
    for frame in (transactions, stock, offers, shared, outcomes):
        unique(frame, KEY)
        check(frame[KEY].sort_values(KEY).reset_index(drop=True).equals(shared[KEY]),
              "Weekly keys disagree")
        check(all(pd.api.types.is_integer_dtype(frame[col]) for col in KEY), "Invalid key type")
    check(all(pd.api.types.is_integer_dtype(frame[col]) for frame, col in [
        (stock, "units_received"), (stock, "opening_stock_units"), (stock, "closing_stock_units"),
        (transactions, "units_sold"), (outcomes, "demand_units")]), "Non-integer units")
    check(len(shared) == (len(calendar) - pairs.launch_week + 1).sum(), "Incomplete active weeks")
    check(stock.days_out_of_stock.isna().all() and stock.other_stock_movements.eq(0).all()
          and transactions.units_returned.eq(0).all(), "Unsupported movements or stockout days")
    check(tables["calibration"].latest_week_end.lt(
        pd.Timestamp(sim["demand"]["calibration_cutoff_exclusive"])).all(), "Calibration leakage")
    check(shared.uniform.between(0, 1, inclusive="neither").all(), "Invalid shared uniforms")
    np.testing.assert_array_equal(outcomes.demand_units, poisson.ppf(shared.uniform, outcomes.expected_demand))
    check(outcomes.unfilled_units.eq(outcomes.demand_units - transactions.units_sold).all(),
          "Unfilled demand mismatch")
    validate_prices(sim, tables, prices)
    joined = shared.merge(stock, on=KEY, validate="1:1").merge(
        transactions, on=KEY + ["lifecycle_week_index"], validate="1:1")
    for frame, key in [(outcomes, KEY), (offers, KEY), (pairs[PAIR + ["launch_week"]], PAIR),
                       (styles[["style_id", "unit_cost"]], ["style_id"]),
                       (calendar[["week_id", "week_of_season"]], ["week_id"])]:
        joined = joined.merge(frame, on=key, validate="m:1")
    check(len(joined) == len(shared), "Missing parent or age mismatch")
    age = joined.week_of_season - joined.launch_week
    check(age.ge(0).all() and age.eq(joined.lifecycle_week_index).all(), "Launch violation")
    prior = joined.groupby(PAIR).closing_stock_units.shift()
    check(joined.opening_stock_units.eq(prior.fillna(joined.initial_stock)).all() and
          joined.units_received.eq(joined.planned_receipts).all(), "Stock continuity error")
    available = joined.opening_stock_units + joined.units_received
    check(joined.units_sold.eq(np.minimum(available, joined.demand_units)).all() and
          joined.closing_stock_units.eq(available - joined.units_sold).all() and
          joined.closing_stock_units.ge(0).all(), "Inventory reconciliation failed")
    check(joined.reported_units.eq(joined.units_sold - joined.units_returned).all() and
          joined.zero_reported_units_flag.eq(joined.reported_units.eq(0)).all(), "Unit mismatch")
    check(joined.net_revenue.eq(joined.offered_price * joined.reported_units).all() and
          joined.total_cogs.eq(joined.unit_cost * joined.reported_units).all() and
          joined.gross_profit.eq(joined.net_revenue - joined.total_cogs).all() and
          joined.below_cost.eq(joined.offered_price < joined.unit_cost).all(), "Financial mismatch")


def validate_prices(sim, tables, prices):
    calendar = tables["dim_season_week"].set_index("week_id")
    products = tables["dim_product"].set_index("style_id")
    channels = tables["dim_store"].set_index("store_id").channel_type
    costs = tables["cost_inputs"].set_index("style_id")
    source = prices.loc[prices.style_id.isin(products.index)]
    references = {(s, t): money(Decimal(str(p)) * Decimal(str(sim["price"]["scale_candidate"])), sim)
                  for s, t, p in source[PAIR + ["price"]].itertuples(index=False, name=None)}
    for style, rows in source.groupby("style_id"):
        base = median(references[style, shop] for shop in rows.store_id)
        references[style, sim["stores"]["online_id"]] = money(base, sim)
        ratio = costs.at[style, "cost_ratio"]
        lo, _, hi = sim["cost"]["triangular_cost_ratios"][products.at[style, "product_group_name"]]
        check(lo <= ratio <= hi and costs.at[style, "style_median_inr"] == base and
              products.at[style, "unit_cost"] == money(base * Decimal(str(ratio)), sim), "Cost mismatch")
    campaigns = sim["promotions"]["campaigns"]
    check(len(tables["dim_promotion"]) == len(campaigns), "Missing promotion")
    for promo in tables["dim_promotion"].itertuples():
        spec = campaigns[promo.promo_id - 1]
        check(promo.start_date == calendar.at[spec["first_week"], "week_start_date"] and
              promo.end_date == calendar.at[spec["last_week"], "week_end_date"], "Bad campaign dates")
    actual = {(r.style_id, r.store_id, r.week_id): (r.promo_id, r.promo_discount_fraction, r.exposure_days)
              for r in tables["fact_promotion_style"].itertuples()}
    expected = {}
    for row in tables["fact_price_history"].itertuples():
        week = calendar.at[row.week_id, "week_of_season"]
        steps = sim["policies"]["baseline"]["markdown_steps"]
        depth = next((s["discount_fraction"] for s in reversed(steps) if week >= s["from_week"]), 0.)
        reason = "MARKDOWN" if depth else "REGULAR"
        check(row.markdown_fraction == depth, "Wrong markdown depth")
        for number, campaign in enumerate(campaigns, 1):
            if (campaign["first_week"] <= week <= campaign["last_week"] and
                    products.at[row.style_id, "product_group_name"] in campaign["eligible_groups"] and
                    channels[row.store_id] in campaign["eligible_channels"]):
                depth = campaign["discount_fraction"]
                reason = "PROMOTIONAL"
                expected[row.style_id, row.store_id, row.week_id] = (number, depth, 7)
        check(row.price_type == reason and row.discount_fraction == depth and 0 <= depth < 1,
              "Action reason or depth mismatch")
        check(isinstance(row.regular_price, Decimal) and row.regular_price ==
              references[row.style_id, row.store_id] and row.offered_price > 0 and
              row.offered_price == money(row.regular_price * (1 - Decimal(str(depth))), sim),
              "Price formula mismatch")
    check(actual == expected, "Invalid promotional exposure")
