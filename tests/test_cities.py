"""The city model, yields and banner placement (pipeline/build/city_model.py, yields.py, cities.py), and the
facts the built web/data files must show."""

import json
import math
import unittest

from pipeline.build import cities, city_model, yields
from pipeline.build.growth import Growth
from pipeline.core.hexgrid import HexGrid
from pipeline.core.paths import WEB_DATA
from pipeline.sources.kosis_grdp import WON_PER_UNIT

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
    """A row of the economic census: workers by KSIC section letter, and their total."""
    by = dict.fromkeys(yields.JOB_KEYS, 0) | sections
    return by | {"total": sum(v for v in by.values() if v is not None)}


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
    def test_the_table_is_the_settled_design(self):
        self.assertEqual(yields.YIELD_INDUSTRIES, {
            "food": ("agriculture",),
            "production": ("mining", "manufacturing", "construction", "utilities"),
            "science": ("information", "business", "education"),
            "culture": ("culture_other", "accommodation"),
        })
        self.assertEqual(set(yields.UNASSIGNED), {"trade", "transportation", "finance", "real_estate", "government", "health"})

    def test_every_industry_is_under_one_yield_or_unassigned(self):
        listed = [k for keys in yields.YIELD_INDUSTRIES.values() for k in keys] + list(yields.UNASSIGNED)
        self.assertEqual(len(listed), len(set(listed)), "an industry under two yields")
        self.assertEqual(set(listed), set(yields.GDP_INDUSTRIES))
        self.assertEqual(len(yields.GDP_INDUSTRIES), 16)
        for y in yields.YIELDS:
            self.assertEqual(tuple(y["gdp_industries"]), yields.YIELD_INDUSTRIES.get(y["key"], ()), y["key"])
            self.assertEqual(y["unit"], "krw", y["key"])

    def test_the_five_yields(self):
        g = gdp(1000.0, agriculture=10.0, mining=1.0, manufacturing=300.0, construction=50.0, utilities=9.0, information=40.0,
                business=60.0, education=30.0, culture_other=20.0, accommodation=15.0, trade=100.0, finance=200.0)
        y = yields.yields_of(g)
        self.assertEqual(y, {"food": 10.0, "production": 360.0, "gold": 1000.0, "science": 130.0, "culture": 35.0})
        unassigned = sum(g["by_industry"][k] for k in yields.UNASSIGNED)
        self.assertEqual(sum(v for k, v in y.items() if k != "gold") + unassigned + g["taxes"], y["gold"])

    def test_without_grdp_every_yield_is_null(self):
        self.assertEqual(yields.yields_of(None), dict.fromkeys(yields.YIELD_KEYS))

    def test_a_blank_industry_is_what_the_total_leaves(self):
        g = gdp(1000.0, manufacturing=600.0, trade=200.0)
        g["taxes"] = 100.0
        self.assertEqual(yields.yields_of(g)["production"], 600.0)
        g["by_industry"]["mining"] = None  # withheld: GRDP - taxes - the other industries = 100
        y = yields.yields_of(g)
        self.assertEqual((y["production"], y["science"], y["gold"]), (700.0, 0.0, 1000.0))

    def test_blank_industries_under_two_groups_leave_their_yields_null(self):
        g = gdp(1000.0, manufacturing=600.0, trade=200.0)
        g["taxes"] = 100.0
        g["by_industry"]["mining"] = g["by_industry"]["education"] = None  # 100 between them: no way to split it
        y = yields.yields_of(g)
        self.assertEqual((y["production"], y["science"], y["food"]), (None, None, 0.0))
        g["by_industry"]["education"] = 0.0
        g["by_industry"]["trade"] = None  # an unassigned industry is blank too
        self.assertIsNone(yields.yields_of(g)["production"])

    def test_definitions_name_their_tables_and_industries(self):
        text = {y["key"]: y["description"] for y in yields.YIELDS}
        self.assertEqual(list(text), ["food", "production", "gold", "science", "culture"])
        for key, t in text.items():
            for lang in ("en", "ko"):
                self.assertIn("DT_1C91", t[lang], key)
                self.assertIn("2023", t[lang], key)
            self.assertIn("당해년가격", t["ko"], key)
            self.assertIn("지역내총생산", t["ko"], key)
        for key, keys in yields.YIELD_INDUSTRIES.items():
            self.assertIn("part of Gold", text[key]["en"])
            self.assertIn("금의 일부", text[key]["ko"])
            self.assertIn("부가가치", text[key]["ko"])
            self.assertIn("경제활동", text[key]["ko"])
            self.assertIn("computed by koreaciv from the cited tables", text[key]["en"])
            self.assertIn("koreaciv가 합산한", text[key]["ko"])
            for k in keys:
                name = yields.industry_name(k)
                self.assertIn(name["en"], text[key]["en"])
                self.assertIn(name["ko"], text[key]["ko"])
        everything = " ".join(t["en"] + t["ko"] for t in text.values()) + yields.PARTS_NOTE["en"] + yields.PARTS_NOTE["ko"]
        for word in ("workers", "종사자", "SAUPM", "DT_1AG25204", "ACS", "BEA", "Census Bureau", "dollars", "metro"):
            self.assertNotIn(word, everything)

    def test_korean_names_are_the_accounts_own_labels(self):
        self.assertEqual({k: yields.industry_name(k)["ko"] for k in ("agriculture", "utilities", "education", "accommodation")},
                         {"agriculture": "농업, 임업 및 어업", "utilities": "전기, 가스, 증기 및 공기 조절 공급업",
                          "education": "교육 서비스업", "accommodation": "숙박 및 음식점업"})
        self.assertTrue(yields.industry_name("culture_other")["ko"].startswith("문화 및 기타서비스업("))
        self.assertTrue(yields.industry_name("business")["en"].startswith("business services ("))

    def test_the_note_says_why_the_four_do_not_sum_to_gold(self):
        note = yields.PARTS_NOTE
        for k in yields.UNASSIGNED:
            self.assertIn(yields.industry_name(k)["en"], note["en"])
            self.assertIn(yields.industry_name(k)["ko"], note["ko"])
        for lang in ("en", "ko"):
            self.assertIn("순생산물세", note[lang])
            self.assertIn("16", note[lang])
            self.assertIn("6", note[lang])
        self.assertIn("not additions", note["en"])
        self.assertIn("더해지는 값이 아닙니다", note["ko"])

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
    grdp = {"counties": {"11110": gdp(700.0, finance=400.0, agriculture=1.0, culture_other=30.0),
                         "11140": gdp(300.0, finance=100.0, agriculture=3.0, accommodation=20.0, manufacturing=4.0),
                         "41110": gdp(90.0, manufacturing=8.0)}}
    job = {"states": {"11": jobs(R=9, C=4, O=2)}, "counties": {"41110": jobs(C=8, B=None)}}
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
        self.assertEqual(seoul["yields"], {"food": 4.0, "production": 4.0, "gold": 1000.0, "science": 0.0, "culture": 50.0})
        self.assertEqual(seoul["farm"], {"farming": 3, "forestry": 1, "fishing": 0})  # people, not a yield
        self.assertEqual(seoul["pop_series"], {"2021": 150, "2025": 150})
        self.assertEqual(seoul["growth"], 0.0)
        self.assertEqual(seoul["counties"], ["11110", "11140"])
        self.assertTrue(seoul["capital"] and seoul["metro"])

    def test_its_workers_are_the_census_row_of_the_sido(self):
        seoul = self.record("11000")
        self.assertEqual((seoul["employed"], seoul["jobs"]["arts"], seoul["jobs"]["manufacturing"], seoul["jobs"]["government"]),
                         (15, 9, 4, 2))
        self.assertEqual(set(seoul["jobs"]), set(yields.JOB_SECTIONS))
        suwon = self.record("41110")  # a 시: its own row
        self.assertEqual((suwon["employed"], suwon["jobs"]["manufacturing"], suwon["yields"]["production"]), (8, 8, 8.0))
        self.assertIsNone(suwon["jobs"]["mining"])  # withheld by the census: null, never zero

    def test_a_member_without_a_figure_makes_the_total_null(self):
        grdp = {"counties": {"11110": self.grdp["counties"]["11110"]}}
        c = next(c for c in city_model.cities_of(BOUNDS) if c.id == "11000")
        rec = cities.city_record(c, "서울", self.population, grdp, self.job, self.farm, Growth(self.population, 2025))
        self.assertIsNone(rec["gdp"])
        self.assertEqual(rec["yields"], dict.fromkeys(yields.YIELD_KEYS))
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

    def areas(self):
        """(name, area, table rows it is made of) for the nation, every 시도 and every city."""
        yield "nation", self.nation["nation"], 1
        for s in self.states:
            yield s["abbr"], s, 2  # its own row, plus or minus 군위군 for 대구 and 경북
        for c in self.cities:
            yield c["full"], c, len(c["counties"])

    def test_workers_come_from_the_economic_census_everywhere(self):
        n = self.nation["nation"]
        self.assertIn("DT_2KI2010", self.nation["jobs_vintage"]["en"])
        self.assertIn("DT_1AG25204", self.nation["farm_vintage"]["en"])
        self.assertEqual(set(self.nation["industries"]), set(yields.JOB_SECTIONS))
        self.assertEqual(len(self.nation["industries"]), 19)  # KSIC A to S, public administration (O) included
        self.assertTrue(24e6 < n["employed"] < 26e6, n["employed"])
        self.assertEqual(sum(n["jobs"].values()), n["employed"])
        self.assertGreater(n["jobs"]["government"], 500_000)
        self.assertEqual(sum(c["employed"] for c in self.cities), n["employed"])
        self.assertEqual(sum(s["employed"] for s in self.states), n["employed"])
        farmers = lambda o: sum(o["farm"].values())  # noqa: E731
        self.assertEqual(sum(farmers(c) for c in self.cities), farmers(n))  # people on family farms, beside the jobs
        self.assertTrue(1.5e6 < farmers(n) < 2e6, farmers(n))

    def test_every_yield_is_won(self):
        self.assertEqual({y["key"]: y["unit"] for y in self.nation["yields"]}, dict.fromkeys(yields.YIELD_KEYS, "krw"))
        self.assertEqual({y["key"]: tuple(y["gdp_industries"]) for y in self.nation["yields"] if y["key"] != "gold"},
                         yields.YIELD_INDUSTRIES)
        self.assertEqual(self.nation["yield_parts"]["unassigned"], list(yields.UNASSIGNED))

    def test_the_four_yields_the_unassigned_industries_and_net_taxes_make_gold(self):
        """At every level. The accounts publish each line rounded to 백만원, so a table row's total can differ from
        its 16 industries plus net taxes (순생산물세, its own line, under no industry) by half a 백만원 per line."""
        per_row = 0.5 * WON_PER_UNIT * (len(yields.GDP_INDUSTRIES) + 2)
        for name, o, rows in self.areas():
            y = o["yields"]
            unassigned = sum(o["gdp_by_industry"][k] for k in yields.UNASSIGNED)
            parts = y["food"] + y["production"] + y["science"] + y["culture"] + unassigned + o["gdp_taxes"]
            self.assertLessEqual(abs(y["gold"] - parts), per_row * rows, name)
            self.assertEqual(y["gold"], o["gdp"], name)

    def test_a_yield_is_the_sum_of_its_industries(self):
        for name, o, _ in self.areas():
            for key, keys in yields.YIELD_INDUSTRIES.items():
                values = [o["gdp_by_industry"][k] for k in keys]
                if None not in values:
                    self.assertEqual(o["yields"][key], sum(values), f"{name} {key}")

    def test_no_part_is_missing_negative_or_above_gold(self):
        for name, o, _ in self.areas():
            for key, v in o["yields"].items():
                self.assertIsNotNone(v, f"{name} {key}")
                self.assertTrue(0 <= v <= o["gdp"], f"{name} {key} {v}")
            self.assertGreater(o["gdp_taxes"], 0, name)

    def test_only_withheld_mining_is_taken_from_the_total(self):
        blank = {c["name"]: [k for k, v in c["gdp_by_industry"].items() if v is None] for c in self.cities
                 if c["gdp_undisclosed"] is not None}
        self.assertEqual(blank, {"음성": ["mining"], "증평": ["mining"]})
        self.assertTrue(all(c["gdp_undisclosed"] <= 2 * WON_PER_UNIT for c in self.cities if c["name"] in blank))

    def test_sejong_takes_its_sido_figures_and_gunwi_is_counted_in_daegu(self):
        sido = {s["abbr"]: s for s in self.states}
        self.assertEqual(self.by_id["36000"]["yields"], sido["세종"]["yields"])
        self.assertEqual(self.by_id["36000"]["gdp_by_industry"], sido["세종"]["gdp_by_industry"])
        daegu = self.by_id["27000"]
        self.assertIn("27720", daegu["counties"])  # 군위군
        for key in yields.YIELD_KEYS:  # Σ 구 and 군 with 군위군 = Statistics Korea's 대구 row + 군위군, to rounding
            self.assertAlmostEqual(daegu["yields"][key] / sido["대구"]["yields"][key], 1, places=4, msg=key)

    def test_cities_and_sido_add_up_to_the_nation_in_every_yield(self):
        n = self.nation["nation"]["yields"]
        for key in yields.YIELD_KEYS:
            self.assertAlmostEqual(sum(c["yields"][key] for c in self.cities) / n[key], 1, places=5, msg=key)
            self.assertAlmostEqual(sum(s["yields"][key] for s in self.states) / n[key], 1, places=9, msg=key)

    def test_seoul_leads_gold_science_and_culture(self):
        for key in ("gold", "science", "culture"):
            self.assertEqual(max(self.cities, key=lambda c: c["yields"][key])["name"], "서울", key)
            self.assertEqual(self.by_id["11000"]["ranks"][key], 1, key)

    def test_industrial_cities_lead_production_per_resident(self):
        per = lambda c: c["yields"]["production"] / c["population"]  # noqa: E731
        top = [c["name"] for c in sorted(self.cities, key=per, reverse=True)[:10]]
        self.assertGreaterEqual(len({"아산", "여수", "화성", "서산", "당진"} & set(top)), 3, top)
        national = per(self.nation["nation"])
        for city_id in ("31000", "41590", "48120", "46130", "44200"):  # 울산, 화성, 창원, 여수, 아산
            self.assertGreater(per(self.by_id[city_id]), 1.2 * national, self.by_id[city_id]["name"])
        self.assertLess(per(self.by_id["11000"]), national)  # 서울 is a service city

    def test_a_farming_gun_leads_food_per_resident(self):
        per = lambda c: c["yields"]["food"] / c["population"]  # noqa: E731
        top = sorted(self.cities, key=per, reverse=True)[:10]
        self.assertFalse(top[0]["metro"], top[0]["full"])  # a 군
        self.assertGreaterEqual(sum(not c["metro"] for c in top), 8, [c["name"] for c in top])
        self.assertGreater(per(top[0]), 10 * per(self.nation["nation"]))
        self.assertLess(per(self.by_id["11000"]), 0.1 * per(self.nation["nation"]))

    def test_banners_stand_on_their_own_city(self):
        self.assertEqual(len({c["cell"] for c in self.cities}), len(self.cities))
        county_of = {c["geoid"]: k for k, c in enumerate(self.world["counties"])}
        for c in self.cities:
            self.assertGreaterEqual(self.world["owner"][c["cell"]], 0, c["full"])
            self.assertIn(self.world["county"][c["cell"]], {county_of[g] for g in c["counties"]}, c["full"])


if __name__ == "__main__":
    unittest.main()
