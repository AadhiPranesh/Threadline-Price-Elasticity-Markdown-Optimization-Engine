"""Monetary assumptions and campaign eligibility at one offer per active week."""
from decimal import Decimal, ROUND_HALF_UP
from statistics import median

import pandas as pd

from .common import KEY, PAIR, check, profile, rng, unique


def money(value, sim):
    unit = Decimal(1).scaleb(-sim["price"]["rounding_decimal_places"])
    return Decimal(str(value)).quantize(unit, rounding=ROUND_HALF_UP)


def price_review(sales, prices, sim):
    spec = sim["price"]
    scaled = prices.price * spec["scale_candidate"]
    qs = spec["profile_quantiles"]
    return {"reference_inr_before_rounding": profile(scaled, qs),
            "target_inr": spec["reference_median_target_inr"],
            "implied_scale": spec["reference_median_target_inr"] / float(prices.price.median()),
            "by_category": {name: profile(scaled.loc[rows.index], qs)
                            for name, rows in sales.groupby("category")},
            "extremes": prices.loc[[scaled.idxmin(), scaled.idxmax()], PAIR + ["price"]].to_dict("records")}


def price_inputs(tables, prices, sim):
    products = tables["dim_product"]
    reference = prices.loc[prices.style_id.isin(products.style_id), PAIR + ["price"]].copy()
    scale = Decimal(str(sim["price"]["scale_candidate"]))
    reference["regular_price"] = [money(Decimal(str(p)) * scale, sim) for p in reference.price]
    medians = {style: median(rows.regular_price) for style, rows in reference.groupby("style_id")}
    rows = []
    for product in products.itertuples():
        style = product.style_id
        params = sim["cost"]["triangular_cost_ratios"][product.product_group_name]
        ratio = rng(sim, "cost", style).triangular(*params)
        rows.append((style, medians[style], ratio, money(medians[style] * Decimal(str(ratio)), sim)))
    costs = pd.DataFrame(rows, columns=["style_id", "style_median_inr", "cost_ratio", "unit_cost"])
    tables["dim_product"] = products.merge(costs[["style_id", "unit_cost"]], on="style_id", validate="1:1")
    tables["cost_inputs"] = costs.drop(columns="unit_cost")
    pairs = tables["assortment"].merge(reference[PAIR + ["regular_price"]], how="left",
                                        on=PAIR, validate="1:1")
    online = pairs.store_id.eq(sim["stores"]["online_id"])
    pairs.loc[online, "regular_price"] = pairs.loc[online, "style_id"].map(
        lambda style: money(medians[style], sim))
    check(pairs.regular_price.notna().all() and pairs.regular_price.gt(0).all(), "Unpriced pair")
    tables["assortment"] = pairs


def price_schedule(tables, active, sim, policy="baseline"):
    weeks = tables["dim_season_week"].set_index("week_of_season")
    plan = active.merge(tables["assortment"][PAIR + ["regular_price"]], on=PAIR, validate="m:1")
    plan = plan.merge(tables["dim_product"][["style_id", "product_group_name"]],
                      on="style_id", validate="m:1")
    plan = plan.merge(tables["dim_store"][["store_id", "channel_type"]], on="store_id", validate="m:1")
    plan["markdown_fraction"] = 0.0
    for step in sim["policies"][policy]["markdown_steps"]:
        plan.loc[plan.week_of_season >= step["from_week"], "markdown_fraction"] = step["discount_fraction"]
    plan["discount_fraction"] = plan.markdown_fraction
    plan["price_type"] = "REGULAR"
    plan.loc[plan.markdown_fraction.gt(0), "price_type"] = "MARKDOWN"
    campaigns, exposures = [], []
    for promo_id, campaign in enumerate(sim["promotions"]["campaigns"], start=1):
        first, last = campaign["first_week"], campaign["last_week"]
        start, end = weeks.loc[first, "week_start_date"], weeks.loc[last, "week_end_date"]
        campaigns.append([promo_id, campaign["name"], campaign["type"], start, end])
        eligible = (plan.week_of_season.between(first, last) &
                    plan.product_group_name.isin(campaign["eligible_groups"]) &
                    plan.channel_type.isin(campaign["eligible_channels"]) &
                    plan.markdown_fraction.eq(0))
        depth = campaign["discount_fraction"]
        plan.loc[eligible, "price_type"] = "PROMOTIONAL"
        plan.loc[eligible, "discount_fraction"] = depth
        exposure = plan.loc[eligible, KEY].copy()
        exposure["promo_id"] = promo_id
        exposure["promo_discount_fraction"] = depth
        exposure["exposure_days"] = 7
        exposures.append(exposure)
    tables["dim_promotion"] = pd.DataFrame(campaigns, columns=[
        "promo_id", "promo_name", "promo_type", "start_date", "end_date"])
    if exposures:
        promo = pd.concat(exposures, ignore_index=True)
    else:
        promo = plan.iloc[:0][KEY].assign(promo_id=0, promo_discount_fraction=0.0, exposure_days=0)
    promo.insert(0, "promo_style_id", range(1, len(promo) + 1))
    unique(promo, KEY)
    tables["fact_promotion_style"] = promo
    plan["offered_price"] = [money(p * (1 - Decimal(str(d))), sim)
                             for p, d in zip(plan.regular_price, plan.discount_fraction)]
    unique(plan, KEY)
    check(plan.offered_price.gt(0).all() and plan.offered_price.le(plan.regular_price).all(),
          "Invalid offer")
    check(len(promo) == plan.price_type.eq("PROMOTIONAL").sum(), "Exposure mismatch")
    tables["fact_price_history"] = plan[KEY + ["regular_price", "price_type", "discount_fraction",
                                                "markdown_fraction", "offered_price"]]
