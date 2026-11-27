"""pipeline.check on a tiny synthetic v2 dataset (a 3×2 grid)."""

import copy
import json
import math
import tempfile
import unittest
from pathlib import Path

from pipeline.core import geo
from pipeline import check

from bilingual import write_web

# Which GRDP industries each yield adds up; trade is under none. Culture's one industry is blank, so it is null.
YIELD_INDUSTRIES = {"food": ["agriculture"], "production": ["manufacturing", "mining"], "gold": [],
                    "science": ["information"], "culture": ["culture_other"]}
UNASSIGNED = ["trade"]
GDP_BY_INDUSTRY = {"agriculture": 1e8, "manufacturing": 1e9, "mining": 2e8, "information": 5e8, "culture_other": None,
                   "trade": 1e9}


def economy(scale: float = 1.0) -> dict:
    """The GRDP fields of an area `scale` times the base one: yields are the sums of their industries."""
    by = {k: (None if v is None else v * scale) for k, v in GDP_BY_INDUSTRY.items()}
    return {"gdp": 3.5e9 * scale, "gdp_year": 2024, "gdp_by_industry": by, "gdp_taxes": 5e8 * scale,
            "yields": {"food": by["agriculture"], "production": by["manufacturing"] + by["mining"], "gold": 3.5e9 * scale,
                       "science": by["information"], "culture": None}}


YIELDS = economy()["yields"]
ECON = {"population": 1000, "employed": 500, "jobs": {"agriculture": 10, "mining": None},
        "farm": {"farming": 10, "forestry": 0, "fishing": 0},
        "median_income": 60000, "unemployment": 0.05,  # optional numbers: validated when a file carries them
        **economy(), "growth": 0.031, "growth_years": [2021, 2025]}
# The two cities partition the country, so the nation is their sum (check: "cities add up to the nation").
NATION = {**ECON, "population": 1010, "employed": 1000, **economy(2)}
HEX_AREA = 1.5 * math.sqrt(3) * geo.km(25.0) ** 2  # km²: the density lens is people per km²


def dataset():
    """Grid 3×2: cells 0, 1, 3 are state 0 and cell 4 state 1 (counties 0/1), cell 2 is ocean, cell 5 foreign."""
    owner = [0, 0, -1, 0, 1, -2]
    world = {
        "version": 2, "grid": {"radius": 25.0, "cols": 3, "rows": 2}, "width": 120.0, "height": 60.0, "margin": 0,
        "projection": {"min_x": 0.0, "max_y": 0.0, "margin": 0, "scale": 1.0},
        "owner": owner, "county": [0, 0, -1, 1, 1, -1], "elev": [10, 20, -50, 30, 40, 100],
        "water": [0, 0, 1, 0, 0, 0], "relief": [0, 1, 0, 0, 2, 1], "cover": [1, 7, 0, 9, 5, 0],
        "pct": {k: [50 if k == "forest" and o >= 0 else 0 for o in owner] for k in check.PCT_KEYS},
        "tables": {
            "water": [{"id": i, "name": n} for i, n in enumerate(["Land", "Ocean", "Coast", "Lake"])],
            "relief": [{"id": i, "name": n} for i, n in enumerate(["Flat", "Hills", "Mountains", "Peaks"])],
            "cover": [{"id": 0, "key": "none", "name": "None"}]
            + [{"id": i, "key": k, "name": k, "color": "#123456"} for i, k in enumerate(check.COVER_KEYS) if i],
        },
        "states": [{"fips": "01", "abbr": "AL", "name": "Alpha"}, {"fips": "02", "abbr": "AK", "name": "Beta"}],
        "counties": [{"geoid": "01001", "name": "A County", "state_fips": "01"},
                     {"geoid": "01003", "name": "B County", "state_fips": "01"}],
        "general_gu": [{"code": "01002", "name": "East", "name_en": "East", "geoid": "01001", "cbsa": "10000", "cell": 0}],
        "rivers": [{"name": "Big", "rank": 1, "pts": [1.0, 1.0, 50.0, 30.0]}],
    }
    # Ranks: equal values keep population order; Small has the higher GDP per person (same GDP, fewer people).
    city_ranks = {"population": 1, "gdp": 1, "gdp_per_capita": 2, "growth": 1,
                  **{k: (None if v is None else 1) for k, v in YIELDS.items()}}
    cities = [
        {"id": "10000", "name": "Big", "full": "Big, AL", "states": ["AL"], "metro": True, "capital": True,
         "x": 1.0, "y": 1.0, "cell": 0, **ECON, "counties": ["01001"], "footprint": [0, 1], "footprint_residents": [80, 0],
         "pop_series": {"2020": 990, "2021": 995, "2025": 1020}, "ranks": city_ranks, "peers": ["10001"]},
        {"id": "10001", "name": "Small", "full": "Small, AL", "states": ["AL"], "metro": False, "capital": False,
         "x": 40.0, "y": 40.0, "cell": 4, **ECON, "population": 10, "counties": ["01003"], "footprint": [3, 4], "footprint_residents": [4, 6],
         "pop_series": None, "ranks": {k: (None if v is None else (1 if k == "gdp_per_capita" else 2))
                                       for k, v in city_ranks.items()}, "peers": ["10000"]},
    ]
    # Two states, so ranks have an order to check. Yields: AL > AK except culture (null in both).
    ranks = {k: (None if v is None else 1) for k, v in YIELDS.items()}
    land = {k: (0.5 if k == "forest" else 0.0) for k in check.PCT_KEYS}
    energy = {"unit": "MW", "total": 100, "by_type": {"nuclear": 100}, "sites": {"nuclear": 1}, "note": "mapped sites only"}
    states = [{"fips": "01", "abbr": "AL", "name": "Alpha", **ECON, "ranks": ranks,
               "label": {"x": 10, "y": 10, "angle": 0, "size": 12}, "land": land, "energy": energy},
              {"fips": "02", "abbr": "AK", "name": "Beta", **ECON, **economy(0.5),
               "ranks": {k: (None if v is None else 2) for k, v in ranks.items()}, "land": None,
               "energy": {**energy, "total": 0, "by_type": {"nuclear": 0}, "sites": {"nuclear": 0}}}]
    nation = {"vintage": "Residents 2025", "year": 2025, "gdp_vintage": None, "nation": NATION, "industries": {"agriculture": "Agriculture"},
              "gdp_industries": {k: k for k in GDP_BY_INDUSTRY},
              "yield_parts": {"note": "parts of Gold", "unassigned": UNASSIGNED},
              "yields": [{"key": k, "icon": f"y-{k}", "emoji": "*", "label": k, "color": "#7fbf3f", "unit": "krw",
                          "gdp_industries": YIELD_INDUSTRIES[k], "description": "d"} for k in check.YIELD_KEYS]}
    # Population 2000 + 1000 spread as density over full-land cells → conserves exactly.
    d0, d1 = 1000 / (2 * HEX_AREA), 2000 / (2 * HEX_AREA)
    lenses = {"vintage": "Census 2024", "groups": [{"id": "people", "name": "People"}],
              "lenses": [{"id": "density", "group": "people", "name": "Population", "icon": "l-people", "emoji": "*",
                          "unit": "people / km²", "format": "float", "scale": "log", "domain": [1, 2000],
                          "ramp": ["#000000", "#ffffff"], "higher_is": "neutral", "source": "census_2024", "basis": "hex", "description": "d",
                          "values": [d0, d0, None, d1, d1, None]}]}
    sources = [{"id": "census_2024", "title": "Census", "publisher": "Statistics Office", "homepage": "h", "license": "pd", "description": "d",
                "used_for": ["lenses"], "vintage": "2024", "files": [{"file": "a", "url": "u", "retrieved": "t", "sha256": "s", "bytes": 1}]}]
    resources = {"types": [{"id": "nuclear", "name": "Nuclear", "category": "energy", "emoji": "*", "icon": "r-n", "color": "#e8d44d",
                            "unit": "MW", "description": "≥ 1 MW", "source": "census_2024"}],
                 "items": [{"type": "nuclear", "name": "P", "x": 5.0, "y": 5.0, "cell": 0, "value": 100, "detail": "",
                            "state": "AL", "cbsa": "10000"}],
                 "summary": {"note": "mapped sites only", "national": {"nuclear": {"count": 1, "value": 100, "unit": "MW"}},
                             "states": {"AL": {"nuclear": {"count": 1, "value": 100, "unit": "MW"}}}}}
    county_fields = [{"key": k, "label": k, "format": f, "unit": None, "higher_is": "neutral", "source": "census_2024",
                      "description": "d"}
                     for k, f in [("geoid", "text"), ("name", "text"), ("state", "text"), ("population", "int"),
                                  ("land_km2", "km2"), ("density", "float"), ("poverty", "pct"), ("cbsa", "text")]]
    counties = {"vintage": "Census 2024", "fields": county_fields, "columns": [f["key"] for f in county_fields],
                "rows": [["01001", "A County", "AL", 1000, 100.0, 10.0, 0.12, "10000"],
                         ["01003", "B County", "AL", 2000, 50.0, 40.0, None, None]]}
    interim = {
        "_world": {"data": {"counties": ["01001", "01003"], "county_samples": [[0] * 7, [0] * 7, [], [1] * 7, [1] * 7, []]}},
        check.POPULATION_SOURCE: {"data": {"counties": {"01001": {"total": 1000.0}, "01003": {"total": 2000.0}}}},
    }
    return {"world.json": world, "cities.json": cities, "states.json": states, "nation.json": nation,
            "lenses2.json": lenses, "sources.json": sources, "resources.json": resources, "counties.json": counties}, interim


class CheckTest(unittest.TestCase):
    def run_check(self, web, interim, after=None):
        """`after(web_dir)` changes the written files before the check reads them."""
        with tempfile.TemporaryDirectory() as tmp:
            wd, idir = Path(tmp) / "web", Path(tmp) / "interim"
            wd.mkdir()
            idir.mkdir()
            write_web(wd, web)
            if after:
                after(wd)
            for name, doc in interim.items():
                (idir / f"{name}.json").write_text(json.dumps(doc))
            return check.run(wd, idir, quiet=True)

    def levels(self, rep, level):
        return [m for lv, m in rep.lines if lv == level]

    def test_clean_dataset_passes(self):
        rep = self.run_check(*dataset())
        self.assertEqual(self.levels(rep, "FAIL"), [])
        self.assertEqual(self.levels(rep, "WARN"), [])
        self.assertTrue(any("density conservation" in m and "100.00%" in m for m in self.levels(rep, "PASS")))

    def test_missing_optional_is_a_note(self):
        web, interim = dataset()
        web["resources.json"] = None
        web["counties.json"] = None
        for s in web["states.json"]:
            s["energy"] = None  # what states.py writes when resources.json is not built
        rep = self.run_check(web, interim)
        self.assertFalse(rep.failed)
        notes = " | ".join(self.levels(rep, "NOTE"))
        self.assertIn("resources.json", notes)
        self.assertIn("counties.json", notes)

    def test_missing_required_fails(self):
        web, interim = dataset()
        web["states.json"] = None
        self.assertTrue(self.run_check(web, interim).failed)

    def test_v1_world_fails(self):
        web, interim = dataset()
        del web["world.json"]["version"]
        rep = self.run_check(web, interim)
        self.assertTrue(any("version" in m for m in self.levels(rep, "FAIL")))

    def test_contract_violations(self):
        cases = {
            "lens without a basis": lambda w: w["lenses2.json"]["lenses"][0].pop("basis"),
            "lens basis unknown": lambda w: w["lenses2.json"]["lenses"][0].__setitem__("basis", "dong"),
            "시군구 lens without coverage": lambda w: w["lenses2.json"]["lenses"][0].__setitem__("basis", "county"),
            "owner out of range": lambda w: w["world.json"]["owner"].__setitem__(0, 7),
            "relief on water": lambda w: w["world.json"]["relief"].__setitem__(2, 2),
            "pct over 100": lambda w: w["world.json"]["pct"]["crop"].__setitem__(0, 90),
            "cities unsorted": lambda w: w["cities.json"].reverse(),
            "duplicate city id": lambda w: w["cities.json"][1].__setitem__("id", "10000"),
            "bad yield key": lambda w: w["cities.json"][0].__setitem__("yields", {"food": 1}),
            "unemployment as percent": lambda w: w["states.json"][0].__setitem__("unemployment", 5.0),
            "state order": lambda w: w["states.json"].reverse(),
            "bad resource type": lambda w: w["resources.json"]["items"][0].__setitem__("type", "unicorn"),
            "sources without sha": lambda w: w["sources.json"][0]["files"][0].pop("sha256"),
            "rank too big": lambda w: w["states.json"][0]["ranks"].__setitem__("food", 9),
            "string population": lambda w: w["nation.json"]["nation"].__setitem__("population", "1000"),
            "water above sea level": lambda w: w["world.json"]["elev"].__setitem__(2, 500),
            "state missing econ fields": lambda w: [w["states.json"][0].pop(k) for k in ("gdp", "jobs")],
            "ranks missing yield keys": lambda w: w["states.json"][0].__setitem__("ranks", {"food": 1}),
            "ranks not a permutation": lambda w: w["states.json"][1]["ranks"].__setitem__("food", 1),
            "ranks against yield order": lambda w: (w["states.json"][0]["ranks"].__setitem__("gold", 2),
                                                   w["states.json"][1]["ranks"].__setitem__("gold", 1)),
            "rank on null yield": lambda w: w["states.json"][0]["ranks"].__setitem__("culture", 1),
            "nation missing econ fields": lambda w: [w["nation.json"]["nation"].pop(k) for k in ("population", "gdp")],
            "pct lens as percent": lambda w: w["lenses2.json"]["lenses"].append(
                {**w["lenses2.json"]["lenses"][0], "id": "share", "format": "pct", "scale": "linear",
                 "values": [50.0, 20.0, None, 10.0, 5.0, None]}),
            "city in unknown state": lambda w: w["cities.json"][0].__setitem__("states", ["ZZ"]),
            "metro not a bool": lambda w: w["cities.json"][0].__setitem__("metro", "yes"),
            "capital not a bool": lambda w: w["cities.json"][1].__setitem__("capital", 0),
            "river rank not int": lambda w: w["world.json"]["rivers"][0].__setitem__("rank", "x"),
            "일반구 on another unit's hex": lambda w: w["world.json"]["general_gu"][0].__setitem__("cell", 3),
            "pct on non-US cell": lambda w: w["world.json"]["pct"]["forest"].__setitem__(5, 30),
            "growth over the cap": lambda w: w["cities.json"][0].__setitem__("growth", check.GROWTH_MAX + 0.1),
            "city without net taxes": lambda w: w["cities.json"][0].pop("gdp_taxes"),
            "farm with an unknown key": lambda w: w["cities.json"][0].__setitem__("farm", {"farming": 1}),
            "gdp_by_industry not numbers": lambda w: w["states.json"][0].__setitem__("gdp_by_industry", {"mining": "x"}),
            "yield unit unknown": lambda w: w["nation.json"]["yields"][0].__setitem__("unit", "eur"),
            "yield counted in workers": lambda w: w["nation.json"]["yields"][0].__setitem__("unit", "workers"),
            "industry under two yields": lambda w: w["nation.json"]["yields"][0]["gdp_industries"].append("information"),
            "industry under no yield and not unassigned": lambda w: w["nation.json"]["yield_parts"]["unassigned"].clear(),
            "Gold with industries": lambda w: w["nation.json"]["yields"][2]["gdp_industries"].append("trade"),
            "yield parts without the note": lambda w: w["nation.json"]["yield_parts"].pop("note"),
            "yield not the sum of its industries": lambda w: w["cities.json"][0]["yields"].__setitem__("production", 1e9),
            "yield above Gold": lambda w: w["states.json"][0]["yields"].__setitem__("culture", 9e9),
            "negative yield": lambda w: w["nation.json"]["nation"]["yields"].__setitem__("culture", -1.0),
            "Gold is not gdp": lambda w: w["states.json"][1]["yields"].__setitem__("gold", 1.0),
            "growth as percent": lambda w: w["states.json"][0].__setitem__("growth", 3.1),
            "growth_years reversed": lambda w: w["cities.json"][0].__setitem__("growth_years", [2025, 2021]),
            "growth without years": lambda w: w["nation.json"]["nation"].__setitem__("growth_years", None),
            "city missing growth": lambda w: w["cities.json"][1].pop("growth"),
            "state growth null within a window": lambda w: w["states.json"][0].__setitem__("growth", None),
            "nation growth null within a window": lambda w: w["nation.json"]["nation"].__setitem__("growth", None),
            "growth window ends before nation year": lambda w: [
                o.__setitem__("growth_years", [2021, 2024])
                for o in (*w["cities.json"], *w["states.json"], w["nation.json"]["nation"])],
            "growth windows differ": lambda w: w["cities.json"][1].__setitem__("growth_years", [2020, 2025]),
            # City view
            "footprint without own cell": lambda w: w["cities.json"][0].__setitem__("footprint", [1]),
            "footprint residents not one per cell": lambda w: w["cities.json"][0].__setitem__("footprint_residents", [80]),
            "footprint residents not whole": lambda w: w["cities.json"][0].__setitem__("footprint_residents", [80, 0.5]),
            "footprint unsorted": lambda w: w["cities.json"][0].__setitem__("footprint", [1, 0]),
            "footprint on water": lambda w: w["cities.json"][0].__setitem__("footprint", [0, 2]),
            "city missing footprint": lambda w: w["cities.json"][0].pop("footprint"),
            "county geoid not a string": lambda w: w["cities.json"][0].__setitem__("counties", [1001]),
            "pop_series negative": lambda w: w["cities.json"][0]["pop_series"].__setitem__("2021", -5),
            "pop_series bad year": lambda w: w["cities.json"][0]["pop_series"].__setitem__("y2", 5),
            "peer is self": lambda w: w["cities.json"][0].__setitem__("peers", ["10000"]),
            "unknown peer": lambda w: w["cities.json"][0].__setitem__("peers", ["99999"]),
            "city ranks missing key": lambda w: w["cities.json"][0]["ranks"].pop("gdp_per_capita"),
            "city ranks against value": lambda w: (w["cities.json"][0]["ranks"].__setitem__("gdp_per_capita", 1),
                                                   w["cities.json"][1]["ranks"].__setitem__("gdp_per_capita", 2)),
            "city rank on null yield": lambda w: w["cities.json"][0]["ranks"].__setitem__("culture", 1),
            # states land / energy
            "land as percent": lambda w: w["states.json"][0]["land"].__setitem__("forest", 50),
            "land missing key": lambda w: w["states.json"][0]["land"].pop("crop"),
            "energy total wrong": lambda w: w["states.json"][0]["energy"].__setitem__("total", 999),
            "energy without note": lambda w: w["states.json"][0]["energy"].pop("note"),
            "energy sites disagree": lambda w: w["states.json"][0]["energy"]["sites"].__setitem__("nuclear", 0),
            # resources state / cbsa / summary
            "resource unknown state": lambda w: w["resources.json"]["items"][0].__setitem__("state", "ZZ"),
            "resource unknown cbsa": lambda w: w["resources.json"]["items"][0].__setitem__("cbsa", "99999"),
            "resource missing cbsa": lambda w: w["resources.json"]["items"][0].pop("cbsa"),
            "summary missing": lambda w: w["resources.json"].pop("summary"),
            "summary count off": lambda w: w["resources.json"]["summary"]["national"]["nuclear"].__setitem__("count", 2),
            "summary value off": lambda w: w["resources.json"]["summary"]["states"]["AL"]["nuclear"].__setitem__("value", 5),
            "summary missing state": lambda w: w["resources.json"]["summary"].__setitem__("states", {}),
            # counties.json
            "county columns vs fields": lambda w: w["counties.json"]["columns"].reverse(),
            "county row too short": lambda w: w["counties.json"]["rows"][0].pop(),
            "county pct as percent": lambda w: w["counties.json"]["rows"][0].__setitem__(6, 12.0),
            "county unknown cbsa": lambda w: w["counties.json"]["rows"][1].__setitem__(7, "99999"),
            "county order": lambda w: w["counties.json"]["rows"].reverse(),
            "county bad format": lambda w: w["counties.json"]["fields"][3].__setitem__("format", "weird"),
        }
        for label, mutate in cases.items():
            web, interim = dataset()
            web = copy.deepcopy(web)
            mutate(web)
            with self.subTest(label):
                self.assertTrue(self.run_check(web, interim).failed, label)

    def test_a_lens_is_its_row_in_the_index_and_its_part(self):
        def edit(name, change):
            def after(wd):
                doc = json.loads((wd / name).read_text())
                change(doc)
                (wd / name).write_text(json.dumps(doc))
            return after

        part = "lenses/density.json"
        cases = {
            "density.json is missing": lambda wd: (wd / part).unlink(),
            "is not the lens that names it": edit(part, lambda d: d.__setitem__("id", "other")),
            "one entry per `cells` entry": edit(part, lambda d: d["values"].pop()),
            "whole number or null": edit(part, lambda d: d["values"].__setitem__(0, 1.5)),
            "factor must be a power of ten": edit(part, lambda d: d.__setitem__("factor", 3)),
            "a part no lens of lenses2.json names": lambda wd: (wd / "lenses" / "gone.json").write_text("{}"),
            "`file` must match": edit("lenses2.json", lambda d: d["lenses"][0].__setitem__("file", "../world.json")),
            "they belong in its part": edit("lenses2.json", lambda d: d["lenses"][0].__setitem__("values", [1])),
            "must list the land cells": edit("lenses2.json", lambda d: d["cells"].reverse()),
        }
        for message, after in cases.items():
            with self.subTest(message):
                fails = self.levels(self.run_check(*dataset(), after=after), "FAIL")
                self.assertTrue(any(message in m for m in fails), fails)

    def test_the_part_factor_wins_over_the_index(self):
        def after(wd):
            index = json.loads((wd / "lenses2.json").read_text())
            index["lenses"][0]["factor"] = 1
            (wd / "lenses2.json").write_text(json.dumps(index))

        self.assertEqual(self.levels(self.run_check(*dataset(), after=after), "FAIL"), [])

    def test_zero_yield_is_a_note(self):
        """The builders write null for unknown, so a 0 is the source's own figure: listed, not flagged."""
        web, interim = dataset()
        web["cities.json"][0]["yields"] = {**YIELDS, "culture": 0}
        web["cities.json"][0]["ranks"] = {**web["cities.json"][0]["ranks"], "culture": 1}
        rep = self.run_check(web, interim)
        self.assertEqual(self.levels(rep, "WARN"), [])
        self.assertTrue(any("source reports as 0" in m and "culture" in m for m in self.levels(rep, "NOTE")))

    def test_cities_must_add_up_to_the_nation(self):
        web, interim = dataset()
        self.assertTrue(any("cities add up to the nation, residents" in m for m in self.levels(self.run_check(web, interim), "PASS")))
        web["nation.json"]["nation"] = {**NATION, "population": 1500}  # a unit of 490 people fell out of every city
        rep = self.run_check(web, interim)
        self.assertFalse(rep.failed)
        self.assertTrue(any("cities add up to the nation, residents" in m and "1,010" in m for m in self.levels(rep, "WARN")))

    def test_null_growth_is_fine(self):
        web, interim = dataset()
        web["cities.json"][1] = {**web["cities.json"][1], "growth": None}
        web["cities.json"][1]["ranks"] = {**web["cities.json"][1]["ranks"], "growth": None}
        web["states.json"][1] = {**web["states.json"][1], "growth": None, "growth_years": None}
        rep = self.run_check(web, interim)
        self.assertFalse(rep.failed)
        self.assertTrue(any("cities growth 2021→2025: 1 of 2" in m for m in self.levels(rep, "NOTE")))
        self.assertTrue(any(m.startswith("growth: one window 2021→2025") for m in self.levels(rep, "PASS")))

    def test_quality_warnings(self):
        web, interim = dataset()
        web["cities.json"][1]["cell"] = 0  # shares Big's cell
        web["cities.json"][1]["footprint"] = [0, 3, 4]
        web["cities.json"][1]["footprint_residents"] = [80, 4, 6]
        web["lenses2.json"]["lenses"][0]["values"][0] *= 3  # breaks conservation
        web["world.json"]["rivers"].append({"name": "Lost", "rank": 5, "pts": [-500.0, -500.0, -400.0, -450.0]})
        rep = self.run_check(web, interim)
        warns = " | ".join(self.levels(rep, "WARN"))
        self.assertFalse(rep.failed)
        for text in ("density conservation", "more than one city", "outside the map"):
            self.assertIn(text, warns)

    def test_city_on_water_and_null_lens_share(self):
        web, interim = dataset()
        web["cities.json"][1]["cell"] = 2
        web["cities.json"][1]["footprint"] = [2, 3, 4]
        web["cities.json"][1]["footprint_residents"] = [0, 4, 6]
        web["lenses2.json"]["lenses"][0]["values"][3] = None
        rep = self.run_check(web, interim)
        warns = " | ".join(self.levels(rep, "WARN"))
        self.assertIn("non-land cells: 1", warns)
        self.assertIn("lens density: 25.0%", warns)

    def test_partial_land_share(self):
        """Cells half covered by county samples count half their area."""
        web, interim = dataset()
        interim["_world"]["data"]["county_samples"][0] = [0, 0, 0, -1, -1, -1, 0]  # 4/7 land
        rep = self.run_check(web, interim)
        self.assertTrue(any("density conservation" in m for m in self.levels(rep, "WARN")))

    def _add_unsampled_county(self, web, interim, pop):
        interim["_world"]["data"]["counties"].append("01005")
        web["world.json"]["counties"].append({"geoid": "01005", "name": "C County"})
        interim[check.POPULATION_SOURCE]["data"]["counties"]["01005"] = {"total": pop}

    def test_unsampled_county_placed_is_noted(self):
        """The lens carries the unsampled county's people (ratio exactly 1), so the line is only a NOTE."""
        web, interim = dataset()
        self._add_unsampled_county(web, interim, 1000.0)
        web["lenses2.json"]["lenses"][0]["values"][0] *= 2  # cells 0/1 now carry 2000 = counties 01001 + 01005
        web["lenses2.json"]["lenses"][0]["values"][1] *= 2
        rep = self.run_check(web, interim)
        self.assertTrue(any("hit by no sample" in m and "consistent" in m for m in self.levels(rep, "NOTE")))

    def test_dropped_unsampled_county_warns(self):
        """A county dropped by the builders: the ratio is short by exactly its share, so the check can't vouch for it."""
        web, interim = dataset()
        self._add_unsampled_county(web, interim, 5.0)  # 0.17%: inside CONSERVATION_TOLERANCE, so only this line can tell
        rep = self.run_check(web, interim)
        self.assertTrue(any("density conservation" in m for m in self.levels(rep, "PASS")))
        self.assertTrue(any("hit by no sample" in m for m in self.levels(rep, "WARN")))


if __name__ == "__main__":
    unittest.main()
