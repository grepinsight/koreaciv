"""The 시군구 columns (counties.py) and the lenses spread from them (lenses.py), on small synthetic inputs."""

import tempfile
import json
import unittest
from pathlib import Path

from pipeline.build import counties, lenses
from pipeline.core.hexgrid import HexGrid
from pipeline.sources import mois_population

BANDS = mois_population.FINE_BANDS


def raw(**over):
    """Units.raw() of a unit with every table present; `over` replaces parts of it."""
    base = {
        "population": 1000, "elders": 250, "young_women": 100, "children": 90, "growth": -0.04,
        "grdp": 50_000_000_000, "income": {"earners": 400, "pay": 16_000_000_000},
        "education": {"total": 800, "none": 20, "primary": 80, "middle": 100, "high": 300, "college": 100,
                      "university": 150, "masters": 40, "doctorate": 10},
        "commute_mode": {"total": 500, "walk": 50, "bicycle": 10, "car": 250, "truck": 20, "bus": 60, "shuttle": 10,
                         "coach": 5, "subway": 40, "rail": 5, "taxi": 5, "scooter": 5, "other": 0, "mixed": 40},
        "commute_time": {"total": 500, "under_15": 150, "15_29": 150, "30_44": 100, "45_59": 50, "60_89": 30,
                         "90_119": 15, "120_plus": 5},
        "religion": {"total": 900, "religious": 300, "buddhist": 120, "protestant": 130, "catholic": 40, "none": 600},
        "occupation": {"total": 500, "professional": 100, "office": 90, "service_sales": 110, "farming": 50,
                       "craft": 90, "labourer": 60},
        "fertility": 0.81, "foreign": {"population": 1100, "foreign": 55},
        "election": {"electors": 800, "cast": 640, "invalid": 10,
                     "votes": {"lee_jm": 300, "kim_ms": 250, "lee_js": 60, "kwon_yg": 15, "song_jh": 5}},
    }
    return {**base, **over}


class ExtinctionRiskTest(unittest.TestCase):
    def test_index_is_young_women_over_elders(self):
        self.assertEqual(counties.extinction_risk(100, 250), 0.4)
        self.assertEqual(counties.extinction_risk(300, 200), 1.5)
        self.assertIsNone(counties.extinction_risk(100, 0))
        self.assertIsNone(counties.extinction_risk(None, 250))

    def test_bands_are_taken_whole(self):
        self.assertEqual([BANDS[k] for k in counties.band_range(BANDS, 20, 39)], ["20-24", "25-29", "30-34", "35-39"])
        elders = counties.band_range(BANDS, 65, None)
        self.assertEqual(BANDS[elders[0]], "65-69")
        self.assertEqual(BANDS[elders[-1]], "100+")
        self.assertEqual([BANDS[k] for k in counties.band_range(BANDS, 0, 14)], ["0-4", "5-9", "10-14"])

    def test_a_band_cut_by_the_edge_is_refused(self):
        with self.assertRaises(ValueError):
            counties.band_range(mois_population.AGE_BANDS, 65, None)  # ten-year bands: 60-69 straddles 65

    def test_column_from_five_year_bands(self):
        women = [0] * len(BANDS)
        people = [0] * len(BANDS)
        for band, n in (("20-24", 10), ("35-39", 30), ("40-44", 99)):
            women[BANDS.index(band)] = n
        for band, n in (("60-64", 99), ("65-69", 50), ("100+", 30)):
            people[BANDS.index(band)] = n
        units = counties.Units.__new__(counties.Units)
        units._elder = counties.band_range(BANDS, counties.ELDER_FROM, None)
        units._women = counties.band_range(BANDS, *counties.YOUNG_WOMEN)
        units._child = counties.band_range(BANDS, 0, counties.CHILD_UNDER - 1)
        got = units.age_counts({"age": people, "age_female": women})
        self.assertEqual((got["young_women"], got["elders"]), (40, 80))
        self.assertEqual(counties.extinction_risk(got["young_women"], got["elders"]), 0.5)
        self.assertEqual(units.age_counts(None), {"elders": None, "young_women": None, "children": None})


class ColumnsTest(unittest.TestCase):
    def test_values_of_one_unit(self):
        v = counties.unit_values(raw())
        self.assertEqual(v["elderly"], 0.25)
        self.assertEqual(v["extinction_risk"], 0.4)
        self.assertEqual(v["income"], 40_000_000)            # pay ÷ employees, whole won
        self.assertEqual(v["gdp_per_capita"], 50_000_000)
        self.assertEqual(v["bachelors"], 0.25)               # (150 + 40 + 10) / 800
        self.assertEqual(v["transit"], 0.3)                  # bus, coach, subway, rail and mixed
        self.assertEqual(v["car"], 0.54)
        self.assertEqual(v["long_commute"], 0.1)             # 60 minutes and over
        self.assertEqual(v["professionals"], 0.2)
        self.assertEqual(v["foreign"], 0.05)
        self.assertEqual(v["religion"], "protestant")
        self.assertEqual(v["turnout"], 0.8)
        self.assertAlmostEqual(v["vote_lee_jm"], 300 / 630, places=4)   # of valid votes, not of ballots cast
        self.assertAlmostEqual(v["vote_margin"], 50 / 630, places=4)

    def test_margin_is_negative_when_the_second_candidate_leads(self):
        e = {"electors": 10, "cast": 10, "invalid": 0, "votes": {"lee_jm": 3, "kim_ms": 6, "lee_js": 1, "kwon_yg": 0, "song_jh": 0}}
        self.assertEqual(counties.unit_values(raw(election=e))["vote_margin"], -0.3)

    def test_a_missing_table_is_null_not_zero(self):
        v = counties.unit_values(raw(income=None, election=None, religion=None, foreign=None, fertility=None))
        for key in ("income", "vote_margin", "turnout", "religious", "religion", "foreign", "fertility"):
            self.assertIsNone(v[key], key)

    def test_a_withheld_part_is_null(self):
        mode = dict(raw()["commute_mode"], rail=None)
        self.assertIsNone(counties.unit_values(raw(commute_mode=mode))["transit"])

    def test_fields_describe_the_korean_tables(self):
        fs = counties.fields()
        keys = [f["key"] for f in fs]
        self.assertEqual(len(keys), len(set(keys)))
        for k in ("geoid", "name", "state", "population", "land_km2", "density", "growth", "elderly", "extinction_risk",
                  "fertility", "gdp", "gdp_per_capita", "income", "bachelors", "transit", "long_commute", "forest",
                  "farmland", "developed", "cbsa", "cell"):
            self.assertIn(k, keys)
        by = {f["key"]: f for f in fs}
        self.assertEqual({by[k]["format"] for k in ("gdp", "gdp_per_capita", "income")}, {"krw"})
        self.assertIn("DT_133001N_4215", by["income"]["description"]["en"])
        self.assertIn("DT_133001N_4215", by["income"]["description"]["ko"])
        self.assertIn("65 and over", by["extinction_risk"]["description"]["en"])
        text = " ".join(f["description"]["en"] for f in fs)
        for word in ("ACS", "FIPS", "Gazetteer", "NLCD", "county"):
            self.assertNotIn(word, text)


class HexValuesTest(unittest.TestCase):
    WORLD = {"grid": {"radius": 25.0, "cols": 2, "rows": 2}, "owner": [0, 0, 0, -1],
             "county_samples": [[0] * 7, [0, 0, 1, 1, 1, -1, -1], [1] * 7, []]}
    # cell 0: 1,000 residents of unit 0; cell 1: nobody; cell 2: 60 residents; cell 3: water
    RESIDENTS = {"residents": [1000, 0, 60, 0], "elders": [250.0, 0.0, 30.0, 0.0], "young_women": [100.0, 0.0, 3.0, 0.0],
                 "county_parts": [[[0, 1000]], [], [[1, 60]], []]}

    def test_a_hex_is_weighted_by_its_residents_and_an_empty_land_hex_by_its_samples(self):
        weights = lenses.hex_weights(self.RESIDENTS, self.WORLD)
        self.assertEqual(weights, [[(0, 1000.0)], [(0, 2), (1, 3)], [(1, 60.0)], []])

    def test_a_hex_lists_its_시군구_only_when_two_or_more_reach_the_share(self):
        weights = [[(0, 1000.0)], [(0, 2), (1, 3)], [(3, 76.0), (1, 24.0)], [(0, 960.0), (1, 40.0)],
                   [(2, 50.0), (0, 30.0), (1, 16.0), (4, 4.0)], []]
        self.assertEqual(lenses.blends(weights), {1: [[1, 60], [0, 40]], 2: [[3, 76], [1, 24]],
                                                  4: [[2, 50], [0, 30], [1, 16]]})
        doc = lenses.blend_doc(weights)
        self.assertEqual((doc["share"], doc["cells"]), (lenses.BLEND_SHARE, [1, 2, 4]))
        self.assertEqual(doc["parts"][0], [[1, 60], [0, 40]])

    def test_the_built_file_names_the_시군구_of_the_hexes_on_오산s_border(self):
        path = lenses.WEB_DATA / lenses.BLENDS
        if not path.exists():
            self.skipTest("web/data is not built")
        doc, world = json.loads(path.read_text()), json.loads((lenses.WEB_DATA / "world.json").read_text())
        geoid = [c["geoid"] for c in world["counties"]]
        by_cell = {cell: [(geoid[k], pct) for k, pct in mix] for cell, mix in zip(doc["cells"], doc["parts"])}
        self.assertEqual(by_cell[6819], [("41590", 76), ("41370", 24)])  # 화성시 and 오산시
        self.assertEqual(by_cell[6963], [("41370", 93), ("41220", 7)])  # 오산시, though the centre is in 평택시
        self.assertEqual(geoid[world["county"][6963]], "41220")
        self.assertNotIn(6818, by_cell)  # 오산시 99%: one 시군구
        self.assertEqual(lenses.check_blends(lenses.WEB_DATA, world)[0][0], "PASS")

    def test_density_is_residents_over_the_land_of_the_hex(self):
        grid = HexGrid(**self.WORLD["grid"])
        area = lenses.hex_area_km2(grid)
        density = lenses.density_values(self.RESIDENTS, self.WORLD, grid)
        self.assertEqual(density, [round(1000 / area, 2), 0.0, round(60 / area, 2), None])
        half_land = {**self.WORLD, "county_samples": [[0, 0, 0, -1, -1, -1, -1]] + self.WORLD["county_samples"][1:]}
        self.assertAlmostEqual(lenses.density_values(self.RESIDENTS, half_land, grid)[0], 1000 / (area * 3 / 7), places=2)

    def test_age_ratios_come_from_the_hex_and_stop_under_the_resident_floor(self):
        self.assertEqual(lenses.ratio_values(self.RESIDENTS, self.WORLD, "elderly", 4), [0.25, None, None, None])
        self.assertEqual(lenses.ratio_values(self.RESIDENTS, self.WORLD, "extinction_risk", 3), [0.4, None, None, None])
        self.assertEqual(lenses.ratio_values(self.RESIDENTS, self.WORLD, "elderly", 4, floor=50)[2], 0.5)

    def test_shops_are_a_count_per_land_hex(self):
        self.assertEqual(lenses.shop_values({0: 12, 2: 3}, self.WORLD["owner"]), [12, 0, 3, None])

    def test_the_index_and_parts_read_back_to_the_same_values(self):
        doc = {"vintage": "v", "groups": [], "lenses": [
            {"id": "a", "values": [0.25, None, 0.5012, None]}, {"id": "b", "values": [7, 0, 1200, None]}]}
        small = lenses.compact(doc, self.WORLD["owner"])
        self.assertEqual(small["cells"], [0, 1, 2])
        self.assertEqual([(l["factor"], l["values"]) for l in small["lenses"]], [(10000, [2500, None, 5012]), (1, [7, 0, 1200])])
        with tempfile.TemporaryDirectory() as tmp:
            index, parts = lenses.write_split(doc, self.WORLD["owner"], tmp)
            self.assertEqual([(l["id"], l["file"], "values" in l) for l in index["lenses"]],
                             [("a", "lenses/a.json", False), ("b", "lenses/b.json", False)])
            self.assertEqual(parts["lenses/a.json"], {"id": "a", "factor": 10000, "values": [2500, None, 5012]})
            back, problems = lenses.load(tmp, 4)
            self.assertEqual(problems, [])
            self.assertEqual([l["values"] for l in back["lenses"]], [l["values"] for l in doc["lenses"]])
            self.assertIsInstance(back["lenses"][1]["values"][0], int)  # a count comes back whole, not 7.0

    def test_a_lens_dropped_from_the_build_takes_its_part_with_it(self):
        def lens(i):
            return {"id": i, "values": [1, 2, 3, None]}

        with tempfile.TemporaryDirectory() as tmp:
            lenses.write_split({"vintage": "v", "groups": [], "lenses": [lens("a"), lens("b")]}, self.WORLD["owner"], tmp)
            lenses.write_split({"vintage": "v", "groups": [], "lenses": [lens("b")]}, self.WORLD["owner"], tmp)
            self.assertEqual(sorted(p.name for p in (Path(tmp) / "lenses").iterdir()), ["b.json"])
            self.assertEqual(lenses.load(tmp, 4)[1], [])

    def test_a_lens_id_that_makes_no_fetchable_file_name_is_refused(self):
        with self.assertRaisesRegex(ValueError, "file name"):
            lenses.split({"cells": [0], "lenses": [{"id": "../x", "factor": 1, "values": [1]}]})

    def test_weighted_mean_ignores_units_without_a_value(self):
        weights = [[(0, 300.0), (1, 100.0)], [(1, 50.0)], []]
        self.assertEqual(lenses.weighted_mean(weights, [0.2, 0.6], 4), [0.3, 0.6, None])
        self.assertEqual(lenses.weighted_mean(weights, [0.2, None], 4), [0.2, None, None])


class LensShapeTest(unittest.TestCase):
    def test_every_lens_is_a_column_with_its_metadata(self):
        self.assertGreaterEqual(len(lenses.COUNTY_LENSES) + 1 + len(lenses.LAND_LENSES), 12)
        groups = {g["id"] for g in lenses.GROUPS}
        ids = [spec["id"] for spec in lenses.COUNTY_LENSES]
        self.assertEqual(len(ids), len(set(ids)))
        for spec in lenses.COUNTY_LENSES:
            f = counties.BY_KEY[spec["key"]]
            self.assertIn(spec["group"], groups)
            self.assertTrue(f.unit and f.description and f.source, spec["id"])
            self.assertIn(spec["scale"], ("linear", "log"))
            self.assertGreaterEqual(len(spec["ramp"]), 2)
        money = [spec["id"] for spec in lenses.COUNTY_LENSES if counties.BY_KEY[spec["key"]].format == "krw"]
        self.assertEqual(money, ["income", "gdp_per_capita"])

    def test_domains(self):
        self.assertEqual(lenses.symmetric_domain([-0.04] * 50 + [None] + [0.1] * 50), [-0.1, 0.1])
        self.assertIsNone(lenses.symmetric_domain([None]))
        lo, hi = lenses.percentile_domain(list(range(1, 101)), False)
        self.assertEqual((lo, hi), (2, 98))
        self.assertEqual(lenses.percentile_domain([0, 0, 5, 50], True)[0], 5)  # a log scale starts above zero

    def test_largest_religion_adds_followers_over_the_units_in_a_hex(self):
        raws = [{"religion": {"buddhist": 500, "protestant": 100, "catholic": 50}},
                {"religion": {"buddhist": 100, "protestant": 300, "catholic": 50}},
                {"religion": None}]
        pops = [1000, 1000, 1000]
        lens = lenses.religion_lens([[(0, 1000.0), (1, 1000.0)], [(1, 500.0)], [(2, 10.0)], []], raws, pops)
        cats = [c["id"] for c in lens["categories"]]
        self.assertEqual([cats[v] if v is not None else None for v in lens["values"]], ["buddhist", "protestant", None, None])
        self.assertEqual(lens["domain"], [0, len(cats) - 1])
        self.assertEqual(lens["ramp"], [c["color"] for c in lens["categories"]])


if __name__ == "__main__":
    unittest.main()
