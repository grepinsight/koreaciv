"""core/kosis.py and the KOSIS sources, against small cuts of the real CP949 downloads (tests/fixtures)."""

import json
import unittest
from pathlib import Path

from pipeline.core import kosis
from pipeline.sources import kosis_farm, kosis_grdp, kosis_jobs

FIXTURES = Path(__file__).parent / "fixtures"
PAGE = """<html><script>
var g_jsonStatInfo = '%s';
</script>
<form id="ParamInfo" method="post">
<input type="hidden" name="orgId" value="203"><input type="hidden" name="tblId" value="DT_X">
<input type="checkbox" name="off" value="1"><input type="checkbox" name="on" value="1" checked>
<select name="lang"><option value="ko">ko</option><option value="en" selected>en</option></select>
<input type="button" name="go" value="go"><input type="text" name="gone" value="x" disabled>
</form></html>
"""
INFO = {
    "tblNm": "It's a table", "periodStr": "Y,F", "periodInfo": {"listY": [2022, 2023]}, "dimCo": 2,
    "itemInfo": {"itmList": [{"itmId": "T1", "scrKor": "명목"}, {"itmId": "T2", "scrKor": "실질"}]},
    "classInfoList": [
        {"classId": "A", "classNm": "시군구별", "itmList": [{"itmId": "22", "scrKor": "대구광역시"}, {"itmId": "22010", "scrKor": "중구"}]},
        {"classId": "B", "classNm": "경제활동별", "itmList": [{"itmId": "Z10", "scrKor": "지역내총생산(시장가격)"}]},
    ],
}


def page() -> str:
    return PAGE % json.dumps(INFO, ensure_ascii=False).replace("'", "\\'")


def fixture(name: str) -> kosis.Grid:
    return kosis.parse_csv((FIXTURES / name).read_bytes())


class PageTest(unittest.TestCase):
    def test_metadata_and_form_fields(self):
        self.assertEqual(kosis.stat_info(page())["tblNm"], "It's a table")
        # What a browser would submit: checked boxes, the selected option, no buttons, no disabled inputs.
        self.assertEqual(kosis.form_fields(page()), {"orgId": "203", "tblId": "DT_X", "on": "1", "lang": "en"})

    def test_a_page_without_metadata_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "g_jsonStatInfo"):
            kosis.stat_info("<html>점검 중</html>")

    def test_grid_form_asks_for_periods_items_and_members(self):
        req = kosis.TableRequest("203", "DT_X", periods=("2023",), items=("T1",), keep={"B": ("Z10",)},
                                 add={"A": ("22520", "22010"), kosis.ANY_CLASS: ("99990",)})
        form, _ = kosis.grid_form(page(), req)
        fields = [(f["targetId"], f["targetValue"] or f["prdValue"]) for f in json.loads(form["fieldList"])]
        self.assertEqual(fields, [
            ("PRD", "Y,2023,@"), ("ITM_ID", "T1"),
            ("OV_L1_ID", "22"), ("OV_L1_ID", "22010"), ("OV_L1_ID", "22520"), ("OV_L1_ID", "99990"),
            ("OV_L2_ID", "Z10"), ("OV_L2_ID", "99990"),
        ])
        self.assertEqual(form["isFirst"], "Y")  # with N the server answers HTTP 500
        self.assertEqual((form["rowAxis"], form["colAxis"], form["view"]), ("A,B", "TIME,ITEM", "csv"))
        self.assertEqual(form["orgId"], "203")

    def test_newest_period_by_default_and_unknown_ones_refused(self):
        form, _ = kosis.grid_form(page(), kosis.TableRequest("203", "DT_X"))
        self.assertEqual(json.loads(form["fieldList"])[0]["prdValue"], "Y,2023,@")
        with self.assertRaisesRegex(ValueError, "no period"):
            kosis.grid_form(page(), kosis.TableRequest("203", "DT_X", periods=("2030",)))
        with self.assertRaisesRegex(ValueError, "items"):
            kosis.grid_form(page(), kosis.TableRequest("203", "DT_X", items=("T9",)))

    def test_unit_code_candidates(self):
        codes = kosis.unit_code_candidates("27")  # 대구: 행안부 27 is KOSTAT 22
        self.assertEqual((codes[0], codes[-1], len(codes)), ("22010", "22990", 99))
        self.assertIn("22520", codes)  # 군위군
        self.assertTrue(all(c.endswith("0") for c in codes), "일반구 codes end in a non-zero digit and are not units")


class ParseTest(unittest.TestCase):
    def test_cp949_two_header_rows_and_label_columns(self):
        g = fixture("kosis_grdp_daegu_2023_cp949.csv")
        self.assertEqual(g.classes, ("경제활동별(1)", "시군구별(1)"))  # 대구 puts the industry first
        self.assertEqual(g.columns, (("2023", "명목"), ("2023", "실질")))
        self.assertEqual(g.rows[0], (("지역내총생산(시장가격)", "대구광역시"), (72359049.0, 67161010.0)))
        self.assertEqual(g.column("2023", "명목"), 0)
        with self.assertRaises(ValueError):
            g.column("2022", "명목")

    def test_dash_is_zero_and_withheld_is_none(self):
        g = fixture("kosis_farm_2025_cut_cp949.csv")
        jongno = next(v for labels, v in g.rows if labels[0] == "종로구")
        self.assertEqual(jongno, (401.0, 183.0, 1.0, 0.0))
        raw = '"구","항목",2023\r\n"구","항목",값\r\n"가","a",X\r\n"나","a","1,234"\r\n"다","a",\r\n'.encode("cp949")
        self.assertEqual([v for _, v in kosis.parse_csv(raw).rows], [(None,), (1234.0,), (None,)])

    def test_a_file_without_data_is_an_error(self):
        with self.assertRaises(ValueError):
            kosis.parse_csv('"a",2023\r\n"a",값\r\n'.encode("cp949"))


class JoinTest(unittest.TestCase):
    def test_names_are_matched_inside_one_sido_only(self):
        seoul = {"종로구": "11110", "중구": "11140"}
        m = kosis.match_names("서울", ["서울시", "종로구", "중 구", "강남구"], seoul, ignore=("서울시",))
        self.assertEqual(m.codes, {"종로구": "11110", "중 구": "11140"})
        self.assertEqual(m.unmatched, ["강남구"])  # reported by name, never dropped silently
        self.assertEqual(m.missing, [])
        self.assertIn("2 of 2 units matched; rows not matched: 강남구", m.report())
        m = kosis.match_names("서울", ["종로구"], seoul)
        self.assertEqual(m.missing, ["중구"])
        self.assertIn("1 of 2 units matched; units without a row: 중구", m.report())

    def test_rows_are_placed_by_the_sido_row_above_them(self):
        rows = kosis_farm.read_rows(fixture("kosis_farm_2025_cut_cp949.csv"))
        sido = {"서울특별시", "부산광역시", "세종특별자치시", "강원특별자치도", "경상남도"}
        groups = kosis.split_by_parent(rows, lambda r: r[0], sido)
        self.assertEqual([n for n, _ in groups["서울특별시"]], ["종로구", "중구", "용산구"])
        self.assertEqual([n for n, _ in groups["부산광역시"]], ["중구", "서구"])
        self.assertEqual(groups["세종특별자치시"], [])  # the table repeats 세종 as its own only unit
        # The two 중구 and the two 고성군 keep their own numbers.
        self.assertEqual(dict(groups["서울특별시"])["중구"]["farming"], 160)
        self.assertEqual(dict(groups["부산광역시"])["중구"]["farming"], 25)
        self.assertEqual(dict(groups["강원특별자치도"])["고성군"]["farming"], 3200)
        self.assertEqual(dict(groups["경상남도"])["고성군"]["farming"], 8425)
        self.assertEqual([n for n, _ in groups[""]][:2], ["전국", "서울특별시"])


class GrdpTest(unittest.TestCase):
    def test_reads_regions_whichever_column_holds_them(self):
        regions, unknown = kosis_grdp.read_table(fixture("kosis_grdp_daegu_2023_cp949.csv"), "명목")
        self.assertEqual(unknown, [])
        self.assertEqual(list(regions)[:3], ["대구광역시", "중구", "동구"])
        self.assertNotIn("군위군", regions)  # the 2023 accounts keep it in 경북
        p = kosis_grdp.profile(regions["대구광역시"])
        self.assertEqual(p["total"], 72359049 * 1_000_000)  # 백만원 → won
        self.assertEqual(set(p["by_industry"]), set(kosis_grdp.INDUSTRIES))
        parts = sum(v for v in p["by_industry"].values()) + p["taxes"]
        self.assertAlmostEqual(parts / p["total"], 1, places=6)
        units = sum(kosis_grdp.profile(r)["total"] for name, r in regions.items() if name != "대구광역시")
        self.assertAlmostEqual(units / p["total"], 1, places=6)

    def test_row_labels_differ_between_provinces(self):
        for label in ("전기, 가스, 증기 및 공기 조절 공급업", "전기, 가스, 증기 및 공기조절 공급업"):
            self.assertEqual(kosis_grdp.row_key(label), "utilities")
        for label in ("공공 행정, 국방 및 사회보장 행정", "공공행정,국방 및 사회보장행정"):
            self.assertEqual(kosis_grdp.row_key(label), "government")
        self.assertEqual(kosis_grdp.row_key("금융보험업"), "finance")
        self.assertIsNone(kosis_grdp.row_key("광제조업"))

    def test_settings_cover_every_sido_but_sejong(self):
        fips = [t.fips for t in kosis_grdp.PROVINCE_TABLES]
        self.assertEqual(len(fips), len(set(fips)))
        self.assertEqual(set(kosis.KOSTAT_SIDO) - set(fips), {"36"})

    def test_a_moved_unit_leaves_one_total_and_joins_the_other(self):
        ind = dict.fromkeys(kosis_grdp.INDUSTRIES, 10.0)
        whole = {"total": 1000.0, "taxes": 100.0, "by_industry": {**ind, "mining": None}}
        unit = {"total": 50.0, "taxes": 5.0, "by_industry": {**ind, "manufacturing": None}}
        less = kosis_grdp.shift(whole, unit, -1)
        self.assertEqual((less["total"], less["taxes"], less["by_industry"]["trade"]), (950.0, 95.0, 0.0))
        self.assertIsNone(less["by_industry"]["mining"])
        self.assertEqual(less["by_industry"]["manufacturing"], 10.0)  # the unit's blank changes nothing
        self.assertEqual(kosis_grdp.shift(whole, unit, +1)["total"], 1050.0)


class JobsTest(unittest.TestCase):
    def test_sections_and_totals(self):
        regions, unknown = kosis_jobs.read_table(fixture("kosis_jobs_sigun_2024_cut_cp949.csv"), 2)
        self.assertEqual(unknown, [])
        self.assertEqual(set(regions), {("경기도", "소계"), ("경기도", "수원시")})
        suwon = kosis_jobs.profile(regions[("경기도", "수원시")])
        self.assertEqual(suwon["total"], 372393)
        self.assertEqual(suwon["by_section"]["agriculture"], 192)
        self.assertEqual(set(suwon["by_section"]), {key for key, _ in kosis_jobs.SECTIONS.values()})
        self.assertEqual(sum(suwon["by_section"].values()), suwon["total"])

    def test_section_key(self):
        self.assertEqual(kosis_jobs.section_key("C.제조업(10~34)"), "manufacturing")
        self.assertEqual(kosis_jobs.section_key("전체"), "total")
        self.assertIsNone(kosis_jobs.section_key("O.공공 행정, 국방 및 사회보장 행정(84)"))


if __name__ == "__main__":
    unittest.main()
