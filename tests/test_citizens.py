"""citizens.py: rows from summed 시군구 tables, figures, specialists and the reliable flag, on synthetic tables."""

import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import citizens
from pipeline.sources import mois_population

BANDS = mois_population.FINE_BANDS


def five(children, young, midlife, elders):
    ages = [0] * len(BANDS)
    for band, n in (("5-9", children), ("20-24", young), ("40-44", midlife), ("70-74", elders)):
        ages[BANDS.index(band)] = n
    return {"age": ages, "age_female": [0] * len(BANDS)}


def occupation(scale=1):
    return {"total": 100_000 * scale, "professional": 30_000 * scale, "office": 20_000 * scale,
            "service_sales": 20_000 * scale, "farming": 2_000 * scale, "craft": 18_000 * scale, "labourer": 10_000 * scale}


def commute(car, bus, subway, mixed, walk):
    return {"total": car + bus + subway + mixed + walk, "walk": walk, "bicycle": 0, "car": car, "truck": 0, "bus": bus,
            "shuttle": 0, "coach": 0, "subway": subway, "rail": 0, "taxi": 0, "scooter": 0, "other": 0, "mixed": mixed}


def education(n):
    return {"total": 10 * n, "none": 0, "primary": n, "middle": n, "high": 3 * n, "college": n, "university": 3 * n,
            "masters": n, "doctorate": 0}


def religion(none, protestant, buddhist, catholic, small=0):
    return {"total": none + protestant + buddhist + catholic + small, "religious": protestant + buddhist + catholic + small,
            "buddhist": buddhist, "protestant": protestant, "catholic": catholic, "won_buddhist": small, "confucian": 0,
            "cheondoist": 0, "daesun": 0, "daejong": 0, "other": 0, "none": none}


def tables():
    population = {"five_year": {"bands": BANDS,
                                "counties": {"A": five(10, 30, 40, 20), "B": five(30, 20, 40, 10), "C": five(5, 5, 30, 60)},
                                "nation": five(45, 55, 110, 90)}}
    census = {
        "commute_mode": {"counties": {"A": commute(300, 200, 300, 100, 100), "B": commute(600, 100, 0, 0, 300),
                                      "C": commute(80, 5, 0, 0, 15)},
                         "nation": commute(5000, 1500, 1000, 500, 2000)},
        "education": {"counties": {"A": education(100), "B": education(50), "C": education(10)}, "nation": education(1000)},
        "religion": {"counties": {"A": religion(600, 250, 100, 50), "B": religion(300, 50, 130, 20), "C": religion(50, 10, 35, 5)},
                     "nation": religion(6500, 1700, 1000, 700, 100)},
    }
    occ = {"counties": {"A": occupation(2), "B": occupation(1), "C": {**occupation(0), "total": 9000, "farming": 6000,
                                                                      "service_sales": 2000, "labourer": 1000}},
           "nation": occupation(250)}
    return citizens.Tables(population, census, occ)


class LargestRemainderTest(unittest.TestCase):
    def test_sums_exactly(self):
        got = citizens.largest_remainder({"a": 1, "b": 1, "c": 1}, 10)
        self.assertEqual(sum(got.values()), 10)
        self.assertEqual(got, {"a": 4, "b": 3, "c": 3})  # ties go to the earlier key

    def test_proportional_and_empty(self):
        self.assertEqual(citizens.largest_remainder({"a": 75, "b": 25}, 20), {"a": 15, "b": 5})
        self.assertEqual(citizens.largest_remainder({"a": 0, "b": 0}, 10), {"a": 0, "b": 0})


class RowTest(unittest.TestCase):
    def test_metropolitan_city_is_the_sum_of_its_members(self):
        t = tables()
        metro = citizens.full_row(t.records(["A", "B"]), None)
        a, b = citizens.full_row(t.records(["A"]), None), citizens.full_row(t.records(["B"]), None)
        for name in citizens.GROUPS:
            for key in metro[name]["counts"]:
                self.assertEqual(metro[name]["counts"][key], a[name]["counts"][key] + b[name]["counts"][key], (name, key))
            self.assertEqual(metro[name]["total"], a[name]["total"] + b[name]["total"])

    def test_categories_add_the_table_lines(self):
        r = citizens.full_row(tables().records(["A"]), None)
        self.assertEqual(r["age"]["counts"], {"child": 10, "young": 30, "midlife": 40, "elder": 20})
        self.assertEqual(r["commute"]["counts"]["transit"], 500)      # bus + subway (+ coach + rail)
        self.assertEqual(r["commute"]["counts"]["mixed"], 100)
        self.assertEqual(r["education"]["counts"]["lower"], 200)      # none + primary + middle
        self.assertEqual(r["education"]["bachelors_plus"], 0.4)       # university + graduate school
        self.assertEqual(r["religion"]["religious"], 0.4)
        for name, n in citizens.FIGURES.items():
            self.assertEqual(sum(r[name]["figures"].values()), n)
        self.assertNotIn("figures", r["education"])

    def test_a_member_without_a_row_makes_the_row_null(self):
        t = tables()
        del t.census["religion"]["counties"]["B"]
        r = citizens.full_row(t.records(["A", "B"]), None)
        self.assertIsNone(r["religion"])
        self.assertIsNotNone(r["commute"])

    def test_one_withheld_category_is_the_total_minus_the_rest(self):
        rec = religion(600, 250, 100, 50, small=7)
        rec["won_buddhist"] = None                       # the census withholds a small religion
        got = citizens.row("religion", rec)
        self.assertEqual(got["counts"]["other"], 7)
        self.assertEqual(got["total"], 1007)

    def test_two_withheld_categories_make_the_row_null(self):
        rec = commute(300, 200, 300, 100, 100)
        rec["walk"] = rec["mixed"] = None
        self.assertIsNone(citizens.row("commute", rec))


class SpecialistTest(unittest.TestCase):
    def setUp(self):
        self.t = tables()
        self.nat = citizens.full_row(self.t.nation(), None)

    def test_over_and_under_represented_categories(self):
        r = citizens.full_row(self.t.records(["C"]), self.nat)
        spec = {(s["row"], s["key"]): s for s in r["specialists"]}
        self.assertIn(("workforce", "farming"), spec)                 # two thirds farmers against 2% nationally
        self.assertGreaterEqual(spec[("workforce", "farming")]["ratio"], citizens.SPECIALIST_HIGH)
        self.assertLessEqual(len([s for s in r["specialists"] if s["ratio"] >= 1]), citizens.MAX_HIGH)
        self.assertLessEqual(len([s for s in r["specialists"] if s["ratio"] < 1]), citizens.MAX_LOW)
        self.assertTrue(all(s["ratio"] >= citizens.SPECIALIST_HIGH or s["ratio"] <= citizens.SPECIALIST_LOW for s in r["specialists"]))

    def test_reliable_follows_the_number_of_employed_residents(self):
        self.assertTrue(citizens.full_row(self.t.records(["A"]), self.nat)["reliable"])
        self.assertFalse(citizens.full_row(self.t.records(["C"]), self.nat)["reliable"])   # 9,000 employed

    def test_a_city_with_no_table_at_all_is_null(self):
        self.assertIsNone(citizens.full_row({name: None for name in citizens.GROUPS}, self.nat))


class CheckTest(unittest.TestCase):
    def doc(self):
        t = tables()
        nat = citizens.full_row(t.nation(), None)
        nat.pop("reliable")
        nat["specialists"] = []
        groups = {n: [{k: v for k, v in g.items() if not k.startswith("_")} for g in gs] for n, gs in citizens.GROUPS.items()}
        return {"version": 1, "vintage": "test", "year": 2025, "sources": ["kosis_census"], "figures": dict(citizens.FIGURES),
                "groups": groups, "national": nat,
                "cities": {"X": citizens.full_row(t.records(["A", "B"]), nat), "Y": None}}

    def run_check(self, doc):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "citizens.json").write_text(json.dumps(doc))
            return citizens.check(Path(d))

    def test_good_file_passes(self):
        self.assertFalse([m for lv, m in self.run_check(self.doc()) if lv == "FAIL"])

    def test_counts_that_do_not_add_up_fail(self):
        doc = self.doc()
        doc["cities"]["X"]["age"]["counts"]["child"] += 5
        self.assertTrue(any("counts sum" in m for lv, m in self.run_check(doc) if lv == "FAIL"))

    def test_origin_row_is_gone(self):
        self.assertNotIn("nativity", citizens.GROUPS)
        self.assertEqual(list(citizens.GROUPS), ["workforce", "age", "commute", "education", "religion"])


if __name__ == "__main__":
    unittest.main()
