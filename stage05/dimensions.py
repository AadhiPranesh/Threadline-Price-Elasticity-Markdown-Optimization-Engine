"""Build scenario dimensions, launch schedule and active weekly keys."""
import numpy as np
import pandas as pd

from .common import KEY, PAIR, check, rng, unique
from .history import calendar_fields, seasons


def scenario_calendar(settings):
    year = settings["season_year"]
    kind = settings["season_type"]
    start = pd.Timestamp(year=year, month=1, day=1)
    start += pd.Timedelta(days=(-start.weekday()) % 7)
    if kind == "AW":
        start += pd.Timedelta(weeks=settings["autumn_offset_weeks"])
    code = f"{kind}{year % 100:02d}"
    season = seasons([code])
    check(season.season_year.item() == year, "Year outside the supported century")
    numbers = np.arange(1, settings["weeks"] + 1)
    weeks = calendar_fields(pd.DataFrame({
        "season_id": code, "week_id": numbers, "week_of_season": numbers,
        "week_start_date": pd.date_range(start, periods=len(numbers), freq="W-MON")}))
    season["start_date"] = start
    season["end_date"] = weeks.week_end_date.max()
    check((season.end_date.item() - start).days + 1 == len(numbers) * 7, "Calendar length")
    return season, weeks


def scenario_stores(original, sim):
    spec = sim["stores"]
    stores = original.copy().reset_index(drop=True)
    check(spec["online_id"] not in set(stores.store_id), "Online ID collision")
    locations = [(region, city) for region, cities in spec["physical_geography"].items()
                 for city, count in cities.items() for _ in range(count)]
    check(len(locations) == len(stores), "Geography count mismatch")
    rng(sim, "geography").shuffle(locations)
    stores["region"], stores["city_name"] = zip(*locations)
    stores["channel_type"] = "PHYSICAL"
    stores.loc[len(stores)] = dict(store_id=spec["online_id"], store_code=None,
                                   channel_type="ONLINE", region=spec["online_region"], city_name=None)
    stores["store_code"] = stores.store_code.astype("Int64")
    stores["country_code"] = sim["country_code"]
    unique(stores, ["store_id"])
    physical = stores[stores.channel_type == "PHYSICAL"]
    check(physical.store_id.eq(physical.store_code).all() and
          set(physical.store_id) == set(original.store_id), "Store lineage mismatch")
    return stores


def dimensions(config, hist, size):
    sim = config["simulation"]
    cal = sim["calendar"]
    season, weeks = scenario_calendar(cal)
    stores = scenario_stores(hist["dim_store"], sim)
    products = hist["dim_product"].copy().reset_index(drop=True)
    mapping = {label: group for group, labels in config["taxonomy"]["groups"].items() for label in labels}
    products["product_group_name"] = products.category_name.map(mapping)
    check(products.product_group_name.notna().all(), "Missing group")
    unique(products, ["style_id"])
    counts = sim["samples"][size]
    physical = hist["panel"][PAIR].drop_duplicates()
    online = rng(sim, size, "online").choice(sorted(products.style_id),
                                            counts["online_styles"], replace=False)
    assortment = pd.concat([physical, pd.DataFrame({"style_id": online,
                            "store_id": sim["stores"]["online_id"]})], ignore_index=True)
    unique(assortment, PAIR)
    check(len(physical) == counts["physical_pairs"], "Wrong physical assortment")
    assortment["launch_week"] = [
        rng(sim, "launch", style, shop).integers(cal["launch_week_min"], cal["launch_week_max"] + 1)
        for style, shop in assortment[PAIR].itertuples(index=False, name=None)]
    active = assortment.merge(weeks[["week_id", "week_of_season"]], how="cross")
    active = active[active.week_of_season >= active.launch_week].copy().reset_index(drop=True)
    active["lifecycle_week_index"] = active.week_of_season - active.launch_week
    unique(active, KEY)
    check(len(active) == (cal["weeks"] + 1 - assortment.launch_week).sum(), "Launch coverage")
    return {"dim_store": stores, "dim_product": products, "dim_season": season,
            "dim_season_week": weeks, "assortment": assortment}, active
