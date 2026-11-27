"""The 시군구 sources behind the lenses: placing rows on the admin map, the election aggregation, the occupation
pairing and withheld census cells, on synthetic rows."""

import unittest

from pipeline.sources import _units, kosis_census, kosis_economic_census, kosis_occupation, nec_election

BOUNDS = {
    "states": [{"fips": "11", "abbr": "서울", "name": "서울특별시"}, {"fips": "26", "abbr": "부산", "name": "부산광역시"},
               {"fips": "27", "abbr": "대구", "name": "대구광역시"}, {"fips": "36", "abbr": "세종", "name": "세종특별자치시"},
               {"fips": "41", "abbr": "경기", "name": "경기도"}, {"fips": "47", "abbr": "경북", "name": "경상북도"},
               {"fips": "51", "abbr": "강원", "name": "강원특별자치도"}, {"fips": "48", "abbr": "경남", "name": "경상남도"}],
    "counties": [
        {"geoid": "11140", "name": "중구", "state_fips": "11"}, {"geoid": "26110", "name": "중구", "state_fips": "26"},
        {"geoid": "27720", "name": "군위군", "state_fips": "27"}, {"geoid": "36110", "name": "세종시", "state_fips": "36"},
        {"geoid": "41110", "name": "수원시", "state_fips": "41"}, {"geoid": "41590", "name": "화성시", "state_fips": "41"},
        {"geoid": "47730", "name": "의성군", "state_fips": "47"}, {"geoid": "51820", "name": "고성군", "state_fips": "51"},
        {"geoid": "48820", "name": "고성군", "state_fips": "48"},
    ],
}


class PlaceTest(unittest.TestCase):
    def test_same_name_in_two_sido_and_three_spellings_of_a_sido(self):
        rows = [("전국", "소계", 0), ("서울", "소계", 10), ("서울", "중구", 1), ("부산광역시", "중구", 2),
                ("강원도", "고성군", 3), ("경상남도", "고성군", 4), ("기타", "소계", 9)]
        p = _units.place("t", rows, BOUNDS)
        self.assertEqual((p.counties["11140"], p.counties["26110"], p.counties["51820"], p.counties["48820"]), (1, 2, 3, 4))
        self.assertEqual((p.nation, p.states["11"]), (0, 10))
        self.assertEqual(p.unmatched, [])
        self.assertIn("경기도 수원시", p.missing)

    def test_unit_listed_in_its_old_sido_and_a_renamed_unit(self):
        p = _units.place("t", [("경상북도", "군위군", 7), ("서울", "중구(옛이름)", 8), ("서울", "없는구", 9)], BOUNDS)
        self.assertEqual(p.counties["27720"], 7)
        self.assertEqual(p.counties["11140"], 8)
        self.assertEqual(p.unmatched, ["서울 없는구"])

    def test_single_unit_sido_takes_its_own_row(self):
        p = _units.place("t", [("세종특별자치시", None, 5)], BOUNDS)
        self.assertEqual(p.counties["36110"], 5)
        q = _units.place("t", [("세종", "세종특별자치시", 6)], BOUNDS)
        self.assertEqual(q.counties["36110"], 6)

    def test_rows_below_their_sido(self):
        rows = [("전국", 1), ("동부", 2), ("서울특별시", 3), ("중구", 4), ("부산광역시", 5), ("중구", 6)]
        got = list(_units.below_parent(rows, lambda r: r[0], BOUNDS))
        self.assertEqual([(s, u) for s, u, _ in got],
                         [("전국", None), ("동부", None), ("서울특별시", None), ("서울특별시", "중구"), ("부산광역시", None), ("부산광역시", "중구")])
        p = _units.place("t", got, BOUNDS)
        self.assertEqual((p.counties["11140"][1], p.counties["26110"][1], p.nation[1]), (4, 6, 1))


class ElectionTest(unittest.TestCase):
    def rows(self):
        def station(sido, gusigun, electors, cast, lee, kim, invalid):
            return [(sido, gusigun, nec_election.ELECTORS, electors), (sido, gusigun, nec_election.CAST, cast),
                    (sido, gusigun, "더불어민주당 이재명", lee), (sido, gusigun, "국민의힘 김문수", kim),
                    (sido, gusigun, nec_election.INVALID, invalid), (sido, gusigun, nec_election.ABSTAINED, electors - cast)]
        return (station("경기도", "수원시장안구", 100, 80, 40, 38, 2) + station("경기도", "수원시팔달구", 50, 40, 25, 14, 1)
                + station("경기도", "화성시갑", 200, 150, 90, 58, 2) + station("경기도", "화성시을", 100, 70, 30, 39, 1)
                + station("서울특별시", "중구", 60, 50, 20, 29, 1) + station("부산광역시", "중구", 40, 30, 10, 19, 1)
                + station("세종특별자치시", "세종특별자치시", 30, 25, 15, 9, 1) + station("경기도", "없는시", 10, 5, 3, 2, 0))

    def test_general_gu_and_constituencies_fold_into_their_si(self):
        by_unit, nation, lost, unknown = nec_election.aggregate(self.rows(), BOUNDS)
        self.assertEqual(by_unit["41110"]["electors"], 150)
        self.assertEqual(by_unit["41110"]["votes"]["lee_jm"], 65)
        self.assertEqual(by_unit["41590"]["cast"], 220)
        self.assertEqual(by_unit["41590"]["votes"]["kim_ms"], 97)
        self.assertEqual((by_unit["11140"]["votes"]["kim_ms"], by_unit["26110"]["votes"]["kim_ms"]), (29, 19))
        self.assertEqual(by_unit["36110"]["electors"], 30)
        self.assertEqual(lost, ["경기도 없는시"])
        self.assertEqual(unknown, [])

    def test_nation_counts_every_row_once(self):
        by_unit, nation, _, _ = nec_election.aggregate(self.rows(), BOUNDS)
        self.assertEqual(nation["electors"], 590)
        self.assertEqual(nation["cast"], 450)                          # abstentions are not added to anything
        self.assertEqual(nec_election.valid(nation), 441)
        self.assertEqual(nation["invalid"] + nec_election.valid(nation), nation["cast"])
        placed = sum(nec_election.valid(u) for u in by_unit.values())
        self.assertEqual(placed, nec_election.valid(nation) - 5)       # the unplaced 구시군 is the only difference

    def test_a_name_that_only_starts_like_a_si_is_not_folded(self):
        units = {"수원시": "41110", "화성시": "41590"}
        self.assertEqual(nec_election.unit_of("수원시장안구", units), "41110")
        self.assertEqual(nec_election.unit_of("화성시갑", units), "41590")
        self.assertIsNone(nec_election.unit_of("화성시청", units))
        self.assertIsNone(nec_election.unit_of("수원군", units))


class OccupationTest(unittest.TestCase):
    def test_regions_are_paired_with_the_page_by_position(self):
        members = {"1102": "서울 중구", "2101": "부산 중구", "3252": "고성군", "3854": "고성군"}
        regions = [("서울 중구", {"total": 1}), ("부산 중구", {"total": 2}), ("고성군", {"total": 3}), ("고성군", {"total": 4})]
        got = kosis_occupation.with_sido(regions, members)
        self.assertEqual([(f, u, v["total"]) for f, u, v in got],
                         [("11", "중구", 1), ("26", "중구", 2), ("51", "고성군", 3), ("48", "고성군", 4)])

    def test_a_region_the_page_does_not_list_is_an_error(self):
        with self.assertRaises(ValueError):
            kosis_occupation.with_sido([("없는군", {})], {"1102": "서울 중구"})


class WithheldTest(unittest.TestCase):
    def test_one_withheld_cell_is_the_total_minus_the_rest(self):
        rec = {"total": 100, "car": 60, "bus": 30, "rail": None}
        self.assertTrue(kosis_census.restore_withheld(rec))
        self.assertEqual(rec["rail"], 10)

    def test_two_withheld_cells_stay_null(self):
        rec = {"total": 100, "car": 60, "bus": None, "rail": None}
        self.assertFalse(kosis_census.restore_withheld(rec))
        self.assertIsNone(rec["bus"])

    def test_moving_a_unit_between_sido_rows_skips_withheld_codes(self):
        got = kosis_economic_census.shift({"total": 100, "C": 40, "05": None}, {"total": 10, "C": None, "05": 3}, -1)
        self.assertEqual(got, {"total": 90, "C": 40, "05": None})


if __name__ == "__main__":
    unittest.main()
