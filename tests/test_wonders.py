"""wonders builder: the selection rules on synthetic input (top-N parks, one wonder per World Heritage
number, universities with a per-city cap) and wonders.json's check()."""

import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import wonders
from pipeline.core.hexgrid import HexGrid

GRID = HexGrid(25.0, 4, 4)


class FakeLocator:
    """Places a row by its `city` field; a row with city None has no land hex."""

    def __init__(self, city_of):
        self.city_of = city_of

    def place(self, lon, lat, *, settle=False):
        city = self.city_of.get((lon, lat))
        if city is None:
            return None
        return {"x": 50.0, "y": 50.0, "cell": 5, "county": city, "cbsa": city, "state": "경기", "place": "경기 어딘가"}


def point(ko, k, **extra):
    return {"qid": f"Q{k}", "ko": ko, "en": f"E{k}", "lon": float(k), "lat": 0.0, **extra}


class ParkRuleTest(unittest.TestCase):
    def test_top_n_by_visitors_among_parks_with_a_point(self):
        visitors = {"북한산": 700, "경주": 420, "오동도": 300, "한려해상": 380, "지리산": 320, "설악산": 180}
        placed = {name: None for name in visitors if name != "오동도"}
        self.assertEqual(wonders.select_parks(visitors, placed, n=3), [("북한산", 700), ("경주", 420), ("한려해상", 380)])
        self.assertEqual(len(wonders.select_parks(visitors, placed, n=10)), 5)

    def test_parks_join_by_name_and_report_rows_that_are_not_parks(self):
        table = {"year": 2025, "parks": {"북한산": 700, "오동도": 300, "한려해상": 380, "변산반도": 140, "팔공산": 300}}
        rows = [point("북한산국립공원", 1), point("한려해상국립공원", 2), point("변산반도", 3), point("팔공산", 4)]
        loc = FakeLocator({(float(k), 0.0): "41280" for k in (1, 2, 3, 4)})
        out, unplaced, line = wonders.parks(loc, table, rows)
        self.assertEqual([(x["short"], x["rank"], x["metrics"]["visits"]) for x in out],
                         [("북한산", 1, 700), ("한려해상", 2, 380), ("팔공산", 3, 300), ("변산반도", 4, 140)])
        self.assertEqual(out[0]["name"], "북한산국립공원")
        self.assertEqual([x["metrics"]["coastal"] for x in out], [False, True, False, True])
        self.assertEqual(unplaced, [{"name": "오동도", "visits": 300}])
        self.assertIn("4 of 5", line)
        self.assertTrue(all(x["county"] and x["cbsa"] and x["kind"] == "natural" and x["curated"] is False for x in out))

    def test_n_is_published_in_the_rule_text(self):
        text = {r["id"]: r["text"]["en"] for r in wonders._rules(2025, 2026)}
        self.assertIn(f"The {wonders.N_PARKS} national parks", text["national_park"])
        self.assertIn(f"at most {wonders.PER_CITY} per city", text["university"])
        self.assertIn("one wonder per World Heritage number", text["world_heritage"])
        self.assertEqual(set(text), {"national_park", "world_heritage", "university"})   # no hand-picked family
        self.assertIn("No landmark family", wonders.NO_LANDMARKS["en"])


class HeritageRuleTest(unittest.TestCase):
    def test_world_heritage_numbers(self):
        self.assertEqual(wonders.whs_number("816"), 816)
        self.assertEqual(wonders.whs_number("1264bis"), 1264)     # an extended site keeps its number
        self.assertIsNone(wonders.whs_number("1498-001"))          # a component of a serial site
        self.assertIsNone(wonders.whs_number(None))

    def test_one_wonder_per_site_in_number_order_and_components_are_not_drawn(self):
        rows = [point("한국의 서원", 1, whs="1498"), point("소수서원", 2, whs="1498-001", partof="Q1"),
                point("종묘", 3, whs="738"), point("백제의 고분", 4, whs=None), point(None, 5, whs="737"),
                {"qid": "Q6", "ko": "좌표 없는 유산", "en": None, "lon": None, "lat": None, "whs": "999"}]
        picked, no_point = wonders.select_heritage(rows)
        self.assertEqual([(n, r["qid"]) for n, r in picked], [(737, "Q5"), (738, "Q3"), (1498, "Q1")])
        self.assertEqual(no_point, ["좌표 없는 유산"])
        loc = FakeLocator({(float(k), 0.0): "11000" for k in (1, 3, 5)})
        out, unplaced = wonders.heritage(loc, rows)
        self.assertEqual([(x["id"], x["rank"], x["name"]) for x in out],
                         [("whs-737", 1, "E5"), ("whs-738", 2, "종묘"), ("whs-1498", 3, "한국의 서원")])
        self.assertEqual([x["metrics"]["korean_name"] for x in out], [False, True, True])
        named, _ = wonders.heritage(loc, [point(None, 5, whs="736")])   # no Korean label in Wikidata: the UNESCO list's name
        self.assertEqual((named[0]["name"], named[0]["name_en"], named[0]["metrics"]["korean_name"]), ("석굴암과 불국사", "E5", True))
        self.assertEqual(unplaced, [{"name": "좌표 없는 유산"}])


def school(name, students, kind="대학교"):
    return {"name": name, "kind": kind, "students": students}


class UniversityRuleTest(unittest.TestCase):
    SCHOOLS = [school("방송대", 92000, "방송통신대학"), school("A대학교", 900), school("B대학교", 800), school("C대학교", 700),
               school("D대학교", 600), school("사이버대", 550, "사이버대학(대학)"), school("E대학교", 500), school("F교육대학교", 400, "교육대학")]

    def test_cap_per_city_skips_and_keeps_walking(self):
        city = {"A대학교": "11000", "B대학교": "11000", "C대학교": "11000", "D대학교": None, "E대학교": "26000", "F교육대학교": "27000"}
        kept, capped, unplaced = wonders.select_universities(self.SCHOOLS, lambda s: city[s["name"]], n=4, per_city=2)
        self.assertEqual([s["name"] for s in kept], ["A대학교", "B대학교", "E대학교", "F교육대학교"])
        self.assertEqual(capped, ["C대학교"])            # a third school in 서울
        self.assertEqual(unplaced, ["D대학교"])          # no coordinate: named, not silently dropped
        kept, capped, unplaced = wonders.select_universities(self.SCHOOLS, lambda s: city[s["name"]], n=2, per_city=2)
        self.assertEqual(([s["name"] for s in kept], capped, unplaced), (["A대학교", "B대학교"], [], []))

    def test_universities_join_by_name_with_a_miss(self):
        table = {"year": 2026, "schools": [school("국립부경대학교", 900), school("이름없는대학교", 800), school("경희대학교", 700)]}
        rows = [point("부경대학교", 1), point("경희대학교", 2)]
        loc = FakeLocator({(1.0, 0.0): "26000", (2.0, 0.0): "11000"})
        out, unplaced, capped, line = wonders.universities(loc, table, rows)
        self.assertEqual([(x["name"], x["short"], x["rank"], x["metrics"]["students"]) for x in out],
                         [("국립부경대학교", "국립부경대", 1, 900), ("경희대학교", "경희대", 2, 700)])
        self.assertEqual(unplaced, [{"name": "이름없는대학교", "students": 800}])
        self.assertEqual(capped, [])
        self.assertIn("2 of 3", line)
        self.assertEqual(wonders.university_labels("국립부경대학교"), ["국립부경대학교", "부경대학교"])


def good_doc():
    at = {"x": 50.0, "y": 50.0, "cell": 5, "cells": None, "county": "11110", "cbsa": "11000", "state": "서울",
          "place": "서울 종로구", "curated": False}
    rules = wonders._rules(2025, 2026)
    return {
        "version": 1, "vintage": {"parks": "2025"}, "sources": ["knps_visitors"], "rules": rules,
        "wonders": [
            {"id": "park-Q1", "name": "북한산국립공원", "short": "북한산", "kind": "natural", "rule": "national_park",
             "rank": 1, "metrics": {"visits": 700, "year": 2025}, **at},
            {"id": "park-Q2", "name": "경주국립공원", "short": "경주", "kind": "natural", "rule": "national_park",
             "rank": 2, "metrics": {"visits": 420, "year": 2025}, **at},
            {"id": "whs-738", "name": "종묘", "short": "종묘", "kind": "landmark", "rule": "world_heritage", "rank": 1,
             "metrics": {"whs_id": 738}, **at},
            {"id": "univ-Q9", "name": "경희대학교", "short": "경희대", "kind": "university", "rule": "university", "rank": 1,
             "metrics": {"students": 25921, "year": 2026}, **at},
        ],
        "unplaced": {"national_park": [{"name": "오동도", "visits": 300}], "world_heritage": [], "university": []},
    }


class CheckTest(unittest.TestCase):
    def run_check(self, doc):
        with tempfile.TemporaryDirectory() as tmp:
            owner = [0] * GRID.size
            owner[2] = -1
            (Path(tmp) / "world.json").write_text(json.dumps({"grid": GRID.to_dict(), "owner": owner,
                                                              "counties": [{"geoid": "11110", "name": "종로구"}]}))
            (Path(tmp) / "cities.json").write_text(json.dumps([{"id": "11000"}]))
            if doc is not None:
                (Path(tmp) / "wonders.json").write_text(json.dumps(doc))
            return wonders.check(Path(tmp))

    def test_missing_file_is_a_note(self):
        self.assertEqual({lv for lv, _ in self.run_check(None)}, {"NOTE"})

    def test_valid_file_passes_with_a_count_warning_and_the_unplaced_named(self):
        lines = self.run_check(good_doc())
        self.assertEqual([m for lv, m in lines if lv == "FAIL"], [])
        self.assertTrue(any(lv == "WARN" and "expected about 30-60" in m for lv, m in lines))   # four wonders only
        self.assertTrue(any(lv == "NOTE" and "오동도" in m for lv, m in lines))

    def test_violations_fail(self):
        changes = {
            "a wonder stands on land": lambda d: d["wonders"][0].update(cell=2),
            "its rule exists": lambda d: d["wonders"][0].update(rule="nope"),
            "its kind is its rule's": lambda d: d["wonders"][0].update(kind="landmark"),
            "ranks do not repeat": lambda d: d["wonders"][1].update(rank=1),
            "parks are in visitor order": lambda d: d["wonders"][1]["metrics"].update(visits=900),
            "visits are positive": lambda d: d["wonders"][0]["metrics"].update(visits=0),
            "nothing is curated": lambda d: d["wonders"][2].update(curated=True),
            "it has a 시군구": lambda d: d["wonders"][3].update(county=None),
            "it has a known city": lambda d: d["wonders"][3].update(cbsa="99999"),
            "ids are unique": lambda d: d["wonders"][1].update(id="park-Q1"),
            "version": lambda d: d.update(version=2),
        }
        for what, change in changes.items():
            doc = good_doc()
            change(doc)
            with self.subTest(what):
                self.assertTrue(any(lv == "FAIL" for lv, _ in self.run_check(doc)))


if __name__ == "__main__":
    unittest.main()
