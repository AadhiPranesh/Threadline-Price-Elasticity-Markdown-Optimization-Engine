"""Regression tests for the small Stage 5 smoke case and release edge cases."""
from copy import deepcopy
from decimal import Decimal
import unittest

import pandas as pd

from stage05.__main__ import build
from stage05.common import KEY, read_config
from stage05.dimensions import scenario_stores
from stage05.history import historical, load_release
from stage05.ledger import calibration, shared_inputs, simulate
from stage05.pricing import money, price_schedule
from stage05.provenance import provenance
from stage05.validation import validate


class PilotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = read_config()
        cls.sim = cls.config["simulation"]
        cls.release = load_release(cls.config)
        result = build(cls.config, cls.release, "smoke")
        cls.history, cls.tables = result["historical"], result["simulation"]

    def test_real_source_exceptions_round_trip(self):
        sales, prices, receipts, weeks, report = self.release
        self.assertEqual(report["missing_discounts"], [{"style": 4613, "store": 102, "index": 0}])
        self.assertEqual((report["zeros"], report["negatives"]), (477680, 3386))
        missing = sales.index[(sales.style_id == 4613) & (sales.store_id == 102)][0]
        negative = sales.index[sales[weeks].min(axis=1) < 0][0]
        panel = historical(sales, prices, receipts, weeks, sorted({missing, negative}))["panel"]
        self.assertEqual(panel.offer_index.isna().sum(), 1)
        self.assertLess(panel.reported_units.min(), 0)
        self.assertTrue(panel.units_received.isna().any())

    def test_receipt_staging_retains_unmatched_and_repeated_keys(self):
        events = self.release[2]
        self.assertEqual(len(events), 949766)
        self.assertTrue(events.source_row.is_unique)
        self.assertEqual(events.alignment.eq("unmatched_pair").sum(), 536973)
        self.assertEqual(events.duplicated(["style_id", "store_id", "year", "week"]).sum(), 1)

    def test_calendar_and_store_identity(self):
        weeks = self.history["dim_season_week"]
        self.assertEqual(len(weeks), 354)
        self.assertEqual(weeks.groupby("week_start_date").size().gt(1).sum(), 116)
        stores = self.tables["dim_store"]
        self.assertEqual(stores.loc[stores.store_id == 0, "store_code"].item(), 0)
        spec = deepcopy(self.sim)
        spec["stores"]["online_id"] = 0
        with self.assertRaisesRegex(ValueError, "collision"):
            scenario_stores(self.history["dim_store"], spec)

    def test_late_launch_and_half_up(self):
        self.assertEqual(money(Decimal("857.175"), self.sim), Decimal("857.18"))
        frame = self.tables["fact_price_history"].merge(self.tables["assortment"], on=["style_id", "store_id"])
        late = frame[frame.launch_week.ge(18)]
        self.assertFalse(late.empty)
        self.assertTrue(late[late.week_id.lt(23)].discount_fraction.eq(0.30).all())
        self.assertTrue(late[late.week_id.ge(23)].discount_fraction.eq(0.50).all())

    def test_no_future_calibration(self):
        sales, prices, _, weeks, _ = self.release
        cutoff = pd.Timestamp(self.sim["demand"]["calibration_cutoff_exclusive"])
        altered = sales.copy()
        for age, col in enumerate(weeks):
            after = sales.launch + pd.Timedelta(weeks=age, days=6) >= cutoff
            altered.loc[after, col] = 9999
        pd.testing.assert_frame_equal(self.tables["calibration"],
                                      calibration(altered, prices, weeks, self.sim))

    def test_policy_inputs_are_shared(self):
        tables = self.tables.copy()
        config = deepcopy(self.sim)
        config["policies"]["test"] = {"markdown_steps": []}
        shared = tables["shared_inputs"]
        active = shared[KEY + ["lifecycle_week_index"]].copy()
        active["week_of_season"] = active.week_id
        price_schedule(tables, active, config, "test")
        repeated = shared_inputs(tables, active, tables["calibration"], config)
        pd.testing.assert_frame_equal(shared, repeated, check_exact=True)
        different = simulate(repeated, tables["fact_price_history"], config)
        self.assertTrue(different.expected_demand.lt(self.tables["outcomes"].expected_demand).any())

    def test_validation_rejects_broken_outputs(self):
        for name, column, value in [
                ("fact_inventory", "closing_stock_units", -1),
                ("fact_weekly_sales", "total_cogs", Decimal("-0.01")),
                ("fact_price_history", "price_type", "UNKNOWN"),
                ("fact_promotion_style", "exposure_days", 8),
                ("fact_weekly_sales", "week_id", 999)]:
            with self.subTest(table=name, column=column):
                tables = self.tables.copy()
                tables[name] = tables[name].copy()
                tables[name].loc[0, column] = value
                with self.assertRaises((ValueError, AssertionError)):
                    validate(self.config, "smoke", self.history, tables, self.release)

    def test_provenance_coverage(self):
        rows = provenance(self.history, self.tables)
        self.assertEqual(len(rows), sum(len(t.columns) for layer in (self.tables, self.history)
                                        for t in layer.values()))
        extra = dict(self.tables, unexplained=pd.DataFrame({"unknown": [1]}))
        with self.assertRaisesRegex(ValueError, "Missing provenance"):
            provenance(self.history, extra)


if __name__ == "__main__":
    unittest.main()
