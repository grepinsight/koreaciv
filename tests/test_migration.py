"""Migration: the KOSIS member tree and codes options, the crosswalk to the map's units, the fold to cities,
the identities flows.json rests on, and the facts of the real build when web/data/flows.json is present."""

import copy
import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from pipeline.build import counties, flows
from pipeline.core import kosis
from pipeline.core.paths import WEB_DATA
from pipeline.sources import kosis_migration as source

from test_kosis import INFO, PAGE

FIXTURES = Path(__file__).parent / "fixtures"
TREE = (FIXTURES / "kosis_tree_migration_cut.html").read_text()
MATRIX = (FIXTURES / "kosis_migration_codes_cut_cp949.csv").read_bytes()
REGION_CLASSES = {"B", "C", "SBB"}

# 서울 종로구 and 중구 (one city), 수원 (a 시 with 일반구), 화성, 청주, 광주 동구, 목포.
COUNTIES = [
    {"geoid": "11110", "sgg": [{"code": "11110"}]}, {"geoid": "11140", "sgg": [{"code": "11140"}]},
    {"geoid": "29110", "sgg": [{"code": "29110"}]},
    {"geoid": "41110", "sgg": [{"code": "41111"}, {"code": "41113"}]},
    {"geoid": "41590", "sgg": [{"code": "41590"}]}, {"geoid": "43110", "sgg": [{"code": "43111"}]},
    {"geoid": "46110", "sgg": [{"code": "46110"}]},
]
UNITS = [c["geoid"] for c in COUNTIES]
CITY_OF = {"11110": "11000", "11140": "11000", "29110": "29000", "41110": "41110", "41590": "41590",
           "43110": "43110", "46110": "46110"}


def page(**over) -> str:
    return PAGE % json.dumps({**INFO, **over}, ensure_ascii=False).replace("'", "\\'")


def members() -> list[kosis.Member]:
    return [m for m in kosis.parse_tree(TREE, REGION_CLASSES) if m.class_id == "B"]


def walk() -> source.Crosswalk:
    return source.Crosswalk.from_tree(members(), COUNTIES)


class KosisOptionsTest(unittest.TestCase):
    def test_codes_are_asked_for_only_when_wanted(self):
        plain, _ = kosis.grid_form(page(), kosis.TableRequest("203", "DT_X"))
        coded, _ = kosis.grid_form(page(), kosis.TableRequest("203", "DT_X", codes=True))
        self.assertNotIn("dataOpt", plain)
        self.assertEqual(coded["dataOpt"], "cdko")

    def test_a_table_published_at_several_periods_is_asked_by_letter(self):
        monthly = page(periodStr="M#Q#Y", periodInfo={"listM": [202609, 202610], "listY": [2024, 2025]})
        form, _ = kosis.grid_form(monthly, kosis.TableRequest("203", "DT_X", periods=("2025",), ptype="Y"))
        self.assertEqual(json.loads(form["fieldList"])[0]["prdValue"], "Y,2025,@")
        self.assertEqual(form["periodStr"], "Y")
        with self.assertRaisesRegex(ValueError, "no period"):  # 2025 is a year, not one of the table's months
            kosis.grid_form(monthly, kosis.TableRequest("203", "DT_X", periods=("2025",)))

    def test_tree_form_asks_for_the_default_members_after_a_first_query(self):
        classes = copy.deepcopy(INFO["classInfoList"])
        classes[0]["defaultItmList"] = ["1^1#22", "2^2#22010"]
        classes[1]["defaultItmList"] = ["1^1#Z10"]
        form = kosis.tree_form(page(classInfoList=classes))
        self.assertEqual(form["isFirst"], "N")  # treeInfo.do answers HTTP 500 to the Y that downGrid.do needs
        self.assertEqual((form["rowAxis"], form["colAxis"], form["endNum"]), ("A,B", "TIME", "5000"))
        fields = [(f["targetId"], f["targetValue"] or f["prdValue"]) for f in json.loads(form["fieldList"])]
        self.assertEqual(fields, [("PRD", "Y,2023,@"), ("ITM_ID", "T1"), ("ITM_ID", "T2"), ("OV_L1_ID", "22"),
                                  ("OV_L1_ID", "22010"), ("OV_L2_ID", "Z10")])
        self.assertEqual(json.loads(form["defaultClassArr"])[1],
                         {"objVarId": "A", "data": ["22010"], "classType": 2, "classLvlCnt": 1})

    def test_tree_lists_every_level_with_its_parent(self):
        tree = kosis.parse_tree(TREE, REGION_CLASSES)
        by_id = {m.id: m for m in tree if m.class_id == "B"}
        self.assertEqual((by_id["11"].level, by_id["11"].parent, by_id["11"].name), (1, "", "서울특별시"))
        self.assertEqual((by_id["11110"].level, by_id["11110"].parent, by_id["11110"].name), (2, "11", "종로구"))
        self.assertEqual(by_id["12110"].parent, "12")
        # The item tree and the period list sit in the same answer and are no classification members.
        self.assertEqual({m.class_id for m in tree}, {"B", "SBB"})
        self.assertNotIn("T70", {m.id for m in tree})

    def test_an_answer_without_members_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "no classification member"):
            kosis.parse_tree("<html>점검 중</html>", REGION_CLASSES)

    def test_coded_cells_split_into_id_and_name(self):
        self.assertEqual(kosis.split_code("11110 종로구"), ("11110", "종로구"))
        self.assertEqual(kosis.split_code("26110 중  구"), ("26110", "중  구"))
        self.assertEqual(kosis.split_code("Y2025 2025"), ("Y2025", "2025"))
        cells = source.read_cells(kosis.parse_csv(MATRIX))
        self.assertIn(("41110", "41590", 2025, 15522), cells)
        self.assertIn(("00", "00", 2025, 6117784), cells)


class CrosswalkTest(unittest.TestCase):
    def test_a_unit_is_itself_and_a_si_with_general_gu_is_one_member(self):
        w = walk()
        self.assertEqual(w.place("11110"), "11110")
        self.assertEqual(w.place("41110"), "41110")  # 수원시: the table lists the 시, not its four 구

    def test_a_general_gu_row_folds_into_its_city(self):
        w = walk()
        self.assertEqual(w.place("41111"), "41110")  # 수원시 장안구
        cells = [("41111", "41590", 2025, 30), ("41113", "41590", 2025, 12), ("41590", "41111", 2025, 5)]
        year = source.fold_matrix(cells, w, UNITS)
        self.assertEqual(year.matrix[UNITS.index("41110")][UNITS.index("41590")], 42)
        self.assertEqual(year.matrix[UNITS.index("41590")][UNITS.index("41110")], 5)
        self.assertEqual(w.folded, {"41111": 30, "41113": 12})
        self.assertEqual(w.unplaced, {})

    def test_a_unit_of_an_earlier_map_counts_in_its_successor(self):
        w = walk()
        self.assertEqual(w.place("43710"), "43110")  # 청원군, merged into 청주시 in 2014
        self.assertIsNone(w.place("47720"))          # 군위군's successor (대구 27720) is not on this small map

    def test_a_unit_of_the_2026_map_is_mapped_back_by_name(self):
        w = walk()
        self.assertEqual(w.place("12110"), "46110")  # 전남광주 목포시 → 전남 목포시
        self.assertEqual(w.place("12210"), "29110")  # 전남광주 동구 → 광주 동구

    def test_a_2026_unit_with_no_unit_here_is_reported_never_dropped_silently(self):
        w = walk()
        cells = [("28125", "11110", 2025, 7), ("11110", "28125", 2025, 4), ("11110", "11140", 2025, 9),
                 ("00", "00", 2025, 20)]
        year = source.fold_matrix(cells, w, UNITS)
        self.assertIsNone(w.place("28125"))  # 인천 제물포구 cuts across two 2025 구
        self.assertEqual(w.unplaced, {"28125": 11})
        self.assertEqual(sum(map(sum, year.matrix)), 9)
        self.assertEqual(year.nation - sum(map(sum, year.matrix)), 11)  # the difference the report states

    def test_a_listed_code_without_movers_is_not_a_problem(self):
        w = walk()
        source.fold_matrix([("41710", "11110", 2025, 0)], w, UNITS)  # 양주군, abolished in 2003
        self.assertEqual((w.unplaced, w.folded), ({}, {}))

    def test_published_totals_come_from_the_nation_row_and_column(self):
        year = source.fold_matrix(source.read_cells(kosis.parse_csv(MATRIX)), walk(), UNITS)
        self.assertEqual(year.nation, 6117784)
        self.assertEqual((year.arrivals["11110"], year.departures["11110"]), (18734, 19550))
        self.assertEqual(year.matrix[UNITS.index("11110")][UNITS.index("11140")], 481)
        self.assertEqual(year.states["11"]["41"], 276867)

    def test_the_series_follows_a_unit_through_its_merger(self):
        cells = [("00", "43110", 2012, 100), ("00", "43710", 2012, 20), ("00", "43110", 2015, 130), ("00", "00", 2012, 7)]
        got, nation = source.fold_series(cells, walk(), UNITS, side=1)
        self.assertEqual((got["43110"][0], got["43110"][3]), (120, 130))
        self.assertEqual(nation[0], 7)


def matrix_of(pairs: dict) -> list[list[int]]:
    m = [[0] * len(UNITS) for _ in UNITS]
    for (a, b), n in pairs.items():
        m[UNITS.index(a)][UNITS.index(b)] = n
    return m


MOVES = {
    ("11110", "11110"): 50, ("11110", "11140"): 9, ("11140", "11110"): 4,   # inside 서울
    ("41110", "41590"): 1500, ("41590", "41110"): 900,
    ("11110", "41110"): 300, ("11140", "41110"): 200, ("41110", "11140"): 700,
    ("29110", "46110"): 40, ("46110", "29110"): 40,
}


class CityFoldTest(unittest.TestCase):
    def setUp(self):
        self.moves = flows.CityMoves.of(matrix_of(MOVES), UNITS, CITY_OF)

    def test_moves_between_two_gu_of_seoul_are_within_the_city_not_an_arc(self):
        self.assertEqual(self.moves.within["11000"], 63)
        self.assertEqual(self.moves.within_unit, 50)
        self.assertNotIn(("11000", "11000"), self.moves.between)
        self.assertEqual(self.moves.between["11000", "41110"], 500)  # both 구 added up

    def test_nobody_is_lost_and_nets_sum_to_zero(self):
        total = sum(MOVES.values())
        self.assertEqual(sum(self.moves.within.values()) + sum(self.moves.between.values()), total)
        arrivals, departures = self.moves.arrivals(), self.moves.departures()
        self.assertEqual(sum(arrivals.values()), sum(departures.values()))
        self.assertEqual(sum(arrivals[c] - departures[c] for c in set(CITY_OF.values())), 0)

    def test_a_pair_is_listed_once_pointing_the_way_more_people_went(self):
        got = flows.pair_flows(self.moves.between, min_movers=100)
        self.assertEqual([(f["rank"], f["from"], f["to"], f["count"], f["back"], f["net"], f["total"]) for f in got], [
            (1, "41110", "41590", 1500, 900, 600, 2400),
            (2, "41110", "11000", 700, 500, 200, 1200),
        ])
        self.assertEqual([f["same_state"] for f in got], [True, False])

    def test_the_threshold_looks_at_the_larger_direction_and_a_tie_is_kept_once(self):
        self.assertEqual(len(flows.pair_flows(self.moves.between, min_movers=701)), 1)
        tie = flows.pair_flows(self.moves.between, min_movers=40)[-1]
        self.assertEqual((tie["from"], tie["to"], tie["net"]), ("29000", "46110", 0))
        self.assertEqual(len(flows.pair_flows(Counter({("a", "b"): 5}), min_movers=1)), 1)  # nobody moved back

    def test_partners_are_the_largest_each_way_with_the_count_back(self):
        self.assertEqual(flows.partners(self.moves.between, "41110", outward=True, n=1), [["41590", 1500, 900]])
        self.assertEqual(flows.partners(self.moves.between, "41110", outward=False),
                         [["41590", 900, 1500], ["11000", 500, 700]])

    def test_net_series_adds_member_units_and_sums_to_zero(self):
        arrivals = {"11110": [10, 0], "11140": [5, 8], "41110": [0, 7]}
        departures = {"11110": [0, 9], "11140": [5, 0], "41110": [10, 6]}
        got = flows.net_series(arrivals, departures, {"11000": ("11110", "11140"), "41110": ("41110",)})
        self.assertEqual(got, {"11000": [10, -1], "41110": [-10, 1]})

    def test_conservation_counts_what_the_matrix_and_the_published_totals_disagree_on(self):
        matrix = matrix_of(MOVES)
        col = {g: sum(row[k] for row in matrix) for k, g in enumerate(UNITS)}
        row = {g: sum(matrix[k]) for k, g in enumerate(UNITS)}
        states = sorted({g[:2] for g in UNITS})
        published = {a: {b: v for b, v in zip(states, r)} for a, r in zip(states, flows.state_matrix(matrix, UNITS, states))}
        mig = {"units": UNITS, "matrix": matrix, "arrivals": col, "departures": row, "nation": sum(MOVES.values()),
               "states": published, "report": {"unplaced": {}}, "series": {"unplaced": {}}}
        clean = flows.conservation(mig)
        self.assertEqual({k: v for k, v in clean.items() if k not in ("published", "matrix")},
                         {"difference": 0, "unplaced": 0, "units_arrivals_off": 0, "units_departures_off": 0,
                          "state_cells_off": 0})
        mig["nation"] += 11
        mig["arrivals"] = {**col, "11110": col["11110"] + 11}
        off = flows.conservation(mig)
        self.assertEqual((off["difference"], off["units_arrivals_off"]), (-11, 1))

    def test_unit_rates_leave_out_moves_inside_the_unit(self):
        mig = {"units": ["11110", "11140"], "matrix": [[50, 9], [4, 0]],
               "arrivals": {"11110": 54, "11140": 9}, "departures": {"11110": 59, "11140": 4}}
        by_unit = counties.migration_by_unit(mig)
        self.assertEqual(by_unit["11110"], {"arrivals": 4, "departures": 9})
        u = {"population": 1000, "migration": by_unit["11110"]}
        self.assertEqual((counties.per_1000(u, 1, -1), counties.per_1000(u, 1, 0), counties.per_1000(u, 0, 1)), (-5.0, 4.0, 9.0))
        self.assertIsNone(counties.per_1000({"population": 1000}, 1, -1))


@unittest.skipUnless((WEB_DATA / "flows.json").exists(), "no built flows.json")
class RealBuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((WEB_DATA / "flows.json").read_text())
        cls.table = json.loads((WEB_DATA / "counties.json").read_text())

    def levels(self, doc) -> list[str]:
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "flows.json").write_text(json.dumps(doc))
            return [level for level, _ in flows.check(tmp)]

    def test_the_built_file_passes_its_check_and_broken_copies_fail(self):
        self.assertNotIn("FAIL", self.levels(self.doc))
        breaks = {
            "a self-flow": lambda d: d["flows"][0].update(to=d["flows"][0]["from"]),
            "a net that is not the difference": lambda d: d["flows"][3].update(net=1),
            "movers lost against the published total": lambda d: d["conservation"].update(difference=-5),
            "a city net off by one": lambda d: d["cities"]["11000"].update(net=d["cities"]["11000"]["net"] + 1),
            "a year that does not sum to zero": lambda d: d["series"]["counties"]["11110"].__setitem__(0, 10**6),
            "the same pair twice": lambda d: d["flows"].append(dict(d["flows"][-1], rank=len(d["flows"]) + 1)),
        }
        for what, damage in breaks.items():
            doc = copy.deepcopy(self.doc)
            damage(doc)
            self.assertIn("FAIL", self.levels(doc), what)

    def test_suwon_to_hwaseong_is_among_the_largest_flows(self):
        f = next(f for f in self.doc["flows"] if (f["from"], f["to"]) == ("41110", "41590"))
        self.assertLessEqual(f["rank"], 10)
        self.assertGreater(f["count"], 10000)
        self.assertGreater(f["net"], 0)

    def test_seoul_loses_people_to_gyeonggi(self):
        order, matrix = self.doc["states"]["order"], self.doc["states"]["matrix"]
        seoul, gyeonggi = order.index("11"), order.index("41")
        self.assertGreater(matrix[seoul][gyeonggi], matrix[gyeonggi][seoul])
        self.assertLess(self.doc["cities"]["11000"]["net"], 0)

    def test_a_shrinking_gun_has_a_negative_net_rate(self):
        cols = self.table["columns"]
        buyeo = next(r for r in self.table["rows"] if r[cols.index("name")] == "부여군")
        self.assertLess(buyeo[cols.index("net_migration")], 0)
        self.assertTrue(all(v < 0 for v in self.doc["series"]["counties"][buyeo[cols.index("geoid")]]))

    def test_the_file_fits_the_eager_budget_and_the_series_ends_on_the_flow_year(self):
        self.assertLess((WEB_DATA / "flows.json").stat().st_size, 300_000)
        self.assertEqual(self.doc["series"]["years"][-1], self.doc["year"])
        self.assertEqual(self.doc["totals"]["movers"], self.doc["conservation"]["published"])


if __name__ == "__main__":
    unittest.main()
