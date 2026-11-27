"""Population change from the registered-resident series (pipeline/build/growth.py)."""

import unittest

from pipeline.build import growth

POPULATION = {"series": {"years": [2020, 2021, 2025], "counties": {
    "11110": [150, 100, 110], "11140": [150, 100, 90], "41110": [300, 200, 230], "51820": [30, None, 27],
}}}


class RateTest(unittest.TestCase):
    def test_rate(self):
        self.assertEqual(growth.rate(110, 100), 0.1)
        self.assertEqual(growth.rate(126, 100), 0.26, "a new town does add a quarter in four years")
        self.assertIsNone(growth.rate(100 * (1 + growth.MAX_GROWTH) + 1, 100), "beyond the cap it is a broken series")
        self.assertIsNone(growth.rate(None, 100))
        self.assertIsNone(growth.rate(100, 0))


class GrowthTest(unittest.TestCase):
    def test_window_runs_from_the_baseline_to_the_year_shown(self):
        g = growth.Growth(POPULATION, 2025)
        self.assertEqual(g.years, [growth.BASELINE_YEAR, 2025])

    def test_a_group_of_units_is_compared_as_one_place(self):
        g = growth.Growth(POPULATION, 2025)
        self.assertEqual(g.of(["11110"]), 0.1)
        self.assertEqual(g.of(["11110", "11140"]), 0.0)  # +10 and -10 on 200
        self.assertEqual(g.series(["11110", "11140"]), {"2020": 300, "2021": 200, "2025": 200})

    def test_a_missing_year_of_any_member_gives_null_not_a_partial_sum(self):
        g = growth.Growth(POPULATION, 2025)
        self.assertIsNone(g.of(["11110", "51820"]))
        self.assertEqual(g.series(["11110", "51820"]), {"2020": 180, "2021": None, "2025": 137})
        self.assertIsNone(g.of(["99999"]))

    def test_nation_is_every_unit(self):
        full = {"series": {"years": [2021, 2025], "counties": {"a": [100, 99], "b": [100, 101]}}}
        self.assertEqual(growth.Growth(full, 2025).nation(), 0.0)

    def test_no_window_without_both_years(self):
        g = growth.Growth(POPULATION, 2024)
        self.assertIsNone(g.years)
        self.assertIsNone(g.of(["11110"]))


if __name__ == "__main__":
    unittest.main()
