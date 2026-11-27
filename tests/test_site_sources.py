"""The sources behind roads, rail, ports, airports, power plants and wonders: what each reads out of its raw file."""

import json
import tempfile
import unittest
from pathlib import Path

from pipeline.core import datagokr, kosis, overpass, wikidata
from pipeline.sources import academyinfo, kosis_airports, kosis_ports, nssc_nuclear, osm_power, osm_rail, osm_roads, unlocode, wikidata_points


class RoadNameTest(unittest.TestCase):
    def test_expressways_keep_their_name(self):
        name = lambda **tags: osm_roads.route_name(osm_roads.EXPRESSWAY, tags)
        self.assertEqual(name(name="경부고속도로", ref="1"), "경부고속도로")
        self.assertEqual(name(name="미사대로;서울양양고속도로", ref="60;176"), "서울양양고속도로")
        self.assertEqual(name(ref="45"), "고속국도 45호선")
        self.assertIsNone(name())

    def test_national_highways_are_numbered_and_city_expressways_named(self):
        national = osm_roads.national_route_numbers([
            {"type": "relation", "tags": {"network": "KR:national", "ref": "1", "name": "국도 제1호선 (평택-파주)"}},
            {"type": "relation", "tags": {"network": "KR:national", "ref": "1"}},
            {"type": "relation", "tags": {"network": "KR:national", "ref": "38"}},
            {"type": "relation", "tags": {"network": "KR:national", "ref": "88"}},
            {"type": "relation", "tags": {"network": "KR:local", "ref": "61"}},
            {"type": "relation", "tags": {"network": "KR:national"}},
        ])
        self.assertEqual(national, {1, 38, 88})
        name = lambda **tags: osm_roads.route_name(osm_roads.NATIONAL, tags, national)
        self.assertEqual(name(ref="1", name="경수대로"), "1번 국도")
        self.assertEqual(name(ref="38;77"), "38번 국도")
        self.assertEqual(name(ref="88", name="올림픽대로", motorroad="yes"), "올림픽대로")   # city route 88, not 국도 88
        self.assertEqual(name(ref="61", name="동부간선도로"), "동부간선도로")                  # 61 is no 국도
        self.assertEqual(name(ref="309"), "309번 지방도")
        self.assertIsNone(name(ref="61"))
        self.assertEqual(osm_roads.route_name(osm_roads.NATIONAL, {"ref": "1", "name": "경수대로"}), "경수대로")  # no list, no 국도

    def test_power_plants_keep_a_korean_name_a_point_and_a_capacity(self):
        plants = osm_power.named_plants([
            {"type": "way", "center": {"lat": 36.4, "lon": 126.49}, "tags": {"name": "보령화력발전소", "name:en": "Boryeong Power Plant",
                                                                          "plant:source": "coal;gas", "plant:output:electricity": "5350 MW"}},
            {"type": "node", "lat": 37.0, "lon": 127.0, "tags": {"name": "작은 연료전지", "plant:source": "gas", "plant:output:electricity": "300 kW"}},
            {"type": "way", "center": {"lat": 35.0, "lon": 127.0}, "tags": {"name": "Parking 7", "plant:source": "solar"}},
            {"type": "relation", "tags": {"name": "점 없는 발전소"}},
        ])
        self.assertEqual([(p["name"], p["sources"], p["mw"]) for p in plants],
                         [("보령화력발전소", ["coal", "gas"], 5350.0), ("작은 연료전지", ["gas"], 0.3)])
        self.assertEqual((plants[0]["lon"], plants[0]["lat"]), (126.49, 36.4))
        self.assertIsNone(osm_power.output_mw("yes"))

    def test_lines_are_thinned_but_keep_their_ends(self):
        geom = [{"lon": 127.0 + k * 0.0002, "lat": 37.0} for k in range(40)]   # about 18 m apart
        out = osm_roads.ways_to_lines([{"type": "way", "tags": {"name": "A"}, "geometry": geom},
                                       {"type": "way", "tags": {}, "geometry": geom[:1]}], lambda t: t.get("name"))
        self.assertEqual(len(out), 1)
        line = out[0]["line"]
        self.assertEqual((line[0], line[-1]), ((127.0, 37.0), (127.0078, 37.0)))
        self.assertLess(len(line), 8)


class RailClassTest(unittest.TestCase):
    def test_dedicated_lines_and_their_links_are_high_speed(self):
        cls = osm_rail.rail_class
        self.assertEqual(cls({"name": "경부고속선", "highspeed": "yes"}), osm_rail.HIGH_SPEED)
        self.assertEqual(cls({"name": "수서평택고속선"}), osm_rail.HIGH_SPEED)
        self.assertEqual(cls({"name": "시흥연결선", "highspeed": "yes"}), osm_rail.HIGH_SPEED)
        self.assertEqual(cls({"name": "중앙선", "highspeed": "yes"}), osm_rail.MAIN)   # upgraded, shared track
        self.assertEqual(cls({"name": "경부선"}), osm_rail.MAIN)
        self.assertEqual(cls({"name": "부발기지선"}), osm_rail.MAIN)
        self.assertEqual(osm_rail.line_name({"name": "안산선;수인선"}), "안산선")


class OverpassTest(unittest.TestCase):
    def test_a_timed_out_answer_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "a.json"
            p.write_text(json.dumps({"elements": [{"type": "way"}], "remark": "runtime error: Query timed out"}))
            with self.assertRaises(ValueError):
                overpass.load(p)
            p.write_text(json.dumps({"elements": [{"type": "way"}], "osm3s": {"timestamp_osm_base": "2026-11-27T05:40:22Z"}}))
            self.assertEqual(overpass.load(p), ([{"type": "way"}], "2026-11-27T05:40:22Z"))
        self.assertIn('area["ISO3166-1"="KR"]', overpass.korea_query("way(area.kr);out;"))


CSV_PORTS = (
    '"항구(1)","품목(1)","구분(1)",' + ",".join(f'"2025.{m:02d}","2025.{m:02d}","2025.{m:02d}"' for m in range(1, 13)) + "\n"
    + '"항구(1)","품목(1)","구분(1)",' + ",".join('"계","수출입계","연안"' for _ in range(12)) + "\n"
    + '"부산","총계","전체",' + ",".join("10,8,2" for _ in range(12)) + "\n"
    + '"부산","총계","수입",' + ",".join("6,-,1" for _ in range(12)) + "\n"
    + '"부산","총계","수출",' + ",".join("4,-,1" for _ in range(12)) + "\n"
)
CSV_AIRPORTS = (
    '"공항별(1)","도착출발별(1)",' + ",".join(f'"2025.{m:02d}","2025.{m:02d}","2025.{m:02d}"' for m in range(1, 13)) + "\n"
    + '"공항별(1)","도착출발별(1)",' + ",".join('"운항 (편)","여객 (명)","화물 (톤)"' for _ in range(12)) + "\n"
    + '"인천","계",' + ",".join("3,600,40" for _ in range(12)) + "\n"
)


class YearlyTableTest(unittest.TestCase):
    def test_port_months_add_up_to_a_year(self):
        ports = kosis_ports.yearly(kosis.parse_csv(CSV_PORTS.encode(kosis.ENCODING)))
        self.assertEqual(ports, {"부산": {"tons": 120, "foreign": 96, "coastal": 24, "imports": 60, "exports": 36}})

    def test_a_year_with_a_missing_month_is_refused(self):
        with self.assertRaises(ValueError):
            kosis_ports.yearly(kosis.parse_csv(CSV_PORTS.encode(kosis.ENCODING)), year=2024)

    def test_airport_months_add_up_to_a_year(self):
        airports = kosis_airports.yearly(kosis.parse_csv(CSV_AIRPORTS.encode(kosis.ENCODING)))
        self.assertEqual(airports, {"인천": {"flights": 36, "passengers": 7200, "cargo_tons": 480}})


class SmallFilesTest(unittest.TestCase):
    def test_unlocode_coordinates(self):
        self.assertEqual(unlocode.degrees("3508N 12903E"), (129.05, 35.1333))
        self.assertEqual(unlocode.degrees("3350S 15112E"), (151.2, -33.8333))
        self.assertIsNone(unlocode.degrees(""))

    def test_nuclear_units(self):
        raw = ("번호,구분,발전소명,호기,노형,원자로공급사,용량1(MWe),용량2(MWe),건설허가일,착공일(기초굴착일),운영허가일,상업운전개시일,설계수명만료일\n"
               "1,정지원전,고리,#1,PWR,W/H,587,587,1972-05-31,1971-11-15,1972-05-31,1978-04-29,2017-06-18\n"
               "25,운영원전,신한울,#1,PWR,두산중공업(APR1400),1400,8700,2011-12-02,2011-12-03,2021-07-09,2022-12-07,2081-07-08\n"
               "1,건설원전,새울,#3,PWR,두산중공업(APR1400),1400,2800,2016-06-27,2016-06-28,심사중,추후 예정,추후 확정 \n")
        units = nssc_nuclear.read_units(raw.encode("cp949"))
        self.assertEqual([(u["plant"], u["unit"], u["status"], u["mw"], u["online"]) for u in units],
                         [("고리", "1", "shut_down", 587, 1978), ("신한울", "1", "operating", 1400, 2022),
                          ("새울", "3", "building", 1400, None)])

    def test_enrolment_adds_main_campus_departments_of_the_newest_year(self):
        def dept(year, name, campus, inside, outside, kind="대학교", status="기존"):
            return {"공시연도": year, "학교명": name, "본분교명": campus, "학교종류": kind, "학교상태": status,
                    "재학생_계_정원내": inside, "재학생_계_정원외": outside}

        rows = [dept("2026", "가대학교", "본교", "100", "10"), dept("2026", "가대학교", "본교", "50", ""),
                dept("2026", "가대학교", "제2캠퍼스", "999", "0"), dept("2025", "가대학교", "본교", "777", "0"),
                dept("2026", "나사이버대학교", "본교", "500", "0", kind="사이버대학(대학)"),
                dept("2026", "문닫은대학교", "본교", "300", "0", status="폐교")]
        year, schools = academyinfo.enrolment(rows)
        self.assertEqual(year, "2026")
        self.assertEqual(schools, [{"name": "나사이버대학교", "kind": "사이버대학(대학)", "students": 500},
                                   {"name": "가대학교", "kind": "대학교", "students": 160}])

    def test_wikidata_rows(self):
        self.assertEqual(wikidata.point("Point(126.7975 37.556944444)"), (126.7975, 37.556944444))
        self.assertIsNone(wikidata.point(None))
        rows = [{"item": "http://www.wikidata.org/entity/Q482493", "ko": "김포국제공항", "coord": "Point(126.8 37.5)", "iata": "GMP"},
                {"item": "http://www.wikidata.org/entity/Q482493", "ko": "김포국제공항", "coord": "Point(1 1)", "iata": "SEL"},
                {"item": "http://www.wikidata.org/entity/Q9", "en": "No point", "partof": "http://www.wikidata.org/entity/Q5"}]
        out = wikidata_points.tidy(rows, ("iata", "partof"))
        self.assertEqual(out, [
            {"qid": "Q9", "ko": None, "en": "No point", "lon": None, "lat": None, "iata": None, "partof": "Q5"},
            {"qid": "Q482493", "ko": "김포국제공항", "en": None, "lon": 126.8, "lat": 37.5, "iata": "GMP", "partof": None},
        ])

    def test_datagokr_page(self):
        html = "<a onclick=\"fn_fileDataDown('15046076', 'uddi:abc-123', '1')\">" \
               "<th>수정일</th>\n<td> 2025-06-12 </td>"
        self.assertEqual(datagokr.file_key(html), "uddi:abc-123")
        self.assertEqual(datagokr.updated(html), "2025-06-12")
        with self.assertRaises(Exception):
            datagokr.file_key("<html>link dataset</html>")

    def test_datagokr_page_as_the_site_serves_it(self):
        html = (Path(__file__).parent / "fixtures" / "datagokr_page_15002503_cut.html").read_text(encoding="utf-8")
        self.assertEqual(datagokr.updated(html), "2026-11-18")
        self.assertEqual(datagokr.file_key(html), "uddi:1ee1821a-d231-4be7-950d-8b73e7599a68")
        self.assertIsNone(datagokr.updated("<strong class=\"key\">등록일</strong><div class=\"value\">2020-01-01</div>"))


if __name__ == "__main__":
    unittest.main()
