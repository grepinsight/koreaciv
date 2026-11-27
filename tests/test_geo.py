"""core.geo: the Korea-centred projection with its map-unit scale, and the polygon helpers."""

import math
import unittest

from pipeline.core import geo
from pipeline.core.geo import Albers, MapProjection, Shape, clip_ring, haversine_km, km, units

PLACES = {"서울": (126.978, 37.5665), "부산": (129.0756, 35.1796), "한라산": (126.5312, 33.3617),
          "독도": (131.8669, 37.2396), "백령도": (124.63, 37.96)}


class ProjectionTest(unittest.TestCase):
    def test_a_hex_is_3_km_and_25_units(self):
        self.assertEqual(geo.HEX_RADIUS_KM, 3.0)
        self.assertEqual(geo.HEX_RADIUS_UNITS, 25.0)
        self.assertAlmostEqual(units(3.0), 25.0)
        self.assertAlmostEqual(km(25.0), 3.0)
        self.assertAlmostEqual(km(1.0), 0.12)

    def test_round_trip_with_scale(self):
        proj = MapProjection(-262.4, 293.7, units(50.0))
        self.assertEqual(proj.scale, geo.MAP_UNITS_PER_KM)
        for name, (lon, lat) in PLACES.items():
            lon2, lat2 = proj.inverse(*proj(lon, lat))
            self.assertAlmostEqual(lon2, lon, places=9, msg=name)
            self.assertAlmostEqual(lat2, lat, places=9, msg=name)

    def test_round_trip_survives_to_dict(self):
        proj = MapProjection(-262.4, 293.7, 416.7)
        again = MapProjection(**proj.to_dict())
        self.assertEqual(again(127.0, 36.0), proj(127.0, 36.0))
        self.assertEqual(set(proj.to_dict()), {"min_x", "max_y", "margin", "scale"})

    def test_map_units_measure_real_distance(self):
        proj = MapProjection(-262.4, 293.7, units(50.0))
        seoul, busan = PLACES["서울"], PLACES["부산"]
        on_map = km(math.dist(proj(*seoul), proj(*busan)))
        self.assertAlmostEqual(on_map, haversine_km(seoul, busan), delta=1.0)  # about 325 km
        self.assertAlmostEqual(haversine_km(seoul, busan), 325, delta=3)

    def test_origin_is_top_left_and_y_points_down(self):
        albers = Albers()
        x, y = albers(124.61, 38.62)
        proj = MapProjection(x, y, 10.0)
        self.assertEqual(tuple(round(v, 6) for v in proj(124.61, 38.62)), (10.0, 10.0))
        self.assertGreater(proj(124.61, 37.0)[1], 10.0)
        self.assertGreater(proj(126.0, 38.62)[0], 10.0)

    def test_data_window_holds_south_korea(self):
        west, south, east, north = geo.DATA_WINDOW
        for name, (lon, lat) in PLACES.items():
            self.assertTrue(west < lon < east and south < lat < north, name)


class ClipRingTest(unittest.TestCase):
    BOX = (0.0, 0.0, 10.0, 10.0)

    def test_inside_ring_is_unchanged(self):
        ring = [(1.0, 1.0), (5.0, 1.0), (5.0, 5.0)]
        self.assertEqual(clip_ring(ring, self.BOX), ring)

    def test_outside_ring_vanishes(self):
        self.assertEqual(clip_ring([(20.0, 20.0), (30.0, 20.0), (30.0, 30.0)], self.BOX), [])

    def test_straddling_ring_keeps_the_inside_part(self):
        clipped = clip_ring([(5.0, 5.0), (15.0, 5.0), (15.0, 8.0), (5.0, 8.0)], self.BOX)
        shape = Shape([clipped])
        self.assertEqual(shape.bbox, (5.0, 5.0, 10.0, 8.0))
        self.assertTrue(shape.contains(9.0, 6.0))
        self.assertFalse(shape.contains(4.0, 6.0))

    def test_a_ring_around_the_box_becomes_the_box(self):
        clipped = clip_ring([(-50.0, -50.0), (50.0, -50.0), (50.0, 50.0), (-50.0, 50.0)], self.BOX)
        self.assertEqual(Shape([clipped]).bbox, self.BOX)
        self.assertTrue(Shape([clipped]).contains(5.0, 5.0))


if __name__ == "__main__":
    unittest.main()
