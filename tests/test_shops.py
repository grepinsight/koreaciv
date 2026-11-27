"""The shop file: the classes the map counts, the streamed zip reader, and shops placed on hexes."""

import csv
import io
import tempfile
import unittest
import zipfile
from pathlib import Path

from pipeline.build import shops
from pipeline.sources import sbiz_shops

HEADER = ["상가업소번호", "상호명", "상권업종대분류명", "상권업종소분류코드", "상권업종소분류명", "시군구코드", "경도", "위도"]
GANGWON = [
    ["MA01", "카페595", "음식", "I21201", "카페", "51780", "127.413010531364", "38.1657631789129"],
    ["MA02", "정현도토리임자탕", "음식", "I20101", "백반/한정식", "51110", "127.754513223403", "37.85333309146"],
    ["MA03", "통닭, 그리고 \"맥주\"", "음식", "I21006", "치킨", "51110", "127.7301", "37.8812"],
]
SEOUL = [
    ["MA04", "대치수학", "교육", "P10501", "입시/교과학원", "11680", "127.0612", "37.4994"],
    ["MA05", "대치국어", "교육", "P10501", "입시/교과학원", "11680", "127.0614", "37.4996"],
    ["MA06", "좌표없는의원", "보건의료", "Q10201", "내과/소아과 의원", "11680", "", ""],
]


def member(rows: list[list[str]]) -> bytes:
    out = io.StringIO()
    csv.writer(out).writerows([HEADER, *rows])
    return out.getvalue().encode("utf-8-sig")


def shop_zip(folder: str, names=("소상공인시장진흥공단_상가(상권)정보_강원_202609.csv", "소상공인시장진흥공단_상가(상권)정보_서울_202609.csv")) -> Path:
    path = Path(folder) / "shops.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[필독]파일열람방법.txt", "엑셀에서 바로 열지 마십시오")
        z.writestr(names[0], member(GANGWON))
        z.writestr(names[1], member(SEOUL))
    return path


class ClassifyTest(unittest.TestCase):
    def test_the_classes_of_the_file(self):
        # 소분류 code → the file's own class name (2026-09) and the kind the map counts it as.
        cases = {
            "P10501": ("입시/교과학원", "academies"), "P10615": ("외국어학원", None), "P10609": ("음악학원", None),
            "P10601": ("태권도/무술학원", None), "R10202": ("독서실/스터디 카페", None),
            "I21201": ("카페", "cafes"), "I21006": ("치킨", "chicken"), "G20405": ("편의점", "convenience"),
            "Q10101": ("종합병원", "clinics"), "Q10105": ("요양병원", "clinics"), "Q10210": ("치과의원", "clinics"),
            "Q10211": ("한의원", "clinics"), "Q10402": ("유사 의료업", None), "I20101": ("백반/한정식", None),
        }
        for code, (name, kind) in cases.items():
            with self.subTest(code=code, name=name):
                self.assertEqual(sbiz_shops.classify(code), kind)

    def test_every_kind_has_a_name_and_names_its_classes_in_both_languages(self):
        self.assertEqual([k.key for k in sbiz_shops.KINDS], ["academies", "cafes", "chicken", "convenience", "clinics"])
        for kind in sbiz_shops.KINDS:
            self.assertTrue(kind.name.ko and kind.classes.en and kind.classes.ko)


class ReadTest(unittest.TestCase):
    def test_rows_of_every_csv_member_are_read_and_the_text_member_is_skipped(self):
        with tempfile.TemporaryDirectory() as folder:
            rows = list(sbiz_shops.read_rows(shop_zip(folder)))
        self.assertEqual(len(rows), 6)
        self.assertEqual(rows[0], ("I21201", "카페", "127.413010531364", "38.1657631789129"))
        self.assertEqual(rows[2][:2], ("I21006", "치킨"))   # a quoted name with a comma does not shift the columns
        self.assertEqual(rows[5], ("Q10201", "내과/소아과 의원", "", ""))

    def test_rows_arrive_one_at_a_time(self):
        with tempfile.TemporaryDirectory() as folder:
            rows = sbiz_shops.read_rows(shop_zip(folder))
            self.assertEqual(next(rows)[0], "I21201")
            rows.close()

    def test_the_quarter_comes_from_the_member_names(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(sbiz_shops.quarter(shop_zip(folder)), "2026-09")
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):
                sbiz_shops.quarter(shop_zip(folder, ("상가_강원_202609.csv", "상가_서울_202606.csv")))

    def test_a_member_without_the_columns_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bad.zip"
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("상가_강원_202609.csv", "a,b\n1,2\n".encode("utf-8-sig"))
            with self.assertRaises(ValueError):
                list(sbiz_shops.read_rows(path))


class TallyTest(unittest.TestCase):
    def test_kinds_are_counted_on_a_lattice_and_every_class_is_totalled(self):
        with tempfile.TemporaryDirectory() as folder:
            out = sbiz_shops.tally(sbiz_shops.read_rows(shop_zip(folder)))
        self.assertEqual((out["rows"], out["no_coordinates"]), (6, 1))
        self.assertEqual(out["classes"]["P10501"], ["입시/교과학원", 2])
        self.assertEqual(out["classes"]["I20101"], ["백반/한정식", 1])
        self.assertEqual(out["kinds"]["academies"], {"total": 2, "bins": [[127061, 37499, 1], [127061, 37500, 1]]})
        self.assertEqual(out["kinds"]["cafes"], {"total": 1, "bins": [[127413, 38166, 1]]})
        self.assertEqual(out["kinds"]["clinics"], {"total": 1, "bins": []})   # counted, on no lattice point
        self.assertEqual(out["kinds"]["convenience"], {"total": 0, "bins": []})


class PlaceTest(unittest.TestCase):
    def test_shops_land_on_hexes_and_in_counties_and_the_rest_is_reported(self):
        def cell_of(lon, lat):   # (hex, moved there off a water hex)
            return {127.0: (7, False), 127.1: (7, False), 128.0: (9, True)}.get(round(lon, 1), (-1, False))

        def county_of(lon, lat):
            return 3 if lon < 128.5 else -1

        bins = [[127000, 37000, 5], [127100, 37000, 2], [128000, 37000, 4], [129000, 37000, 1], [128400, 37000, 6]]
        out = shops.place(bins, 0.001, cell_of, county_of)
        self.assertEqual(out["hex"], {7: 7, 9: 4})
        self.assertEqual(out["counties"], {3: 17})
        self.assertEqual((out["moved"], out["outside"], out["no_county"]), (4, 7, 1))
        self.assertEqual(sum(out["hex"].values()) + out["outside"], sum(n for _, _, n in bins))


if __name__ == "__main__":
    unittest.main()
