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
from ..core.text import Bi, bi, same
from ..sources import (kosis_births, kosis_census, kosis_foreign, kosis_grdp, kosis_migration, kosis_occupation,
                       mois_population, nec_election, nts_income)
from ..sources import sbiz_shops
from . import county_living
from .cities import city_positions, nearest_land, outline_centre
from .city_model import cities_of
from .growth import BASELINE_YEAR, Growth

REQUIRES = ["_world", "kr_boundaries", "mois_population", "kosis_grdp", "nts_income", "kosis_census",
            "kosis_occupation", "kosis_births", "kosis_foreign", "nec_election", "_transit", "kosis_migration", "_shops"]
REQUIRES += county_living.REQUIRES
PRODUCES = ["counties.json", "_county_points"]

ELDER_FROM = 65
YOUNG_WOMEN = (20, 39)
CHILD_UNDER = 15
LONG_COMMUTE = ("60_89", "90_119", "120_plus")
DEGREE_LEVELS = ("university", "masters", "doctorate")
PUBLIC_TRANSPORT = ("bus", "coach", "subway", "rail", "mixed")
MAJOR_RELIGIONS = ("buddhist", "protestant", "catholic")
RELIGION_NAMES = {"buddhist": bi("Buddhist", "불교"), "protestant": bi("Protestant", "개신교"),
                  "catholic": bi("Catholic", "천주교")}
LEADERS = ("lee_jm", "kim_ms")  # the two leading candidates the margin compares
LAND = {  # output key → (world pct keys, label, what it is)
    "forest": (("forest",), bi("Forest", "산림"), bi("forest", "산림")),
    "farmland": (("crop", "pasture"), bi("Farmland", "농경지"), bi("cropland or pasture", "농경지나 목초지")),
    "developed": (("developed",), bi("Built-up", "시가지"), bi("urban and built-up land", "시가화 건조지역")),
}

_MONTH = f"{mois_population.MONTH[0]}-{mois_population.MONTH[1]:02d}"
_POP = same(f"행정안전부 주민등록 인구통계, {_MONTH}")
_CENSUS = bi(f"인구주택총조사 {kosis_census.YEAR}, 20% sample", f"인구주택총조사 {kosis_census.YEAR}년, 20% 표본")
_ELECTION = bi(f"{nec_election.ELECTION} ({nec_election.DATE})", f"제21대 대통령선거({nec_election.DATE})")
_OCC = bi(f"{kosis_occupation.PERIOD_LABEL}, 지역별고용조사, KOSIS {kosis_occupation.ORG}/{kosis_occupation.TABLE}",
          f"지역별고용조사 {kosis_occupation.PERIOD_LABEL_KO}, KOSIS {kosis_occupation.ORG}/{kosis_occupation.TABLE}")
# Shares, ratios and per-resident figures are koreaciv's arithmetic on the cited table, and say so: the KOSIS
# terms ask that derived figures are not presented as the agency's own.
_OURS = bi("Computed by koreaciv.", "koreaciv가 계산한 값입니다.")


def _table(key: str) -> str:
    return f"KOSIS {kosis_census.ORG}/{kosis_census.BY_KEY[key].tbl}"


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
        self.transit = load_interim("_transit")["counties"]
        self.migration = migration_by_unit(load_interim("kosis_migration"))
        self.shops = shops_by_unit(load_interim("_shops"))
        self.living = county_living.Living()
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
            "transit": self.transit.get(geoid),
            "migration": self.migration.get(geoid),
            "shops": self.shops.get(geoid),
            **self.living.raw(geoid),
        }


def shops_by_unit(shops: dict) -> dict[str, dict]:
    """geoid → {kind: shops whose coordinates fall in the 시군구} (the `_shops` interim); 0 where a kind has none."""
    units = {g for rec in shops["kinds"].values() for g in rec["counties"]}
    return {g: {key: rec["counties"].get(g, 0) for key, rec in shops["kinds"].items()} for g in units}


def migration_by_unit(mig: dict) -> dict[str, dict]:
    """geoid → {arrivals, departures}: movers from and to OTHER 시군구 in the year (kosis_migration interim).
    The table's totals include moves inside the unit, which are no migration into or out of it."""
    inside = {g: mig["matrix"][k][k] for k, g in enumerate(mig["units"])}
    return {g: {"arrivals": mig["arrivals"][g] - inside[g], "departures": mig["departures"][g] - inside[g]}
            for g in mig["units"]}


def per_1000(u: dict, sign_in: int, sign_out: int) -> float | None:
    """(sign_in × arrivals + sign_out × departures) per 1,000 residents of the unit."""
    m = u.get("migration")
    if not m or not u["population"]:
        return None
    return (sign_in * m["arrivals"] + sign_out * m["departures"]) / u["population"] * 1000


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
    label: Bi
    format: str
    unit: Bi | None
    higher_is: str
    source: str
    description: Bi
    value: Callable[[dict], object] | None = None  # from Units.raw(); None = filled in by build()

    def meta(self) -> dict:
        return {"key": self.key, "label": self.label, "format": self.format, "unit": self.unit,
                "higher_is": self.higher_is, "source": self.source, "description": self.description}


_OF_LAND = bi("share of land", "육지 대비 비율")
_OF_RESIDENTS = bi("of residents", "주민등록인구 대비")
_OF_COMMUTERS = bi("of commuters", "통근 인구 대비")
_OF_NATIONALS = bi("of Korean nationals", "내국인 대비")
_OF_VALID = bi("of valid votes", "유효투표 대비")
_OF_EMPLOYED = bi("of employed residents", "취업자 대비")
_PEOPLE_KM2 = bi("people / km²", "명/km²")


_MOVES = bi(
    f"Registered moves (전입신고) during {kosis_migration.YEAR}, KOSIS {kosis_migration.ORG}/{kosis_migration.TABLE}: "
    "a year's flow, not a count of who lives there.",
    f"{kosis_migration.YEAR}년 한 해 동안 신고된 전입(전입신고)이며 KOSIS {kosis_migration.ORG}/{kosis_migration.TABLE} "
    "기준입니다. 한 해의 흐름이지 거주 인구를 센 값이 아닙니다.")
_PER_1000 = bi("per 1,000 residents", "주민 1,000명당")


def _shop_fields() -> list[Field]:
    """Two columns per kind of shop: the count in the 시군구 and the count per 1,000 registered residents."""
    out = []
    for kind in sbiz_shops.KINDS:
        key = kind.key
        counted = bi(
            f"Business locations on the register of 소상공인시장진흥공단 상가(상권)정보 whose coordinates fall in the 시군구: "
            f"{kind.classes.en}. {_OURS.en} A register at the end of one quarter, not a census of open shops; the "
            "quarter is in the Almanac. The file's own 시군구 codes follow a later administrative map and are not used.",
            f"소상공인시장진흥공단 상가(상권)정보 등록부에서 좌표가 시군구 안에 놓인 업소 수입니다. 대상은 {kind.classes.ko}. "
            f"{_OURS.ko} 한 분기 말 등록부이며 영업 중인 가게의 전수조사가 아닙니다. 기준 분기는 자료 출처에 있습니다. "
            "파일의 시군구 코드는 이후 행정구역 기준이라 쓰지 않았습니다.")
        out.append(Field(key, kind.name, "int", bi("shops", "곳"), "neutral", "sbiz_shops", counted,
                         lambda u, key=key: (u.get("shops") or {}).get(key)))
        out.append(Field(f"{key}_per_1000", kind.name + bi(" per 1,000", " (1,000명당)"), "float", _PER_1000, "neutral",
                         "sbiz_shops", bi(
            f"{kind.name.en} in the 시군구 per 1,000 registered residents ({_POP.en}). {_OURS.en} Residents are "
            "counted where they are registered: visitors, soldiers and commuters are not among them, so resorts, "
            "garrison towns and office districts read high.",
            f"시군구의 {kind.name.ko} 수를 주민등록인구 1,000명당으로 나타냈습니다({_POP.ko}). {_OURS.ko} 주민은 주민등록지 "
            "기준이라 관광객, 군인, 통근자는 들어 있지 않으며, 그래서 관광지, 군부대 주변, 업무지구는 높게 나옵니다."),
                         lambda u, key=key: share((u.get("shops") or {}).get(key), u["population"] / 1000 if u["population"] else None)))
    return out


def _migration_fields() -> list[Field]:
    year = kosis_migration.YEAR
    return [
        Field("net_migration", bi("Net migration", "순이동률"), "float", _PER_1000, "neutral", "kosis_migration", bi(
            f"People who moved in from another 시군구 minus people who moved out to one in {year}, per 1,000 "
            f"registered residents ({_POP.en}). {_MOVES.en} {_OURS.en} Positive: more arrived than left. In a small "
            "군 a few hundred registrations move the rate.",
            f"{year}년에 다른 시군구에서 전입한 사람에서 다른 시군구로 전출한 사람을 뺀 값을 주민등록인구 1,000명당으로 "
            f"나타냈습니다({_POP.ko}). {_MOVES.ko} {_OURS.ko} 양수면 떠난 사람보다 들어온 사람이 많은 곳입니다. 작은 "
            "군에서는 전입신고 수백 건으로도 값이 크게 달라집니다."),
            lambda u: per_1000(u, 1, -1)),
        Field("in_migration", bi("Arrivals", "전입률"), "float", _PER_1000, "neutral", "kosis_migration", bi(
            f"People who moved in from another 시군구 in {year}, per 1,000 registered residents ({_POP.en}). Moves "
            f"inside the 시군구 are left out. {_MOVES.en} {_OURS.en}",
            f"{year}년에 다른 시군구에서 전입한 사람 수를 주민등록인구 1,000명당으로 나타냈습니다({_POP.ko}). 시군구 "
            f"안에서 옮긴 이동은 뺐습니다. {_MOVES.ko} {_OURS.ko}"),
            lambda u: per_1000(u, 1, 0)),
        Field("out_migration", bi("Departures", "전출률"), "float", _PER_1000, "neutral", "kosis_migration", bi(
            f"People who moved out to another 시군구 in {year}, per 1,000 registered residents ({_POP.en}). Moves "
            f"inside the 시군구 are left out. {_MOVES.en} {_OURS.en}",
            f"{year}년에 다른 시군구로 전출한 사람 수를 주민등록인구 1,000명당으로 나타냈습니다({_POP.ko}). 시군구 "
            f"안에서 옮긴 이동은 뺐습니다. {_MOVES.ko} {_OURS.ko}"),
            lambda u: per_1000(u, 0, 1)),
    ]


def _land_field(key: str) -> Field:
    _, label, what = LAND[key]
    return Field(key, label, "pct", _OF_LAND, "neutral", "modis_landcover", bi(
        f"Share of the 시군구's land that is {what.en} (MODIS land cover, 500 m), averaged over the hex samples that "
        f"fall in it. {_OURS.en} Null for a 구 too small for any sample.",
        f"시군구 육지 가운데 {what.ko}의 비율입니다(MODIS 토지피복, 500 m). 그 시군구에 든 육각형 표본의 평균이며 "
        f"{_OURS.ko} 너무 작아 표본이 하나도 들지 않는 구는 값이 없습니다."))


def _religion_field(key: str) -> Field:
    name = RELIGION_NAMES[key]
    return Field(key, name, "pct", _OF_NATIONALS, "neutral", "kosis_census", bi(
        f"Korean nationals who say they are {name.en} ({_CENSUS.en}).",
        f"종교가 {name.ko}라고 답한 내국인의 비율입니다({_CENSUS.ko})."),
        lambda u: part(u["religion"], (key,)))


def _vote_field(key: str, en: str, ko: str, party_en: str, party_ko: str) -> Field:
    return Field(f"vote_{key}", bi(f"{en} vote", f"{ko} 득표율"), "pct", _OF_VALID, "neutral", "nec_election", bi(
        f"Share of valid votes for {en} ({party_en}) in the {_ELECTION.en}, polling stations added up to the 시군구.",
        f"{_ELECTION.ko}에서 {ko} 후보({party_ko})가 얻은 유효투표 비율입니다. 투표구를 시군구 단위로 koreaciv가 합산했습니다."),
        lambda u: vote_share(u["election"], key))


FIELDS = [
    Field("geoid", bi("Code", "코드"), "text", None, "neutral", "kr_boundaries", bi(
        "행정안전부 5-digit 시군구 code on the 2025-12-31 map (a 시 with 일반구 is one unit).",
        "2025-12-31 기준 행정안전부 시군구 코드 5자리입니다(일반구가 있는 시는 한 단위입니다).")),
    Field("name", same("시군구"), "text", None, "neutral", "kr_boundaries",
          bi("Name of the 시, 군 or 구.", "시, 군, 구의 이름입니다.")),
    Field("state", same("시도"), "text", None, "neutral", "kr_boundaries",
          bi("The 시도 it belongs to, short form.", "소속 시도의 약칭입니다.")),
    Field("population", bi("Population", "인구"), "int", bi("people", "명"), "neutral", "mois_population", bi(
        f"Registered residents ({_POP.en}). Korean nationals at their registered address; foreign residents are not counted.",
        f"주민등록인구입니다({_POP.ko}). 주민등록지 기준 내국인이며 외국인은 포함하지 않습니다."),
        lambda u: u["population"]),
    Field("land_km2", bi("Area", "면적"), "km2", same("km²"), "neutral", "kr_boundaries", bi(
        "Area of the 시군구 in km², from its 행정동 outlines (vuski/admdongkor 2025-12-31) on an equal-area projection. "
        f"{_OURS.en} The outlines follow the coast, so tidal flats and reclaimed land can differ from the official "
        "cadastral area.",
        "시군구의 면적(km²)입니다. 행정동 경계(vuski/admdongkor 2025-12-31)를 정적 도법에 놓고 잰 값으로 "
        f"{_OURS.ko} 경계가 해안선을 따르므로 갯벌과 매립지에서는 공식 지적 면적과 다를 수 있습니다.")),
    Field("density", bi("Density", "인구밀도"), "float", _PEOPLE_KM2, "neutral", "mois_population", bi(
        f"Registered residents per km² of the 시군구's area. {_OURS.en}",
        f"시군구 면적 1 km²당 주민등록인구입니다. {_OURS.ko}")),
    Field("growth", bi("Population change", "인구 증감"), "pct",
          bi(f"{BASELINE_YEAR} to {mois_population.MONTH[0]}", f"{BASELINE_YEAR}~{mois_population.MONTH[0]}년"),
          "neutral", "mois_population", bi(
        f"Change in registered residents from December {BASELINE_YEAR} to December {mois_population.MONTH[0]}, on "
        f"today's borders. {_OURS.en}",
        f"{BASELINE_YEAR}년 12월부터 {mois_population.MONTH[0]}년 12월까지 주민등록인구의 증감률입니다. 현재 행정구역 "
        f"기준이며 {_OURS.ko}"),
        lambda u: u["growth"]),
    Field("elderly", bi("Aged 65+", "65세 이상"), "pct", _OF_RESIDENTS, "neutral", "mois_population", bi(
        f"Share of registered residents aged 65 and over ({_POP.en}, five-year bands). {_OURS.en}",
        f"주민등록인구 가운데 65세 이상의 비율입니다({_POP.ko}, 5세 단위 연령대). {_OURS.ko}"),
        lambda u: share(u["elders"], u["population"])),
    Field("children", bi("Under 15", "15세 미만"), "pct", _OF_RESIDENTS, "neutral", "mois_population", bi(
        f"Share of registered residents under 15 ({_POP.en}, five-year bands). {_OURS.en}",
        f"주민등록인구 가운데 15세 미만의 비율입니다({_POP.ko}, 5세 단위 연령대). {_OURS.ko}"),
        lambda u: share(u["children"], u["population"])),
    Field("extinction_risk", bi("Extinction-risk index", "소멸위험지수"), "float",
          bi("women 20-39 per resident 65+", "65세 이상 인구 대비 20-39세 여성"), "good", "mois_population", bi(
        "소멸위험지수: registered women aged 20 to 39 divided by registered residents aged 65 and over "
        f"({_POP.en}). Under 0.5 a 시군구 is called at risk of extinction (소멸위험지역), under 0.2 at high risk "
        "(the index of 한국고용정보원, 2016). Lower is worse. Computed by koreaciv from the resident counts: not the "
        "institute's published figure.",
        f"소멸위험지수는 20~39세 여성 주민등록인구를 65세 이상 주민등록인구로 나눈 값입니다({_POP.ko}). 0.5 미만이면 "
        "소멸위험지역, 0.2 미만이면 소멸고위험지역으로 부릅니다(한국고용정보원 지수, 2016). 낮을수록 위험합니다. "
        "koreaciv가 주민등록인구로 계산한 값이며 한국고용정보원이 공표한 수치가 아닙니다."),
        lambda u: extinction_risk(u["young_women"], u["elders"])),
    Field("fertility", bi("Fertility rate", "합계출산율"), "float", bi("children per woman", "여성 1명당 자녀 수"),
          "good", "kosis_births", bi(
        f"Total fertility rate in {kosis_births.YEAR}: the children a woman would have over her life at the year's "
        f"age-specific birth rates (KOSIS {kosis_births.ORG}/{kosis_births.TABLE}). In a small 군 a few dozen births move it.",
        f"{kosis_births.YEAR}년 합계출산율입니다. 여성 한 명이 그해의 연령별 출산율대로 평생 낳을 것으로 기대되는 자녀 "
        f"수입니다(KOSIS {kosis_births.ORG}/{kosis_births.TABLE}). 작은 군에서는 출생아 수십 명 차이로도 값이 달라집니다."),
        lambda u: u["fertility"]),
    Field("foreign", bi("Foreign residents", "외국인주민"), "pct", bi("of census population", "총조사 인구 대비"),
          "neutral", "kosis_foreign", bi(
        f"외국인주민 in November {kosis_foreign.YEAR} (foreign nationals staying 90 days or more, naturalised citizens and "
        f"their children) divided by the census population in the same table (KOSIS {kosis_foreign.ORG}/{kosis_foreign.TABLE}). "
        f"{_OURS.en} Not published for 여주시 and 당진시 through this route.",
        f"{kosis_foreign.YEAR}년 11월 외국인주민(90일 넘게 머무는 외국 국적자, 귀화자, 그 자녀)을 같은 표의 총조사 인구로 "
        f"나눈 비율입니다(KOSIS {kosis_foreign.ORG}/{kosis_foreign.TABLE}). {_OURS.ko} 여주시와 당진시는 이 경로로 "
        "공표되지 않습니다."),
        lambda u: share((u["foreign"] or {}).get("foreign"), (u["foreign"] or {}).get("population"))),
    *_migration_fields(),
    Field("gdp", bi("GRDP", "지역내총생산"), "krw", bi("won", "원"), "neutral", "kosis_grdp", bi(
        f"Gross regional domestic product in {kosis_grdp.YEAR} at current prices, counted where the work is done "
        "(the provincial 시군구 GRDP tables on KOSIS).",
        f"{kosis_grdp.YEAR}년 지역내총생산(당해년가격)이며 생산이 이루어진 곳 기준입니다(KOSIS의 시도별 시군구 "
        "지역내총생산 표)."),
        lambda u: u["grdp"]),
    Field("gdp_per_capita", bi("GRDP per resident", "1인당 지역내총생산"), "krw",
          bi("won per resident", "주민 1인당 원"), "neutral", "kosis_grdp", bi(
        f"GRDP {kosis_grdp.YEAR} divided by registered residents. {_OURS.en} Output is counted at the workplace and "
        "residents at home, so a 구 full of offices or a 군 with one large plant reads far above what its residents earn.",
        f"{kosis_grdp.YEAR}년 지역내총생산을 주민등록인구로 나눈 값입니다. {_OURS.ko} 생산은 일터 기준이고 인구는 "
        "거주지 기준이어서, 사무실이 몰린 구나 큰 공장 하나가 있는 군은 주민 소득보다 훨씬 높게 나옵니다."),
        lambda u: share(u["grdp"], u["population"])),
    Field("income", bi("Wage income", "근로소득"), "krw", bi("won per employee", "근로자 1인당 원"), "good",
          "nts_income", bi(
        f"1인당 평균 총급여 {nts_income.YEAR}: the taxable pay (총급여, 과세대상근로소득) of employees whose income tax "
        "was settled at year end, divided by everyone who settled, by where they live (국세청 근로소득 연말정산, KOSIS "
        f"{nts_income.ORG}/{nts_income.TABLE}). {_OURS.en} Non-taxable allowances are left out, as in 국세청's own "
        "average. Employees only: the self-employed and people without earned income are not in it, so this is not "
        "household income. People who worked part of the year count with what they earned in it, which pulls the "
        "average below a full year's pay.",
        f"{nts_income.YEAR}년 귀속 1인당 평균 총급여입니다. 근로소득 연말정산 신고자의 총급여(과세대상근로소득)를 신고 "
        f"인원으로 나눈 값이며 주소지 기준입니다(국세청 근로소득 연말정산, KOSIS {nts_income.ORG}/{nts_income.TABLE}). "
        f"{_OURS.ko} 국세청이 발표하는 평균과 같이 비과세소득은 넣지 않았습니다. 근로자만 집계하므로 자영업자와 "
        "근로소득이 없는 사람은 빠져 있고 가구소득이 아닙니다. 한 해의 일부만 일한 사람은 그 기간의 급여로 집계되어 "
        "평균이 1년치 급여보다 낮게 나옵니다."),
        lambda u: nts_income.average_pay(u["income"])),
    Field("bachelors", bi("Degrees", "대졸 이상"), "pct", bi("of people 15+", "15세 이상 인구 대비"), "good",
          "kosis_census", bi(
        f"Share of people aged 15 and over whose highest school is a four-year university or graduate school "
        f"({_CENSUS.en}, {_table('education')}). {_OURS.en} The census counts the level attended, so students "
        "still enrolled are included.",
        f"15세 이상 인구 가운데 교육 정도가 4년제 대학교나 대학원인 사람의 비율입니다({_CENSUS.ko}, "
        f"{_table('education')}). {_OURS.ko} 총조사는 다닌 학교 급을 기준으로 하므로 재학생도 포함됩니다."),
        lambda u: part(u["education"], DEGREE_LEVELS)),
    Field("professionals", bi("Managers & professionals", "관리자, 전문가"), "pct", _OF_EMPLOYED, "neutral",
          "kosis_occupation", bi(
        f"Managers, professionals and associate professionals among employed residents ({_OCC.en}). {_OURS.en} "
        "Published in thousands: coarse for a small 군.",
        f"취업자 가운데 관리자, 전문가 및 관련 종사자의 비율입니다({_OCC.ko}). {_OURS.ko} 천 명 단위로 공표되어 작은 "
        "군에서는 값이 거칩니다."),
        lambda u: part(u["occupation"], ("professional",))),
    Field("farmers", bi("Farm & fishery workers", "농림어업 숙련 종사자"), "pct", _OF_EMPLOYED, "neutral",
          "kosis_occupation", bi(
        f"Skilled farm, forestry and fishery workers among employed residents ({_OCC.en}). {_OURS.en} Published in thousands.",
        f"취업자 가운데 농림어업 숙련 종사자의 비율입니다({_OCC.ko}). {_OURS.ko} 천 명 단위로 공표됩니다."),
        lambda u: part(u["occupation"], ("farming",))),
    Field("transit", bi("Public transport", "대중교통"), "pct", _OF_COMMUTERS, "neutral", "kosis_census", bi(
        f"Commuters to work who use a bus, the subway or rail, alone or combined with another means ({_CENSUS.en}, "
        f"{_table('commute_mode')}). {_OURS.en} The census's 복합수단 (two or more means) is counted here, since most "
        "such trips mix bus and subway.",
        f"통근 인구 가운데 버스, 지하철, 철도를 단독으로 또는 다른 수단과 함께 이용하는 사람의 비율입니다({_CENSUS.ko}, "
        f"{_table('commute_mode')}). {_OURS.ko} 총조사의 복합수단(둘 이상의 수단)도 여기에 넣었습니다. 복합수단 통근은 "
        "대부분 버스와 지하철을 함께 타기 때문입니다."),
        lambda u: part(u["commute_mode"], PUBLIC_TRANSPORT)),
    Field("car", bi("Drive to work", "승용차 통근"), "pct", _OF_COMMUTERS, "neutral", "kosis_census", bi(
        f"Commuters to work who go by car, van or truck only ({_CENSUS.en}). {_OURS.en}",
        f"통근 인구 가운데 승용차, 승합차, 화물차만 이용하는 사람의 비율입니다({_CENSUS.ko}). {_OURS.ko}"),
        lambda u: part(u["commute_mode"], ("car", "truck"))),
    Field("long_commute", bi("Long commute", "장거리 통근"), "pct", _OF_COMMUTERS, "bad", "kosis_census", bi(
        f"Commuters whose trip to work takes 60 minutes or more one way ({_CENSUS.en}, {_table('commute_time')}). {_OURS.en}",
        f"통근 인구 가운데 편도 통근 시간이 60분 이상인 사람의 비율입니다({_CENSUS.ko}, {_table('commute_time')}). {_OURS.ko}"),
        lambda u: part(u["commute_time"], LONG_COMMUTE)),
    Field("religious", bi("Religious", "종교 인구"), "pct", _OF_NATIONALS, "neutral", "kosis_census", bi(
        f"Korean nationals who say they have a religion ({_CENSUS.en}, {_table('religion')}). {_OURS.en}",
        f"종교가 있다고 답한 내국인의 비율입니다({_CENSUS.ko}, {_table('religion')}). {_OURS.ko}"),
        lambda u: part(u["religion"], ("religious",))),
    _religion_field("buddhist"), _religion_field("protestant"), _religion_field("catholic"),
    Field("religion", bi("Largest religion", "최대 종교"), "text", None, "neutral", "kosis_census", bi(
        f"The religion with the most followers among Buddhist, Protestant and Catholic ({_CENSUS.en}). In most 시군구 "
        "people without a religion outnumber all three together.",
        f"불교, 개신교, 천주교 가운데 신자가 가장 많은 종교입니다({_CENSUS.ko}). 대부분의 시군구에서는 종교가 없는 사람이 "
        "셋을 합친 것보다 많습니다."),
        lambda u: largest_religion(u["religion"])),
    _vote_field("lee_jm", "Lee Jae-myung", "이재명", "Democratic Party", "더불어민주당"),
    _vote_field("kim_ms", "Kim Moon-soo", "김문수", "People Power Party", "국민의힘"),
    _vote_field("lee_js", "Lee Jun-seok", "이준석", "Reform Party", "개혁신당"),
    Field("vote_margin", bi("Presidential margin", "대통령선거 득표율 차"), "pct",
          bi("Lee minus Kim, of valid votes", "이재명 득표율에서 김문수 득표율을 뺀 값"), "neutral", "nec_election", bi(
        f"Lee Jae-myung's share of valid votes minus Kim Moon-soo's in the {_ELECTION.en}. {_OURS.en} "
        "Positive: Lee led; negative: Kim led.",
        f"{_ELECTION.ko}에서 이재명 후보의 유효투표 득표율에서 김문수 후보의 득표율을 뺀 값입니다. {_OURS.ko} "
        "양수면 이재명 후보가, 음수면 김문수 후보가 앞선 곳입니다."),
        lambda u: margin(u["election"])),
    Field("turnout", bi("Turnout", "투표율"), "pct", bi("of electors", "선거인수 대비"), "neutral", "nec_election", bi(
        f"Ballots cast divided by electors in the {_ELECTION.en}, including early, postal and overseas ballots. {_OURS.en}",
        f"{_ELECTION.ko}의 투표수를 선거인수로 나눈 값입니다. 사전투표, 거소투표, 재외투표를 포함하며 {_OURS.ko}"),
        lambda u: share((u["election"] or {}).get("cast"), (u["election"] or {}).get("electors"))),
    Field("subway_stations", bi("Subway stations", "지하철역"), "int", bi("stations", "개"), "neutral", "osm_subway", bi(
        "Subway, light-rail and commuter-rail stations whose point falls in the 시군구 (transit.json: a transfer "
        f"station counts once). {_OURS.en} Zero outside the six metro regions.",
        f"시군구 안에 점이 놓인 지하철, 경전철, 광역전철 역의 수입니다(transit.json 기준, 환승역은 한 번만 셉니다). {_OURS.ko} "
        "도시철도가 있는 여섯 권역 밖에서는 0입니다."),
        lambda u: (u.get("transit") or {}).get("stations", 0)),
    Field("subway_boardings", bi("Subway boardings per resident", "주민 1인당 지하철 승차"), "float",
          bi("boardings a day per resident", "주민 1명당 하루 승차"), "neutral", "seoul_subway_card", bi(
        "Boardings a day at the 시군구's stations divided by its registered residents: riders who enter there, "
        f"wherever they live, so office districts read far above 1. {_OURS.en} From the operators' station files "
        "(the Seoul card files, Korail, and the 부산, 대구, 광주, 대전, 인천 and 용인 operators), each over its own "
        "period. Stations without a file (신분당선, 김포골드라인, 의정부경전철, GTX-A, 부산김해경전철) add nothing, so a "
        "시군구 served by them reads low. Null where no station has a figure.",
        f"시군구 안 역의 하루 승차 인원을 주민등록인구로 나눈 값입니다. 사는 곳과 관계없이 그 역에서 타는 사람을 세므로 "
        f"업무지구는 1을 크게 넘습니다. {_OURS.ko} 운영기관의 역별 파일(서울 교통카드, 한국철도공사, 부산, 대구, 광주, 대전, "
        "인천, 용인)을 각 파일의 기간대로 썼습니다. 파일이 없는 역(신분당선, 김포골드라인, 의정부경전철, GTX-A, "
        "부산김해경전철)은 더해지지 않아 그런 역이 있는 시군구는 낮게 나옵니다. 수치가 있는 역이 없으면 값이 없습니다."),
        lambda u: share(u["transit"]["on"], u["population"]) if (u.get("transit") or {}).get("counted") else None),
    *_shop_fields(),
    *county_living.fields(Field, _POP),
    _land_field("forest"), _land_field("farmland"), _land_field("developed"),
    Field("cbsa", bi("City", "도시"), "text", None, "neutral", "kr_boundaries", bi(
        "cities.json id of the city the 시군구 belongs to: its 특별시 or 광역시 for a 구 or 군 inside one, otherwise itself.",
        "시군구가 속한 도시의 cities.json id입니다. 특별시나 광역시 안의 구와 군은 그 시이고, 그 밖에는 자기 자신입니다.")),
    Field("cell", bi("Map hex", "지도 육각형"), "int", None, "neutral", "mois_population", bi(
        "A representative land hex: the one under the centre of the 시군구's residents, or the nearest land hex of "
        "its 시도. Lets a 구 smaller than a hex still be found on the map.",
        "시군구를 대표하는 육지 육각형입니다. 주민 중심점이 놓인 육각형이며, 그곳이 육지가 아니면 소속 시도의 가장 "
        "가까운 육지 육각형입니다. 육각형보다 작은 구도 지도에서 찾을 수 있게 해 줍니다.")),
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

    meta = fields()
    for j, f in enumerate(meta):
        f["coverage"] = county_living.coverage([r[j] for r in rows])
    write_web("counties.json", {"vintage": pop_payload["vintage"], "fields": meta, "columns": columns, "rows": rows})
    empty = {col: sum(1 for r in rows if r[j] is None) for j, col in enumerate(columns)}
    total_km2 = sum(p["km2"] for p in points.values())
    print(f"    {len(rows)} 시군구 × {len(columns)} columns; total area {total_km2:,.0f} km²")
    gaps = ", ".join(f"{col} {n}" for col, n in empty.items() if n)
    print(f"    units without a value: {gaps or 'none'}")
