"""The admin table: 시도, 시군구 units (일반구 merged into their 시), code crosswalk, point lookup."""

import csv
import unittest
from pathlib import Path

from pipeline.core.admin import AdminIndex
from pipeline.core.geo import MapProjection
from pipeline.sources.kr_boundaries import SIDO_ABBR, build_admin, thin, unit_of

CROSSWALK = Path(__file__).resolve().parents[1] / "docs" / "research" / "boundaries_sgg_codes_20251231.csv"


def crosswalk_rows() -> list[dict]:
    """One synthetic 행정동 per 시군구 of the 2025-12-31 crosswalk, in the boundary file's property names."""
    with open(CROSSWALK, encoding="utf-8", newline="") as f:
        return [
            {"sido": r["sgg_mois5"][:2], "sidonm": r["sido_nm"], "sgg": r["sgg_mois5"], "sggnm": r["sgg_nm"],
             "adm_cd2": r["sgg_mois5"] + "51000", "adm_cd": r["kostat5"] + "510"}
            for r in csv.DictReader(f)
        ]


class AdminTableTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.states, cls.counties, cls.dong_county = build_admin(crosswalk_rows())
        cls.by_geoid = {c["geoid"]: c for c in cls.counties}

    def test_seventeen_sido_and_229_units(self):
        self.assertEqual(len(self.states), 17)
        self.assertEqual(len(self.counties), 229)
        self.assertEqual([s["fips"] for s in self.states], sorted(SIDO_ABBR))
        self.assertEqual({s["fips"]: s["abbr"] for s in self.states}["51"], "강원")
        self.assertEqual({s["fips"]: s["name"] for s in self.states}["52"], "전북특별자치도")
        self.assertEqual([c["geoid"] for c in self.counties], sorted(self.by_geoid))

    def test_gunwi_is_in_daegu(self):
        gunwi = self.by_geoid["27720"]
        self.assertEqual((gunwi["name"], gunwi["state_fips"], gunwi["kostat"]), ("군위군", "27", "22520"))

    def test_suwon_is_one_unit(self):
        suwon = self.by_geoid["41110"]
        self.assertEqual((suwon["name"], suwon["state_fips"], suwon["kostat"]), ("수원시", "41", "31010"))
        self.assertEqual([m["code"] for m in suwon["sgg"]], ["41111", "41113", "41115", "41117"])
        self.assertEqual([m["kostat"] for m in suwon["sgg"]], ["31011", "31012", "31013", "31014"])
        self.assertEqual([m["name"] for m in suwon["sgg"]], ["장안구", "권선구", "팔달구", "영통구"])
        self.assertFalse({"41111", "41113", "41115", "41117"} & set(self.by_geoid))
        self.assertEqual(self.dong_county["4111151000"], "41110")

    def test_every_city_with_general_gu_is_merged(self):
        merged = sorted(c["name"] for c in self.counties if len(c["sgg"]) > 1)
        self.assertEqual(merged, sorted(["수원시", "성남시", "안양시", "부천시", "안산시", "고양시", "용인시", "청주시",
                                         "천안시", "전주시", "포항시", "창원시"]))
        self.assertFalse([c["name"] for c in self.counties if c["name"].endswith("구") and c["state_fips"] not in
                          {"11", "26", "27", "28", "29", "30", "31"}])

    def test_sejong_is_one_unit(self):
        sejong = [c for c in self.counties if c["state_fips"] == "36"]
        self.assertEqual([(c["geoid"], c["name"], c["kostat"]) for c in sejong], [("36110", "세종시", "29010")])

    def test_metropolitan_gu_stay_separate(self):
        self.assertEqual(sum(c["state_fips"] == "11" for c in self.counties), 25)
        self.assertEqual(self.by_geoid["11110"]["name"], "종로구")
        self.assertEqual(self.by_geoid["11110"]["sgg"], [{"code": "11110", "kostat": "11010", "name": "종로구"}])

    def test_unit_of(self):
        self.assertEqual(unit_of("48", "48121", "창원시의창구", "38111"), ("48120", "창원시", "38110"))
        self.assertEqual(unit_of("26", "26110", "중구", "21010"), ("26110", "중구", "21010"))
        self.assertEqual(unit_of("41", "41390", "시흥시", "31150"), ("41390", "시흥시", "31150"))

    def test_a_sido_off_the_2025_map_is_refused(self):
        with self.assertRaisesRegex(ValueError, "2025-12-31"):
            build_admin([{"sido": "12", "sidonm": "전남광주통합특별시", "sgg": "12110", "sggnm": "동구",
                          "adm_cd2": "1211051000", "adm_cd": "12010510"}])


class ThinTest(unittest.TestCase):
    def test_drops_close_vertices_and_keeps_small_rings_whole(self):
        ring = [(127.0, 37.0), (127.00005, 37.0), (127.001, 37.0), (127.001, 37.001), (127.0, 37.001), (127.0, 37.0)]
        self.assertEqual(thin(ring), [(127.0, 37.0), (127.001, 37.0), (127.001, 37.001), (127.0, 37.001), (127.0, 37.0)])
        tiny = [(127.0, 37.0), (127.00005, 37.0), (127.00005, 37.00005)]
        self.assertEqual(thin(tiny), tiny)


class AdminIndexTest(unittest.TestCase):
    def test_point_to_unit_to_sido(self):
        def square(lon, lat):
            return [[(lon, lat), (lon + 0.1, lat), (lon + 0.1, lat + 0.1), (lon, lat + 0.1)]]

        bounds = {
            "states": [{"fips": "11", "abbr": "서울", "name": "서울특별시"}, {"fips": "41", "abbr": "경기", "name": "경기도"}],
            "counties": [{"geoid": "11110", "name": "종로구", "state_fips": "11"}, {"geoid": "41110", "name": "수원시", "state_fips": "41"}],
            "dongs": [{"code": "a", "county": "11110", "rings": square(127.0, 37.5)},
                      {"code": "b", "county": "41110", "rings": square(127.0, 37.2)},
                      {"code": "c", "county": "41110", "rings": square(127.1, 37.2)}],
        }
        proj = MapProjection(-100.0, 300.0, 50.0)
        index = AdminIndex(bounds, proj)
        self.assertEqual(index.county_at(*proj(127.05, 37.55)), 0)
        self.assertEqual(index.county_at(*proj(127.05, 37.25)), 1)
        self.assertEqual(index.county_at(*proj(127.15, 37.25)), 1)
        self.assertEqual(index.state_at(*proj(127.15, 37.25)), 1)
        self.assertEqual(index.county_at(*proj(127.05, 37.40)), -1)
        self.assertEqual(index.state_at(*proj(128.0, 37.0)), -1)


if __name__ == "__main__":
    unittest.main()
