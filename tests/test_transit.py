"""transit: line grouping, station merging, the ridership join, the period rule, shared-track marking, and
the facts of the real build when web/data/transit.json is present."""

import json
import unittest
from datetime import date, timedelta

from pipeline.build import transit
from pipeline.build import transit_lines as table
from pipeline.core.geo import units
from pipeline.core.hexgrid import HexGrid
from pipeline.core.paths import WEB_DATA
from pipeline.sources import korail_metro, metro_operators, osm_subway, seoul_subway_card

GRID = HexGrid(25.0, 12, 10)
DEG_PER_KM = 1 / 111.0  # of latitude; the synthetic stations sit on one meridian


def identity(lon, lat):
    return lon, lat


def centre(cell):
    return GRID.center(*GRID.col_row(cell))


def relation(rid, name, way_ids, stop_ids, **tags):
    members = [{"type": "way", "ref": w, "role": ""} for w in way_ids]
    members += [{"type": "node", "ref": n, "role": "stop"} for n in stop_ids]
    return {"type": "relation", "id": rid, "members": members, "tags": {"name": name, "route": "subway", **tags}}


def track(wid, lat0, lat1, railway="subway"):
    return {"id": wid, "tags": {"railway": railway}, "geometry": [{"lon": 127.0, "lat": lat0}, {"lon": 127.0, "lat": lat1}]}


def stop(nid, name, km_north=0.0, lon=127.0):
    return {"id": nid, "lon": lon, "lat": 37.0 + km_north * DEG_PER_KM, "tags": {"name": name}}


def line_stop(name, km_north=0.0, lon=127.0):
    return {"id": 0, "name": name, "name_en": None, "lon": lon, "lat": 37.0 + km_north * DEG_PER_KM}


class LineGroupingTest(unittest.TestCase):
    def setUp(self):
        self.ways = {1: track(1, 37.0, 37.1), 2: track(2, 37.0, 37.1), 3: track(3, 37.1, 37.2), 4: track(4, 35.0, 35.1)}
        self.nodes = {n: stop(n, name) for n, name in ((1, "서울역"), (2, "서울역"), (3, "시청"), (4, "서면"))}

    def test_directions_patterns_and_branches_collapse_to_one_line(self):
        dot = chr(0xB7)
        relations = [
            relation(10, "수도권 전철 1호선: 인천 → 소요산", [1], [1], colour="#004A85"),
            relation(11, "수도권 전철 1호선: 소요산 → 인천", [2], [2], colour="#004A85"),
            relation(12, "수도권 전철 1호선 급행: 인천 → 동두천 급행", [1, 3], [1, 3], colour="#004A85"),
            relation(13, f"수도권 전철 1호선 경인{dot}경원 계통: 양주 → 인천", [1], [1]),
        ]
        lines = osm_subway.group_lines(relations, self.ways, self.nodes)
        self.assertEqual([(ln["system"], ln["name"]) for ln in lines], [("수도권", "수도권 전철 1호선")])
        line = lines[0]
        self.assertEqual(line["relations"], 4)
        self.assertEqual(line["colour"], "#004a85")
        self.assertEqual({w["id"] for w in line["ways"]}, {1, 2, 3})
        self.assertEqual([w["id"] for w in line["ways"]][:2], [1, 3], "the longest relation's track comes first")
        self.assertEqual({s["name"] for s in line["stops"]}, {"서울역", "시청"})

    def test_the_same_line_number_in_two_cities_stays_two_lines(self):
        relations = [relation(20, "부산 도시철도 1호선: 다대포해수욕장 → 노포", [4], [4]),
                     relation(21, "대구 도시철도 1호선: 설화명곡 → 하양", [1], [3]),
                     relation(22, "수도권 전철 1호선: 인천 → 소요산", [1], [1])]
        lines = osm_subway.group_lines(relations, self.ways, self.nodes)
        self.assertEqual(sorted(ln["system"] for ln in lines), ["대구", "부산", "수도권"])

    def test_lines_not_in_service_are_left_out(self):
        relations = [relation(30, "광주 도시철도 2호선 내선순환", [1], [1], state="construction"),
                     relation(31, "월미바다열차", [1], [1]),
                     relation(32, "Tokyo Metro Ginza Line", [1], [1])]
        self.assertEqual(osm_subway.group_lines(relations, self.ways, self.nodes), [])

    def test_track_shared_with_long_distance_trains(self):
        trains = [{"type": "relation", "id": 1, "members": [{"type": "way", "ref": 7}]},
                  {"type": "relation", "id": 2, "members": [{"type": "way", "ref": 8}]}]
        self.assertEqual(osm_subway.long_distance_ways(trains, service_ids={2}), {7})

    def test_every_line_of_the_table_has_a_distinct_id_and_a_system(self):
        self.assertEqual(len({ln.id for ln in table.LINES}), len(table.LINES))
        per_system = {s.id: sum(1 for ln in table.LINES if ln.system == s.id) for s in table.SYSTEMS}
        self.assertEqual(per_system, table.EXPECTED_LINES)
        for t in table.TRACKS:
            self.assertTrue(all(line in table.LINE_BY_ID for line in t.lines), t)


class StationMergeTest(unittest.TestCase):
    def test_platform_nodes_of_one_name_are_one_station(self):
        stops = transit.line_stops([line_stop("교대"), line_stop("교대(법원" + chr(0xB7) + "검찰청)", 0.05), line_stop("강남", 1.0)])
        self.assertEqual(sorted(s["key"] for s in stops), ["강남", "교대"])

    def test_a_stray_platform_on_another_stop_joins_it(self):
        stops = transit.line_stops([line_stop("삼양"), line_stop("삼양", 0.02), line_stop("삼양", 0.7), line_stop("삼양사거리", 0.7)])
        self.assertEqual(sorted(s["key"] for s in stops), ["삼양", "삼양사거리"])

    def test_seoul_station_is_one_station_with_four_lines(self):
        per_line = {
            "capital-1": transit.line_stops([line_stop("서울역")]),
            "capital-4": transit.line_stops([line_stop("서울역", 0.15)]),
            "capital-arex": transit.line_stops([line_stop("서울역", 0.4)]),
            "capital-gyeongui-jungang": transit.line_stops([line_stop("서울역", 0.3)]),
        }
        stations = transit.merge_stations(per_line)
        self.assertEqual(len(stations), 1)
        self.assertEqual(stations[0]["name"], "서울역")
        self.assertEqual(len(stations[0]["lines"]), 4)

    def test_the_same_name_in_two_cities_stays_two_stations(self):
        per_line = {"capital-1": transit.line_stops([line_stop("시청")]),
                    "capital-2": transit.line_stops([line_stop("시청", 0.1)]),
                    "daejeon-1": transit.line_stops([line_stop("시청", -140.0)])}
        stations = transit.merge_stations(per_line)
        self.assertEqual(sorted(len(s["lines"]) for s in stations), [1, 2])

    def test_the_same_name_beyond_the_merge_distance_is_not_a_transfer(self):
        per_line = {"capital-2": transit.line_stops([line_stop("신촌")]),
                    "capital-gyeongui-jungang": transit.line_stops([line_stop("신촌", 0.68)])}
        self.assertEqual(len(transit.merge_stations(per_line)), 2)

    def test_a_bracketed_sub_name_joins_the_station_of_that_name(self):
        per_line = {"capital-4": transit.line_stops([line_stop("총신대입구 (이수)")]),
                    "capital-7": transit.line_stops([line_stop("이수", 0.19)])}
        stations = transit.merge_stations(per_line)
        self.assertEqual(len(stations), 1)
        self.assertEqual(stations[0]["lines"], ["capital-4", "capital-7"])

    def test_station_keys(self):
        self.assertEqual(transit.station_key("서울역"), "서울")
        self.assertEqual(transit.station_key("경성대" + chr(0xB7) + "부경대역"), "경성대부경대")
        self.assertEqual(transit.station_key("잠실(송파구청)"), "잠실")
        self.assertEqual(transit.station_key("역곡"), "역곡")

    def test_the_official_list_adds_a_missing_stop_and_a_missing_station(self):
        stations = transit.merge_stations({
            "capital-6": transit.line_stops([line_stop("디지털미디어시티")]),
            "capital-arex": transit.line_stops([line_stop("홍대입구", 5.0)]),
            "busan-donghae": transit.line_stops([line_stop("동래", -300.0)]),
            "busan-1": transit.line_stops([line_stop("동래", -301.5)]),
        })
        kric = [
            {"line": "인천국제공항선", "name": "디지털미디어시티", "lon": 127.0, "lat": 37.0 + 0.2 * DEG_PER_KM},
            {"line": "동해선", "name": "부산원동역", "lon": 127.0, "lat": 37.0 - 305 * DEG_PER_KM, "name_en": "Busanwondong"},
            # the list puts 동해선 동래 on the subway station's coordinate: the service has its own stop already
            {"line": "동해선", "name": "동래역", "lon": 127.0, "lat": 37.0 - 301.5 * DEG_PER_KM},
        ]
        transit.complete_from_list(stations, kric, table.kric_line_ids())
        by_name = {(s["name"], tuple(s["lines"])) for s in stations}
        self.assertIn(("디지털미디어시티", ("capital-6", "capital-arex")), by_name)
        self.assertIn(("부산원동", ("busan-donghae",)), by_name)
        self.assertIn(("동래", ("busan-1",)), by_name)
        self.assertIn(("동래", ("busan-donghae",)), by_name)


def station(name, lines, km_north=0.0):
    key = transit.station_key(name)
    return {"name": name, "key": key, "keys": {key}, "lon": 127.0, "lat": 37.0 + km_north * DEG_PER_KM, "lines": lines}


class RidershipJoinTest(unittest.TestCase):
    def setUp(self):
        self.stations = [station("불암산", ["capital-4"]), station("양평", ["capital-5"], 10),
                         station("양평", ["capital-gyeongui-jungang"], 60), station("왕십리", ["capital-2", "capital-gyeongui-jungang"], 20)]
        self.kric = [{"line": "4호선", "name": "불암산", "lon": 127.0, "lat": 37.0},
                     {"line": "5호선", "name": "양평", "lon": 127.0, "lat": 37.0 + 10 * DEG_PER_KM},
                     {"line": "경의중앙선", "name": "양평역", "lon": 127.0, "lat": 37.0 + 60 * DEG_PER_KM}]

    def test_a_station_renamed_during_the_period_is_one_row(self):
        rows = [{"line": "4호선", "station": "당고개", "on": 96 * 100, "off": 96 * 50},
                {"line": "4호선", "station": "불암산", "on": 269 * 100, "off": 269 * 50}]
        counts = transit.daily_counts("seoul", rows, 365, 0)
        self.assertEqual([(c.station, round(c.on), round(c.off)) for c in counts], [("불암산", 100, 50)])
        joined, reports = transit.join_counts(counts, self.kric, self.stations)
        self.assertEqual(joined[0], [("capital-4", 100.0, 50.0, 0)])
        self.assertEqual((reports["seoul"].rows, reports["seoul"].matched), (1, 1))

    def test_the_same_name_on_two_lines_goes_to_each_lines_own_station(self):
        counts = [transit.Count("seoul", "5호선", "양평", 10, 10, 0), transit.Count("seoul", "중앙선", "양평", 3, 3, 0)]
        joined, _ = transit.join_counts(counts, self.kric, self.stations)
        self.assertEqual(joined[1][0][0], "capital-5")
        self.assertEqual(joined[2][0][0], "capital-gyeongui-jungang")

    def test_a_track_name_counts_for_the_service_that_stops_there(self):
        counts = [transit.Count("seoul", "경원선", "왕십리", 7, 7, 0)]
        joined, _ = transit.join_counts(counts, self.kric, self.stations)
        self.assertEqual(joined[3][0][0], "capital-gyeongui-jungang")

    def test_a_miss_is_reported_by_name_and_never_dropped(self):
        counts = [transit.Count("seoul", "4호선", "없는역", 40, 60, 0), transit.Count("seoul", "없는선", "불암산", 1, 1, 0),
                  transit.Count("seoul", "4호선", "불암산", 300, 300, 0)]
        joined, reports = transit.join_counts(counts, self.kric, self.stations)
        rep = reports["seoul"]
        self.assertEqual((rep.rows, rep.matched), (3, 1))
        self.assertEqual([(u["line"], u["station"], u["riders"]) for u in rep.unmatched],
                         [("4호선", "없는역", 100), ("없는선", "불암산", 2)])
        self.assertAlmostEqual(rep.riders_matched / rep.riders, 600 / 702)
        self.assertEqual(list(joined), [0])

    def test_names_as_the_files_write_them(self):
        self.assertEqual(table.file_station("incheon", "7", "7호선 부평구청"), "부평구청")
        self.assertEqual(table.file_station("daegu", "2", "반월당2"), "반월당")
        self.assertEqual(table.file_station("daegu", "1", "명덕1"), "명덕")
        self.assertEqual(table.file_station("busan", "1", "서면역"), "서면역")


class PeriodTest(unittest.TestCase):
    def test_only_whole_months_count_and_they_end_with_the_newest_whole_month(self):
        days = {date(2026, 1, 15) + timedelta(n) for n in range(0, 150)}  # 15 January to 13 June
        self.assertEqual(metro_operators.whole_months(days), (date(2026, 2, 1), date(2026, 5, 31)))

    def test_a_rolling_year_is_twelve_whole_months(self):
        rows = [["호선", "통행일자", "역명", "이용인원", "승차인원", "하차인원"]]
        day = date(2025, 6, 20)
        while day <= date(2026, 7, 3):
            rows.append(["1", day.isoformat(), "부평", "30", "10", "20"])
            day += timedelta(1)
        res = metro_operators.read_incheon(rows)
        self.assertEqual(res["period"], {"from": "2025-07-01", "to": "2026-06-30", "days": 365})
        self.assertEqual(res["counts"], [{"line": "1", "station": "부평", "on": 3650, "off": 7300}])

    def test_a_years_totals_must_match_its_days(self):
        row = ["1", "서면역", "3650000", "10000", "3650000", "10000", "0", "0", "0"]
        self.assertEqual(metro_operators.read_busan([["h"] * 9, row], 2025)["period"]["days"], 365)
        with self.assertRaises(ValueError):
            metro_operators.read_busan([["h"] * 9, row], 2024)  # a leap year: the file is not of that year

    def test_korail_is_added_up_over_the_months_of_its_systems_period(self):
        years = {"2026": [{"line": "대경선", "station": "구미", "on": [100.0] * 10 + [0.0, 0.0], "off": [50.0] * 10 + [0.0, 0.0]}]}
        rows = transit.korail_counts(years, "2026-01-01", "2026-10-31")
        self.assertEqual(rows, [{"line": "대경선", "station": "구미", "on": 1000.0, "off": 500.0}])
        with self.assertRaises(ValueError):
            transit.korail_counts(years, "2025-07-01", "2026-06-30")  # no 2025 workbook: no silent short period

    def test_a_year_in_progress_reports_its_months(self):
        stations = [{"on": [5.0] * 10 + [0.0, 0.0], "off": [5.0] * 12}]
        self.assertEqual(korail_metro.months_reported(stations), 10)

    def test_every_system_names_the_file_its_period_comes_from(self):
        self.assertEqual({s.counts for s in table.SYSTEMS} - set(table.COUNT_SOURCES), set())

    def test_period_labels(self):
        self.assertEqual(transit.period_label({"from": "2025-01-01", "to": "2025-12-31"}).en, "2025, the whole year")
        self.assertIn("2026-10-31", transit.period_label({"from": "2026-01-01", "to": "2026-10-31"}).ko)

    def test_the_card_files_month_is_checked(self):
        raw = '"사용일자","노선명","역명","승차총승객수","하차총승객수","등록일자"\n"20250201","2호선","강남","10","20","20250204"\n'.encode("utf-8-sig")
        self.assertEqual(seoul_subway_card.read_month(raw, "202502"), [("20250201", "2호선", "강남", 10, 20)])
        with self.assertRaises(ValueError):
            seoul_subway_card.read_month(raw, "202503")
        html = """<a href="javascript:downloadFile('159');" title="CARD_SUBWAY_MONTH_202610.csv">"""
        self.assertEqual(seoul_subway_card.listed_files(html), {"202610": "159"})


class SharedTrackTest(unittest.TestCase):
    def test_the_two_directions_of_a_line_are_drawn_once(self):
        up = [(0.0, 0.0), (100.0, 0.0)]
        down = [(100.0, 0.1), (0.0, 0.1)]       # 12 m beside it
        branch = [(100.0, 0.0), (100.0, 60.0)]
        self.assertEqual(transit.one_track([up, down, branch], corridor=units(0.06)), [0, 2])

    def test_a_path_is_marked_where_it_runs_on_main_line_track(self):
        ways = [{"id": 1, "line": [(0.0, 0.0), (40.0, 0.0)]}, {"id": 2, "line": [(40.0, 0.0), (80.0, 0.0)]},
                {"id": 3, "line": [(80.0, 0.0), (120.0, 0.0)]}]
        paths, length, shared = transit.line_paths(ways, {2, 3}, identity)
        ends = sorted((p["shared"], *sorted([tuple(p["pts"][:2]), tuple(p["pts"][-2:])])) for p in paths)
        self.assertEqual(ends, [(0, (0.0, 0.0), (40.0, 0.0)), (1, (40.0, 0.0), (120.0, 0.0))])
        self.assertAlmostEqual(length * 1000, 120 * 120, delta=1)   # 1 map unit is 120 m
        self.assertAlmostEqual(shared / length, 2 / 3)

    def test_simplify_keeps_a_bend_and_drops_a_wobble(self):
        line = [(0.0, 0.0), (10.0, 0.05), (20.0, 0.0), (20.0, 20.0)]
        self.assertEqual(transit.simplify(line, 0.25), [(0.0, 0.0), (20.0, 0.0), (20.0, 20.0)])

    def test_a_railway_link_is_covered_only_when_nothing_else_runs_on_it(self):
        owner = [0] * GRID.size
        row = lambda r: [centre(GRID.index(1, r)), centre(GRID.index(9, r))]  # noqa: E731
        rail = [{"id": 1, "class": "main", "name": "경강선", "line": row(2)},     # subway only
                {"id": 2, "class": "main", "name": "경부선", "line": row(6)},     # 1호선's track ...
                {"id": 3, "class": "main", "name": "경부선", "line": row(6)}]     # ... and the KTX track beside it
        covered = transit.covered_rail_links(GRID, identity, owner, rail, subway_only={1, 2})
        cells = {c for link in covered for c in link}
        self.assertTrue(cells and all(GRID.col_row(c)[1] == 2 for c in cells), covered)
        self.assertEqual(len(covered), 8)

    def test_colours(self):
        self.assertEqual(transit.line_colour("#00A23F"), "#00a23f")
        self.assertEqual(transit.line_colour("yellow"), "#ffff00")
        self.assertIsNone(transit.line_colour(None))
        self.assertIsNone(transit.line_colour("mauve"))


@unittest.skipUnless((WEB_DATA / "transit.json").exists(), "web/data/transit.json is not built")
class RealBuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((WEB_DATA / "transit.json").read_text())
        cls.lines = cls.doc["lines"]
        cls.stations = cls.doc["stations"]

    def test_every_system_has_its_lines(self):
        self.assertEqual({s["id"]: len(s["lines"]) for s in self.doc["systems"]}, table.EXPECTED_LINES)

    def test_the_busiest_stations(self):
        ranked = sorted((s for s in self.stations if s["riders"] is not None), key=lambda s: -s["riders"])
        top = [s["name"] for s in ranked[:10]]
        for name in ("서울역", "잠실", "홍대입구", "고속터미널", "강남"):
            self.assertIn(name, top)

    def test_line_2_is_the_busiest_line(self):
        latest = {ln["id"]: ln["yearly"][-1] for ln in self.lines if ln["yearly"] and ln["yearly"][-1]}
        self.assertEqual(max(latest, key=latest.get), "capital-2")
        daily = {ln["id"]: ln["riders"] for ln in self.lines if ln["riders"]}
        self.assertEqual(max(daily, key=daily.get), "capital-2")

    def test_seoul_station_is_one_station(self):
        hits = [s for s in self.stations if s["name"] == "서울역"]
        self.assertEqual(len(hits), 1)
        names = {self.lines[k]["name"] for k in hits[0]["lines"]}
        self.assertTrue({"1호선", "4호선", "공항철도", "경의중앙선"} <= names, names)

    def test_city_hall_stations_stay_apart(self):
        states = sorted(s["state"] for s in self.stations if s["name"] == "시청")
        self.assertIn("서울", states)
        self.assertIn("대전", states)

    def test_every_line_is_drawn_in_a_colour(self):
        for ln in self.lines:
            self.assertRegex(ln["color"], r"^#[0-9a-f]{6}$")
            self.assertTrue(ln["paths"] and ln["name"] and ln["name_en"], ln["id"])

    def test_shared_track_is_marked_on_commuter_lines_and_not_on_metro_lines(self):
        by_id = {ln["id"]: ln for ln in self.lines}
        self.assertEqual(by_id["capital-2"]["shared_km"], 0)
        self.assertGreater(by_id["capital-gyeonggang"]["shared_km"], 0.9 * by_id["capital-gyeonggang"]["km"])
        self.assertGreater(by_id["capital-1"]["shared_km"], 150)
        self.assertTrue(self.doc["rail_links_covered"])

    def test_a_station_without_a_file_has_no_figure(self):
        gimpo = next(k for k, ln in enumerate(self.lines) if ln["id"] == "capital-gimpo")
        only = [s for s in self.stations if s["lines"] == [gimpo]]
        self.assertTrue(only and all(s["riders"] is None for s in only))

    def test_no_ridership_row_is_dropped_silently(self):
        for rep in self.doc["ridership"]:
            self.assertEqual(rep["rows"], rep["matched"] + len(rep["unmatched"]), rep["source"])
            self.assertGreaterEqual(rep["riders_matched"], 0.99, rep["source"])


if __name__ == "__main__":
    unittest.main()
