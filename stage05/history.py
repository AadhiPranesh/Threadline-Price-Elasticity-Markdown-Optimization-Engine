"""Read-only release reconciliation and pilot historical extracts."""
from pathlib import Path

import numpy as np
import pandas as pd

from .common import KEY, PAIR, check, profile, rng, unique


def load_release(config):
    source = config["source"]
    root = Path(source["root"])

    def read(name):
        return pd.read_csv(root / source["files"][name], float_precision="round_trip").rename(
            columns={"external_code": "style_id", "retail": "store_id"})

    sales, prices, receipts = read("sales"), read("price_discounts"), read("receipts")
    labels = read("category_labels")
    weeks = [str(i) for i in range(source["lifecycle_positions"])]
    for frame in [sales, prices]:
        unique(frame, PAIR)
        check([c for c in frame if c.isdigit()] == weeks, "Unexpected weekly columns")
    sales = sales.sort_values(PAIR).reset_index(drop=True)
    prices = prices.sort_values(PAIR).reset_index(drop=True)
    check(sales[PAIR].equals(prices[PAIR]), "Unmatched sales and prices")
    counts = dict(styles=sales.style_id.nunique(), stores=sales.store_id.nunique(),
                  pairs=len(sales), weekly_positions=len(sales) * len(weeks))
    check(counts == source["expected"], f"Release counts differ: {counts}")
    tags = ["category", "color", "fabric"]
    check(not sales[tags].isna().any().any() and
          sales.groupby("style_id")[tags].nunique().eq(1).all().all(), "Conflicting product tags")
    mapping = {label: group for group, items in config["taxonomy"]["groups"].items() for label in items}
    check(set(sales.category) == set(mapping) <= set(labels.label), "Taxonomy mismatch")
    sales["product_group_name"] = sales.category.map(mapping)
    sales["launch"] = pd.to_datetime(sales.release_date, format="%Y-%m-%d")
    check(sales.launch.dt.weekday.eq(0).all(), "Invalid release Monday")
    check(sales.season.str.fullmatch("(SS|AW)[0-9]{2}").all(), "Invalid season code")
    units = sales[weeks].to_numpy()
    discounts = prices[weeks].to_numpy()
    check(np.isfinite(units).all() and np.equal(units, np.floor(units)).all(), "Invalid units")
    check((np.isnan(discounts) | ((discounts >= 0) & (discounts <= 1))).all(), "Invalid depth")
    check((np.isfinite(prices.price) & prices.price.gt(0)).all(), "Invalid reference")
    holes = [dict(style=int(sales.style_id[i]), store=int(sales.store_id[i]), index=int(j))
             for i, j in zip(*np.where(np.isnan(discounts)))]
    unique(labels, ["label"])
    unique(labels, ["label_id"])
    receipt_keys = PAIR + ["year", "week"]
    check(not receipts[receipt_keys + ["qty"]].isna().any().any() and
          receipts.qty.gt(0).all(), "Missing receipt key or invalid receipt quantity")
    iso = receipts.year.astype(str) + "-" + receipts.week.astype(str).str.zfill(2) + "-1"
    receipts["week_start_date"] = pd.to_datetime(iso, format="%G-%V-%u")
    receipts["source_row"] = receipts.index
    receipts = receipts.merge(sales[PAIR + ["launch"]], on=PAIR, how="left", validate="m:1")
    offset = (receipts.week_start_date - receipts.launch).dt.days // 7
    receipts["alignment"] = np.select(
        [offset.isna(), offset.lt(0), offset.ge(len(weeks))],
        ["unmatched_pair", "before_launch", "after_window"], default="in_window")
    quantiles = config["simulation"]["price"]["profile_quantiles"]
    report = dict(counts=counts, zeros=int((units == 0).sum()), negatives=int((units < 0).sum()),
                  signed_units=profile(units.ravel(), quantiles), missing_discounts=holes,
                  discount=profile(discounts.ravel(), quantiles),
                  unused_labels=sorted(set(labels.label) - set(mapping)),
                  receipts=len(receipts), receipt_alignment=receipts.alignment.value_counts().to_dict(),
                  duplicate_receipt_keys=int(receipts.duplicated(receipt_keys).sum()))
    return sales, prices, receipts, weeks, report


def select_pairs(sales, sim, size):
    """Allocate the physical sample evenly across the five groups, using no outcomes."""
    groups = sales.groupby("product_group_name", sort=True)
    quota, remainder = divmod(sim["samples"][size]["physical_pairs"], groups.ngroups)
    selected = []
    for i, (group, rows) in enumerate(groups):
        selected.extend(rng(sim, size, "sample", group).choice(
            rows.index, quota + int(i < remainder), replace=False))
    return sorted(selected)


def seasons(codes):
    frame = pd.DataFrame({"season_id": sorted(set(codes))})
    frame["season_year"] = frame.season_id.str[2:].astype(int) + 2000
    frame["season_name"] = frame.season_id.str[:2].map({"SS": "Spring/Summer", "AW": "Autumn/Winter"})
    frame["start_date"] = frame["end_date"] = pd.NaT
    return frame


def calendar_fields(frame):
    frame = frame.copy()
    frame["week_end_date"] = frame.week_start_date + pd.Timedelta(days=6)
    frame["calendar_year"] = frame.week_start_date.dt.year
    frame["calendar_month"] = frame.week_start_date.dt.month
    unique(frame, ["season_id", "week_start_date"])
    unique(frame, ["week_id"])
    return frame


def historical(sales, prices, receipts, weeks, indices):
    sample = sales.loc[indices]
    offers = prices.loc[indices]
    n = len(weeks)
    panel = sample.loc[sample.index.repeat(n), PAIR + ["season", "release_date", "launch"]]
    panel = panel.rename(columns={"season": "season_id"}).reset_index(drop=True)
    panel["lifecycle_week_index"] = np.tile(np.arange(n), len(sample))
    panel["week_start_date"] = panel.pop("launch") + pd.to_timedelta(panel.lifecycle_week_index * 7, unit="D")
    panel["reported_units"] = sample[weeks].to_numpy().ravel().astype("int64")
    panel["zero_reported_units_flag"] = panel.reported_units.eq(0)
    panel["reference_index"] = np.repeat(offers.price.to_numpy(), n)
    panel["discount_fraction"] = offers[weeks].to_numpy().ravel()
    panel["offer_index"] = panel.reference_index * (1 - panel.discount_fraction)
    # Derive IDs from the complete season/date vocabulary, independent of pilot selection.
    launches = sales[["season", "launch"]].drop_duplicates()
    vocabulary = pd.concat([
        launches.assign(week_start_date=launches.launch + pd.Timedelta(weeks=i))
        for i in range(n)
    ])[["season", "week_start_date"]].drop_duplicates().sort_values(["season", "week_start_date"])
    vocabulary = vocabulary.rename(columns={"season": "season_id"})
    vocabulary["week_id"] = np.arange(1, len(vocabulary) + 1)
    panel = panel.merge(vocabulary, on=["season_id", "week_start_date"], how="left", validate="m:1")
    unique(panel, KEY)
    unique(panel, PAIR + ["lifecycle_week_index"])
    subset = receipts.merge(sample[PAIR], on=PAIR, validate="m:1")
    aligned = subset.loc[subset.alignment.eq("in_window")]
    received = aligned.groupby(PAIR + ["week_start_date"], as_index=False).qty.sum()
    received = received.rename(columns={"qty": "units_received"})
    panel = panel.merge(received, on=PAIR + ["week_start_date"], how="left", validate="1:1")
    panel["units_received"] = panel.units_received.astype("Int64")
    panel = panel.sort_values(PAIR + ["lifecycle_week_index"]).reset_index(drop=True)
    validate_history(panel, sample, offers, weeks)
    products = sample[["style_id", "category", "color", "fabric"]].drop_duplicates()
    products = products.rename(columns={"category": "category_name"})
    stores = sales[["store_id"]].drop_duplicates().sort_values("store_id")
    stores["store_code"] = stores.store_id
    # Preserve every receipt at source grain through its original file and row locator.
    return {"panel": panel, "dim_product": products, "dim_store": stores,
            "dim_season": seasons(sales.season), "dim_season_week": calendar_fields(vocabulary),
            "receipt_events": subset.drop(columns="launch")}


def validate_history(panel, sample, offers, weeks):
    unique(panel, KEY)
    check(len(panel) == len(sample) * len(weeks), "Historical count mismatch")
    for i, column in enumerate(weeks):
        block = panel.loc[panel.lifecycle_week_index == i].sort_values(PAIR)
        for field in PAIR + ["release_date"]:
            np.testing.assert_array_equal(block[field], sample[field])
        np.testing.assert_array_equal(block.season_id, sample.season)
        np.testing.assert_array_equal(block.reported_units, sample[column])
        np.testing.assert_array_equal(block.zero_reported_units_flag, sample[column].eq(0))
        np.testing.assert_array_equal(block.reference_index, offers.price)
        np.testing.assert_array_equal(block.discount_fraction, offers[column])
        np.testing.assert_array_equal(block.offer_index, offers.price * (1 - offers[column]))
        np.testing.assert_array_equal(block.week_start_date, sample.launch + pd.Timedelta(weeks=i))
