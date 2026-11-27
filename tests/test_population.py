"""sources/mois_population.py against a cut of the real December 2025 download (CP949, quoted thousands)."""

import unittest
from pathlib import Path

from pipeline.sources import mois_population as mp

RAW = (Path(__file__).parent / "fixtures" / "jumin_age_sgg_202512_cut_cp949.csv").read_bytes()
COUNTIES = [
    {"geoid": "11110", "sgg": [{"code": "11110"}]},
    {"geoid": "41110", "sgg": [{"code": c} for c in ("41111", "41113", "41115", "41117")]},  # 수원시 and its 일반구
    {"geoid": "41190", "sgg": [{"code": c} for c in ("41192", "41194", "41196")]},            # 부천시
    {"geoid": "51820", "sgg": [{"code": "51820"}]},                                           # 강원 고성군
]


def row(code: str, total: int, name: str = "x") -> dict:
    n = len(mp.AGE_BANDS)
    return {"code": code, "name": name, "total": total, "male": 0, "female": 0,
            "age": [0] * n, "age_male": [0] * n, "age_female": [0] * n}


class ParseTest(unittest.TestCase):
    def test_code_name_and_numbers(self):
        rows = mp.parse_rows(RAW)
        seoul, jongno = rows[0], rows[1]
        self.assertEqual((seoul["code"], seoul["name"], seoul["total"]), ("1100000000", "서울특별시", 9299548))
        self.assertTrue(mp.is_sido(seoul["code"]))
        self.assertEqual((jongno["code"], jongno["name"], jongno["total"]), ("1111000000", "서울특별시 종로구", 137048))
        self.assertEqual(jongno["male"] + jongno["female"], jongno["total"])
        self.assertEqual(len(jongno["age"]), len(mp.AGE_BANDS))
        self.assertEqual(sum(jongno["age"]), jongno["total"])
        self.assertEqual([a + b for a, b in zip(jongno["age_male"], jongno["age_female"])], jongno["age"])

    def test_an_unexpected_layout_is_an_error(self):
        with self.assertRaises(ValueError):
            mp.parse_rows('"행정구역","총인구수"\r\n"서울특별시  (1100000000)","1"\r\n'.encode("cp949"))


class UnitsTest(unittest.TestCase):
    def test_general_gu_are_summed_into_their_city_once(self):
        units, unmatched = mp.sum_to_units(mp.parse_rows(RAW), COUNTIES)
        self.assertEqual(unmatched, [])  # 북부출장소 has no residents of its own and is no unit
        # The file lists 수원시 and 부천시 both as the 시 and as each 구: the 구 are added, the 시 row is not.
        self.assertEqual(units["41110"]["total"], 271136 + 361064 + 191822 + 362493)
        self.assertEqual(units["41110"]["total"], 1186515)
        self.assertEqual(units["41190"]["total"], 758796)
        self.assertEqual(sum(units["41110"]["age"]), 1186515)
        self.assertEqual(units["11110"]["total"], 137048)

    def test_a_city_without_gu_rows_is_read_from_its_own_row(self):
        # 부천시 had no 구 from 2016 to 2023: the file then holds the 시 row only.
        units, unmatched = mp.sum_to_units([row("4119000000", 800000)], COUNTIES)
        self.assertEqual((units["41190"]["total"], unmatched), (800000, []))

    def test_renumbered_and_moved_codes_count_under_todays_code(self):
        self.assertEqual(mp.current_code("42820"), "51820")  # 강원 42 → 51
        self.assertEqual(mp.current_code("45110"), "52110")  # 전북 45 → 52
        self.assertEqual(mp.current_code("47720"), "27720")  # 군위군: 경북 → 대구
        self.assertEqual(mp.current_code("11110"), "11110")
        units, _ = mp.sum_to_units([row("4282000000", 27000)], COUNTIES)
        self.assertEqual(units["51820"]["total"], 27000)

    def test_a_row_of_no_unit_is_reported_by_name(self):
        _, unmatched = mp.sum_to_units([row("9999900000", 5, "어디군")], COUNTIES)
        self.assertEqual(unmatched, ["어디군 (9999900000)"])


class DongTest(unittest.TestCase):
    def test_branch_office_residents_count_in_the_eupmyeon_above(self):
        rows = [row("2771000000", 0, "대구광역시 달성군"),
                row("2771025300", 100, "대구광역시 달성군 논공읍"), row("2771025400", 40, "대구광역시 달성군 논공읍공단출장소"),
                row("2771025600", 7, "대구광역시 달성군 다사읍"), row("2771099900", 3, "대구광역시 달성군 없는동")]
        totals, leftover = mp.dong_totals(rows, {"2771025300", "2771025600"})
        self.assertEqual(totals, {"2771025300": 140, "2771025600": 7})
        self.assertEqual(leftover, ["대구광역시 달성군 없는동 (2771099900)"])

    def test_branch_office_age_bands_count_in_the_eupmyeon_above_too(self):
        def aged(code, name, age, women):
            return {**row(code, sum(age), name), "age": age, "age_female": women}

        n = len(mp.AGE_BANDS)
        rows = [aged("2771025300", "대구광역시 달성군 논공읍", [10] + [0] * (n - 1), [4] + [0] * (n - 1)),
                aged("2771025400", "대구광역시 달성군 논공읍공단출장소", [1, 2] + [0] * (n - 2), [0, 2] + [0] * (n - 2)),
                aged("2772025400", "대구광역시 군위군 다른출장소", [9] + [0] * (n - 1), [9] + [0] * (n - 1))]
        sums, leftover = mp.dong_sums(rows, {"2771025300"})
        self.assertEqual(sums, {"2771025300": {"total": 13, "age": [11, 2] + [0] * (n - 2), "age_female": [4, 2] + [0] * (n - 2)}})
        self.assertEqual(leftover, ["대구광역시 군위군 다른출장소 (2772025400)"])   # a 출장소 of another 시군구 is not folded in


if __name__ == "__main__":
    unittest.main()
