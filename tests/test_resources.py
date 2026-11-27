"""resources builder: fuel types, nuclear sites from the regulator's units, per-hex floors and the summary."""

import unittest

from pipeline.build import resources
from pipeline.core.hexgrid import HexGrid

GRID = HexGrid(25.0, 8, 6)


def centre(cell):
    return GRID.center(*GRID.col_row(cell))


class FakeLocator:
    """lon/lat are map units; every hex is 충남 보령시 land except those in `sea`."""

    def __init__(self, sea=()):
        self.sea = set(sea)

    def place(self, lon, lat, *, settle=False):
        cell = GRID.cell_at(lon, lat)
        if cell < 0 or cell in self.sea:
            return None
        return {"x": round(lon, 1), "y": round(lat, 1), "cell": cell, "county": "44180", "cbsa": "44180", "state": "충남",
                "place": "충남 보령시"}


def plant(name, mw, cell, fuel="Coal", dx=0.0, **extra):
    x, y = centre(cell)
    return {"name": name, "fuel": fuel, "mw": mw, "lon": x + dx, "lat": y, "owner": "KOMIPO", "commissioned": None, **extra}


def unit(plant_name, n, status="operating", mw=1000, online=2000):
    return {"plant": plant_name, "unit": str(n), "status": status, "reactor": "PWR", "mw": mw, "online": online}


class TypeTest(unittest.TestCase):
    def test_types_are_korean_power_plants_only(self):
        ids = [t["id"] for t in resources.TYPES]
        self.assertEqual(ids, ["nuclear", "coal_plant", "gas_plant", "oil_plant", "pumped_storage", "hydro", "tidal",
                               "wind", "solar", "biomass", "waste"])
        self.assertEqual(set(resources.MIN_MW), set(ids))
        text = " ".join(t["description"] for t in resources.TYPES)
        for gone in ("EIA", "MSHA", "shale", "Palisades", "Hoover"):
            self.assertNotIn(gone, text)

    def test_fuel_to_type(self):
        self.assertEqual(resources.plant_type(plant("Sihwa Lake Tidal Power Plant", 254, 0, "Wave and Tidal")), "tidal")
        self.assertEqual(resources.plant_type(plant("Yangyang", 1000, 0, "Hydro")), "pumped_storage")
        self.assertEqual(resources.plant_type(plant("Soyang gang", 200, 0, "Hydro")), "hydro")
        self.assertEqual(resources.plant_type(plant("Ulsan", 3000, 0, "Oil")), "oil_plant")
        self.assertIsNone(resources.plant_type(plant("Hanbit", 5900, 0, "Nuclear")))   # the units file replaces it
        self.assertEqual(resources.tidy("Boryeong (poryang)"), "Boryeong")
        self.assertEqual(resources.tidy("Bukpyung power station"), "Bukpyung")


class NuclearTest(unittest.TestCase):
    def test_units_are_grouped_by_site_and_only_operating_ones_count(self):
        units = [unit("고리", 1, "shut_down", 587, 1978), unit("고리", 2, mw=650, online=1983), unit("신고리", 1, online=2011),
                 unit("새울", 1, mw=1400, online=2016), unit("새울", 3, "building", 1400, None),
                 unit("한울", 1, mw=950, online=1988), unit("신한울", 2, mw=1400, online=2024)]
        wri = [plant("Kori", 3137, 9, "Nuclear"), plant("Shin-Kori", 3340, 10, "Nuclear"), plant("Hanul", 5900, 20, "Nuclear")]
        plants, missing = resources.nuclear_plants(units, wri)
        by_name = {p["name"]: p for p in plants}
        self.assertEqual({n: p["mw"] for n, p in by_name.items()}, {"고리": 1650, "새울": 1400, "한울": 2350})
        self.assertEqual(missing, [])
        self.assertEqual(by_name["고리"]["lon"], centre(9)[0])
        self.assertIn("2 reactors in operation (1983 to 2011), 1 shut down for good", by_name["고리"]["detail"])
        self.assertIn("1 under construction", by_name["새울"]["detail"])

    def test_a_site_without_a_point_is_reported_not_guessed(self):
        plants, missing = resources.nuclear_plants([unit("한빛", 1)], [plant("Kori", 3137, 9, "Nuclear")])
        self.assertEqual((plants, missing), ([], ["한빛"]))

    def test_a_site_with_no_operating_unit_is_not_shown(self):
        plants, missing = resources.nuclear_plants([unit("월성", 1, "shut_down")], [plant("Wolsong", 2799, 9, "Nuclear")])
        self.assertEqual((plants, missing), ([], []))


class ClusterTest(unittest.TestCase):
    def test_plants_in_one_hex_are_one_site_and_the_floor_applies_to_the_hex(self):
        a, b = GRID.index(2, 2), GRID.index(5, 3)
        plants = [{**plant("Boryeong", 4000, a), "detail": "KOMIPO"}, {**plant("Shin Boryeong", 2000, a, dx=3.0), "detail": ""},
                  {**plant("Small", 200, b), "detail": ""}, {**plant("Tiny", 150, b, dx=2.0), "detail": ""}]
        items, lost = resources.cluster("coal_plant", plants, FakeLocator(), 300)
        self.assertEqual(lost, 0)
        by_cell = {it["cell"]: it for it in items}
        self.assertEqual((by_cell[a]["name"], by_cell[a]["value"], by_cell[a]["plants"]), ("Boryeong + Shin Boryeong", 6000, 2))
        self.assertIn("Boryeong 4,000 MW (KOMIPO); Shin Boryeong 2,000 MW", by_cell[a]["detail"])
        self.assertEqual(by_cell[b]["value"], 350)          # neither reaches 300 MW alone; the hex does
        self.assertEqual(by_cell[a]["county"], "44180")
        self.assertEqual(resources.cluster("coal_plant", plants[2:3], FakeLocator(), 300), ([], 0))

    def test_a_plant_with_no_land_hex_is_counted_as_lost(self):
        items, lost = resources.cluster("wind", [{**plant("Offshore", 30, 4), "detail": ""}], FakeLocator(sea={4}), 20)
        self.assertEqual((items, lost), ([], 1))

    def test_site_names(self):
        self.assertEqual(resources.site_name(["A"]), "A")
        self.assertEqual(resources.site_name(["A", "B"]), "A + B")
        self.assertEqual(resources.site_name(["A", "B", "C"]), "A (+2)")
        self.assertEqual(resources.site_name(["Pyeongtaek", "Pyeongtaek"]), "Pyeongtaek")


class SummaryTest(unittest.TestCase):
    def test_summary_adds_the_mapped_sites_beside_the_published_capacity(self):
        types = [{"id": "wind", "unit": "MW"}, {"id": "nuclear", "unit": "MW"}, {"id": "solar", "unit": "MW"}]
        items = [{"type": "wind", "value": 500, "state": "강원"}, {"type": "wind", "value": 700, "state": "강원"},
                 {"type": "wind", "value": 600, "state": "제주"}, {"type": "nuclear", "value": 5900, "state": "전남"}]
        national = {"years": {"2019": {"total": 125338, "by_source": {"원자력": 23250}},
                              "2025": {"total": 157063, "by_source": {"원자력": 26050}}}}
        s = resources.summarize(items, types, national)
        self.assertEqual(s["national"]["wind"], {"count": 3, "value": 1800, "unit": "MW"})
        self.assertEqual(s["national"]["solar"], {"count": 0, "value": 0, "unit": "MW"})
        self.assertEqual(list(s["states"]), ["강원", "전남", "제주"])
        self.assertEqual(s["states"]["강원"]["wind"]["value"], 1200)
        self.assertNotIn("nuclear", s["states"]["강원"])
        self.assertEqual(s["mapped_mw"], 7700)
        self.assertEqual(s["published"], {"2019": 125338, "2025": 157063})
        self.assertEqual((s["published_year"], s["published_by_source"]), (2025, {"원자력": 26050}))
        self.assertIn("steel mills", s["note"])


if __name__ == "__main__":
    unittest.main()
