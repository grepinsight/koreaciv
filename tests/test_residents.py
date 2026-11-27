"""build/residents.py on a strip of three hexes and a one-row population grid."""

import unittest

from pipeline.build import residents

# Three hexes side by side, each 0.1° of longitude wide, then sea. The grid has one pixel over each hex.
BAND = (0.9, 1.0)


def cell_of(lon: float, lat: float) -> int:
    return int(lon * 10 + 1e-9) if 0 <= lon < 0.3 else -1


def grid(*people: float) -> dict:
    return {"west": 0.0, "north": 1.0, "dx": 0.1, "dy": 0.1, "width": len(people), "height": 1, "values": list(people)}


def box(west: float, east: float, south: float = BAND[0], north: float = BAND[1], name: str = "동") -> dict:
    return {"name": name, "rings": [[(west, south), (east, south), (east, north), (west, north)]]}


def nowhere(dong, lon, lat):
    raise AssertionError(f"{dong['name']} should have a piece on land")


class FillTest(unittest.TestCase):
    def test_a_square_holds_the_lattice_points_inside_it(self):
        runs = sorted(residents.fill_runs([[(0.5, 0.5), (3.5, 0.5), (3.5, 2.5), (0.5, 2.5)]]))
        self.assertEqual(runs, [(1, 1, 4), (2, 1, 4)])

    def test_a_point_on_a_shared_edge_belongs_to_one_shape_only(self):
        left = sorted(residents.fill_runs([[(0, 0), (2, 0), (2, 2), (0, 2)]]))
        right = sorted(residents.fill_runs([[(2, 0), (4, 0), (4, 2), (2, 2)]]))
        points = [(row, col) for shape in (left, right) for row, first, end in shape for col in range(first, end)]
        self.assertEqual(len(points), len(set(points)))
        self.assertEqual(sorted(points), [(row, col) for row in (0, 1) for col in range(4)])

    def test_a_hole_is_left_out(self):
        outer, hole = [(0, 0), (5, 0), (5, 5), (0, 5)], [(1.5, 1.5), (3.5, 1.5), (3.5, 3.5), (1.5, 3.5)]
        cells = {(row, col) for row, first, end in residents.fill_runs([outer, hole]) for col in range(first, end)}
        self.assertEqual(len(cells), 25 - 4)
        self.assertNotIn((2, 2), cells)


class ApportionTest(unittest.TestCase):
    def test_whole_people_that_add_up(self):
        self.assertEqual(residents.apportion(100, {0: 1.0, 1: 1.0, 2: 1.0}), {0: 34, 1: 33, 2: 33})
        self.assertEqual(residents.apportion(7, {5: 0.5, 9: 0.5}), {5: 4, 9: 3})
        self.assertEqual(sum(residents.apportion(51_117_378, {k: k + 0.37 for k in range(97)}).values()), 51_117_378)

    def test_no_weight_is_an_error(self):
        with self.assertRaises(ValueError):
            residents.apportion(10, {})


class AllocateTest(unittest.TestCase):
    def test_a_dong_over_three_hexes_follows_the_grid(self):
        shares, basis = residents.allocate([box(0.0, 0.3)], grid(10, 30, 0), cell_of, nowhere)
        self.assertEqual(basis, ["grid"])
        self.assertEqual({cell: round(s, 9) for cell, s in shares[0].items()}, {0: 0.25, 1: 0.75})
        out = residents.hex_totals(shares, [{"county": 0, "residents": 1000, "elders": 400, "young_women": 40}], 4)
        self.assertEqual(out["residents"], [250, 750, 0, 0])
        self.assertEqual(out["elders"], [100.0, 300.0, 0.0, 0.0])
        self.assertEqual(out["young_women"], [10.0, 30.0, 0.0, 0.0])

    def test_an_empty_grid_falls_back_to_area(self):
        shares, basis = residents.allocate([box(0.0, 0.3)], grid(0, 0, 0), cell_of, nowhere)
        self.assertEqual(basis, ["area"])
        self.assertEqual({cell: round(s, 9) for cell, s in shares[0].items()}, {0: round(1 / 3, 9), 1: round(1 / 3, 9), 2: round(1 / 3, 9)})
        out = residents.hex_totals(shares, [{"county": 0, "residents": 100, "elders": 0, "young_women": 0}], 4)
        self.assertEqual(out["residents"], [34, 33, 33, 0])

    def test_a_hex_shared_by_two_dong_adds_both_and_every_total_is_kept(self):
        dongs = [box(0.0, 0.15, name="갑동"), box(0.15, 0.3, name="을동")]
        shares, _ = residents.allocate(dongs, grid(10, 30, 20), cell_of, nowhere)
        self.assertEqual({c: round(s, 9) for c, s in shares[0].items()}, {0: 0.4, 1: 0.6})
        self.assertEqual({c: round(s, 9) for c, s in shares[1].items()}, {1: round(3 / 7, 9), 2: round(4 / 7, 9)})
        rows = [{"county": 0, "residents": 1000, "elders": 500, "young_women": 50},
                {"county": 1, "residents": 700, "elders": 70, "young_women": 140}]
        out = residents.hex_totals(shares, rows, 4)
        self.assertEqual(out["residents"], [400, 900, 400, 0])
        self.assertEqual(sum(out["residents"]), 1700)
        self.assertEqual(out["county_parts"], [[(0, 400)], [(0, 600), (1, 300)], [(1, 400)], []])
        self.assertEqual(out["dong_parts"][1], [[0, 600], [1, 300]])
        self.assertAlmostEqual(out["elders"][1], 0.6 * 500 + 3 / 7 * 70, places=3)
        self.assertAlmostEqual(sum(out["elders"]), 570, places=2)
        self.assertAlmostEqual(sum(out["young_women"]), 190, places=2)

    def test_a_dong_on_water_and_one_under_the_lattice_step_go_whole_to_the_hex_they_are_given(self):
        asked = []

        def anchor(dong, lon, lat):
            asked.append((dong["name"], round(lon, 3), round(lat, 3)))
            return 2

        offshore, speck = box(0.3, 0.4, name="섬동"), box(0.051, 0.053, 0.951, 0.953, name="점동")
        shares, basis = residents.allocate([offshore, speck], grid(10, 30, 20), cell_of, anchor)
        self.assertEqual(basis, ["centre", "centre"])
        self.assertEqual(shares, [{2: 1.0}, {2: 1.0}])
        self.assertEqual(asked, [("섬동", 0.35, 0.95), ("점동", 0.052, 0.952)])

    def test_a_finer_lattice_changes_a_piece_cut_inside_a_pixel(self):
        # 갑동 ends 30% into the second pixel: 4 points per pixel side see a quarter of it, 20 see 30%.
        coarse, _ = residents.allocate([box(0.0, 0.13)], grid(10, 30, 0), cell_of, nowhere, subdivide=4)
        fine, _ = residents.allocate([box(0.0, 0.13)], grid(10, 30, 0), cell_of, nowhere, subdivide=20)
        self.assertAlmostEqual(coarse[0][1], 7.5 / 17.5)
        self.assertAlmostEqual(fine[0][1], 9 / 19)


if __name__ == "__main__":
    unittest.main()
