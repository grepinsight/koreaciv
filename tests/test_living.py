"""Housing, health, local finance and doctors: the crosswalk from a table's members to the map's units, shares
recomputed over 일반구, the units absent by design, coverage, the wage average, and the facts of the real build
when web/data/counties.json is present."""

import json
import unittest

from pipeline.build import counties, county_living, lenses
from pipeline.core import kosis
from pipeline.core.paths import WEB_DATA
from pipeline.core.text import is_bi
from pipeline.sources import hira_doctors, kdca_health, kosis_fiscal, kosis_housing, nts_income
from pipeline.sources._crosswalk import BASE_MAP, KOSTAT, Crosswalk, read_rows

STATES = [("26", "부산광역시", "부산"), ("28", "인천광역시", "인천"), ("29", "광주광역시", "광주"),
          ("36", "세종특별자치시", "세종"), ("41", "경기도", "경기"), ("46", "전라남도", "전남"),
          ("50", "제주특별자치도", "제주")]
# (geoid, name, KOSTAT code, [(행안부 code, KOSTAT code) of each 일반구])
UNITS = [
    ("26230", "부산진구", "21050", []), ("28110", "중구", "23010", []), ("29110", "동구", "24010", []),
    ("36110", "세종시", "29010", []),
    ("41110", "수원시", "31010", [("41111", "31011"), ("41113", "31012")]),
    ("41590", "화성시", "31240", []), ("46110", "목포시", "36010", []),
    ("50110", "제주시", "39010", []), ("50130", "서귀포시", "39020", []),
]
BOUNDS = {
    "states": [{"fips": f, "name": n, "abbr": a} for f, n, a in STATES],
    "counties": [{"geoid": g, "name": n, "state_fips": g[:2], "kostat": k,
                  "sgg": [{"code": c, "kostat": pk} for c, pk in parts] or [{"code": g, "kostat": k}]}
                 for g, n, k, parts in UNITS],
}


def tree(*rows) -> list[kosis.Member]:
    """Members of one region classification from (level, id, parent, name) rows."""
    return [kosis.Member("A", level, mid, parent, name) for level, mid, parent, name in rows]


def grid(text: str) -> kosis.Grid:
    return kosis.parse_csv(text.encode(kosis.ENCODING))


class CrosswalkTest(unittest.TestCase):
    def test_census_codes_place_a_unit_and_its_ilbangu(self):
        walk = Crosswalk(tree((1, "00", "", "전국"), (1, "31", "", "경기도"), (2, "31010", "31", "수원시"),
                              (2, "31011", "31", "장안구"), (2, "31012", "31", "권선구"), (2, "31003", "31", "동부")),
                         BOUNDS, scheme=KOSTAT)
        folded = walk.fold({"00": {"n": 9}, "31": {"n": 9}, "31011": {"n": 3}, "31012": {"n": 4}, "31003": {"n": 8}},
                           combine_parts=True)
        self.assertEqual(folded.counties["41110"], {"n": 7})
        self.assertEqual(folded.from_parts, ["경기도 수원시"])
        self.assertEqual((folded.nation, folded.states["41"]), ({"n": 9}, {"n": 9}))
        self.assertEqual(folded.unplaced, {})  # 동부 is an urban total, not a place: left out without a report

    def test_a_unit_row_is_kept_and_checked_against_its_parts(self):
        walk = Crosswalk(tree((1, "31", "", "경기도"), (2, "31010", "31", "수원시"), (2, "31011", "31", "장안구"),
                              (2, "31012", "31", "권선구")), BOUNDS, scheme=KOSTAT)
        same = walk.fold({"31010": {"n": 7}, "31011": {"n": 3}, "31012": {"n": 4}}, combine_parts=True)
        self.assertEqual((same.counties["41110"], same.from_parts, same.part_mismatch), ({"n": 7}, [], {}))
        off = walk.fold({"31010": {"n": 9}, "31011": {"n": 3}, "31012": {"n": 4}}, combine_parts=True)
        self.assertEqual((off.counties["41110"], off.part_mismatch), ({"n": 9}, {"경기도 수원시": 2}))

    def test_a_census_code_of_another_sido_is_not_trusted(self):
        walk = Crosswalk(tree((1, "23", "", "인천광역시"), (2, "31010", "23", "어느구")), BOUNDS, scheme=KOSTAT)
        folded = walk.fold({"31010": {"n": 5}}, combine_parts=True)
        self.assertEqual((folded.counties, list(folded.unplaced)), ({}, ["31010 인천광역시 어느구"]))

    def test_names_place_members_of_a_table_with_its_own_ids(self):
        walk = Crosswalk(tree((1, "x0", "", "전체"), (1, "x1", "", "경기"), (2, "a", "x1", "수원시 권선구"),
                              (2, "b", "x1", "수원시 장안구"), (2, "c", "x1", "화성시"), (1, "x2", "", "부산"),
                              (2, "d", "x2", "진구")), BOUNDS)
        folded = walk.fold({"x0": {"n": 20}, "a": {"n": 1}, "b": {"n": 2}, "c": {"n": 5}, "d": {"n": 12}},
                           combine_parts=True)
        self.assertEqual(folded.counties, {"41590": {"n": 5}, "26230": {"n": 12}, "41110": {"n": 3}})
        self.assertEqual(folded.nation, {"n": 20})

    def test_a_published_rate_is_never_combined_from_parts(self):
        members = tree((1, "008", "", "경기도"), (2, "00822", "008", "수원시"), (3, "0082201", "00822", "권선구"),
                       (3, "0082202", "00822", "장안구"), (2, "00831", "008", "화성시"), (3, "0083101", "00831", "동부"))
        walk = Crosswalk(members, BOUNDS)
        published = walk.fold({"00822": {"rate": 17.0}, "0082201": {"rate": 10.0}, "0082202": {"rate": 30.0}},
                              combine_parts=False)
        self.assertEqual(published.counties["41110"], {"rate": 17.0})
        parts_only = walk.fold({"0082201": {"rate": 10.0}, "0082202": {"rate": 30.0}, "0083101": {"rate": 9.0}},
                               combine_parts=False)
        self.assertEqual(parts_only.counties, {})
        self.assertEqual(sorted(parts_only.parts_only), ["경기도 수원시", "경기도 화성시"])

    def test_the_2026_map_folds_back_where_it_can_and_reports_the_rest(self):
        members = tree(
            (1, "12", "", "전남광주통합특별시"), (2, "1224", "12", "광주광역시"), (3, "1224010", "1224", "동구"),
            (2, "12110", "12", "목포시"), (1, "23", "", "인천광역시"), (2, "23010", "23", "중구"),
            (1, "23125", "", "제물포구"), (1, "31", "", "경기도"), (2, "h1", "31", "화성시 만세구"),
            (2, "h2", "31", "화성시 동탄구"))
        walk = Crosswalk(members, BOUNDS)
        self.assertEqual(walk.edition, "2026-07")
        self.assertEqual(sorted(walk.later_names), ["전남광주통합특별시", "제물포구", "화성시 동탄구", "화성시 만세구"])
        folded = walk.fold({"1224010": {"n": 1}, "12110": {"n": 2}, "23010": {"n": 3}, "23125": {"n": 4},
                            "h1": {"n": 5}, "h2": {"n": 6}}, combine_parts=True)
        self.assertEqual(folded.counties, {"29110": {"n": 1}, "46110": {"n": 2}, "28110": {"n": 3}, "41590": {"n": 11}})
        self.assertEqual(folded.unplaced, {"23125 제물포구": {"n": 4}})
        empty = walk.fold({"23125": {"n": 0}, "23010": {"n": 3}}, combine_parts=True)
        self.assertEqual(empty.unplaced, {})  # a new 구 with no figure yet is not a row that was dropped

    def test_a_table_of_the_2025_map_says_so(self):
        walk = Crosswalk(tree((1, "31", "", "경기도"), (2, "31240", "31", "화성시")), BOUNDS, scheme=KOSTAT)
        self.assertEqual((walk.edition, walk.later_names), (BASE_MAP, {}))

    def test_a_single_unit_sido_takes_the_sido_row_and_a_two_unit_one_does_not(self):
        walk = Crosswalk(tree((1, "29", "", "세종특별자치시"), (1, "39", "", "제주특별자치도")), BOUNDS)
        folded = walk.fold({"29": {"rate": 51.56}, "39": {"rate": 31.07}}, combine_parts=False)
        self.assertEqual(folded.counties, {"36110": {"rate": 51.56}})
        self.assertIn("제주특별자치도 제주시", folded.without_value)
        self.assertIn("제주특별자치도 서귀포시", folded.without_value)

    def test_rows_are_read_at_the_deepest_level_that_names_a_member(self):
        rows = read_rows(grid(
            '"CHS_CT 시군구별(1)",CHS_CT 시군구별(2),CHS_CT 시군구별(3),Y2025 2025,Y2025 2025\n'
            '"CHS_CT 시군구별(1)",CHS_CT 시군구별(2),CHS_CT 시군구별(3),N 응답자수,CR 조율\n'
            '"008 경기도",소계,소계,9000,15.5\n'
            '"008 경기도",00822 수원시,소계,3600,17.0\n'
            '"008 경기도",00822 수원시,0082201 권선구,900,18.1\n'), "CHS_CT")
        self.assertEqual([r[0] for r in rows], ["008", "00822", "0082201"])
        self.assertEqual(rows[1][2], {"N": 3600.0, "CR": 17.0})


class SharesTest(unittest.TestCase):
    def test_a_city_share_is_recomputed_from_its_summed_counts_not_averaged(self):
        walk = Crosswalk(tree((1, "31", "", "경기도"), (2, "31011", "31", "장안구"), (2, "31012", "31", "권선구")),
                         BOUNDS, scheme=KOSTAT)
        homes = walk.fold({"31011": {"total": 100, "apartment": 90}, "31012": {"total": 900, "apartment": 10}},
                          combine_parts=True).counties["41110"]
        self.assertEqual(homes, {"total": 1000, "apartment": 100})
        self.assertEqual(county_living.ratio(homes, ("apartment",), homes), 0.1)  # the mean of 90% and 1.1% is 45.6%

    def test_housing_records_join_the_item_and_the_other_member(self):
        table = kosis_housing.BY_KEY["households"]
        recs = kosis_housing.records(table, grid(
            '"A 행정구역별(시군구)",B 가구원수별,Y2025 2025\n"A 행정구역별(시군구)",B 가구원수별,T00 일반가구\n'
            '"31010 수원시",0 계,500\n"31010 수원시",1 1인,180\n"31010 수원시",2 2인,140\n'))
        self.assertEqual(recs, {"31010": {"total": 500, "one_person": 180}})

    def test_a_share_needs_both_tables_and_every_part(self):
        self.assertIsNone(county_living.ratio(None, ("vacant",), {"total": 10}))
        self.assertIsNone(county_living.ratio({"vacant": 1}, ("vacant",), None))
        self.assertIsNone(county_living.ratio({"owned": 5, "jeonse": None}, ("owned", "jeonse"), {"total": 10}))
        self.assertEqual(county_living.ratio({"a": 2, "b": 3}, ("a", "b"), {"total": 10}), 0.5)

    def test_doctors_per_thousand_and_published_percentages(self):
        self.assertEqual(county_living.per_1000(50, 20_000), 2.5)
        self.assertIsNone(county_living.per_1000(50, None))
        self.assertEqual(county_living.percent({"rate": 16.6}), 0.166)
        self.assertIsNone(county_living.percent(None))

    def test_columns_of_a_unit(self):
        by_key = {f.key: f for f in county_living.fields(counties.Field, counties._POP)}
        unit = {"population": 10_000, "homes": {"total": 1000, "apartment": 700}, "vacant": {"vacant": 50},
                "old_homes": {"years_30_plus": 200}, "households": {"total": 800, "one_person": 320},
                "tenure": {"total": 800, "owned": 400, "jeonse": 120, "monthly_deposit": 200, "monthly_no_deposit": 30,
                           "sagulse": 10, "free": 40},
                "health": {"smoking": {"rate": 18.0}, "walking": {"rate": 50.0}}, "fiscal": {"rate": 25.0},
                "doctors": {"doctors": 30}}
        got = {key: by_key[key].value(unit) for key in county_living.COLUMNS}
        self.assertEqual(
            {k: got[k] for k in ("apartments", "vacant_homes", "old_homes", "one_person", "home_owners", "jeonse",
                                 "monthly_rent", "smoking", "walking", "obesity", "fiscal_independence", "doctors",
                                 "doctors_per_1000")},
            {"apartments": 0.7, "vacant_homes": 0.05, "old_homes": 0.2, "one_person": 0.4, "home_owners": 0.5,
             "jeonse": 0.15, "monthly_rent": 0.3, "smoking": 0.18, "walking": 0.5, "obesity": None,
             "fiscal_independence": 0.25, "doctors": 30, "doctors_per_1000": 3.0})
        self.assertTrue(all(by_key[key].value({"population": 5}) is None for key in county_living.COLUMNS))


class HousingFootnoteTest(unittest.TestCase):
    def test_every_table_names_a_footnote_sentence_and_the_cached_footnote_has_it(self):
        from pipeline.core.paths import ROOT
        raw = ROOT / "data" / "raw" / "kosis_housing"
        for t in kosis_housing.TABLES:
            self.assertTrue(t.says.strip(), t.key)
            if not (raw / t.note_file).exists():
                continue  # a clone without the download cache
            self.assertIn(kosis.squash(t.says), kosis.squash((raw / t.note_file).read_text()), t.key)


class AbsentByDesignTest(unittest.TestCase):
    GEOIDS = [f"{n:05d}" for n in range(98)] + ["50110", "50130"]

    def test_jeju_cities_have_no_fiscal_figure_and_that_is_not_a_gap(self):
        values = [0.2] * 98 + [None, None]
        self.assertEqual(county_living.coverage(values), {"units": 98, "of": 100})
        self.assertIsNone(county_living.coverage_problem("fiscal_independence", self.GEOIDS, values))

    def test_any_other_missing_unit_is_a_gap(self):
        values = [None] + [0.2] * 97 + [None, None]
        self.assertIn("00000", county_living.coverage_problem("fiscal_independence", self.GEOIDS, values))

    def test_a_figure_for_a_unit_declared_absent_is_refused(self):
        values = [0.2] * 99 + [None]
        self.assertIn("50110", county_living.coverage_problem("fiscal_independence", self.GEOIDS, values))

    def test_a_column_ships_at_95_percent_and_not_below(self):
        self.assertIsNone(county_living.coverage_problem("smoking", self.GEOIDS, [0.1] * 95 + [None] * 5))
        self.assertIn("94 of 100", county_living.coverage_problem("smoking", self.GEOIDS, [0.1] * 94 + [None] * 6))

    def test_fiscal_rows_without_a_figure_are_dropped(self):
        recs = kosis_fiscal.records(grid(
            '"SGG 행정구역별(1)",SGG 행정구역별(2),Y2026 2026,Y2026 2026\n'
            '"SGG 행정구역별(1)",SGG 행정구역별(2),T10 재정자립도(세입과목개편전),T20 재정자립도(세입과목개편후)\n'
            '"39 제주특별자치도",소계,35.35,31.07\n"23125 제물포구",소계,-,-\n"23 인천광역시",23010 중구,41.63,36.24\n'))
        self.assertEqual(recs, {"39": {"rate": 31.07, "rate_old_headings": 35.35},
                                "23010": {"rate": 36.24, "rate_old_headings": 41.63}})


class DefinitionsTest(unittest.TestCase):
    def test_every_column_and_lens_is_declared_once_in_two_languages(self):
        fields = county_living.fields(counties.Field, counties._POP)
        self.assertEqual(tuple(f.key for f in fields), county_living.COLUMNS)
        self.assertTrue(all(is_bi(f.label) and is_bi(f.description) and is_bi(f.unit) for f in fields))
        specs = county_living.lenses(lenses._lens)
        self.assertEqual(tuple(s["id"] for s in specs), county_living.LENS_IDS)
        self.assertLessEqual(len(specs), 10)
        self.assertLessEqual(set(county_living.LENS_IDS), set(county_living.COLUMNS))
        self.assertLessEqual({s["group"] for s in specs}, {g["id"] for g in lenses.GROUPS})
        self.assertLessEqual({s["key"] for s in specs}, {s["key"] for s in lenses.COUNTY_LENSES})

    def test_a_health_column_quotes_the_survey_and_states_its_margin(self):
        by_key = {f.key: f for f in county_living.fields(counties.Field, counties._POP)}
        for column, key in (("smoking", "smoking"), ("obesity", "obesity"), ("depression", "depression"),
                            ("high_risk_drinking", "drinking"), ("walking", "walking")):
            ind = kdca_health.BY_KEY[key]
            for lang in ("en", "ko"):
                text = by_key[column].description[lang]
                self.assertIn(ind.definition, text)
                self.assertIn(ind.tbl, text)
                self.assertIn(f"{kdca_health.margin95(ind.typical_se):.1f}", text)

    def test_computed_columns_say_so_and_name_their_table(self):
        by_key = {f.key: f for f in county_living.fields(counties.Field, counties._POP)}
        for key, tbl in (("apartments", "DT_1JU1501"), ("one_person", "DT_1JC1505"), ("vacant_homes", "DT_1JU1512"),
                         ("old_homes", "DT_1JU1521"), ("home_owners", "DT_1PE2502"),
                         ("doctors_per_1000", hira_doctors.TABLE)):
            self.assertIn("Computed by koreaciv from the cited table.", by_key[key].description.en)
            self.assertIn("인용한 표로 koreaciv가 계산한 값입니다.", by_key[key].description.ko)
            self.assertIn(tbl, by_key[key].description.en)
        fiscal = by_key["fiscal_independence"].description
        self.assertIn(kosis_fiscal.TABLE, fiscal.en)
        self.assertIn("Jeju-si", fiscal.en)
        self.assertIn("서귀포시", fiscal.ko)

    def test_a_health_row_without_a_rate_is_dropped(self):
        recs = kdca_health.records(grid(
            '"CHS_CT 시군구별(1)",CHS_CT 시군구별(2),Y2025 2025,Y2025 2025,Y2025 2025,Y2025 2025,Y2025 2025\n'
            '"CHS_CT 시군구별(1)",CHS_CT 시군구별(2),N 응답자수,CR 조율,CR_SE 조율표준오차,SR 표준화율,SR_SE 표준화율표준오차\n'
            '"001 서울특별시",00101 강남구,916,9.0,1.0,9.4,1.0\n"001 서울특별시",00199 없는구,-,-,-,-,-\n'))
        self.assertEqual(recs, {"00101": {"respondents": 916.0, "rate": 9.0, "se": 1.0, "std_rate": 9.4, "std_se": 1.0}})


class WageAverageTest(unittest.TestCase):
    """1인당 평균 총급여 = 총급여 ÷ everyone who settled: the rows of 서초구, 2023, as the table publishes them."""

    CSV = ('"행정구역(시군구)별(1)","행정구역(시군구)별(2)",신고현황별(1),2023,2023\n'
           '"행정구역(시군구)별(1)","행정구역(시군구)별(2)",신고현황별(1),인원 (명),금액 (백만원)\n'
           '"서울","서초구",급여총계,177341,15477920\n"서울","서초구",과세대상근로소득(총급여),177147,15231642\n'
           '"서울","강남구",급여총계,238731,20649805\n')

    def test_taxable_pay_over_everyone_who_settled(self):
        rows = list(nts_income.read_rows(grid(self.CSV)))
        self.assertEqual([(s, u) for s, u, _ in rows], [("서울", "서초구")])  # 강남구 lacks the 총급여 row
        rec = rows[0][2]
        self.assertEqual((rec["earners"], rec["taxable_earners"]), (177341, 177147))
        self.assertEqual(round(nts_income.average_pay(rec) / 10_000), 8589)
        self.assertEqual(round(rec["gross_pay"] / rec["earners"] / 10_000), 8728)       # 급여총계 ÷ 인원
        self.assertEqual(round(rec["pay"] / rec["taxable_earners"] / 10_000), 8598)     # 총급여 ÷ its own 인원
        self.assertIsNone(nts_income.average_pay(None))


def ranked(rows: list[dict], key: str) -> list[str]:
    """"시도 name" of the units with a value, lowest first."""
    return [f"{r['state']} {r['name']}" for r in sorted((r for r in rows if r[key] is not None), key=lambda r: r[key])]


class BuiltLivingTest(unittest.TestCase):
    """What a Korean reader expects of these maps. Skipped on a checkout whose data is not built yet."""

    @classmethod
    def setUpClass(cls):
        try:
            doc = json.loads((WEB_DATA / "counties.json").read_text())
        except FileNotFoundError as exc:
            raise unittest.SkipTest(f"web/data is not built: {exc}")
        lens_doc, _ = lenses.load(WEB_DATA)
        if lens_doc is None:
            raise unittest.SkipTest("web/data is not built: no lens index")
        cls.lenses = {l["id"]: l for l in lens_doc["lenses"]}
        if "apartments" not in doc["columns"]:
            raise unittest.SkipTest("counties.json was built before the housing and health columns")
        cls.fields = {f["key"]: f for f in doc["fields"]}
        cls.rows = [dict(zip(doc["columns"], r)) for r in doc["rows"]]
        cls.order = {key: ranked(cls.rows, key) for key in county_living.COLUMNS + ("income",)}

    def is_gun(self, place: str) -> bool:
        return place.endswith("군")

    def test_coverage_is_written_and_only_jeju_lacks_a_fiscal_figure(self):
        for key in county_living.COLUMNS:
            want = {"units": 227 if key == "fiscal_independence" else 229, "of": 229}
            self.assertEqual(self.fields[key]["coverage"], want, key)
        for lens_id in county_living.LENS_IDS:
            self.assertEqual(self.lenses[lens_id]["coverage"], self.fields[lens_id]["coverage"], lens_id)
        missing = [f"{r['state']} {r['name']}" for r in self.rows if r["fiscal_independence"] is None]
        self.assertEqual(sorted(missing), ["제주 서귀포시", "제주 제주시"])

    def test_the_builder_check_passes(self):
        self.assertEqual([m for level, m in county_living.check(WEB_DATA) if level == "FAIL"], [])

    def test_apartments_lead_in_sejong_and_the_new_towns_and_trail_in_rural_gun(self):
        top, bottom = self.order["apartments"][-10:], self.order["apartments"][:10]
        self.assertLessEqual({"세종 세종시", "인천 연수구", "경기 하남시", "대전 유성구"}, set(top))
        self.assertTrue(all(self.is_gun(p) for p in bottom), bottom)

    def test_gwanak_has_the_most_one_person_households(self):
        self.assertEqual(self.order["one_person"][-1], "서울 관악구")

    def test_vacant_homes_lead_in_rural_gun_and_trail_in_seoul(self):
        top, bottom = self.order["vacant_homes"][-10:], self.order["vacant_homes"][:5]
        self.assertGreaterEqual(sum(self.is_gun(p) for p in top), 8, top)
        self.assertGreaterEqual(sum(p.startswith("서울") for p in bottom), 4, bottom)

    def test_old_homes_lead_in_jeonnam_and_gyeongbuk_gun(self):
        top = self.order["old_homes"][-10:]
        self.assertGreaterEqual(sum(self.is_gun(p) and p[:2] in ("전남", "경북") for p in top), 6, top)
        self.assertLessEqual({"경기 화성시", "세종 세종시", "경기 김포시"}, set(self.order["old_homes"][:10]))

    def test_gangnam_and_seocho_smoke_least_and_are_thinnest(self):
        for key in ("smoking", "obesity"):
            self.assertLessEqual({"서울 강남구", "서울 서초구"}, set(self.order[key][:5]), key)

    def test_fiscal_independence_is_high_in_gangnam_and_jongno_and_lowest_in_rural_gun(self):
        order = self.order["fiscal_independence"]
        self.assertIn("서울 강남구", order[-5:])
        self.assertIn("서울 종로구", order[-20:])
        self.assertTrue(all(self.is_gun(p) for p in order[:20]), order[:20])

    def test_jongno_has_the_most_doctors_per_resident_and_hospital_districts_follow(self):
        order = self.order["doctors_per_1000"]
        self.assertEqual(order[-1], "서울 종로구")
        self.assertLessEqual({"대구 중구", "부산 서구", "서울 강남구"}, set(order[-5:]))
        self.assertTrue(all(self.is_gun(p) for p in order[:8]), order[:8])

    def test_housing_and_obesity_texts_say_what_the_footnotes_say(self):
        homes, households = self.fields["apartments"]["description"], self.fields["one_person"]["description"]
        for word in ("단독주택", "아파트", "연립주택", "다세대주택", "비주거용 건물 내 주택"):  # 101/DT_1PE2502's list
            self.assertIn(word, homes["en"])
            self.assertIn(word, homes["ko"])
        self.assertNotIn("counts as one home", homes["en"])  # the footnote does not say how a 다가구 house is counted
        self.assertIn("6인 이상 비친족 가구", households["ko"])
        self.assertIn("외국인가구", households["en"])
        self.assertNotIn("second homes", self.fields["vacant_homes"]["description"]["en"])
        obesity = self.fields["obesity"]["description"]
        self.assertIn("자가보고 체질량지수(kg/㎡)가 25 이상인 분율(%)", obesity["en"])
        self.assertIn("25", self.lenses["obesity"]["note"]["en"])
        self.assertIn("25", self.lenses["obesity"]["note"]["ko"])

    def test_doctors_per_resident_is_neither_good_nor_bad_and_says_patients_travel(self):
        field, lens = self.fields["doctors_per_1000"], self.lenses["doctors_per_1000"]
        self.assertEqual((field["higher_is"], lens["higher_is"]), ("neutral", "neutral"))
        for text in (field["description"], lens["note"]):
            self.assertIn("patients travel", text["en"])
            self.assertIn("환자가", text["ko"])

    def test_wage_income_is_named_as_the_tax_office_names_it_everywhere(self):
        sources = {s["id"]: s for s in json.loads((WEB_DATA / "sources.json").read_text())}
        note = self.lenses["income"]["note"]
        for text in (note, self.fields["income"]["description"], sources["nts_income"]["description"]):
            for lang, words in (("en", ("1인당 평균 총급여", "Non-taxable pay", "household income")),
                                ("ko", ("1인당 평균 총급여", "비과세소득", "가구소득"))):
                for word in words:
                    self.assertIn(word.lower(), text[lang].lower(), text[lang])

    def test_owner_jeonse_and_monthly_rent_stay_within_all_households(self):
        for r in self.rows:
            self.assertLess(r["home_owners"] + r["jeonse"] + r["monthly_rent"], 1.0, r["name"])

    def test_wage_income_is_the_published_average(self):
        by_place = {f"{r['state']} {r['name']}": r["income"] for r in self.rows}
        self.assertEqual(round(by_place["서울 서초구"] / 10_000), 8589)
        self.assertEqual(round(by_place["부산 중구"] / 10_000), 2784)
        self.assertEqual((self.order["income"][-1], self.order["income"][0]), ("서울 서초구", "부산 중구"))


if __name__ == "__main__":
    unittest.main()
