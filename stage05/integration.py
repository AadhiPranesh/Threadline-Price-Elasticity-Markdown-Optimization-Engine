"""Integrate weekly V7 facts and derive monetary measures."""
from decimal import Decimal

import pandas as pd

from .common import KEY, PAIR, check, unique


def integrate(tables, plan):
    inventory = plan[KEY + ["units_received", "opening_stock_units", "closing_stock_units",
                            "other_stock_movements", "days_out_of_stock"]].copy()
    inventory.insert(0, "inventory_id", range(1, len(plan) + 1))
    sales = plan[KEY + ["lifecycle_week_index", "units_sold", "units_returned"]].copy()
    sales.insert(0, "sales_id", range(1, len(plan) + 1))
    sales["reported_units"] = sales.units_sold - sales.units_returned
    sales["zero_reported_units_flag"] = sales.reported_units.eq(0)
    costs = sales.style_id.map(tables["dim_product"].set_index("style_id").unit_cost)
    sales["net_revenue"] = sales.reported_units * plan.offered_price
    sales["total_cogs"] = sales.reported_units * costs
    outcomes = plan[KEY + ["expected_demand", "demand_units"]].copy()
    outcomes["gross_profit"] = sales.net_revenue - sales.total_cogs
    outcomes["below_cost"] = plan.offered_price < costs
    outcomes["unfilled_units"] = outcomes.demand_units - sales.units_sold
    tables.update(fact_inventory=inventory, fact_weekly_sales=sales, outcomes=outcomes)
    for frame in (inventory, sales, outcomes):
        unique(frame, KEY)
        check(frame[KEY].equals(plan[KEY]), "Weekly integration error")
    check(sum(outcomes.gross_profit) == sum(sales.net_revenue) - sum(sales.total_cogs),
          "Financial totals differ")


def summary(tables):
    sales, inventory = tables["fact_weekly_sales"], tables["fact_inventory"]
    outcomes = tables["outcomes"]
    supplied = int(tables["shared_inputs"].initial_stock.sum() + inventory.units_received.sum())
    revenue, cogs = sum(sales.net_revenue), sum(sales.total_cogs)
    profit = revenue - cogs
    check(isinstance(profit, Decimal), "Financial precision lost")
    sold = int(sales.units_sold.sum())
    closing = int(inventory.sort_values(KEY).groupby(PAIR).closing_stock_units.last().sum())
    check(supplied == sold + closing, "Season stock mismatch")
    return dict(active_weeks=len(sales), styles=sales.style_id.nunique(),
                physical_shops=sales.loc[sales.store_id.isin(tables["dim_store"].loc[
                    tables["dim_store"].channel_type == "PHYSICAL", "store_id"]), "store_id"].nunique(),
                supplied=supplied, demand=int(outcomes.demand_units.sum()), sold=sold,
                unfilled=int(outcomes.unfilled_units.sum()), remaining=closing, sell_through=sold / supplied,
                revenue_inr=str(revenue), cogs_inr=str(cogs), gross_profit_inr=str(profit),
                margin_rate=float(profit / revenue) if revenue > 0 else None,
                below_cost_weeks=int(outcomes.below_cost.sum()),
                price_types=tables["fact_price_history"].price_type.value_counts().to_dict())
