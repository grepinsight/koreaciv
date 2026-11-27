"""The two-language text contract: bi(), the text and neutral lists, and the Korean copy itself."""

import json
import re
import unittest

from pipeline import text_fields
from pipeline.build import districts
from pipeline.core.paths import ROOT, WEB_DATA
from pipeline.core.romanize import SIDO_EN, place_name_en, romanize, unit_name_en
from pipeline.core.text import Bi, as_bi, banned_in, bi, is_bi, join, same

MIDDLE_DOT, EM_DASH = chr(0xB7), chr(0x2014)
# A number, not one that is part of a code (DT_1C91, MCD12Q1, v1.3.0, H1).
_NUMBER = re.compile(r"(?<![A-Za-z_\d.,])\d[\d,]*(?:\.\d+)?")
_TABLE_ID = re.compile(r"\b(?:DT|TX)_[A-Z0-9_]+\b")
_SCALE = {"million": 1e6, "billion": 1e9, "백만": 1e6, "만": 1e4, "억": 1e8, "조": 1e12}
_SCALED = re.compile(r"\s?(million|billion|백만|만|억|조)")


def numbers(text: str) -> set[float]:
    """The numbers a sentence states, with '10 million' and '1,000만' read as the same value."""
    out = set()
    for m in _NUMBER.finditer(text):
        raw = m.group().rstrip(",").replace(",", "")
        if not raw or raw == ".":
            continue
        value = float(raw)
        scale = _SCALED.match(text, m.end())
        out.add(value * _SCALE[scale.group(1)] if scale else value)
    return out


def built_texts():
    """(file, path, {en, ko}) for every text field of the built data."""
    for path in sorted(WEB_DATA.glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        for where, value in text_fields._leaves(doc):
            if is_bi(value):
                yield path.name, where, value


class BiTest(unittest.TestCase):
    def test_both_sides_are_required(self):
        for en, ko in (("", "한국어"), ("English", ""), ("  ", "한국어"), ("English", None), (None, "한국어")):
            with self.assertRaises(ValueError):
                bi(en, ko)

    def test_banned_characters_are_refused(self):
        for text in (f"목{MIDDLE_DOT}금", f"a pause {EM_DASH} like this"):
            with self.assertRaises(ValueError):
                bi("fine", text)
            with self.assertRaises(ValueError):
                bi(text, "괜찮음")
        self.assertEqual(banned_in(f"9{chr(0x2013)}10, a{EM_DASH}b"), [])   # an unspaced dash in a range is allowed

    def test_it_is_the_json_object_the_front_end_reads(self):
        text = bi("Food", "식량")
        self.assertEqual(json.loads(json.dumps(text)), {"en": "Food", "ko": "식량"})
        self.assertTrue(is_bi(json.loads(json.dumps(text))))
        self.assertFalse(is_bi({"en": "Food"}))
        self.assertFalse(is_bi("Food"))

    def test_texts_join_language_by_language(self):
        a, b = bi("One.", "하나."), bi("Two.", "둘.")
        self.assertEqual(join([a, None, b]), {"en": "One. Two.", "ko": "하나. 둘."})
        self.assertEqual(join([a, b], "; ", ", "), {"en": "One.; Two.", "ko": "하나., 둘."})
        self.assertEqual(a + b, {"en": "One.Two.", "ko": "하나.둘."})
        self.assertIsInstance(as_bi({"en": "x", "ko": "가"}), Bi)
        self.assertEqual(same("km²"), {"en": "km²", "ko": "km²"})
        with self.assertRaises(TypeError):
            as_bi("plain")


class ListsTest(unittest.TestCase):
    def audit(self, doc, name="nation.json"):
        return text_fields.audit(name, doc)

    def test_a_string_on_neither_list_fails(self):
        _, _, problems = self.audit({"yields": [{"key": "food", "tagline": "Bread for the people"}]})
        self.assertEqual(len(problems), 1)
        self.assertIn("yields[].tagline", problems[0])
        self.assertIn("neither", problems[0])
        _, _, problems = self.audit({"yields": [{"key": "food", "tagline": {"en": "Bread", "ko": "빵"}}]})
        self.assertIn("neither", problems[0])

    def test_a_text_field_must_be_bilingual_and_a_neutral_one_plain(self):
        self.assertIn("plain string", self.audit({"yields": [{"label": "Food"}]})[2][0])
        self.assertIn("neutral", self.audit({"yields": [{"key": {"en": "food", "ko": "식량"}}]})[2][0])
        self.assertIn("ko side is empty", self.audit({"yields": [{"label": {"en": "Food", "ko": " "}}]})[2][0])
        self.assertIn("middle dot", self.audit({"yields": [{"label": {"en": "Food", "ko": f"식{MIDDLE_DOT}량"}}]})[2][0])
        self.assertEqual(self.audit({"yields": [{"key": "food", "label": {"en": "Food", "ko": "식량"}}], "gdp_vintage": None}),
                         (1, 1, []))

    def test_id_keyed_objects_and_nested_lists_match(self):
        doc = {"cities": {"11000": {"badge": {"id": "x", "label": {"en": "Capital city", "ko": "수도"}}}},
               "counties": {"11110": {"districts": [["campus", 1.5, 900]]}}}
        self.assertEqual(text_fields.audit("districts.json", doc), (1, 2, []))

    def test_no_path_is_on_both_lists(self):
        for name in text_fields.TEXT:
            self.assertEqual(set(text_fields.TEXT[name]) & set(text_fields.NEUTRAL.get(name, [])), set(), name)

    def test_the_contract_document_carries_both_lists(self):
        doc = (ROOT / "docs" / "DATA_CONTRACTS.md").read_text(encoding="utf-8")
        self.assertIn(text_fields.markdown(), doc)


class CatalogueTest(unittest.TestCase):
    def test_every_district_badge_and_speciality_has_both_names(self):
        for d in districts.CATALOG:
            texts = [d["name"], d["description"], d["badge"]["label"], *d["sub"].values(), *d["badge"]["labels"].values()]
            texts += [d["caveat"]] if d["caveat"] is not None else []
            for text in texts:
                self.assertIsInstance(text, Bi, d["id"])
                self.assertTrue(re.search("[가-힣]", text.ko), f"{d['id']}: no Hangul in {text.ko!r}")
            self.assertEqual(set(d["sub"]), set(d["badge"]["labels"]), d["id"])
        self.assertIsInstance(districts.CAPITAL_LABEL, Bi)

    def test_district_names_are_the_games_korean_ones(self):
        ko = {d["id"]: d["name"].ko for d in districts.CATALOG}
        self.assertEqual({k: ko[k] for k in ("campus", "commercial_hub", "industrial_zone", "harbor", "theater_square",
                                             "entertainment_complex", "aerodrome", "government_plaza")},
                         {"campus": "캠퍼스", "commercial_hub": "상업 중심지", "industrial_zone": "산업 구역", "harbor": "항만",
                          "theater_square": "극장가", "entertainment_complex": "유흥 단지", "aerodrome": "비행장",
                          "government_plaza": "정부 청사"})
        self.assertIn("송수로", ko["aqueduct"])

    def test_badge_text_is_one_sentence_per_language(self):
        best = {"id": "industrial_zone", "lq": 2.1, "sub": "24", "sub_lq": 11.7, "lower_bound": False}
        self.assertEqual(districts.badge_for(best)["text"],
                         {"en": "Steel & primary metals: 11.7× the national share of jobs",
                          "ko": "철강, 1차 금속: 일자리 비중이 전국의 11.7배"})
        floor = {"id": "granary", "lq": 3.04, "sub": None, "sub_lq": None, "lower_bound": True}
        self.assertEqual(districts.badge_for(floor)["text"],
                         {"en": "Granary: ≥3.0× the national share of workers", "ko": "곡창: 종사 인구 비중이 전국의 3.0배 이상"})


class ParityTest(unittest.TestCase):
    def test_number_reading(self):
        self.assertEqual(numbers("at least 1.25 and 2,000 jobs or 0.5% (KOSIS 101/DT_1C91, v1.3.0, 2026 H1)"),
                         {1.25, 2000, 0.5, 101, 2026})
        self.assertEqual(numbers("10 million passengers"), numbers("여객 1,000만 명"))
        self.assertEqual(numbers("100 million R/T"), numbers("1억 R/T"))
        self.assertEqual(numbers("2025-06-03"), numbers("2025년 6월 3일"))

    @unittest.skipUnless((WEB_DATA / "nation.json").exists(), "web/data is not built")
    def test_every_number_and_table_id_of_the_english_is_in_the_korean(self):
        """Korean may add a number (4분의 3 for 'three quarters'); it may never drop one the English states."""
        bad = []
        seen = set()
        for name, where, text in built_texts():
            key = (text["en"], text["ko"])
            if key in seen:
                continue
            seen.add(key)
            missing = numbers(text["en"]) - numbers(text["ko"])
            ids = set(_TABLE_ID.findall(text["en"])) ^ set(_TABLE_ID.findall(text["ko"]))
            if missing or ids:
                bad.append(f"{name} {where}: numbers {sorted(missing)} ids {sorted(ids)}\n    {text['en']}\n    {text['ko']}")
        self.assertEqual(bad, [], "\n" + "\n".join(bad))


class BuiltDataTest(unittest.TestCase):
    @unittest.skipUnless((WEB_DATA / "nation.json").exists(), "web/data is not built")
    def test_no_text_field_of_the_built_files_is_a_plain_string(self):
        total = 0
        for path in sorted(WEB_DATA.glob("*.json")):
            n_text, _, problems = text_fields.audit(path.name, json.loads(path.read_text(encoding="utf-8")))
            self.assertEqual(problems, [], path.name)
            total += n_text
        self.assertGreater(total, 1000)

    @unittest.skipUnless((WEB_DATA / "nation.json").exists(), "web/data is not built")
    def test_korean_sides_are_korean(self):
        """A Korean side with no Hangul is either a proper name kept in Latin script or a forgotten
        translation. Only names, licences and symbols may be the same on both sides."""
        same_ok = re.compile(r"^(resources\.json items\[\]\.(name|detail)|counties\.json fields\[\]\.(unit|label)"
                             r"|sources\.json \[\]\.(license|vintage)|sources_index\.json \[\]\.vintage|nation\.json vintage|lenses2\.json (vintage|lenses\[\]\.unit)"
                             r"|counties\.json vintage|citizens\.json (vintage\.age|groups\..*\.lines)"
                             r"|build\.json .*)$")
        bad = [f"{name} {where}: {text['ko']!r}" for name, where, text in built_texts()
               if not re.search("[가-힣]", text["ko"]) and not same_ok.match(f"{name} {where}")]
        self.assertEqual(bad, [])


class VocabularyTest(unittest.TestCase):
    """One Korean vocabulary in the data and the interface: the forms the interface dropped do not come back."""

    RETIRED = {
        "도시 보기": "도시 화면", "신앙": "종교", "(?<!스)타일": "육각형 (N칸)", "인구 이동": "인구이동", "인구증감": "인구 증감",
        "인구 변화": "인구 증감", "자가용 통근": "승용차 통근",
    }
    ARC_AS_LINE = re.compile(r"(?<![0-9가-힣A-Za-z])호선")  # 호선 is a numbered line (1호선); a migration arc is 곡선

    @unittest.skipUnless((WEB_DATA / "nation.json").exists(), "web/data is not built")
    def test_no_retired_form_is_in_the_built_data(self):
        bad = [f"{name} {where}: {word!r} (write {now})" for name, where, text in built_texts()
               for word, now in self.RETIRED.items() if re.search(word, text["ko"])]
        bad += [f"{name} {where}: 호선 for an arc (write 곡선)" for name, where, text in built_texts()
                if self.ARC_AS_LINE.search(text["ko"])]
        self.assertEqual(bad, [])

    def test_the_groups_the_interface_names_are_named_the_same_here(self):
        from pipeline.build import lenses
        names = {g["id"]: g["name"]["ko"] for g in lenses.GROUPS}
        self.assertEqual((names["prosperity"], names["faith"]), ("번영", "종교"))


class RomanizeTest(unittest.TestCase):
    # Official English names (each council's own site and 행정안전부's English map), typed by hand.
    OFFICIAL = {
        "종로구": "Jongno-gu", "해운대구": "Haeundae-gu", "평창군": "Pyeongchang-gun", "울릉군": "Ulleung-gun",
        "신안군": "Sinan-gun", "여수시": "Yeosu-si", "중구": "Jung-gu", "강릉시": "Gangneung-si", "철원군": "Cheorwon-gun",
        "영월군": "Yeongwol-gun", "밀양시": "Miryang-si", "중랑구": "Jungnang-gu", "동래구": "Dongnae-gu",
        "관악구": "Gwanak-gu", "영등포구": "Yeongdeungpo-gu", "서귀포시": "Seogwipo-si", "의정부시": "Uijeongbu-si",
        "정읍시": "Jeongeup-si", "익산시": "Iksan-si", "계룡시": "Gyeryong-si", "창녕군": "Changnyeong-gun",
        "구례군": "Gurye-gun", "합천군": "Hapcheon-gun", "횡성군": "Hoengseong-gun", "괴산군": "Goesan-gun",
        "의왕시": "Uiwang-si", "미추홀구": "Michuhol-gu", "부산진구": "Busanjin-gu", "북구": "Buk-gu", "옥천군": "Okcheon-gun",
        "영암군": "Yeongam-gun", "고령군": "Goryeong-gun", "문경시": "Mungyeong-si", "천안시": "Cheonan-si",
        "남원시": "Namwon-si", "임실군": "Imsil-gun", "김해시": "Gimhae-si", "세종시": "Sejong",
    }

    def test_official_unit_names(self):
        self.assertEqual({k: unit_name_en(k) for k in self.OFFICIAL}, self.OFFICIAL)

    def test_sound_changes(self):
        for hangul, roman in (("독도", "dokdo"), ("신라", "silla"), ("독립문", "dongnimmun"), ("왕십리", "wangsimni"),
                              ("종로", "jongno"), ("울릉", "ulleung"), ("신안", "sinan"), ("백마", "baengma"),
                              ("한라산", "hallasan"), ("설악", "seorak")):
            self.assertEqual(romanize(hangul), roman)
        self.assertEqual(place_name_en("평창"), "Pyeongchang")

    def test_the_17_sido_are_a_table_of_official_names(self):
        self.assertEqual(len(SIDO_EN), 17)
        self.assertEqual([unit_name_en(n) for n in ("서울특별시", "경기도", "강원특별자치도", "전북특별자치도", "제주특별자치도")],
                         ["Seoul", "Gyeonggi-do", "Gangwon State", "Jeonbuk State", "Jeju"])

    @unittest.skipUnless((WEB_DATA / "world.json").exists(), "web/data is not built")
    def test_every_unit_of_the_built_map_has_an_english_name(self):
        world = json.loads((WEB_DATA / "world.json").read_text(encoding="utf-8"))
        cities = json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))
        states = json.loads((WEB_DATA / "states.json").read_text(encoding="utf-8"))
        for rows in (world["states"], world["counties"], cities, states):
            for row in rows:
                self.assertRegex(row["name_en"], r"^[A-Z][A-Za-z]+(-(si|gun|gu|do)| State)?$", row["name"])


if __name__ == "__main__":
    unittest.main()
