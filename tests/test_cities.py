"""The city model, yields and banner placement (pipeline/build/city_model.py, yields.py, cities.py), and the
facts the built web/data files must show."""

import json
import math
import unittest

from pipeline.build import cities, city_model, yields
from pipeline.build.growth import Growth
from pipeline.core.hexgrid import HexGrid
from pipeline.core.paths import WEB_DATA

BOUNDS = {
    "states": [{"fips": "11", "abbr": "서울", "name": "서울특별시"}, {"fips": "36", "abbr": "세종", "name": "세종특별자치시"},
               {"fips": "41", "abbr": "경기", "name": "경기도"}, {"fips": "48", "abbr": "경남", "name": "경상남도"},
               {"fips": "51", "abbr": "강원", "name": "강원특별자치도"}],
    "counties": [
        {"geoid": "11110", "name": "종로구", "state_fips": "11"}, {"geoid": "11140", "name": "중구", "state_fips": "11"},
        {"geoid": "36110", "name": "세종특별자치시", "state_fips": "36"},
        {"geoid": "41110", "name": "수원시", "state_fips": "41"}, {"geoid": "41610", "name": "광주시", "state_fips": "41"},
        {"geoid": "48820", "name": "고성군", "state_fips": "48"}, {"geoid": "51820", "name": "고성군", "state_fips": "51"},
    ],
}


def gdp(total: float, **industries) -> dict:
    by = dict.fromkeys(yields.GDP_INDUSTRIES, 0.0) | industries
    return {"total": total, "taxes": total - sum(v for v in by.values() if v is not None), "by_industry": by}


def jobs(**sections) -> dict:
    by = dict.fromkeys(yields.JOB_SECTIONS, 0) | sections
    return {"total": sum(by.values()), "by_section": by}


class CityModelTest(unittest.TestCase):
    def setUp(self):
        self.cities = {c.id: c for c in city_model.cities_of(BOUNDS)}

    def test_a_metropolitan_city_is_one_city_of_all_its_gu(self):
        seoul = self.cities["11000"]
        self.assertEqual((seoul.name, seoul.full, seoul.counties), ("서울", "서울특별시", ("11110", "11140")))
        self.assertTrue(seoul.metro and seoul.whole_sido)
        self.assertNotIn("11110", self.cities)

    def test_sejong_is_one_city_with_itself_as_member(self):
        sejong = self.cities["36000"]
        self.assertEqual((sejong.name, sejong.counties), ("세종", ("36110",)))
        self.assertTrue(sejong.whole_sido)

    def test_only_seoul_is_the_capital(self):
        self.assertEqual([c.id for c in self.cities.values() if c.capital], ["11000"])

    def test_a_si_or_gun_is_its_own_city_under_its_geoid(self):
        suwon = self.cities["41110"]
        self.assertEqual((suwon.name, suwon.full, suwon.counties, suwon.metro, suwon.whole_sido),
                         ("수원", "경기도 수원시", ("41110",), True, False))
        self.assertFalse(self.cities["48820"].metro)  # a 군

    def test_same_names_stay_apart(self):
        goseong = [c for c in self.cities.values() if c.name == "고성"]
        self.assertEqual(sorted(c.full for c in goseong), ["강원특별자치도 고성군", "경상남도 고성군"])
        self.assertEqual(len({c.id for c in goseong}), 2)
        self.assertEqual(self.cities["41610"].name, "광주")  # 경기도 광주시 shares a name with 광주광역시

    def test_short_names(self):
        for full, short in (("서울특별시", "서울"), ("세종특별자치시", "세종"), ("부산광역시", "부산"), ("수원시", "수원"),
                            ("평창군", "평창"), ("시", "시")):
            self.assertEqual(city_model.short_name(full), short)


class YieldsTest(unittest.TestCase):
    def test_the_five_yields(self):
        y = yields.yields_of(
            jobs(manufacturing=100, construction=20, mining=3, professional=40, information=7, arts=5, trade=900),
            {"farming": 50, "forestry": 2, "fishing": 1}, gdp(1e12),
        )
        self.assertEqual(y, {"food": 53, "production": 123, "gold": 1e12, "science": 47, "culture": 5})

    def test_a_missing_part_makes_the_yield_null_not_smaller(self):
        j = jobs(manufacturing=100, construction=20)
        j["by_section"]["mining"] = None
        y = yields.yields_of(j, None, None)
        self.assertEqual((y["production"], y["food"], y["gold"]), (None, None, None))
        self.assertEqual(y["science"], 0)  # the survey found none: a real zero

    def test_definitions_name_their_tables(self):
        text = {y["key"]: y["description"]["en"] + " " + y["description"]["ko"] for y in yields.YIELDS}
        self.assertEqual([y["key"] for y in yields.YIELDS], ["food", "production", "gold", "science", "culture"])
        self.assertEqual(next(y for y in yields.YIELDS if y["key"] == "gold")["unit"], "krw")
        self.assertIn("DT_1AG25204", text["food"])
        self.assertIn("DT_1C91", text["gold"])
        for key in ("production", "science", "culture"):
            self.assertIn("DT_118N_SAUPM78", text[key])
            self.assertTrue(set(next(y for y in yields.YIELDS if y["key"] == key)["industries"]) <= set(yields.JOB_SECTIONS))
        for word in ("ACS", "BEA", "Census Bureau", "dollars", "metro"):
            self.assertFalse(any(word in t for t in text.values()), word)

    def test_undisclosed_is_what_the_blank_industries_leave(self):
        g = gdp(1000.0, manufacturing=600.0, trade=200.0)
        g["taxes"] = 100.0
        self.assertIsNone(yields.economy(10, None, None, g)["gdp_undisclosed"])  # nothing blank
        g["by_industry"]["mining"] = None
        self.assertEqual(yields.economy(10, None, None, g)["gdp_undisclosed"], 100)

    def test_sum_gdp_is_null_where_a_member_is_blank(self):
        a, b = gdp(100.0, mining=1.0), gdp(50.0, mining=None)
        total = yields.sum_gdp([a, b])
        self.assertEqual(total["total"], 150.0)
        self.assertIsNone(total["by_industry"]["mining"])
        self.assertEqual(total["by_industry"]["trade"], 0.0)


class CityRecordTest(unittest.TestCase):
    population = {"counties": {"11110": {"total": 100}, "11140": {"total": 50}, "41110": {"total": 30}},
                  "series": {"years": [2021, 2025], "counties": {"11110": [90, 100], "11140": [60, 50], "41110": [30, 30]}}}
    grdp = {"counties": {"11110": gdp(700.0, finance=400.0), "11140": gdp(300.0, finance=100.0), "41110": gdp(90.0)}}
    job = {"states": {"11": jobs(arts=9, manufacturing=4)}, "counties": {"41110": jobs(manufacturing=8)}}
    farm = {"counties": {"11110": {"farming": 1, "forestry": 0, "fishing": 0}, "11140": {"farming": 2, "forestry": 1, "fishing": 0},
                         "41110": {"farming": 7, "forestry": 0, "fishing": 0}}}

    def record(self, city_id):
        c = next(c for c in city_model.cities_of(BOUNDS) if c.id == city_id)
        return cities.city_record(c, "서울", self.population, self.grdp, self.job, self.farm, Growth(self.population, 2025))

    def test_a_metropolitan_city_is_the_sum_of_its_members(self):
        seoul = self.record("11000")
        self.assertEqual(seoul["population"], 150)
        self.assertEqual(seoul["gdp"], 1000.0)
        self.assertEqual(seoul["gdp_by_industry"]["finance"], 500.0)
        self.assertEqual(seoul["yields"]["food"], 4)
        self.assertEqual(seoul["pop_series"], {"2021": 150, "2025": 150})
        self.assertEqual(seoul["growth"], 0.0)
        self.assertEqual(seoul["counties"], ["11110", "11140"])
        self.assertTrue(seoul["capital"] and seoul["metro"])

    def test_its_workers_come_from_the_sido_row(self):
        seoul = self.record("11000")
        self.assertEqual((seoul["employed"], seoul["yields"]["culture"], seoul["yields"]["production"]), (13, 9, 4))
        self.assertEqual(self.record("41110")["yields"]["production"], 8)  # a 시: its own row of the 시군 table

    def test_a_member_without_a_figure_makes_the_total_null(self):
        grdp = {"counties": {"11110": self.grdp["counties"]["11110"]}}
        c = next(c for c in city_model.cities_of(BOUNDS) if c.id == "11000")
        rec = cities.city_record(c, "서울", self.population, grdp, self.job, self.farm, Growth(self.population, 2025))
        self.assertIsNone(rec["gdp"])
        self.assertIsNone(rec["yields"]["gold"])
        self.assertEqual(rec["population"], 150)


class PositionTest(unittest.TestCase):
    def test_geometric_median_follows_the_residents(self):
        # 90 people in one town, 10 in another: the median is the big town, the mean is not.
        at = cities.geometric_median([(0.0, 0.0, 90), (100.0, 0.0, 10)])
        self.assertLess(math.hypot(*at), 1.0)
        x, y = cities.geometric_median([(0, 0, 1), (10, 0, 1), (5, 8, 1)])
        self.assertTrue(0 < x < 10 and 0 < y < 8)
        self.assertIsNone(cities.geometric_median([(0, 0, 0)]))

    def test_outline_centre_ignores_how_many_vertices_a_side_has(self):
        square = [(0, 0), (1, 0), (2, 0), (3, 0), (4, 0), (4, 4), (0, 4)]
        x, y, area = cities.outline_centre([square])
        self.assertEqual((round(x, 6), round(y, 6), area), (2.0, 2.0, 16.0))

    def test_banner_stays_on_the_citys_own_hexes_and_bigger_cities_choose_first(self):
        grid = HexGrid(25.0, 4, 2)
        owner = [0, 0, 0, -1, 0, 0, 0, -1]
        x1, y1 = grid.center(1, 0)
        x3, y3 = grid.center(3, 0)
        big = {"id": "A", "name": "Big", "state_fips": "s", "x": x1, "y": y1}
        small = {"id": "B", "name": "Small", "state_fips": "s", "x": x1, "y": y1}  # same hex as Big
        sea = {"id": "C", "name": "Sea", "state_fips": "s", "x": x3, "y": y3}      # its residents' centre is in the sea
        notes = cities.banner_cells([big, small, sea], grid, owner, {"A": {0, 1}, "B": {1, 5}, "C": {2, 6}}, {"s": 0})
        self.assertEqual(big["cell"], 1)
        self.assertEqual(small["cell"], 5)
        self.assertEqual(sea["cell"], 2)
        self.assertEqual((notes["moved"], notes["off"], notes["shared"]), (["Small"], ["Sea"], []))


class BuiltDataTest(unittest.TestCase):
    """Facts about Korea that the built files must show. Skipped on a checkout whose data is not built yet."""

    @classmethod
    def setUpClass(cls):
        try:
            cls.cities = json.loads((WEB_DATA / "cities.json").read_text())
            cls.states = json.loads((WEB_DATA / "states.json").read_text())
            cls.nation = json.loads((WEB_DATA / "nation.json").read_text())
            cls.world = json.loads((WEB_DATA / "world.json").read_text())
        except FileNotFoundError as exc:
            raise unittest.SkipTest(f"web/data is not built: {exc}")
        cls.by_id = {c["id"]: c for c in cls.cities}

    def test_seoul_is_the_largest_city_and_the_only_capital(self):
        self.assertEqual((self.cities[0]["id"], self.cities[0]["name"]), ("11000", "서울"))
        self.assertEqual([c["id"] for c in self.cities if c["capital"]], ["11000"])

    def test_gyeonggi_is_the_most_populous_sido(self):
        self.assertEqual(max(self.states, key=lambda s: s["population"])["abbr"], "경기")

    def test_national_totals(self):
        n = self.nation["nation"]
        self.assertTrue(50.5e6 < n["population"] < 52e6, n["population"])
        self.assertTrue(2300e12 < n["gdp"] < 2500e12, n["gdp"])
        self.assertEqual(n["gdp_year"], 2023)
        self.assertEqual(next(y for y in self.nation["yields"] if y["key"] == "gold")["unit"], "krw")

    def test_cities_partition_the_country(self):
        n = self.nation["nation"]
        self.assertEqual(sum(c["population"] for c in self.cities), n["population"])
        self.assertAlmostEqual(sum(c["gdp"] for c in self.cities) / n["gdp"], 1, places=6)
        members = [g for c in self.cities for g in c["counties"]]
        self.assertEqual(sorted(members), sorted(c["geoid"] for c in self.world["counties"]))

    def test_city_model_on_the_real_map(self):
        self.assertEqual(len(self.cities), 161)  # 8 whole 시도 + the 153 시 and 군 of the nine 도
        self.assertEqual(self.by_id["36000"]["counties"], ["36110"])
        self.assertEqual(len(self.by_id["11000"]["counties"]), 25)
        self.assertEqual(sorted(c["states"][0] for c in self.cities if c["name"] == "고성"), ["강원", "경남"])
        self.assertEqual(sum(c["metro"] for c in self.cities), 85)

    def test_industrial_cities_lead_in_production(self):
        share = lambda c: c["yields"]["production"] / c["employed"]  # noqa: E731
        national = share(self.nation["nation"])
        for city_id in ("31000", "47190", "41590"):  # 울산, 구미, 화성
            self.assertGreater(share(self.by_id[city_id]), 1.4 * national, self.by_id[city_id]["name"])
        self.assertLess(share(self.by_id["11000"]), national)  # 서울 is a service city

    def test_banners_stand_on_their_own_city(self):
        self.assertEqual(len({c["cell"] for c in self.cities}), len(self.cities))
        county_of = {c["geoid"]: k for k, c in enumerate(self.world["counties"])}
        for c in self.cities:
            self.assertGreaterEqual(self.world["owner"][c["cell"]], 0, c["full"])
            self.assertIn(self.world["county"][c["cell"]], {county_of[g] for g in c["counties"]}, c["full"])


if __name__ == "__main__":
    unittest.main()
