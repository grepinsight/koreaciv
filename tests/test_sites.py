"""Site helpers: the name-to-coordinate join (with misses) and where a point lands on the map."""

import unittest
from types import SimpleNamespace

from pipeline.build import sites
from pipeline.build.city_model import City
from pipeline.core.hexgrid import HexGrid

GRID = HexGrid(25.0, 8, 6)


def centre(cell):
    return GRID.center(*GRID.col_row(cell))


def row(ko, lon=127.0, lat=37.0, **extra):
    return {"qid": f"Q{abs(hash(ko)) % 1000}", "ko": ko, "lon": lon, "lat": lat, **extra}


class JoinTest(unittest.TestCase):
    def test_join_matches_by_label_and_reports_every_miss(self):
        rows = [row("김포국제공항"), row("광주공항"), row("고현항 (거제시)"), row("울릉공항", lon=None, lat=None)]
        joined = sites.join_names("airports", ["김포", "광주", "무안", "울릉"], rows, lambda n: [n + "국제공항", n + "공항"])
        self.assertEqual({k: v["ko"] for k, v in joined.matched.items()}, {"김포": "김포국제공항", "광주": "광주공항"})
        self.assertEqual(joined.unmatched, ["무안", "울릉"])   # no row, and a row without a point
        self.assertEqual(joined.rate, 0.5)
        self.assertEqual(joined.report(), "airports: 2 of 4 names matched to a coordinate; not matched: 무안, 울릉")

    def test_labels_ignore_brackets_and_spaces(self):
        rows = [row("고현항 (거제시)"), row("평택 당진항")]
        joined = sites.join_names("ports", ["고현", "평택당진"], rows, lambda n: [n + "항"])
        self.assertEqual(joined.unmatched, [])
        self.assertEqual(sites.norm_label("고현항 (거제시)"), "고현항")

    def test_first_row_wins_and_a_custom_key_joins_other_columns(self):
        rows = [{"name": "Busan", "lon": 129.05, "lat": 35.13, "code": "KRPUS"},
                {"name": "Busan", "lon": 0.0, "lat": 0.0, "code": "KRXXX"}]
        joined = sites.join_names("ports", ["부산", "하동"], rows, lambda n: {"부산": ["Busan"]}.get(n, []),
                                  key=lambda r: r["name"])
        self.assertEqual(joined.matched["부산"]["code"], "KRPUS")
        self.assertEqual(joined.unmatched, ["하동"])


def locator(owner, dong_county=None):
    """A SiteLocator over GRID where lon/lat are map units, cell k's hex belongs to county `owner[k]`."""
    loc = sites.SiteLocator.__new__(sites.SiteLocator)
    counties = [{"geoid": "11110", "name": "종로구", "state_fips": "11"}, {"geoid": "44180", "name": "보령시", "state_fips": "44"},
                {"geoid": "36110", "name": "세종특별자치시", "state_fips": "36"}]
    seoul = City("11000", "서울", "서울특별시", "11", True, True, ("11110", "11140"), True)
    boryeong = City("44180", "보령", "충청남도 보령시", "44", True, False, ("44180",), False)
    sejong = City("36000", "세종", "세종특별자치시", "36", True, False, ("36110",), True)
    loc.grid, loc.proj, loc.owner = GRID, (lambda lon, lat: (lon, lat)), owner
    loc._cell_county = [o if o >= 0 else -1 for o in owner]
    loc._geoids = [c["geoid"] for c in counties]
    loc.admin = SimpleNamespace(counties=counties, county_at=dong_county or (lambda x, y: -1))
    loc._abbr = {"11": "서울", "44": "충남", "36": "세종"}
    loc._county = {c["geoid"]: c for c in counties}
    loc._city = {"11110": seoul, "44180": boryeong, "36110": sejong}
    loc.rings = 2
    return loc


class LocatorTest(unittest.TestCase):
    def test_a_point_is_tagged_with_its_unit_city_and_sido(self):
        owner = [1] * GRID.size
        at = locator(owner, lambda x, y: 1).place(*centre(GRID.index(3, 3)))
        self.assertEqual((at["cell"], at["county"], at["cbsa"], at["state"], at["place"]),
                         (GRID.index(3, 3), "44180", "44180", "충남", "충남 보령시"))

    def test_the_admin_polygon_beats_the_hex_owner(self):
        # The hex mostly belongs to 보령, but the point itself is inside a 종로구 행정동.
        at = locator([1] * GRID.size, lambda x, y: 0).place(*centre(10))
        self.assertEqual((at["county"], at["cbsa"], at["place"]), ("11110", "11000", "서울 종로구"))

    def test_a_point_on_water_snaps_to_the_nearest_land_hex_and_takes_its_unit(self):
        owner = [-1] * GRID.size
        land = GRID.index(5, 3)
        owner[land] = 1
        sea = GRID.index(3, 3)   # two hexes west of the land hex
        loc = locator(owner)
        x, y = centre(sea)
        at = loc.place(x, y)
        self.assertEqual((at["cell"], at["county"]), (land, "44180"))
        self.assertEqual((at["x"], at["y"]), (round(x, 1), round(y, 1)))           # the true position is kept
        settled = loc.place(x, y, settle=True)
        self.assertEqual(GRID.cell_at(settled["x"], settled["y"]), land)           # or moved onto the hex on request
        self.assertIsNone(loc.place(*centre(GRID.index(1, 3))))                    # four hexes away: too far
        self.assertIsNone(loc.place(None, None))

    def test_snap_distance_is_stated_in_kilometres(self):
        self.assertEqual(sites.SNAP_KM, 10.0)

    def test_a_one_unit_sido_is_named_once(self):
        at = locator([2] * GRID.size, lambda x, y: 2).place(*centre(10))
        self.assertEqual((at["place"], at["cbsa"]), ("세종", "36000"))


if __name__ == "__main__":
    unittest.main()
