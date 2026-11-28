"""The world builder: relief rules for 3 km hexes, the registries, and a sanity check of the real build."""

import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pipeline.build as build_pkg
import pipeline.sources as sources_pkg
from pipeline.build import world
from pipeline.core.geo import MapProjection, km
from pipeline.core.hexgrid import HexGrid
from pipeline.core.paths import INTERIM, WEB_DATA
from pipeline.sources.etopo import Etopo


class ReliefTest(unittest.TestCase):
    def test_classes(self):
        self.assertEqual(world.classify_relief(mean=12, std=5, highest=25), world.FLAT)          # 김제 plain
        self.assertEqual(world.classify_relief(mean=190, std=75, highest=390), world.HILLS)       # the median hex
        self.assertEqual(world.classify_relief(mean=800, std=94, highest=1040), world.MOUNTAINS)  # 태백: high plateau
        self.assertEqual(world.classify_relief(mean=990, std=214, highest=1380), world.MOUNTAINS) # 소백산
        self.assertEqual(world.classify_relief(mean=1360, std=211, highest=1873), world.PEAKS)    # 한라산

    def test_thresholds_are_the_ones_in_the_table(self):
        rules = " ".join(t["rule"][lang] for t in world.RELIEF_TABLE for lang in ("en", "ko"))
        for value in (world.HILLS_STD_M, world.MOUNTAINS_STD_M, world.MOUNTAINS_MEAN_M):
            self.assertIn(f"{value} m", rules)
        self.assertIn(f"{world.PEAKS_MAX_M:,} m", rules)
        self.assertEqual(world.classify_relief(0, world.HILLS_STD_M - 1, 0), world.FLAT)
        self.assertEqual(world.classify_relief(0, world.HILLS_STD_M, 0), world.HILLS)
        self.assertEqual(world.classify_relief(0, world.MOUNTAINS_STD_M, 0), world.MOUNTAINS)
        self.assertEqual(world.classify_relief(0, 0, world.PEAKS_MAX_M), world.PEAKS)

    def test_a_basin_floor_with_a_rim_is_eased(self):
        basin = [40, 42, 45, 47, 50, 52, 55, 60, 300, 420]  # 서울: flat floor, 북한산 at the edge
        self.assertTrue(world.is_valley_floor(basin))
        self.assertFalse(world.is_valley_floor([100, 180, 260, 340, 420, 500, 580, 660]))

    def test_rivers_are_cut_where_the_sea_begins(self):
        pts = [(float(x), 0.0) for x in range(10)]
        runs = world.inland_runs(pts, lambda p: p[0] in (2, 3, 4, 8, 9))
        self.assertEqual(runs, [pts[1:6], pts[7:10]])  # one vertex of overlap into the water at each cut
        self.assertEqual(world.inland_runs(pts, lambda p: False), [])
        self.assertEqual(world.inland_runs(pts, lambda p: True), [pts])

    def test_tables_name_no_us_dataset(self):
        text = json.dumps([world.WATER_TABLE, world.RELIEF_TABLE, world.COVER, world.WATER_NOTE, world.RELIEF_NOTE,
                           world.COVER_NOTE], ensure_ascii=False)
        for word in ("Census", "ETOPO1", "NLCD 2021", "Chesapeake", "Canada", "Mexico", "US hex", "lower 48"):
            self.assertNotIn(word, text)

    def test_margin_is_in_the_agreed_range(self):
        self.assertTrue(40 <= world.MARGIN_KM <= 70)


def points(inside, water=0, city_water=0, total=92):
    return world.OutlinePoints(total, inside, water, city_water)


class LandRuleTest(unittest.TestCase):
    """hex_owner on made-up hexes: the 행정동 outline decides the coast, open water inside it is taken back out."""

    INCHEON, BUSAN = 3, 1
    SEA, FOREIGN = world.SEA, world.FOREIGN

    def test_inhabited_ground_the_land_cover_calls_sea_is_land(self):
        songdo = points(inside=88, water=88, city_water=88)  # every point open water, all of it in city-dense 동
        self.assertEqual(world.hex_owner([self.INCHEON] * 7, songdo), self.INCHEON)
        self.assertTrue(world.is_reclaimed(songdo))

    def test_open_water_inside_an_outline_nobody_lives_on_is_water(self):
        lake = points(inside=88, water=88)
        self.assertEqual(world.hex_owner([self.INCHEON] * 7, lake), world.WATER)
        self.assertFalse(world.is_reclaimed(lake))
        self.assertEqual(world.hex_owner([self.INCHEON] * 7, points(inside=92, water=46)), world.WATER)  # half is enough
        self.assertEqual(world.hex_owner([self.INCHEON] * 7, points(inside=92, water=45)), self.INCHEON)

    def test_sea_outside_the_outline_does_not_count_against_a_coastal_hex(self):
        yeongdo = points(inside=50, water=9)  # 46% of the hex is harbour, outside every outline
        kinds = [self.SEA, self.BUSAN, self.SEA, self.BUSAN, self.BUSAN, self.SEA, self.BUSAN]
        self.assertEqual(world.hex_owner(kinds, yeongdo), self.BUSAN)

    def test_a_tidal_bay_is_water_whatever_the_elevation_grid_says(self):
        self.assertEqual(world.hex_owner([self.SEA] * 7, None), world.WATER)  # the outlines stop at the shore
        flat = [self.INCHEON, self.SEA, self.SEA, self.INCHEON, self.INCHEON, self.SEA, self.SEA]
        self.assertEqual(world.hex_owner(flat, points(inside=30, water=3)), world.WATER)  # 3 of 7 and a third of the hex

    def test_a_coast_the_seven_points_miss_is_land_by_its_land_cover_points(self):
        harbour = [self.SEA, self.SEA, self.BUSAN, self.BUSAN, self.BUSAN, self.SEA, self.SEA]
        self.assertEqual(world.hex_owner(harbour, points(inside=52, water=10)), self.BUSAN)
        self.assertEqual(world.hex_owner(harbour, points(inside=45, water=0)), world.WATER)

    def test_lucky_samples_do_not_make_land_of_a_hex_with_little_ground(self):
        kinds = [self.INCHEON, self.SEA, self.SEA, self.INCHEON, self.INCHEON, self.INCHEON, self.SEA]
        self.assertEqual(world.hex_owner(kinds, points(inside=37, water=18)), world.WATER)  # 19 of 92 points are ground
        self.assertEqual(world.hex_owner(kinds, points(inside=40, water=6)), self.INCHEON)

    def test_foreign_land_and_the_border(self):
        self.assertEqual(world.hex_owner([self.FOREIGN] * 7, None), self.FOREIGN)
        gangwon = 15
        border = [gangwon, self.FOREIGN, self.FOREIGN, gangwon, gangwon, self.FOREIGN, self.FOREIGN]
        self.assertEqual(world.hex_owner(border, points(inside=40)), self.FOREIGN)  # 4 foreign samples of 7
        self.assertEqual(world.hex_owner(border, points(inside=52)), gangwon)  # over half the hex is in a 행정동

    def test_a_reservoir_is_a_lake_and_a_drowned_hex_by_the_sea_is_sea(self):
        grid = HexGrid(25.0, 5, 5)
        water = [world.LAND] * grid.size
        reservoir, harbour, sea = grid.index(1, 1), grid.index(3, 3), grid.index(4, 3)
        for cell in (reservoir, harbour, sea):
            water[cell] = world.OCEAN
        kinds = world.lake_or_sea({reservoir, harbour}, water, grid.neighbours)
        self.assertEqual(kinds, {reservoir: world.LAKE, harbour: world.OCEAN})
        pair = {grid.index(1, 1), grid.index(2, 1)}  # two drowned hexes side by side do not make each other sea
        water[grid.index(2, 1)] = world.OCEAN
        self.assertEqual(set(world.lake_or_sea(pair, water, grid.neighbours).values()), {world.LAKE})

    def test_density_is_residents_per_km2_of_the_outline(self):
        from pipeline.core.geo import Albers

        square = [(127.0, 36.0), (127.1, 36.0), (127.1, 36.1), (127.0, 36.1)]  # about 9.0 by 11.1 km
        dongs = [{"code": "a", "rings": [square]}, {"code": "b", "rings": [square]}]
        dense, empty = world.dong_density(dongs, {"a": 200_000}, Albers())
        self.assertAlmostEqual(dense, 2000, delta=30)
        self.assertEqual(empty, 0)

    def test_the_four_doubtful_hexes_are_as_the_water_note_says(self):
        try:
            w = json.loads((WEB_DATA / "world.json").read_text())
        except FileNotFoundError as exc:
            self.skipTest(f"web/data is not built: {exc}")
        grid, proj = HexGrid(**w["grid"]), MapProjection(**w["projection"])
        places = {"김제시": ("Gimje", 126.758, 35.790), "부안군": ("Buan", 126.616, 35.587), "김포시": ("Gimpo", 126.650, 37.771)}
        for unit, (en, lon, lat) in places.items():
            cell = grid.cell_at(*proj(lon, lat))
            self.assertEqual((w["water"][cell], w["counties"][w["county"][cell]]["name"]), (world.LAND, unit))
            self.assertIn(en, world.KNOWN_APPROXIMATIONS["en"], "the English note names the place in English")
            self.assertIn(unit[:2], world.KNOWN_APPROXIMATIONS["ko"])
        songsan = grid.cell_at(*proj(126.659, 36.962))
        self.assertNotEqual(w["water"][songsan], world.LAND)
        self.assertIn("당진 송산면", world.KNOWN_APPROXIMATIONS["ko"])
        self.assertIn(world.KNOWN_APPROXIMATIONS["en"], w["tables"]["notes"]["water"]["en"])

    def test_the_published_rule_states_the_thresholds(self):
        rule = world.WATER_TABLE[world.LAND]["rule"]
        self.assertEqual(len(world.hex_lattice(world.HEX_RADIUS_UNITS, world.units(world.COVER_STEP_KM))), 92)
        for lang, words in (("en", ("4 of the hex's 7", "half of its 92", "under a quarter", f"{world.CITY_DENSITY_KM2:,} or more")),
                            ("ko", ("7개", "92개 가운데 절반", "4분의 1", f"{world.CITY_DENSITY_KM2:,}명 이상"))):
            for word in words:
                self.assertIn(word, rule[lang])
        self.assertEqual((world.OUTLINE_SHARE, world.OPEN_WATER_SHARE, world.GROUND_MIN_SHARE), (0.5, 0.5, 0.25))


class GeneralGuTest(unittest.TestCase):
    """일반구 of a 시 the map draws as one unit: the list search reads (world.json general_gu)."""

    @staticmethod
    def square(x: float, y: float, half: float = 0.2) -> list:
        return [[(x - half, y - half), (x + half, y - half), (x + half, y + half), (x - half, y + half)]]

    def bounds(self):
        dongs = [
            {"code": "4113510100", "rings": self.square(10, 10)}, {"code": "4113510200", "rings": self.square(90, 10)},
            {"code": "4113110100", "rings": self.square(10, 60)},
        ]
        counties = [
            {"geoid": "41130", "name": "성남시", "state_fips": "41",
             "sgg": [{"code": "41131", "name": "수정구"}, {"code": "41135", "name": "분당구"}]},
            {"geoid": "41150", "name": "의정부시", "state_fips": "41", "sgg": [{"code": "41150", "name": "의정부시"}]},
        ]
        return {"states": [{"fips": "41", "name": "경기도"}], "counties": counties, "dongs": dongs}

    def test_a_gu_stands_on_the_hex_under_the_centre_of_its_residents(self):
        grid = HexGrid.covering(200, 200, 25)
        county = [0] * grid.size
        got = world.general_gu(self.bounds(), {"4113510100": 100, "4113510200": 900, "4113110100": 5},
                               lambda lon, lat: (lon, lat), grid, county)
        self.assertEqual([(g["code"], g["name"], g["name_en"], g["geoid"], g["cbsa"]) for g in got],
                         [("41131", "수정구", "Sujeong-gu", "41130", "41130"),
                          ("41135", "분당구", "Bundang-gu", "41130", "41130")])
        self.assertEqual(got[1]["cell"], grid.cell_at(90, 10))  # nine in ten of 분당's residents live there
        self.assertEqual(got[0]["cell"], grid.cell_at(10, 60))

    def test_a_centre_on_water_or_on_another_unit_moves_to_the_nearest_hex_of_its_own_city(self):
        grid = HexGrid.covering(200, 200, 25)
        own = grid.cell_at(160, 160)
        county = [-1] * grid.size
        county[grid.cell_at(90, 10)] = 1
        county[own] = 0
        got = world.general_gu(self.bounds(), {"4113510200": 900, "4113110100": 5}, lambda lon, lat: (lon, lat), grid,
                               county)
        self.assertEqual([g["cell"] for g in got], [own, own])

    def test_built_world_lists_every_general_gu_of_the_boundaries(self):
        try:
            w = json.loads((WEB_DATA / "world.json").read_text())
            bounds = json.loads((INTERIM / "kr_boundaries.json").read_text())["data"]
        except FileNotFoundError as exc:
            self.skipTest(f"not built: {exc}")
        expected = sorted(m["code"] for c in bounds["counties"] if len(c["sgg"]) > 1 for m in c["sgg"])
        self.assertEqual(sorted(g["code"] for g in w["general_gu"]), expected)
        self.assertEqual(len(expected), 35)
        city = {c["geoid"]: c["name"] for c in w["counties"]}
        home = {g["name"]: city[g["geoid"]] for g in w["general_gu"]}
        self.assertEqual((home["분당구"], home["일산동구"], home["영통구"], home["덕양구"]),
                         ("성남시", "고양시", "수원시", "고양시"))
        self.assertEqual(len(w["counties"]), 229)  # the 일반구 are beside the units, not among them
        for g in w["general_gu"]:
            self.assertEqual(w["counties"][w["county"][g["cell"]]]["geoid"], g["geoid"], g["name"])


class BoundaryNoteTest(unittest.TestCase):
    def test_the_note_counts_the_units_the_map_draws(self):
        try:
            w = json.loads((WEB_DATA / "world.json").read_text())
        except FileNotFoundError as exc:
            self.skipTest(f"web/data is not built: {exc}")
        note = w["tables"]["notes"]["boundaries"]
        for lang in ("en", "ko"):
            self.assertIn("2025-12-31", note[lang])
            self.assertIn(f"{len(w['states'])}", note[lang])
            self.assertIn(f"{len(w['counties'])}", note[lang])
        self.assertEqual((len(w["states"]), len(w["counties"])), (17, 229))
        self.assertIn("Gwangju", note["en"])
        self.assertNotRegex(note["en"], "광주|전남|인천", "the English note names the places in English")


class NamedIslandTest(unittest.TestCase):
    def test_only_dokdo_is_named(self):
        self.assertEqual([i["name"] for i in world.NAMED_ISLANDS], ["독도"])  # not a rule for every islet
        self.assertIn("Dokdo", world.WATER_NOTE["en"])
        self.assertIn("독도", world.WATER_NOTE["ko"])
        self.assertIn("Exception, by name", world.WATER_NOTE["en"])

    def test_an_island_takes_the_hex_and_county_under_its_point(self):
        islands = [{"name": "독도", "lon": 131.87, "lat": 37.24}]
        hexes = world.named_island_hexes(islands, lambda lon, lat: 6324, lambda lon, lat: 176)
        self.assertEqual(hexes, [("독도", 6324, 176)])

    def test_a_point_in_no_dong_is_an_error_not_a_silent_skip(self):
        islands = [{"name": "독도", "lon": 131.8669, "lat": 37.2396}]  # the strait between its two islets
        with self.assertRaisesRegex(ValueError, "독도"):
            world.named_island_hexes(islands, lambda lon, lat: 6324, lambda lon, lat: -1)
        with self.assertRaisesRegex(ValueError, "독도"):
            world.named_island_hexes(islands, lambda lon, lat: -1, lambda lon, lat: 176)

    def test_built_world_shows_dokdo_as_land_of_gyeongbuk(self):
        from pipeline.core.geo import MapProjection
        from pipeline.core.hexgrid import HexGrid
        from pipeline.core.paths import WEB_DATA

        try:
            w = json.loads((WEB_DATA / "world.json").read_text())
        except FileNotFoundError as exc:
            self.skipTest(f"web/data is not built: {exc}")
        isl = world.NAMED_ISLANDS[0]
        cell = HexGrid(**w["grid"]).cell_at(*MapProjection(**w["projection"])(isl["lon"], isl["lat"]))
        self.assertEqual(w["water"][cell], world.LAND)
        self.assertEqual(w["states"][w["owner"][cell]]["abbr"], "경북")
        self.assertEqual(w["counties"][w["county"][cell]]["name"], "울릉군")
        self.assertGreaterEqual(w["elev"][cell], 0)
        neighbours = HexGrid(**w["grid"]).neighbours(cell)
        self.assertTrue(all(w["owner"][n] == world.WATER for n in neighbours), "one hex, not a patch")


class RegistryTest(unittest.TestCase):
    def test_only_ported_modules_are_active(self):
        base_map = {"kr_boundaries", "etopo", "modis_landcover", "natural_earth", "osm_rivers"}
        people = {"mois_population", "kosis_grdp", "kosis_economic_census", "kosis_farm"}
        sites = {"osm_roads", "osm_rail", "kosis_ports", "kosis_airports", "unlocode", "wikidata_points", "wri_power",
                 "nssc_nuclear", "kpx_capacity", "knps_visitors", "academyinfo"}
        active = {s.id for s in sources_pkg.SOURCES}
        self.assertLessEqual(base_map | people | sites, active)
        self.assertLessEqual({"world", "cities", "states", "infrastructure", "resources", "wonders", "catalog"},
                             set(build_pkg.BUILDERS))
        self.assertEqual(list(build_pkg.BUILDERS)[-1], "catalog")
        self.assertEqual(set(world.REQUIRES), base_map | {"mois_population"})  # residents tell reclaimed ground from a lake
        self.assertEqual(set(build_pkg.BUILDERS["cities"].REQUIRES), {"_world", "kr_boundaries", "_residents", "_transit"} | people)

    def test_sources_are_processed_after_the_interims_they_read(self):
        from pipeline.__main__ import process_order

        needs = {s.id: s.needs for s in sources_pkg.SOURCES}
        order = process_order(sorted(needs), needs)
        self.assertEqual(sorted(order), sorted(needs))
        for sid, deps in needs.items():
            for dep in deps:
                self.assertLess(order.index(dep), order.index(sid), f"{sid} reads the {dep} interim")
        self.assertEqual(needs["kosis_farm"], ("kr_boundaries",))
        self.assertEqual(process_order(["a", "b"], {"a": ("b",)}), ["b", "a"])
        self.assertEqual(process_order(["a"], {"a": ("b",)}), ["a"])  # b was not asked for: its interim must exist
        with self.assertRaises(RuntimeError):
            process_order(["a", "b"], {"a": ("b",), "b": ("a",)})


class EtopoProcessTest(unittest.TestCase):
    def run_process(self, rows):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(Etopo, "raw_dir", Path(tmp)):
            from pipeline.sources import etopo

            with open(Path(tmp) / etopo.FILE, "w", newline="") as f:
                csv.writer(f).writerows([["latitude", "longitude", "z"], ["degrees_north", "degrees_east", ""]] + rows)
            return Etopo().process()

    def test_reads_a_regular_grid(self):
        out = self.run_process([[33.0, 126.0, -12.4], [33.0, 126.5, 0.6], [33.5, 126.0, 1950.0], [33.5, 126.5, 3.0]])
        self.assertEqual((out["lat"], out["lon"], out["alt"]), ([33.0, 33.5], [126.0, 126.5], [-12, 1, 1950, 3]))

    def test_refuses_a_ragged_grid(self):
        with self.assertRaisesRegex(ValueError, "regular"):
            self.run_process([[33.0, 126.0, 1], [33.0, 126.5, 1], [33.5, 126.0, 1], [33.5, 126.7, 1]])
        with self.assertRaisesRegex(ValueError, "values for a"):
            self.run_process([[33.0, 126.0, 1], [33.0, 126.5, 1], [33.5, 126.0, 1]])


def built_world():
    path = WEB_DATA / "world.json"
    if not path.exists():
        return None
    w = json.loads(path.read_text())
    return w if "projection" in w and any(s.get("abbr") == "서울" for s in w.get("states", [])) else None


@unittest.skipUnless(built_world(), "no Korean web/data/world.json: run `uv run python -m pipeline all` first")
class BuiltWorldTest(unittest.TestCase):
    """Day-one sanity on the real build: known places land on the right kind of hex."""

    @classmethod
    def setUpClass(cls):
        cls.w = built_world()
        cls.grid = HexGrid(**cls.w["grid"])
        cls.proj = MapProjection(**cls.w["projection"])

    def cell(self, lon, lat):
        i = self.grid.cell_at(*self.proj(lon, lat))
        self.assertGreaterEqual(i, 0, f"({lon}, {lat}) is off the map")
        return i

    def owner_abbr(self, lon, lat):
        o = self.w["owner"][self.cell(lon, lat)]
        return self.w["states"][o]["abbr"] if o >= 0 else o

    def test_grid_is_3_km_hexes_in_25_unit_space(self):
        self.assertEqual(self.w["grid"]["radius"], 25.0)
        self.assertAlmostEqual(km(self.w["grid"]["radius"]), 3.0)
        self.assertAlmostEqual(self.w["margin"], self.proj.margin, places=1)
        self.assertAlmostEqual(km(self.w["margin"]), world.MARGIN_KM, places=1)

    def test_seoul_city_hall_is_seoul(self):
        self.assertEqual(self.owner_abbr(126.978, 37.5665), "서울")
        county = self.w["counties"][self.w["county"][self.cell(126.978, 37.5665)]]
        self.assertEqual(county["state_fips"], "11")

    def test_other_cities_and_islands(self):
        for abbr, lon, lat in [("부산", 129.06, 35.16), ("대구", 128.60, 35.87), ("광주", 126.85, 35.16), ("대전", 127.38, 36.35),
                               ("세종", 127.29, 36.48), ("제주", 126.53, 33.50), ("강원", 128.90, 37.75), ("전북", 127.15, 35.82),
                               ("경북", 130.87, 37.50)]:  # the last is 울릉도
            self.assertEqual(self.owner_abbr(lon, lat), abbr, f"({lon}, {lat})")

    def test_gunwi_hexes_belong_to_daegu(self):
        i = self.cell(128.57, 36.24)
        self.assertEqual(self.owner_abbr(128.57, 36.24), "대구")
        self.assertEqual(self.w["counties"][self.w["county"][i]]["geoid"], "27720")

    def test_all_seventeen_sido_own_hexes(self):
        owned = {o for o in self.w["owner"] if o >= 0}
        self.assertEqual(len(self.w["states"]), 17)
        self.assertEqual(owned, set(range(17)))

    def test_east_sea_is_water(self):
        i = self.cell(130.0, 38.0)
        self.assertEqual(self.w["owner"][i], world.WATER)
        self.assertEqual(self.w["water"][i], world.OCEAN)
        self.assertLess(self.w["elev"][i], -1000)

    def test_yellow_sea_is_shallow_coast(self):
        i = self.cell(125.3, 36.0)
        self.assertEqual((self.w["owner"][i], self.w["water"][i]), (world.WATER, world.COAST))

    def test_hallasan_is_mountains_or_peaks(self):
        i = self.cell(126.5312, 33.3617)
        self.assertGreaterEqual(self.w["relief"][i], world.MOUNTAINS)
        self.assertGreater(self.w["elev_max"][i], 1700)

    def test_jirisan_and_the_taebaek_range_are_mountains(self):
        for name, lon, lat in [("지리산 천왕봉", 127.7306, 35.3369), ("설악산", 128.4655, 38.1191), ("오대산", 128.5430, 37.7940),
                               ("태백", 128.98, 37.16), ("소백산", 128.48, 36.96)]:
            self.assertGreaterEqual(self.w["relief"][self.cell(lon, lat)], world.MOUNTAINS, name)

    def test_the_plains_are_flat(self):
        for name, lon, lat in [("김제 (호남평야)", 126.88, 35.80), ("나주", 126.72, 35.02), ("논산", 127.10, 36.19),
                               ("평택 (경기)", 127.00, 37.00), ("김포", 126.60, 37.65)]:
            self.assertEqual(self.w["relief"][self.cell(lon, lat)], world.FLAT, name)

    def test_inhabited_coast_is_land(self):
        for abbr, county, lon, lat in [("인천", "연수구", 126.64, 37.39),    # 송도 센트럴파크, reclaimed after the water mask
                                       ("인천", "연수구", 126.655, 37.367),  # 송도3동: open water on every land-cover point
                                       ("인천", "중구", 126.44, 37.46),      # 인천국제공항
                                       ("부산", None, 129.07, 35.09),        # 영도구청: the hex is half harbour
                                       ("제주", "제주시", 126.55, 33.52)]:   # 제주항, 건입동
            i = self.cell(lon, lat)
            self.assertEqual(self.w["water"][i], world.LAND, f"({lon}, {lat})")
            self.assertEqual(self.owner_abbr(lon, lat), abbr, f"({lon}, {lat})")
            if county:
                self.assertEqual(self.w["counties"][self.w["county"][i]]["name"], county)
        self.assertEqual(self.w["tables"]["cover"][self.w["cover"][self.cell(126.655, 37.367)]]["key"], "urban")

    def test_water_inside_and_beside_the_outlines_is_water(self):
        for name, lon, lat, kinds in [("새만금호", 126.60, 35.80, (world.COAST,)), ("시화호", 126.70, 37.29, (world.COAST,)),
                                      ("영암호", 126.47, 34.70, (world.LAKE,)), ("금호호", 126.456, 34.615, (world.LAKE,)),
                                      ("아산호", 126.834, 36.963, (world.LAKE,)), ("아산만", 126.85, 36.93, (world.COAST,)),
                                      ("가로림만", 126.33, 36.92, (world.COAST,)), ("강화 남단 갯벌", 126.45, 37.58, (world.COAST,))]:
            i = self.cell(lon, lat)
            self.assertEqual(self.w["owner"][i], world.WATER, name)
            self.assertIn(self.w["water"][i], kinds, name)

    def test_incheon_has_the_hexes_its_area_warrants(self):
        land = [o for o in self.w["owner"] if o >= 0]
        incheon = next(k for k, s in enumerate(self.w["states"]) if s["abbr"] == "인천")
        # 인천 is 1.16% of the outlines' area; 0.89% of the land hexes before reclaimed and island hexes counted
        self.assertGreater(land.count(incheon) / len(land), 0.0100)

    def test_near_pyongyang_is_foreign(self):
        i = self.cell(125.80, 38.90)
        self.assertEqual(self.w["owner"][i], world.FOREIGN)
        self.assertEqual(self.w["county"][i], -1)
        self.assertTrue(all(self.w["pct"][k][i] == 0 for k in self.w["pct"]))

    def test_dokdo_and_marado_are_inside_the_map(self):
        for lon, lat in [(131.8669, 37.2396), (126.2690, 33.1170), (124.63, 37.96)]:
            x, y = self.proj(lon, lat)
            self.assertTrue(self.w["margin"] * 0.9 <= x <= self.w["width"] - self.w["margin"] * 0.9, (lon, lat))
            self.assertTrue(self.w["margin"] * 0.9 <= y <= self.w["height"] - self.w["margin"] * 0.9, (lon, lat))

    def test_covers(self):
        key = {t["id"]: t["key"] for t in self.w["tables"]["cover"]}
        self.assertEqual(key[self.w["cover"][self.cell(126.978, 37.5665)]], "urban")
        self.assertEqual(key[self.w["cover"][self.cell(126.88, 35.80)]], "cropland")
        self.assertTrue(key[self.w["cover"][self.cell(128.5430, 37.7940)]].startswith("forest"))

    def test_the_four_great_rivers_are_drawn(self):
        names = {r["name"] for r in self.w["rivers"]}
        self.assertTrue({"한강", "낙동강", "금강", "영산강", "섬진강", "임진강"} <= names)
        best = {}
        for r in self.w["rivers"]:
            best[r["name"]] = min(best.get(r["name"], 99), r["rank"])
        self.assertLessEqual(best["한강"], 3)
        self.assertEqual(best["낙동강"], 2)

    def test_rivers_stay_off_the_open_sea(self):
        # A cut river keeps one vertex past the shore, so the test is on stretches: no two consecutive sea vertices.
        sea = (world.OCEAN, world.COAST)
        for r in self.w["rivers"]:
            wet = [self.w["water"][self.grid.cell_at(x, y)] in sea for x, y in zip(r["pts"][::2], r["pts"][1::2])]
            self.assertFalse(any(a and b for a, b in zip(wet[1:-1], wet[2:-1])), r["name"])

    def test_world_interim_matches(self):
        path = INTERIM / "_world.json"
        if not path.exists():
            self.skipTest("no _world interim")
        wi = json.loads(path.read_text())["data"]
        self.assertEqual(wi["projection"], self.w["projection"])
        self.assertEqual(wi["states"], [s["fips"] for s in self.w["states"]])
        self.assertEqual(wi["counties"], [c["geoid"] for c in self.w["counties"]])


if __name__ == "__main__":
    unittest.main()
