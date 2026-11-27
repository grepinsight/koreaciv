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
        rules = " ".join(t["rule"] for t in world.RELIEF_TABLE)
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


class NamedIslandTest(unittest.TestCase):
    def test_only_dokdo_is_named(self):
        self.assertEqual([i["name"] for i in world.NAMED_ISLANDS], ["독도"])  # not a rule for every islet
        self.assertIn("독도", world.WATER_NOTE)
        self.assertIn("Exception, by name", world.WATER_NOTE)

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
        people = {"mois_population", "kosis_grdp", "kosis_jobs", "kosis_farm"}
        sites = {"osm_roads", "osm_rail", "kosis_ports", "kosis_airports", "unlocode", "wikidata_points", "wri_power",
                 "nssc_nuclear", "kpx_capacity", "knps_visitors", "academyinfo"}
        active = {s.id for s in sources_pkg.SOURCES}
        self.assertLessEqual(base_map | people | sites, active)
        self.assertFalse(active & sources_pkg.PARKED)
        self.assertLessEqual({"world", "cities", "states", "infrastructure", "resources", "wonders", "catalog"},
                             set(build_pkg.BUILDERS))
        self.assertFalse(set(build_pkg.BUILDERS) & build_pkg.PARKED)
        self.assertEqual(list(build_pkg.BUILDERS)[-1], "catalog")
        self.assertEqual(set(world.REQUIRES), base_map)
        self.assertEqual(set(build_pkg.BUILDERS["cities"].REQUIRES), {"_world", "kr_boundaries"} | people)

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

    def test_every_parked_name_is_a_module_that_still_exists(self):
        # A stale name would hide nothing today and silently park a new module of that name later.
        for pkg in (sources_pkg, build_pkg):
            folder = Path(pkg.__file__).parent
            missing = [name for name in pkg.PARKED if not (folder / f"{name}.py").exists()]
            self.assertEqual(missing, [], pkg.__name__)

    def test_parked_builders_are_not_checked(self):
        from pipeline import check

        self.assertFalse({name for name, _ in check.builder_checks()} & build_pkg.PARKED)
        self.assertLessEqual({"world.json", "sources.json", "cities.json", "nation.json", "states.json",
                              "infrastructure.json", "resources.json", "wonders.json"}, check.ported_outputs())
        self.assertFalse({"military.json", "trade.json", "disasters.json"} & check.ported_outputs())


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
