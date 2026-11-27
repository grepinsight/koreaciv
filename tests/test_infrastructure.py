"""infrastructure builder: hex rasterisation of lines, road and rail classes, port and airport rules, check()."""

import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import infrastructure as infra
from pipeline.build.sites import tier_of
from pipeline.core.geo import units
from pipeline.core.hexgrid import HexGrid

GRID = HexGrid(25.0, 12, 10)  # 3 km hexes: 25 map units in radius


def identity(lon, lat):
    """lon/lat are already map units in these tests."""
    return lon, lat


def centre(cell):
    return GRID.center(*GRID.col_row(cell))


def row_line(row, col0=0, col1=11):
    return [centre(GRID.index(col0, row)), centre(GRID.index(col1, row))]


def way(cls, name, line):
    return {"class": cls, "name": name, "line": line}


class HexLineTest(unittest.TestCase):
    def test_walk_steps_are_neighbours_and_ends_are_kept(self):
        for a, b in [(0, GRID.size - 1), (13, 58), (5, 5), (40, 41), (GRID.index(11, 0), GRID.index(0, 9))]:
            path = infra.hex_walk(GRID, a, b)
            self.assertEqual(path[0], a)
            self.assertEqual(path[-1], b)
            self.assertEqual(len(path), infra.hex_distance(GRID, a, b) + 1)
            for u, v in zip(path, path[1:]):
                self.assertIn(v, GRID.neighbours(u))

    def test_straighten_drops_corner_clips(self):
        a, b, c = GRID.index(2, 2), GRID.index(2, 3), GRID.index(3, 2)
        self.assertIn(c, GRID.neighbours(a))
        self.assertEqual(infra.straighten(GRID, [a, b, c]), [a, c])

    def test_the_sampling_step_is_half_a_kilometre(self):
        # A hex is 3 km in radius and about 5.2 km across: half-kilometre samples cannot step over one.
        self.assertEqual(infra.SAMPLE_KM, 0.5)
        self.assertLess(units(infra.SAMPLE_KM), GRID.radius / 4)
        line = row_line(4)
        run = infra.sample_cells(GRID, line)
        self.assertEqual(run, [GRID.index(c, 4) for c in range(12)])
        for a, b in zip(run, run[1:]):
            self.assertIn(b, GRID.neighbours(a))

    def test_a_coarse_step_skips_cells_and_the_default_does_not(self):
        # A diagonal across the grid: sampled every 20 km it jumps over hexes; at the default step it never does.
        line = [centre(0), centre(GRID.size - 1)]
        coarse = infra.sample_cells(GRID, line, step=units(20.0))
        fine = infra.sample_cells(GRID, line)
        self.assertTrue(any(b not in GRID.neighbours(a) for a, b in zip(coarse, coarse[1:])))
        self.assertTrue(all(b in GRID.neighbours(a) for a, b in zip(fine, fine[1:])))

    def test_line_along_a_row_boundary_does_not_zigzag(self):
        y = (centre(GRID.index(0, 2))[1] + centre(GRID.index(0, 3))[1]) / 2
        links = infra.links_of(GRID, infra.sample_cells(GRID, [(10.0, y), (450.0, y)]))
        cells = {c for l in links for c in l}
        self.assertGreater(len(links), 5)
        self.assertLessEqual(len(links), len(cells) - 1)
        self.assertTrue({GRID.col_row(c)[1] for c in cells} <= {2, 3})

    def test_ways_are_chained_before_sampling(self):
        # Three short ways of one route, the middle one drawn backwards, meet end to end.
        a, b, c, d = (centre(GRID.index(col, 5)) for col in (1, 4, 7, 10))
        chains = infra.chain([[a, b], [c, b], [c, d]])
        self.assertEqual(len(chains), 1)
        self.assertIn(chains[0], ([a, b, c, d], [d, c, b, a]))


class NetworkTest(unittest.TestCase):
    def links(self, ways, classes, owner=None):
        return infra.build_links(GRID, identity, owner or [0] * GRID.size, ways, classes)

    def test_best_class_wins_and_names_follow_it(self):
        ids = [c["id"] for c in infra.ROAD_CLASSES]
        self.assertEqual(ids, ["expressway", "national"])
        best = self.links([
            way("national", "1번 국도", row_line(5)),
            way("expressway", "경부고속도로", row_line(5, 3, 8)),
            way("national", "3번 국도", row_line(7)),
        ], ids)
        names: list[str] = []
        rows = infra.link_rows(best, names)
        self.assertEqual(len({(a, b) for a, b, *_ in rows}), len(rows))
        by_row = {}
        for a, b, cls, name in rows:
            self.assertLess(a, b)
            self.assertIn(b, GRID.neighbours(a))
            by_row.setdefault(GRID.col_row(a)[1], set()).add((cls, names[name]))
        self.assertEqual(by_row[7], {(1, "3번 국도")})
        self.assertEqual(by_row[5], {(0, "경부고속도로"), (1, "1번 국도")})
        shared = [r for r in rows if GRID.col_row(r[0]) == (4, 5) and GRID.col_row(r[1]) == (5, 5)]
        self.assertEqual([(r[2], names[r[3]]) for r in shared], [(0, "경부고속도로")])

    def test_high_speed_rail_is_its_own_class(self):
        ids = [c["id"] for c in infra.RAIL_CLASSES]
        self.assertEqual([c["name"]["en"] for c in infra.RAIL_CLASSES], ["High-speed rail", "Railway"])
        best = self.links([way("main", "경부선", row_line(2)), way("high_speed", "경부고속선", row_line(6))], ids)
        rows = infra.link_rows(best, names := [])
        self.assertEqual({(GRID.col_row(a)[1], cls, names[n]) for a, _, cls, n in rows},
                         {(2, 1, "경부선"), (6, 0, "경부고속선")})

    def test_links_cross_water_but_not_foreign_land(self):
        owner = [0] * GRID.size
        sea, foreign = GRID.index(4, 5), GRID.index(9, 5)
        owner[sea] = owner[GRID.index(5, 5)] = -1
        owner[foreign] = infra.FOREIGN
        cells = {c for pair in self.links([way("expressway", None, row_line(5))], ["expressway"], owner) for c in pair}
        self.assertIn(sea, cells)
        self.assertNotIn(foreign, cells)

    def test_twin_carriageways_leave_one_line(self):
        # Two carriageways a few metres apart, one each side of a row boundary: a ladder without pruning.
        y = (centre(GRID.index(0, 2))[1] + centre(GRID.index(0, 3))[1]) / 2
        ways = [way("expressway", "A", [(10.0, y - 0.3), (450.0, y - 0.3)]),
                way("expressway", "A", [(450.0, y + 0.3), (10.0, y + 0.3)])]
        best = self.links(ways, ["expressway"])
        degree = {}
        for a, b in best:
            degree[a] = degree.get(a, 0) + 1
            degree[b] = degree.get(b, 0) + 1
        self.assertTrue(all(d <= 2 for d in degree.values()), degree)
        self.assertEqual(sum(1 for d in degree.values() if d == 1), 2)

    def test_connected_follows_links_only(self):
        links = [(1, 2), (2, 3), (7, 8)]
        self.assertTrue(infra.connected(links, {1}, {3}))
        self.assertFalse(infra.connected(links, {1}, {8}))
        self.assertFalse(infra.connected(links, {99}, {3}))


class TierTest(unittest.TestCase):
    def test_port_tiers(self):
        tiers = infra.PORT_TIERS
        self.assertEqual(tier_of(467_700_000, tiers, "min_tons"), 0)   # 부산
        self.assertEqual(tier_of(100_000_000, tiers, "min_tons"), 0)   # the floor counts
        self.assertEqual(tier_of(99_999_999, tiers, "min_tons"), 1)
        self.assertEqual(tier_of(10_000_000, tiers, "min_tons"), 1)
        self.assertEqual(tier_of(3_159, tiers, "min_tons"), 2)
        self.assertEqual(tier_of(None, tiers, "min_tons"), 2)

    def test_airport_tiers(self):
        tiers = infra.AIRPORT_TIERS
        self.assertEqual([tier_of(n, tiers, "min_passengers") for n in (74_000_000, 10_000_000, 4_670_000, 999_999, 0)],
                         [0, 0, 1, 2, 2])

    def test_rule_text_states_the_tier_floors(self):
        self.assertIn("100 million", infra.RULES["ports"]["en"])
        self.assertIn("1억 R/T", infra.RULES["ports"]["ko"])
        self.assertIn("10 million", infra.RULES["airports"]["en"])
        self.assertIn("1,000만 명", infra.RULES["airports"]["ko"])
        for banned in ("Interstate", "FAA", "USACE", "hub class"):
            self.assertNotIn(banned, " ".join(r["en"] for r in infra.RULES.values()))


class PortNameTest(unittest.TestCase):
    def test_port_names_and_join_keys(self):
        self.assertEqual(infra.port_name("부산"), "부산항")
        self.assertEqual(infra.port_name("포항"), "포항항")   # ends in the syllable 항 but is not yet a port name
        self.assertEqual(infra.port_name("경인항"), "경인항")
        self.assertEqual(infra.locode_name("Janghang/Seocheon-gun"), "Janghang")
        self.assertEqual(infra.locode_name("Taean-gun"), "Taean")
        self.assertEqual(infra.locode_name("Busan New Port"), "Busan New Port")
        self.assertEqual(infra.airport_labels("김포"), ["김포국제공항", "김포공항"])


def write_world(web, owner=None):
    owner = owner if owner is not None else [0] * GRID.size
    (web / "world.json").write_text(json.dumps({
        "grid": GRID.to_dict(), "owner": owner, "counties": [{"geoid": "11110", "name": "종로구"}]}))
    (web / "cities.json").write_text(json.dumps([{"id": "11000"}]))


def good_doc():
    a = GRID.index(3, 3)
    b = GRID.neighbours(a)[0]
    x, y = centre(a)
    at = {"x": x, "y": y, "cell": a, "county": "11110", "cbsa": "11000", "state": "서울", "place": "서울 종로구"}
    return {
        "version": 1, "vintage": {"roads": "v"}, "sources": ["osm_roads"], "rules": infra.RULES,
        "road_classes": infra.ROAD_CLASSES, "rail_classes": infra.RAIL_CLASSES,
        "port_tiers": infra.PORT_TIERS, "airport_tiers": infra.AIRPORT_TIERS,
        "names": ["경부고속도로"],
        "roads": [[min(a, b), max(a, b), 0, 0]], "rail": [[min(a, b), max(a, b), 1, None]],
        "ports": [{"id": "부산", "name": "부산항", "rank": 1, "tier": 0, "tons": 5, "foreign": 4, "coastal": 1,
                   "imports": None, "exports": None, **at}],
        "airports": [{"id": "GMP", "name": "김포국제공항", "rank": 1, "tier": 0, "passengers": 10, "cargo_tons": 1,
                      "flights": 2, **at, "x": x + 3}],
        "unplaced": {"ports": [{"name": "하동항", "tons": 7, "rank": 2}], "airports": []},
    }


class CheckTest(unittest.TestCase):
    def run_check(self, doc, owner=None):
        with tempfile.TemporaryDirectory() as tmp:
            web = Path(tmp)
            write_world(web, owner)
            if doc is not None:
                (web / "infrastructure.json").write_text(json.dumps(doc))
            return infra.check(web)

    def levels(self, lines):
        return {lv for lv, _ in lines}

    def test_missing_file_is_a_note(self):
        self.assertEqual(self.levels(self.run_check(None)), {"NOTE"})

    def test_good_file_passes_and_names_what_was_not_placed(self):
        lines = self.run_check(good_doc())
        self.assertNotIn("FAIL", self.levels(lines), lines)
        self.assertIn("PASS", self.levels(lines))
        self.assertTrue(any(lv == "NOTE" and "하동항" in m for lv, m in lines))

    def test_violations_fail(self):
        owner = [0] * GRID.size
        owner[0] = -1
        owner[1] = infra.FOREIGN
        changes = {
            "links must join neighbours": lambda d: d["roads"][0].__setitem__(1, d["roads"][0][0] + 5),
            "a pair appears once": lambda d: d["rail"].append(list(d["rail"][0])),
            "no link onto foreign land": lambda d: d["roads"].append([1, 2, 0, None]),
            "class index in range": lambda d: d["rail"][0].__setitem__(2, 2),
            "name index in range": lambda d: d["roads"][0].__setitem__(3, 5),
            "a site stands on land": lambda d: d["ports"][0].update(cell=0),
            "a site has a 시군구": lambda d: d["ports"][0].update(county=None),
            "a site has a known city": lambda d: d["airports"][0].update(cbsa="99999"),
            "a site has a tier": lambda d: d["airports"][0].update(tier=7),
            "sites are in rank order": lambda d: d["ports"].append({**d["ports"][0], "id": "x", "tons": 50}),
            "every key is present": lambda d: d.pop("airport_tiers"),
        }
        for what, change in changes.items():
            doc = good_doc()
            change(doc)
            with self.subTest(what):
                self.assertIn("FAIL", self.levels(self.run_check(doc, owner)))


if __name__ == "__main__":
    unittest.main()
