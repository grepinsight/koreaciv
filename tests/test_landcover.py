"""The MODIS IGBP land-cover source: colour → class, and the IGBP → NLCD crosswalk the world builder groups by."""

import unittest
from collections import Counter

from pipeline.build import world
from pipeline.sources import modis_landcover as lc


def rgba(igbp: int, alpha: int = 255) -> bytes:
    return bytes.fromhex(lc.IGBP[igbp][1]) + bytes([alpha])


class CrosswalkTest(unittest.TestCase):
    def test_every_igbp_class_lands_on_a_code_the_world_builder_knows(self):
        known = {code for codes in world.GROUPS.values() for code in codes} | set(world.PCT["developed"]) | {0, 11}
        self.assertEqual(set(lc.CROSSWALK), set(lc.IGBP))
        for igbp, nlcd in lc.CROSSWALK.items():
            self.assertIn(nlcd, known, f"IGBP {igbp}")
            self.assertIn(nlcd, lc.LEGEND, f"IGBP {igbp}")
        self.assertEqual(len(set(lc.LEGEND.values())), len(lc.LEGEND), "one character per code")

    def test_the_classes_korea_is_made_of(self):
        self.assertEqual(lc.CROSSWALK[4], 41)   # deciduous broadleaf → deciduous forest
        self.assertEqual(lc.CROSSWALK[1], 42)   # evergreen needleleaf → evergreen forest
        self.assertEqual(lc.CROSSWALK[5], 43)   # mixed forests
        self.assertEqual(lc.CROSSWALK[8], 43)   # woody savannas count as mixed forest
        self.assertEqual(lc.CROSSWALK[12], 82)  # croplands (rice paddy included)
        self.assertEqual(lc.CROSSWALK[14], 82)  # cropland mosaics
        self.assertEqual(lc.CROSSWALK[13], 23)  # urban → developed
        self.assertEqual(lc.CROSSWALK[17], 11)  # water
        self.assertEqual(lc.CROSSWALK[255], 0)  # unclassified → no data

    def test_pixels_decode_to_legend_characters(self):
        row = rgba(4) + rgba(13) + rgba(17) + rgba(12) + rgba(4, alpha=0)
        self.assertEqual(lc.classify_rows([row]), ["dmwc."])

    def test_an_unknown_colour_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "outside the IGBP colour map"):
            lc.classify_rows([bytes([1, 2, 3, 255])])

    def test_window_and_pixel_grid(self):
        self.assertEqual((lc.WIDTH, lc.HEIGHT), (2280, 1740))
        self.assertIn(f"WIDTH={lc.WIDTH}&HEIGHT={lc.HEIGHT}", lc.URL)


class DominantCoverTest(unittest.TestCase):
    """world.dominant_cover on counts keyed by the crosswalked codes."""

    def cover(self, **igbp_counts):
        counts = Counter()
        for name, n in igbp_counts.items():
            counts[lc.CROSSWALK[int(name[1:])]] += n
        land = sum(n for code, n in counts.items() if code not in (0, 11))
        return world.dominant_cover(counts, land)

    def key(self, cover_id):
        return next(key for cid, key, *_ in world.COVER if cid == cover_id)

    def test_forest_types(self):
        self.assertEqual(self.key(self.cover(c4=60, c5=20, c12=20)), "forest_deciduous")
        self.assertEqual(self.key(self.cover(c5=30, c8=30, c4=40)), "forest_mixed")
        self.assertEqual(self.key(self.cover(c1=50, c12=40)), "forest_evergreen")

    def test_paddy_plain_is_cropland(self):
        self.assertEqual(self.key(self.cover(c12=70, c14=10, c4=20)), "cropland")

    def test_urban_wins_at_thirty_percent(self):
        self.assertEqual(self.key(self.cover(c13=30, c4=70)), "urban")
        self.assertEqual(self.key(self.cover(c13=29, c4=71)), "forest_deciduous")

    def test_water_is_not_land(self):
        self.assertEqual(self.key(self.cover(c17=90, c12=10)), "cropland")
        self.assertEqual(self.cover(c17=100), 0)


if __name__ == "__main__":
    unittest.main()
