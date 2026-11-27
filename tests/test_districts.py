"""districts.py: location quotients and the district rule on synthetic cities (KSIC codes, 2020 economic census)."""

import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import districts
from pipeline.sources import kosis_economic_census as census

# A nation of 10 million jobs with round shares, so quotients can be read off the numbers.
NATION = {code: 0 for code in census.INDUSTRIES}
NATION.update({
    census.TOTAL: 10_000_000, "C": 2_000_000, "B": 10_000, "K": 300_000, "O": 300_000, "D": 60_000,
    "30": 150_000, "31": 50_000, "311": 40_000, "261": 60_000, "24": 70_000, "05": 1_000,
    "70": 100_000, "853": 100_000, "582": 120_000, "62": 60_000, "63": 20_000,
    "50": 10_000, "51": 14_000, "313": 7_000, "55": 70_000, "911": 65_000, "912": 55_000,
    "90": 50_000, "59": 26_000, "60": 12_000, "64": 120_000, "65": 90_000, "66": 90_000,
})
NAT_FARM = 700_000


def city(total, **jobs):
    """A place's jobs record: every industry 0 except those given (a code may be None: withheld)."""
    rec = {code: 0 for code in census.INDUSTRIES}
    rec[census.TOTAL] = total
    rec.update({k.lstrip("c"): v for k, v in jobs.items()})
    return rec


def ids(dists):
    return [d["id"] for d in dists]


class QuotientTest(unittest.TestCase):
    def test_lq_and_excess(self):
        self.assertAlmostEqual(districts.lq(400, 1000, 2_000_000, 10_000_000), 2.0)
        self.assertIsNone(districts.lq(None, 1000, 1, 10))
        self.assertIsNone(districts.lq(5, 0, 1, 10))
        self.assertEqual(districts.excess(400, 2.0), 200)
        self.assertEqual(districts.excess(400, 0.8), 0)

    def test_withheld_industries_are_left_out_and_counted(self):
        rec = city(1000, c90=50, c59=None, c60=10)
        self.assertEqual(districts.jobs(rec, ["90", "59", "60"]), {"emp": 60, "suppressed": 1})
        self.assertEqual(districts.jobs(city(1000, c59=None), ["59"]), {"emp": None, "suppressed": 1})


class RuleTest(unittest.TestCase):
    def test_broad_district(self):
        # 40% manufacturing against 20% nationally: quotient 2, half of its jobs above the norm.
        d = districts.evaluate(city(100_000, C=40_000), NATION)
        self.assertEqual(ids(d), ["industrial_zone"])
        self.assertEqual((d[0]["via"], d[0]["lq"], d[0]["sub"]), ("broad", 1.99, None))
        self.assertEqual(d[0]["strength"], round(40_000 * (1 - 1 / (0.4 / 0.201))))

    def test_speciality_alone_makes_a_district(self):
        # Manufacturing at the national share, but a tenth of all jobs in steel (0.7% nationally).
        d = districts.evaluate(city(100_000, C=20_000, c24=10_000), NATION)
        self.assertEqual(ids(d), ["industrial_zone"])
        self.assertEqual((d[0]["via"], d[0]["sub"]), ("specialty", "24"))
        self.assertGreaterEqual(d[0]["sub_lq"], districts.SPECIALTY_LQ)
        self.assertEqual(districts.badge_for(districts.badge_district(d))["label"]["en"], "Steel city")

    def test_small_speciality_under_the_floor_does_not_count(self):
        d = districts.evaluate(city(20_000, C=4_000, c05=districts.MIN_JOBS - 1), NATION)
        self.assertEqual(d, [])

    def test_government_needs_the_higher_quotient(self):
        # Public administration at 2× the national share: a county office, not a government town.
        self.assertEqual(districts.evaluate(city(20_000, O=1_200), NATION), [])
        d = districts.evaluate(city(20_000, O=2_400), NATION)     # 4×
        self.assertEqual(ids(d), ["government_plaza"])
        self.assertEqual(districts.badge_for(d[0])["label"]["en"], "Government town")
        self.assertEqual(districts.badge_for(d[0], capital=True)["label"]["en"], "Capital city")

    def test_harbor_needs_the_sea(self):
        rec = city(50_000, c50=600)
        self.assertEqual(ids(districts.evaluate(rec, NATION, wet=True)), ["harbor"])
        self.assertEqual(districts.evaluate(rec, NATION, wet=False), [])

    def test_granary_counts_farm_workers_beside_the_jobs(self):
        # 10,000 jobs and 10,000 farm workers: half of everyone working, against 700K of 10.7M nationally.
        d = districts.evaluate(city(10_000), NATION, farm=10_000, nat_farm=NAT_FARM)
        self.assertEqual(ids(d), ["granary"])
        self.assertEqual(d[0]["share"], 0.5)
        self.assertAlmostEqual(d[0]["lq"], 0.5 / (NAT_FARM / (10_000_000 + NAT_FARM)), places=2)
        self.assertEqual(districts.badge_for(d[0])["label"]["en"], "Farming town")
        self.assertEqual(districts.evaluate(city(10_000), NATION), [])   # no farm figure: no Granary, not a zero

    def test_ranked_by_jobs_above_the_norm_and_capped(self):
        rec = city(1_000_000, C=400_000, K=90_000, O=120_000, D=30_000, c70=40_000, c90=20_000, c55=30_000, c51=6_000)
        d = districts.evaluate(rec, NATION)
        self.assertEqual(len(d), districts.MAX_PER_CITY)
        self.assertEqual(d[0]["id"], "industrial_zone")
        self.assertEqual([x["strength"] for x in d], sorted((x["strength"] for x in d), reverse=True))

    def test_extreme_district_names_the_city_type(self):
        # Manufacturing is the strongest district; aircraft making is 5% of jobs at 70× the national share.
        rec = city(100_000, C=45_000, c313=5_000)
        d = districts.evaluate(rec, NATION)
        self.assertEqual(d[0]["id"], "industrial_zone")
        best = districts.badge_district(d)
        self.assertEqual(best["id"], "aerodrome")
        self.assertEqual(districts.badge_for(best)["label"]["en"], "Aerospace city")

    def test_shipyard_read_from_the_division_when_shipbuilding_is_withheld(self):
        rec = city(100_000, C=40_000, c31=30_000, c311=None)
        d = districts.evaluate(rec, NATION)
        self.assertEqual(d[0]["sub"], "31")
        self.assertEqual(districts.badge_for(districts.badge_district(d))["label"]["en"], "Shipyard city")

    def test_granary_names_the_type_only_above_the_farm_share(self):
        granary = {"id": "granary", "lq": 1.7, "share": 0.11, "strength": 9000}
        lodging = {"id": "entertainment_complex", "lq": 2.0, "share": 0.05, "strength": 4000}
        self.assertEqual(districts.badge_district([granary, lodging])["id"], "entertainment_complex")
        self.assertIsNone(districts.badge_district([granary]))
        rural = {**granary, "lq": 6.9, "share": 0.45}
        self.assertEqual(districts.badge_district([rural, lodging])["id"], "granary")

    def test_a_city_is_named_by_the_speciality_with_the_highest_quotient(self):
        # Steel at 14 times the national share and research labs at 5 times: steel names the place.
        row = districts.city_row(city(100_000, C=20_000, c24=10_000, c70=5_000), NATION, True, False)
        self.assertEqual([d["sub"] for d in row["districts"]], ["24", "70"])
        self.assertEqual(districts.speciality(row), {"label": districts.BY_ID["industrial_zone"]["sub"]["24"], "lq": 14.29})
        self.assertIsNone(districts.speciality(districts.city_row(city(100_000, C=40_000), NATION, True, False)))
        self.assertIsNone(districts.speciality(None))

    def test_no_district_no_badge(self):
        d = districts.evaluate(city(100_000, C=20_000, K=3_000, O=3_000), NATION)
        self.assertEqual(d, [])
        self.assertIsNone(districts.badge_for(districts.badge_district(d)))
        row = districts.city_row(city(100_000, C=20_000), NATION, True, False)
        self.assertEqual((row["districts"], row["badge"]), ([], None))
        self.assertIsNone(districts.city_row(None, NATION, True, False))

    def test_badges_come_from_the_catalogue_only(self):
        labels = {d["badge"]["label"]["en"] for d in districts.CATALOG} | {x["en"] for d in districts.CATALOG for x in d["badge"]["labels"].values()}
        self.assertIn("Shipyard city", labels)
        self.assertNotIn("Seat of government", labels)
        for d in districts.CATALOG:
            for code in [*d["ksic"], *d["sub"]]:
                self.assertIn(code, census.INDUSTRIES, d["id"])
            self.assertTrue(set(d["badge"]["labels"]) <= set(d["sub"]), d["id"])


class CheckTest(unittest.TestCase):
    def doc(self, counties):
        rec = city(100_000, C=40_000, c24=10_000)
        return {
            "version": 1, "vintage": "test", "year": 2020, "sources": ["kosis_economic_census"],
            "rule": {"text": districts.RULE_TEXT}, "catalog": [dict(d) for d in districts.CATALOG],
            "industries": {code: {"title": title, "kr_emp": NATION.get(code)} for code, (_, title) in census.INDUSTRIES.items()},
            "national": {"emp": NATION[census.TOTAL]},
            "cities": {"A": districts.city_row(rec, NATION, True, False), "B": None},
            "counties": counties,
        }

    def run_check(self, doc):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "districts.json").write_text(json.dumps(doc))
            return districts.check(Path(d))

    def test_good_file_passes(self):
        counties = {"11110": {"emp": 100, "districts": [["industrial_zone", 2.0, 40]]}}
        self.assertFalse([m for lv, m in self.run_check(self.doc(counties)) if lv == "FAIL"])

    def test_counties_without_districts_are_fine(self):
        # No 시군구 rows at all, and a row whose list is empty: both are valid files.
        self.assertFalse([m for lv, m in self.run_check(self.doc({})) if lv == "FAIL"])
        self.assertFalse([m for lv, m in self.run_check(self.doc({"11110": {"emp": 100, "districts": []}})) if lv == "FAIL"])

    def test_cities_json_carries_the_speciality_the_districts_name(self):
        doc = self.doc({})
        named = districts.speciality(doc["cities"]["A"])
        self.assertEqual(named["label"]["en"], "Steel & primary metals")
        for rows, wrong in (([{"id": "A", "speciality": named}, {"id": "B"}], False),
                            ([{"id": "A"}], True), ([{"id": "A", "speciality": {**named, "lq": 1.0}}], True)):
            with tempfile.TemporaryDirectory() as d:
                (Path(d) / "districts.json").write_text(json.dumps(doc))
                (Path(d) / "cities.json").write_text(json.dumps(rows))
                fails = [m for lv, m in districts.check(Path(d)) if lv == "FAIL"]
            self.assertEqual(any("speciality" in m for m in fails), wrong, fails)

    def test_badge_must_name_one_of_the_districts(self):
        doc = self.doc({})
        doc["cities"]["A"]["badge"]["district"] = "harbor"
        self.assertTrue(any("badge does not name" in m for lv, m in self.run_check(doc) if lv == "FAIL"))



class BuiltSpecialityTest(unittest.TestCase):
    """The starting-points strip names 신안 by its speciality, read from cities.json."""

    def test_the_cities_a_reader_knows_are_named_by_what_they_make(self):
        path = districts.WEB_DATA / "cities.json"
        if not path.exists():
            self.skipTest("web/data is not built")
        named = {c["full"]: c.get("speciality") for c in json.loads(path.read_text())}
        for full, en, ko in (("전라남도 신안군", "Quarrying & salt", "채석, 소금"), ("울산광역시", "Motor vehicles", "자동차"),
                             ("경상북도 포항시", "Steel & primary metals", "철강, 1차 금속")):
            self.assertEqual(named[full]["label"], {"en": en, "ko": ko}, full)
            self.assertGreater(named[full]["lq"], districts.SPECIALTY_LQ, full)
        self.assertTrue(any(v is None for v in named.values()), "a city without a named speciality has no such key")


if __name__ == "__main__":
    unittest.main()
