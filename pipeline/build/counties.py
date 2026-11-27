"""Counties: one row per 시군구 for the Explorer table (column-oriented), and the point each one stands at.

Every measure is defined once, in FIELDS: its key, how it reads, where it comes from and the function that
computes it for a unit. lenses.py spreads the same values over the hexes, so a lens and its column never
disagree.

`_county_points` (an interim) holds each unit's area in km² (from its 행정동 outlines; the projection is
equal-area) and the centre of its residents, the same point rule the city banners use. The lens builder
places a 시군구 too small for any hex sample by that point, and `check` tests it.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Callable

from ..core import geo
from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, load_interim_payload, save_interim, write_web
from ..sources import (kosis_births, kosis_census, kosis_foreign, kosis_grdp, kosis_occupation, mois_population,
                       nec_election, nts_income)
from .cities import city_positions, nearest_land, outline_centre
from .city_model import cities_of
from .growth import BASELINE_YEAR, Growth

REQUIRES = ["_world", "kr_boundaries", "mois_population", "kosis_grdp", "nts_income", "kosis_census",
            "kosis_occupation", "kosis_births", "kosis_foreign", "nec_election"]
PRODUCES = ["counties.json", "_county_points"]

ELDER_FROM = 65
YOUNG_WOMEN = (20, 39)
CHILD_UNDER = 15
LONG_COMMUTE = ("60_89", "90_119", "120_plus")
DEGREE_LEVELS = ("university", "masters", "doctorate")
PUBLIC_TRANSPORT = ("bus", "coach", "subway", "rail", "mixed")
MAJOR_RELIGIONS = ("buddhist", "protestant", "catholic")
RELIGION_NAMES = {"buddhist": "Buddhist", "protestant": "Protestant", "catholic": "Catholic"}
LEADERS = ("lee_jm", "kim_ms")  # the two leading candidates the margin compares
LAND = {  # output key → (world pct keys, label, what it is)
    "forest": (("forest",), "Forest", "forest"),
    "farmland": (("crop", "pasture"), "Farmland", "cropland or pasture"),
    "developed": (("developed",), "Built-up", "urban and built-up land"),
}

_POP = f"행정안전부 주민등록 인구통계, {mois_population.MONTH[0]}-{mois_population.MONTH[1]:02d}"
_CENSUS = f"인구주택총조사 {kosis_census.YEAR}, 20% sample"
_ELECTION = f"{nec_election.ELECTION} ({nec_election.DATE})"


def band_range(bands: list[str], lo: int, hi: int | None) -> list[int]:
    """Indices of the age bands lying wholly inside [lo, hi] (hi None = no upper end). Raises when an edge
    cuts a band in two: the measure would then be a guess."""
    out = []
    for k, band in enumerate(bands):
        a, _, b = band.rstrip("+").partition("-")
        start, end = int(a), (int(b) if b else None)
        inside = start >= lo and (hi is None or (end is not None and end <= hi))
        outside = (end is not None and end < lo) or (hi is not None and start > hi)
        if inside:
            out.append(k)
        elif not outside:
            raise ValueError(f"age band {band} straddles {lo}-{hi}")
    return out


def share(num, den) -> float | None:
    return num / den if num is not None and den else None


def extinction_risk(women_20_39, elders) -> float | None:
    """소멸위험지수: women aged 20 to 39 ÷ residents aged 65 and over. Under 0.5 the unit is called at risk of
    extinction, under 0.2 at high risk (한국고용정보원, 이상호 2016)."""
    return women_20_39 / elders if women_20_39 is not None and elders else None


class Units:
    """The interims behind the columns, read once; `raw(geoid)` is everything known about one 시군구."""

    def __init__(self):
        self.population = load_interim("mois_population")
        self.grdp = load_interim("kosis_grdp")["counties"]
        self.income = load_interim("nts_income")["counties"]
        self.census = load_interim("kosis_census")
        self.occupation = load_interim("kosis_occupation")["counties"]
        self.births = load_interim("kosis_births")["counties"]
        self.foreign = load_interim("kosis_foreign")["counties"]
        self.election = load_interim("nec_election")["counties"]
        self.growth = Growth(self.population, self.population["year"])
        bands = self.population["five_year"]["bands"]
        self._elder = band_range(bands, ELDER_FROM, None)
        self._women = band_range(bands, *YOUNG_WOMEN)
        self._child = band_range(bands, 0, CHILD_UNDER - 1)

    def age_counts(self, five: dict | None) -> dict:
        """{elders, young_women, children} from one unit's five-year bands (or the sum of several units')."""
        if not five:
            return {"elders": None, "young_women": None, "children": None}
        return {"elders": sum(five["age"][k] for k in self._elder),
                "young_women": sum(five["age_female"][k] for k in self._women),
                "children": sum(five["age"][k] for k in self._child)}

    def raw(self, geoid: str) -> dict:
        pop = self.population["counties"].get(geoid)
        return {
            "population": pop["total"] if pop else None,
            **self.age_counts(self.population["five_year"]["counties"].get(geoid)),
            "growth": self.growth.of([geoid]),
            "grdp": (self.grdp.get(geoid) or {}).get("total"),
            "income": self.income.get(geoid),
            "education": self.census["education"]["counties"].get(geoid),
            "commute_mode": self.census["commute_mode"]["counties"].get(geoid),
            "commute_time": self.census["commute_time"]["counties"].get(geoid),
            "religion": self.census["religion"]["counties"].get(geoid),
            "occupation": self.occupation.get(geoid),
            "fertility": self.births.get(geoid),
            "foreign": self.foreign.get(geoid),
            "election": self.election.get(geoid),
        }


def part(rec: dict | None, keys, total: str = "total") -> float | None:
    """Σ rec[keys] ÷ rec[total]; None when the table has no row or withholds a part."""
    if not rec or not rec.get(total) or any(rec.get(k) is None for k in keys):
        return None
    return sum(rec[k] for k in keys) / rec[total]


def vote_share(e: dict | None, key: str) -> float | None:
    if not e:
        return None
    valid = sum(e["votes"].values())
    return e["votes"][key] / valid if valid else None


def margin(e: dict | None) -> float | None:
    """Lead of the first of LEADERS over the second, as a share of valid votes (negative when the second leads)."""
    a, b = vote_share(e, LEADERS[0]), vote_share(e, LEADERS[1])
    return a - b if a is not None and b is not None else None


def largest_religion(r: dict | None) -> str | None:
    """The religion with the most followers among MAJOR_RELIGIONS, or None with no row or no follower."""
    if not r:
        return None
    best = max(MAJOR_RELIGIONS, key=lambda k: r.get(k) or 0)
    return best if (r.get(best) or 0) > 0 else None


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    format: str
    unit: str | None
    higher_is: str
    source: str
    description: str
    value: Callable[[dict], object] | None = None  # from Units.raw(); None = filled in by build()

    def meta(self) -> dict:
        return {"key": self.key, "label": self.label, "format": self.format, "unit": self.unit,
                "higher_is": self.higher_is, "source": self.source, "description": self.description}


def _land_field(key: str) -> Field:
    _, label, what = LAND[key]
    return Field(key, label, "pct", "share of land", "neutral", "modis_landcover",
                 f"Share of the 시군구's land that is {what} (MODIS land cover, 500 m), averaged over the hex samples that "
                 "fall in it. Null for a 구 too small for any sample.")


FIELDS = [
    Field("geoid", "Code", "text", None, "neutral", "kr_boundaries",
          "행정안전부 5-digit 시군구 code on the 2025-12-31 map (a 시 with 일반구 is one unit)."),
    Field("name", "시군구", "text", None, "neutral", "kr_boundaries", "Name of the 시, 군 or 구."),
    Field("state", "시도", "text", None, "neutral", "kr_boundaries", "The 시도 it belongs to, short form."),
    Field("population", "Population", "int", "people", "neutral", "mois_population",
          f"Registered residents ({_POP}). Korean nationals at their registered address; foreign residents are not counted.",
          lambda u: u["population"]),
    Field("land_km2", "Area", "km2", "km²", "neutral", "kr_boundaries",
          "Area of the 시군구 in km², from its 행정동 outlines (vuski/admdongkor 2025-12-31) on an equal-area projection. "
          "The outlines follow the coast, so tidal flats and reclaimed land can differ from the official cadastral area."),
    Field("density", "Density", "float", "people / km²", "neutral", "mois_population",
          "Registered residents per km² of the 시군구's area."),
    Field("growth", "Population change", "pct", f"{BASELINE_YEAR} to {mois_population.MONTH[0]}", "neutral", "mois_population",
          f"Change in registered residents from December {BASELINE_YEAR} to December {mois_population.MONTH[0]}, on today's borders.",
          lambda u: u["growth"]),
    Field("elderly", "Aged 65+", "pct", "of residents", "neutral", "mois_population",
          f"Share of registered residents aged 65 and over ({_POP}, five-year bands).",
          lambda u: share(u["elders"], u["population"])),
    Field("children", "Under 15", "pct", "of residents", "neutral", "mois_population",
          f"Share of registered residents under 15 ({_POP}, five-year bands).",
          lambda u: share(u["children"], u["population"])),
    Field("extinction_risk", "Extinction-risk index", "float", "women 20-39 per resident 65+", "good", "mois_population",
          "소멸위험지수: registered women aged 20 to 39 divided by registered residents aged 65 and over "
          f"({_POP}). Under 0.5 a 시군구 is called at risk of extinction (소멸위험지역), under 0.2 at high risk "
          "(the index of 한국고용정보원, 2016). Lower is worse.",
          lambda u: extinction_risk(u["young_women"], u["elders"])),
    Field("fertility", "Fertility rate", "float", "children per woman", "good", "kosis_births",
          f"Total fertility rate in {kosis_births.YEAR}: the children a woman would have over her life at the year's "
          f"age-specific birth rates (KOSIS {kosis_births.ORG}/{kosis_births.TABLE}). In a small 군 a few dozen births move it.",
          lambda u: u["fertility"]),
    Field("foreign", "Foreign residents", "pct", "of census population", "neutral", "kosis_foreign",
          f"외국인주민 in November {kosis_foreign.YEAR} (foreign nationals staying 90 days or more, naturalised citizens and "
          f"their children) divided by the census population in the same table (KOSIS {kosis_foreign.ORG}/{kosis_foreign.TABLE}). "
          "Not published for 여주시 and 당진시 through this route.",
          lambda u: share((u["foreign"] or {}).get("foreign"), (u["foreign"] or {}).get("population"))),
    Field("gdp", "GRDP", "krw", "won", "neutral", "kosis_grdp",
          f"Gross regional domestic product in {kosis_grdp.YEAR} at current prices, counted where the work is done "
          "(the provincial 시군구 GRDP tables on KOSIS).",
          lambda u: u["grdp"]),
    Field("gdp_per_capita", "GRDP per resident", "krw", "won per resident", "neutral", "kosis_grdp",
          f"GRDP {kosis_grdp.YEAR} divided by registered residents. Output is counted at the workplace and residents at "
          "home, so a 구 full of offices or a 군 with one large plant reads far above what its residents earn.",
          lambda u: share(u["grdp"], u["population"])),
    Field("income", "Wage income", "krw", "won per employee", "good", "nts_income",
          f"Average pay of employees who settled their {nts_income.YEAR} income tax (급여총계 ÷ 인원), by where they live "
          f"(국세청, KOSIS {nts_income.ORG}/{nts_income.TABLE}). Employees only: the self-employed and people without "
          "earned income are not in it, so this is not household income.",
          lambda u: share((u["income"] or {}).get("pay"), (u["income"] or {}).get("earners"))),
    Field("bachelors", "Degrees", "pct", "of people 15+", "good", "kosis_census",
          f"Share of people aged 15 and over whose highest school is a four-year university or graduate school "
          f"({_CENSUS}, KOSIS {kosis_census.ORG}/{kosis_census.BY_KEY['education'].tbl}). The census counts the level "
          "attended, so students still enrolled are included.",
          lambda u: part(u["education"], DEGREE_LEVELS)),
    Field("professionals", "Managers & professionals", "pct", "of employed residents", "neutral", "kosis_occupation",
          f"Managers, professionals and associate professionals among employed residents ({kosis_occupation.PERIOD_LABEL}, "
          f"지역별고용조사, KOSIS {kosis_occupation.ORG}/{kosis_occupation.TABLE}). Published in thousands: coarse for a small 군.",
          lambda u: part(u["occupation"], ("professional",))),
    Field("farmers", "Farm & fishery workers", "pct", "of employed residents", "neutral", "kosis_occupation",
          f"Skilled farm, forestry and fishery workers among employed residents ({kosis_occupation.PERIOD_LABEL}, "
          f"지역별고용조사, KOSIS {kosis_occupation.ORG}/{kosis_occupation.TABLE}). Published in thousands.",
          lambda u: part(u["occupation"], ("farming",))),
    Field("transit", "Public transport", "pct", "of commuters", "neutral", "kosis_census",
          f"Commuters to work who use a bus, the subway or rail, alone or combined with another means ({_CENSUS}, "
          f"KOSIS {kosis_census.ORG}/{kosis_census.BY_KEY['commute_mode'].tbl}). The census's 복합수단 (two or more "
          "means) is counted here, since most such trips mix bus and subway.",
          lambda u: part(u["commute_mode"], PUBLIC_TRANSPORT)),
    Field("car", "Drive to work", "pct", "of commuters", "neutral", "kosis_census",
          f"Commuters to work who go by car, van or truck only ({_CENSUS}).",
          lambda u: part(u["commute_mode"], ("car", "truck"))),
    Field("long_commute", "Long commute", "pct", "of commuters", "bad", "kosis_census",
          f"Commuters whose trip to work takes 60 minutes or more one way ({_CENSUS}, "
          f"KOSIS {kosis_census.ORG}/{kosis_census.BY_KEY['commute_time'].tbl}).",
          lambda u: part(u["commute_time"], LONG_COMMUTE)),
    Field("religious", "Religious", "pct", "of Korean nationals", "neutral", "kosis_census",
          f"Korean nationals who say they have a religion ({_CENSUS}, KOSIS {kosis_census.ORG}/{kosis_census.BY_KEY['religion'].tbl}).",
          lambda u: part(u["religion"], ("religious",))),
    Field("buddhist", "Buddhist", "pct", "of Korean nationals", "neutral", "kosis_census",
          f"Korean nationals who say they are Buddhist ({_CENSUS}).", lambda u: part(u["religion"], ("buddhist",))),
    Field("protestant", "Protestant", "pct", "of Korean nationals", "neutral", "kosis_census",
          f"Korean nationals who say they are Protestant ({_CENSUS}).", lambda u: part(u["religion"], ("protestant",))),
    Field("catholic", "Catholic", "pct", "of Korean nationals", "neutral", "kosis_census",
          f"Korean nationals who say they are Catholic ({_CENSUS}).", lambda u: part(u["religion"], ("catholic",))),
    Field("religion", "Largest religion", "text", None, "neutral", "kosis_census",
          f"The religion with the most followers among Buddhist, Protestant and Catholic ({_CENSUS}). In most 시군구 "
          "people without a religion outnumber all three together.",
          lambda u: largest_religion(u["religion"])),
    Field("vote_lee_jm", "Lee Jae-myung vote", "pct", "of valid votes", "neutral", "nec_election",
          f"Share of valid votes for Lee Jae-myung (Democratic Party) in the {_ELECTION}, polling stations added up to the 시군구.",
          lambda u: vote_share(u["election"], "lee_jm")),
    Field("vote_kim_ms", "Kim Moon-soo vote", "pct", "of valid votes", "neutral", "nec_election",
          f"Share of valid votes for Kim Moon-soo (People Power Party) in the {_ELECTION}.",
          lambda u: vote_share(u["election"], "kim_ms")),
    Field("vote_lee_js", "Lee Jun-seok vote", "pct", "of valid votes", "neutral", "nec_election",
          f"Share of valid votes for Lee Jun-seok (Reform Party) in the {_ELECTION}.",
          lambda u: vote_share(u["election"], "lee_js")),
    Field("vote_margin", "Presidential margin", "pct", "Lee minus Kim, of valid votes", "neutral", "nec_election",
          f"Lee Jae-myung's share of valid votes minus Kim Moon-soo's in the {_ELECTION}. "
          "Positive: Lee led; negative: Kim led.",
          lambda u: margin(u["election"])),
    Field("turnout", "Turnout", "pct", "of electors", "neutral", "nec_election",
          f"Ballots cast divided by electors in the {_ELECTION}, including early, postal and overseas ballots.",
          lambda u: share((u["election"] or {}).get("cast"), (u["election"] or {}).get("electors"))),
    _land_field("forest"), _land_field("farmland"), _land_field("developed"),
    Field("cbsa", "City", "text", None, "neutral", "kr_boundaries",
          "cities.json id of the city the 시군구 belongs to: its 특별시 or 광역시 for a 구 or 군 inside one, otherwise itself."),
    Field("cell", "Map hex", "int", None, "neutral", "mois_population",
          "A representative land hex: the one under the centre of the 시군구's residents, or the nearest land hex of "
          "its 시도. Lets a 구 smaller than a hex still be found on the map."),
]
BY_KEY = {f.key: f for f in FIELDS}


def fields() -> list[dict]:
    return [f.meta() for f in FIELDS]


def _round(v, fmt: str):
    if v is None or isinstance(v, str):
        return v
    if fmt == "pct":
        return round(v, 4)
    if fmt in ("int", "krw"):
        return round(v)
    return round(v, 3) if abs(v) < 10 else round(v, 1) if abs(v) < 1000 else round(v)


def unit_values(raw: dict) -> dict:
    """Every computed column of one unit (the columns build() fills in itself are absent)."""
    return {f.key: _round(f.value(raw), f.format) for f in FIELDS if f.value}


@dataclass(frozen=True)
class _Unit:
    id: str
    counties: tuple[str, ...]


def unit_points(bounds: dict, dong_pop: dict, proj: MapProjection) -> dict[str, dict]:
    """geoid → {x, y (map units), km2, name}: the centre of its residents and its area."""
    where = city_positions([_Unit(c["geoid"], (c["geoid"],)) for c in bounds["counties"]], bounds, dong_pop, proj)
    area: Counter = Counter()
    for d in bounds["dongs"]:
        area[d["county"]] += outline_centre([[proj(lon, lat) for lon, lat in r] for r in d["rings"]])[2]
    km2_per_unit2 = geo.km(1.0) ** 2
    return {c["geoid"]: {"x": round(where[c["geoid"]][0], 2), "y": round(where[c["geoid"]][1], 2),
                         "km2": round(area[c["geoid"]] * km2_per_unit2, 2), "name": c["name"]}
            for c in bounds["counties"]}


def land_shares(world: dict) -> list[dict]:
    """Per world county index: {key: share 0..1} over the hex samples that fall in it ({} when none does)."""
    pct, cover = world.get("pct"), world.get("cover")
    sums = [Counter() for _ in world["counties"]]
    hits: Counter = Counter()
    if pct and cover:
        for cell, s in enumerate(world["county_samples"]):
            if not s or not cover[cell] or world["owner"][cell] < 0:
                continue
            for k in s:
                if k < 0:
                    continue
                hits[k] += 1
                for key, (pkeys, _, _) in LAND.items():
                    sums[k][key] += sum(pct[p][cell] for p in pkeys)
    return [{key: round(sums[k][key] / hits[k] / 100, 4) for key in LAND} if hits[k] else {} for k in range(len(sums))]


def build() -> None:
    world = load_interim("_world")
    bounds = load_interim("kr_boundaries")
    pop_payload = load_interim_payload("mois_population")
    units = Units()
    proj, grid, owner = MapProjection(**world["projection"]), HexGrid(**world["grid"]), world["owner"]
    state_idx = {fips: k for k, fips in enumerate(world["states"])}
    abbr = {s["fips"]: s["abbr"] for s in bounds["states"]}
    by_geoid = {c["geoid"]: c for c in bounds["counties"]}
    city_of = {g: c.id for c in cities_of(bounds) for g in c.counties}
    points = unit_points(bounds, units.population["dongs"], proj)
    save_interim("_county_points", {"counties": points})
    land = land_shares(world)

    columns = [f.key for f in FIELDS]
    rows = []
    for k, geoid in enumerate(world["counties"]):
        c, p = by_geoid[geoid], points[geoid]
        v = unit_values(units.raw(geoid))
        cell = grid.cell_at(p["x"], p["y"])
        if cell < 0 or owner[cell] < 0:
            cell = nearest_land(grid, owner, max(cell, 0), p["x"], p["y"], state_idx[c["state_fips"]])
        row = {
            **v, "geoid": geoid, "name": c["name"], "state": abbr[c["state_fips"]],
            "land_km2": p["km2"] or None,
            "density": _round(share(v["population"], p["km2"]), "float"),
            **{key: land[k].get(key) for key in LAND},
            "cbsa": city_of.get(geoid), "cell": cell if cell >= 0 else None,
        }
        rows.append([row[col] for col in columns])

    write_web("counties.json", {"vintage": pop_payload["vintage"], "fields": fields(), "columns": columns, "rows": rows})
    empty = {col: sum(1 for r in rows if r[j] is None) for j, col in enumerate(columns)}
    total_km2 = sum(p["km2"] for p in points.values())
    print(f"    {len(rows)} 시군구 × {len(columns)} columns; total area {total_km2:,.0f} km²")
    gaps = ", ".join(f"{col} {n}" for col, n in empty.items() if n)
    print(f"    units without a value: {gaps or 'none'}")
