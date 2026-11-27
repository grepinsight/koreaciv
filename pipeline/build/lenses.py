"""Lenses = per-hex map overlays.

Residents come per hex from build/residents.py: each 읍면동's registered residents divided among the hexes it
touches, shaped by the WorldPop grid. Three lenses are computed from the hex's own people: density (residents ÷
the hex's land km²), the share aged 65 and over, and the extinction-risk index. A lens of any other 시군구
measure is the mean of the 시군구 in the hex, weighted by the residents each has there. Shop lenses count the
shops of build/shops.py in the hex, or divide them by its residents. Land lenses come from land cover.

The 시군구 values, their units and their descriptions are the columns of counties.py: a lens and its
Explorer column are one definition.

lenses.json holds every lens as one value per map cell. lenses2.json holds the same lenses compactly: land
cells only, whole numbers scaled by a factor (see docs/DATA_CONTRACTS.md).
"""

from __future__ import annotations

import math
from collections import Counter

from ..core import geo
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, load_interim_payload, write_web
from ..core.text import bi, join
from ..sources import sbiz_shops, worldpop
from . import counties as county_table

REQUIRES = ["_world", "_residents", "_shops", "mois_population", "kosis_grdp", "nts_income", "kosis_census",
            "kosis_occupation", "kosis_births", "kosis_foreign", "nec_election", "_transit", "kosis_migration"]
PRODUCES = ["lenses.json", "lenses2.json"]

GROUPS = [
    {"id": "people", "name": bi("People", "인구")},
    {"id": "prosperity", "name": bi("Prosperity", "번영")},
    {"id": "knowledge", "name": bi("Knowledge", "지식")},
    {"id": "life", "name": bi("Daily life", "일상")},
    {"id": "shops", "name": bi("Shops", "가게")},
    {"id": "faith", "name": bi("Faith", "신앙")},
    {"id": "politics", "name": bi("Politics", "정치")},
    {"id": "land", "name": bi("Land", "국토")},
]
PERCENTILES = (0.02, 0.98)
DOMAIN_NOTE = bi("Colours span the 2nd to 98th percentile of hexes; values beyond are drawn at the end colours.",
                 "색상 범위는 육각형 값의 2~98 백분위입니다. 범위를 벗어난 값은 양 끝 색으로 칠합니다.")
SYMMETRIC_NOTE = bi("Colours are centred on zero and reach the 98th percentile of hexes on either side.",
                    "색상은 0을 가운데 두고 양쪽으로 육각형 값의 98 백분위까지 펼칩니다.")
RATIO_FLOOR = 100  # residents: a hex with fewer shows no ratio of its own people
DENSEST = 20  # check(): the densest hexes must all be in the big cities
URBAN_SIDO = {"서울", "경기", "인천", "부산", "대구"}
MOUNTAIN_SIDO, SPARSE_PER_KM2 = "강원", 5
PER_THOUSAND = 1000
MAX_FACTOR_DIGITS = 4
SHAPE_NOTE = bi(
    f"Counts are official per 읍면동. Where people live inside a 읍면동 follows the WorldPop {worldpop.YEAR} grid, a model.",
    f"인구는 읍면동별 공식 집계입니다. 읍면동 안에서 어디에 사는지는 WorldPop {worldpop.YEAR}년 격자(모형)를 따랐습니다.")
FLOOR_NOTE = bi(f"A hex with fewer than {RATIO_FLOOR} residents shows no value.",
                f"주민이 {RATIO_FLOOR}명에 못 미치는 육각형에는 값을 표시하지 않습니다.")
HEX_OWN = bi(
    "A hex shows the ratio of its own residents: each 읍면동's count is divided among the hexes it touches the way "
    "the Population lens divides its residents, and the hex adds up its parts before dividing. Computed by "
    f"koreaciv. A small 읍면동 makes a noisy ratio, and under {RATIO_FLOOR} residents the hex shows nothing.",
    "육각형 값은 그 육각형 주민만으로 낸 비율입니다. 읍면동별 인원을 인구 렌즈와 같은 방식으로 육각형에 나눈 뒤, "
    f"육각형 안에서 합쳐 koreaciv가 나누어 계산했습니다. 작은 읍면동은 비율이 크게 흔들리며, 주민이 {RATIO_FLOOR}명에 "
    "못 미치는 육각형에는 값을 표시하지 않습니다.")
HEX_MEAN = bi("A hex shows the mean of the 시군구 in it, weighted by the residents of each that the hex holds.",
              "육각형 값은 그 안에 든 시군구의 평균이며, 육각형에 든 각 시군구 주민 수로 가중해 koreaciv가 계산합니다.")
SAMPLE_NOTE = bi("A 20% census sample: a small 군's figure carries sampling error.",
                 "총조사 20% 표본 결과라서 작은 군의 값에는 표본오차가 있습니다.")
THOUSANDS_NOTE = bi("Published in thousands of workers: coarse in a small 군.",
                    "천 명 단위로 공표되어 작은 군에서는 값이 거칩니다.")
# Diverging ramps read from one dark end through a pale middle to the other dark end.
SHRINK_GROW = ["#7a1f2b", "#c2463d", "#e8a07a", "#efe6d2", "#8fcbb8", "#2e9c8a", "#0f5e57"]
RISK = ["#5c0f1e", "#b0362f", "#e58a5a", "#f1e3c4", "#8cc7b4", "#2f9486", "#0f5e57"]
RED_BLUE = ["#8f1d1d", "#d9443a", "#f0a79c", "#f1eee6", "#a3bdf0", "#3b6fd4", "#1b3f94"]
RELIGION_COLORS = {"buddhist": "#d9a13a", "protestant": "#4f7cc0", "catholic": "#a15bc4"}


def nice(v: float, up: bool) -> float:
    """v rounded outward (up or down) to 2 significant digits."""
    if v == 0:
        return 0
    mag = 10 ** (math.floor(math.log10(abs(v))) - 1)
    return round((math.ceil if up else math.floor)(v / mag) * mag, 10)


def percentile_domain(values: list, log: bool) -> list[float] | None:
    """[2nd, 98th] percentile of the non-null hex values, rounded outward; positive values only on a log scale."""
    vals = sorted(v for v in values if v is not None and (v > 0 or not log))
    if not vals:
        return None
    lo, hi = vals[int(PERCENTILES[0] * (len(vals) - 1))], vals[int(PERCENTILES[1] * (len(vals) - 1))]
    lo, hi = nice(lo, False), nice(hi, True)
    return [lo, hi] if hi > lo else [lo, nice(vals[-1], True)]


def symmetric_domain(values: list) -> list[float] | None:
    """[-m, m], m the 98th percentile of |value| rounded outward: zero sits in the middle of the ramp."""
    vals = sorted(abs(v) for v in values if v is not None)
    if not vals:
        return None
    m = nice(vals[int(PERCENTILES[1] * (len(vals) - 1))], True) or nice(vals[-1], True) or 1
    return [-m, m]


def _lens(key, group, name, icon, emoji, scale, ramp, *, lens_id=None, domain=None, note=None, how=None):
    """A lens over one counties.py column. `domain`: None (percentiles), "symmetric", or a fixed [lo, hi]."""
    return {"key": key, "id": lens_id or key, "group": group, "name": name, "icon": icon, "emoji": emoji,
            "scale": scale, "ramp": ramp, "domain": domain, "note": note, "how": how}


COUNTY_LENSES = [
    _lens("elderly", "people", bi("Aged 65+", "65세 이상"), "l-age", "🎂", "linear",
          ["#00224e", "#35456c", "#666970", "#948e77", "#c8b866", "#fee838"], note=FLOOR_NOTE),
    _lens("extinction_risk", "people", bi("Extinction risk", "소멸위험"), "l-extinction", "🕯️", "linear", RISK,
          domain=[0.0, 1.0],
          note=join([bi("Under 0.5: at risk of extinction (소멸위험지역). Under 0.2: at high risk. The scale stops at 1.",
                        "0.5 미만은 소멸위험지역, 0.2 미만은 소멸고위험지역입니다. 색상 범위는 1까지입니다."), FLOOR_NOTE]),
          how=bi("Red hexes are below the 0.5 line, green ones above it.",
                 "붉은 육각형은 0.5 아래, 초록 육각형은 0.5 위입니다.")),
    _lens("growth", "people", bi("Population change", "인구 증감"), "l-growth", "📈", "linear", SHRINK_GROW,
          domain="symmetric"),
    _lens("net_migration", "people", bi("Net migration", "순이동"), "l-growth", "🧳", "linear", SHRINK_GROW,
          domain="symmetric",
          note=bi("Registered moves (전입신고) in one year: a flow, not a count of residents. Green gained movers, red lost them.",
                  "한 해 동안 신고된 전입(전입신고)입니다. 흐름이지 거주 인구가 아닙니다. 초록은 순전입, 빨강은 순전출입니다.")),
    _lens("fertility", "people", bi("Fertility", "합계출산율"), "l-fertility", "👶", "linear",
          ["#2b0b1e", "#5e1742", "#93275f", "#c84f7c", "#ea8fa8", "#fbd9e1"],
          note=bi("2.1 children per woman keeps a population level. The national rate is under 0.8.",
                  "인구가 유지되려면 여성 한 명당 2.1명이 필요합니다. 전국 합계출산율은 0.8에 못 미칩니다.")),
    _lens("foreign", "people", bi("Foreign residents", "외국인주민"), "l-foreign-born", "🌍", "linear",
          ["#0b0405", "#382a54", "#395d9c", "#3497a9", "#60ceac", "#def5e5"]),
    _lens("income", "prosperity", bi("Wage income", "근로소득"), "l-income", "💵", "linear",
          ["#3a1c0b", "#7a4413", "#b8781f", "#e3b23c", "#f6e27f", "#fffbe0"],
          note=bi("Average pay of employees, by where they live. Not household income.",
                  "주소지 기준 근로자 평균 급여입니다. 가구소득이 아닙니다.")),
    _lens("gdp_per_capita", "prosperity", bi("GRDP per resident", "1인당 지역내총생산"), "l-gdp", "🏦", "log",
          ["#0b2a2e", "#165a5c", "#2f8f83", "#7cc29a", "#d4ecb0", "#ffffe0"],
          note=bi("Output is counted where people work, residents where they live: office and factory districts read high.",
                  "생산은 일터 기준, 인구는 거주지 기준이어서 사무실과 공장이 몰린 곳이 높게 나옵니다.")),
    _lens("bachelors", "knowledge", bi("Degrees", "대졸 이상"), "l-degrees", "🎓", "linear",
          ["#08203e", "#0f4c81", "#2a7fc1", "#5fa8e0", "#a6d1f2", "#eaf5ff"], note=SAMPLE_NOTE),
    _lens("professionals", "knowledge", bi("Professionals", "관리자, 전문가"), "l-professionals", "💼", "linear",
          ["#1a0a2e", "#3f1d6b", "#6a3fa0", "#9a72c9", "#c9a9e6", "#f3e8ff"], note=THOUSANDS_NOTE),
    _lens("long_commute", "life", bi("Long commute", "장거리 통근"), "l-commute", "🚇", "linear",
          ["#2b0b1e", "#5e1742", "#93275f", "#c84f7c", "#ea8fa8", "#fbd9e1"], note=SAMPLE_NOTE),
    _lens("transit", "life", bi("Public transport", "대중교통"), "l-transit", "🚌", "linear",
          ["#05201c", "#0e4a41", "#1b7a68", "#3fae8e", "#8fd8b8", "#e2f7ea"], note=SAMPLE_NOTE),
    _lens("religious", "faith", bi("Religious", "종교 인구"), "l-faith", "🛕", "linear",
          ["#1a1033", "#3d2466", "#6b3d8f", "#a5649c", "#d99a8f", "#f7dca0"],
          note=join([bi("What people told the census, not membership rolls.",
                        "총조사에서 본인이 답한 종교이며 종단의 신자 명부가 아닙니다."), SAMPLE_NOTE])),
    _lens("vote_margin", "politics", bi("Presidential vote", "대통령선거 득표"), "l-vote", "🗳️", "linear", RED_BLUE,
          domain="symmetric",
          note=bi("Blue: Lee Jae-myung led. Red: Kim Moon-soo led. Share of valid votes, 2025-06-03.",
                  "파랑은 이재명 후보가, 빨강은 김문수 후보가 앞선 곳입니다. 유효투표 대비 득표율, 2025-06-03."),
          how=bi("A hex shows the lead among the people living in it, not among its land.",
                 "육각형은 땅 넓이가 아니라 그 안에 사는 사람들 사이의 득표율 차를 보여 줍니다.")),
    _lens("turnout", "politics", bi("Turnout", "투표율"), "l-turnout", "✅", "linear",
          ["#14161f", "#2e2a4a", "#5b3466", "#93405f", "#cf6a4a", "#f4b860"]),
]

# Land lenses from the world builder's per-hex land-cover shares (MODIS IGBP), 0..100 → 0..1.
LAND_LENSES = {
    "forest": (
        ["forest"],
        {
            "name": bi("Forest", "산림"), "icon": "l-forest", "emoji": "🌲",
            "ramp": ["#0b1f0f", "#14401c", "#1f6b2b", "#3a9443", "#7fc07a", "#d5efcd"],
            "description": bi(
                "Share of the hex's land covered by forest (the MODIS IGBP forest classes, 500 m). Computed by koreaciv.",
                "육각형 육지 가운데 산림의 비율입니다(MODIS IGBP 산림 분류, 500 m). koreaciv가 계산한 값입니다."),
        },
    ),
    "farmland": (
        ["crop", "pasture"],
        {
            "name": bi("Farmland", "농경지"), "icon": "l-farmland", "emoji": "🚜",
            "ramp": ["#141d05", "#2f4510", "#557019", "#84a02a", "#b8cf55", "#eef7b8"],
            "description": bi(
                "Share of the hex's land in cropland or pasture (MODIS IGBP, 500 m). Computed by koreaciv. Rice paddy "
                "is not told apart from other cropland.",
                "육각형 육지 가운데 농경지나 목초지의 비율입니다(MODIS IGBP, 500 m). koreaciv가 계산한 값입니다. 논과 "
                "밭은 구분하지 않습니다."),
        },
    ),
    "developed": (
        ["developed"],
        {
            "name": bi("Built-up", "시가지"), "icon": "l-developed", "emoji": "🏙️",
            "ramp": ["#121218", "#2c2c3c", "#4b4b66", "#727294", "#a3a3c2", "#e2e2f0"],
            "description": bi(
                "Share of the hex's land that is urban and built-up (MODIS IGBP class 13, 500 m). Computed by koreaciv.",
                "육각형 육지 가운데 시가화 건조지역의 비율입니다(MODIS IGBP 분류 13, 500 m). koreaciv가 계산한 값입니다."),
        },
    ),
}


# Distance, not a station count: a 3 km hex holds zero to five stations, so a count would show the same few
# dozen hexes as the station dots do. Distance also shows the edge of each network and the gaps inside it.
SUBWAY_LENS = {
    "id": "subway_distance", "group": "life", "name": bi("Subway distance", "지하철역까지 거리"), "icon": "l-commute",
    "emoji": "🚉", "unit": bi("km to the nearest station", "가장 가까운 역까지 km"), "format": "float", "scale": "log",
    "ramp": ["#fff3b0", "#f6c85f", "#e07b39", "#a23b5a", "#4a2a6a", "#17142b"], "higher_is": "neutral",
    "source": "osm_subway", "domain": [0.5, 50],
    "note": bi("Only six metro regions have a subway. Beyond 50 km a hex is drawn in the darkest colour, which is "
               "about two fifths of the country: dark means far from a station, not a bad score.",
               "도시철도는 여섯 권역에만 있습니다. 50 km를 넘으면 가장 어두운 색으로 칠하며 국토의 약 5분의 2가 그렇습니다. "
               "어두운 색은 역에서 멀다는 뜻이지 나쁜 점수가 아닙니다."),
    "description": bi(
        "Straight-line distance from the centre of the hex to the nearest subway, light-rail or commuter-rail "
        "station, in km, measured across water too. Computed by koreaciv from the station points of transit.json. "
        "The colour scale is logarithmic from 0.5 to 50 km.",
        "육각형 중심에서 가장 가까운 지하철, 경전철, 광역전철 역까지의 직선거리(km)이며 바다도 가로질러 잽니다. "
        "transit.json의 역 위치로 koreaciv가 계산한 값입니다. 색상은 0.5 km에서 50 km까지 로그 눈금입니다."),
}


def hex_area_km2(grid: HexGrid) -> float:
    return 1.5 * math.sqrt(3) * geo.km(grid.radius) ** 2


# The two 시군구 measures a hex computes from its own residents instead of averaging 시군구 values.
HEX_RATIOS = {"elderly": ("elders", "residents"), "extinction_risk": ("young_women", "elders")}


def hex_weights(residents: dict, world: dict) -> list[list[tuple[int, float]]]:
    """Per cell [(county index, weight)] for the lenses of 시군구 values: the residents each 시군구 has in the hex,
    or, in a land hex where nobody lives, the hex's county samples, so the hex is still coloured."""
    out = []
    for i, parts in enumerate(residents["county_parts"]):
        if world["owner"][i] < 0:
            out.append([])
        elif parts:
            out.append([(k, float(people)) for k, people in parts])
        else:
            out.append(sorted(Counter(k for k in world["county_samples"][i] or [] if k >= 0).items()))
    return out


def land_km2(world: dict, grid: HexGrid) -> list[float]:
    """Land area of each cell: the share of its county samples on land (at least one of them) times the hex area."""
    area = hex_area_km2(grid)
    return [area * max(sum(1 for k in s if k >= 0), 1) / max(len(s), 1) for s in world["county_samples"]]


def density_values(residents: dict, world: dict, grid: HexGrid) -> list:
    land = land_km2(world, grid)
    return [round(people / land[i], 2) if world["owner"][i] >= 0 else None for i, people in enumerate(residents["residents"])]


def ratio_values(residents: dict, world: dict, key: str, digits: int, floor: int = RATIO_FLOOR) -> list:
    """Numerator ÷ denominator of HEX_RATIOS[key] over each hex's own people; None under `floor` residents."""
    num, den = (residents[name] for name in HEX_RATIOS[key])
    return [round(num[i] / den[i], digits) if world["owner"][i] >= 0 and people >= floor and den[i] > 0 else None
            for i, people in enumerate(residents["residents"])]


def shop_values(per_hex: dict[int, int], residents: list, owner: list, per_residents: bool,
                floor: int = RATIO_FLOOR) -> list:
    """Shops per land hex (0 where there are none), or per 1,000 residents of the hex (None under `floor` residents)."""
    out = []
    for i, people in enumerate(residents):
        n = per_hex.get(i, 0)
        if owner[i] < 0:
            out.append(None)
        elif per_residents:
            out.append(round(n / people * PER_THOUSAND, 2) if people >= floor else None)
        else:
            out.append(n)
    return out


# (kind, per 1,000 residents?, emoji, ramp). A count shows where a cluster is: 학원가 and hospital streets stand
# out of their surroundings. Cafés, chicken shops and convenience stores are everywhere people are, so their
# count redraws the population map; per resident they show resorts, garrison towns and factory districts.
SHOP_LENSES = [
    ("academies", False, "📚", ["#10142b", "#2a2f6b", "#4f4fb0", "#8a78d8", "#c4a9ee", "#f3e6ff"]),
    ("clinics", False, "🏥", ["#0b1d24", "#12444f", "#1d7480", "#44a7a5", "#93d4c2", "#e6f7ea"]),
    ("cafes", True, "☕", ["#1c110a", "#4a2a14", "#80481f", "#b97332", "#e3ab62", "#fbe6bf"]),
    ("chicken", True, "🍗", ["#200c05", "#5a1f0c", "#983a14", "#cf6a26", "#eea65a", "#fde3b0"]),
    ("convenience", True, "🏪", ["#0d1626", "#1c3a5e", "#2f679a", "#58a0c8", "#9ed0e6", "#e8f7fb"]),
]


def shop_lens(kind: sbiz_shops.Kind, per_residents: bool, emoji: str, ramp: list, values: list, shops: dict) -> dict:
    rec, quarter = shops["kinds"][kind.key], shops["quarter"]
    how = bi(
        "Shops in the hex per 1,000 registered residents of the hex. Residents are counted where they are "
        "registered: soldiers, students and visitors are not among them, so garrison towns, resorts and factory "
        f"districts read high. A hex with fewer than {RATIO_FLOOR} residents shows no value.",
        "육각형 안 업소 수를 그 육각형 주민등록인구 1,000명당으로 나눈 값입니다. 주민은 주민등록지 기준이라 군인, 학생, "
        f"관광객은 들어 있지 않으며, 그래서 군부대 주변, 관광지, 공단은 높게 나옵니다. 주민이 {RATIO_FLOOR}명에 못 미치는 "
        "육각형에는 값을 표시하지 않습니다.") if per_residents else bi(
        "Shops whose coordinates fall in the hex (a hex is about 23 km²). Zero where there is none. The per-resident "
        "figure for a whole 시군구 is in the Explorer.",
        "좌표가 육각형(약 23 km²) 안에 놓인 업소 수이며 없으면 0입니다. 시군구 전체의 주민 1,000명당 수치는 탐색기 표에 "
        "있습니다.")
    return {
        "id": kind.key, "group": "shops", "name": kind.name, "icon": "l-amenities", "emoji": emoji,
        "unit": bi("per 1,000 residents", "주민 1,000명당") if per_residents else bi("in the hex", "곳 (육각형 안)"),
        "format": "float" if per_residents else "int", "scale": "linear" if per_residents else "log", "ramp": ramp,
        "higher_is": "neutral", "source": "sbiz_shops",
        "note": bi(f"Business locations on the register at the end of {quarter}, not a census of open shops.",
                   f"{quarter} 말 등록부에 있는 업소 위치이며, 영업 중인 가게의 전수조사가 아닙니다."),
        "description": join([
            bi(f"Counted by koreaciv from 소상공인시장진흥공단 상가(상권)정보, end of {quarter}: {kind.classes.en}. "
               f"{rec['total']:,} in the file nationwide.",
               f"소상공인시장진흥공단 상가(상권)정보({quarter} 말)에서 koreaciv가 센 수입니다. 대상은 {kind.classes.ko}. "
               f"파일에는 전국 {rec['total']:,}곳이 있습니다."),
            how,
            bi("A shop on a hex the map draws as water (a harbour island, reclaimed land) is counted on the nearest "
               f"land hex, like the residents of such places; {rec['outside']:,} with coordinates in the sea or "
               "far offshore are on no hex.",
               "지도에서 바다로 그린 육각형(항구의 섬, 매립지)에 있는 업소는 그곳 주민과 마찬가지로 가장 가까운 육지 "
               f"육각형에 셉니다. 좌표가 바다나 먼 섬에 찍힌 {rec['outside']:,}곳은 어느 육각형에도 넣지 않았습니다."),
        ]),
        "values": values,
    }


def decimal_digits(values: list) -> int:
    """How many decimals the values carry (0 to MAX_FACTOR_DIGITS): the smallest that makes every one whole."""
    for digits in range(MAX_FACTOR_DIGITS + 1):
        if all(v is None or abs(v * 10 ** digits - round(v * 10 ** digits)) < 1e-6 for v in values):
            return digits
    raise ValueError(f"values carry more than {MAX_FACTOR_DIGITS} decimals")


def compact(doc: dict, owner: list) -> dict:
    """lenses.json → lenses2.json: `cells` lists the land cells in ascending order, and each lens holds one whole
    number per listed cell, its value times the lens's `factor` (a power of ten), or null. Nothing is lost."""
    cells = [i for i, o in enumerate(owner) if o >= 0]
    lenses = []
    for lens in doc["lenses"]:
        factor = 10 ** decimal_digits(lens["values"])
        values = [None if lens["values"][i] is None else round(lens["values"][i] * factor) for i in cells]
        lenses.append({**lens, "factor": factor, "values": values})
    return {"vintage": doc["vintage"], "groups": doc["groups"], "cells": cells, "lenses": lenses}


def expand(doc: dict, size: int) -> list[dict]:
    """The lenses of a lenses2.json document in the lenses.json shape (what the front end does on load)."""
    out = []
    for lens in doc["lenses"]:
        values = [None] * size
        for cell, v in zip(doc["cells"], lens["values"]):
            values[cell] = None if v is None else v / lens["factor"]
        out.append({**{k: v for k, v in lens.items() if k != "factor"}, "values": values})
    return out


def weighted_mean(weights, cvals: list, digits: int) -> list:
    """Population-weighted mean of the county values over each hex's parts (None where no part has a value)."""
    out = [None] * len(weights)
    for i, parts in enumerate(weights):
        vals = [(cvals[k], p) for k, p in parts if cvals[k] is not None]
        wsum = sum(p for _, p in vals)
        if wsum:
            out[i] = round(sum(v * p for v, p in vals) / wsum, digits)
    return out


def digits_for(fmt: str, values: list) -> int:
    if fmt == "pct":
        return 4
    top = max((abs(v) for v in values if v is not None), default=0)
    return 0 if fmt in ("int", "krw") or top >= 1000 else 3 if top < 10 else 1


def religion_lens(weights, raws: list, pops: list) -> dict:
    """The largest of the three big religions per hex: followers summed over the hex's 시군구 parts."""
    names = county_table.RELIGION_NAMES
    cats = [{"id": key, "name": names[key], "color": RELIGION_COLORS[key],
             "description": bi(f"More {names[key].en} followers than either of the other two.",
                               f"{names[key].ko} 신자가 다른 두 종교보다 많은 곳입니다.")}
            for key in county_table.MAJOR_RELIGIONS]
    values = []
    for parts in weights:
        tot = Counter()
        for k, p in parts:
            r = raws[k]["religion"]
            if r and pops[k]:
                for key in county_table.MAJOR_RELIGIONS:
                    tot[key] += (r.get(key) or 0) * p / pops[k]
        best = max(county_table.MAJOR_RELIGIONS, key=lambda key: tot[key]) if tot else None
        values.append(county_table.MAJOR_RELIGIONS.index(best) if best and tot[best] > 0 else None)
    f = county_table.BY_KEY["religion"]
    return {
        "id": "religion", "group": "faith", "name": bi("Largest religion", "최대 종교"), "icon": "l-faith-tradition", "emoji": "⛪",
        "unit": bi("largest of Buddhist, Protestant and Catholic", "불교, 개신교, 천주교 가운데 최대"), "format": "category", "scale": "linear",
        "higher_is": "neutral", "source": f.source, "categories": cats, "ramp": [c["color"] for c in cats],
        "domain": [0, len(cats) - 1],
        "note": bi("Largest of the three, not a majority: people without a religion outnumber all three in most places.",
                   "셋 가운데 가장 많다는 뜻이며 과반이 아닙니다. 대부분 지역에서 종교가 없는 사람이 셋을 합친 것보다 많습니다."),
        "description": join([f.description, bi(
            "A hex adds up each religion's followers over the 시군구 in it, in proportion to how much of each 시군구 "
            "the hex holds.",
            "육각형에 든 시군구별 신자 수를 그 시군구가 육각형에 걸친 비율만큼 koreaciv가 더해 비교합니다.")]),
        "values": values,
    }


def build() -> None:
    world = load_interim("_world")
    residents = load_interim("_residents")
    shops = load_interim("_shops")
    pop_payload = load_interim_payload("mois_population")
    units = county_table.Units()
    grid = HexGrid(**world["grid"])
    owner = world["owner"]

    raws = [units.raw(g) for g in world["counties"]]
    pops = [r["population"] for r in raws]
    cols = [county_table.unit_values(r) for r in raws]
    weights = hex_weights(residents, world)
    density = density_values(residents, world, grid)
    print(f"    residents on hexes {sum(residents['residents']):,} of {sum(p for p in pops if p is not None):,} in the 시군구 table")

    pop_field = county_table.BY_KEY["population"]
    lenses = [
        {
            "id": "density", "group": "people", "name": bi("Population", "인구"), "icon": "l-people", "emoji": "👥",
            "unit": bi("people / km²", "명/km²"), "format": "int", "scale": "log",
            "ramp": ["#1b1035", "#4b2377", "#9a3b8a", "#e0645e", "#f9b24a", "#fff3a8"], "higher_is": "neutral",
            "source": pop_field.source,
            "note": SHAPE_NOTE,
            "description": join([bi(
                "Registered residents per km² of the hex's land, computed by koreaciv. The count is 행정안전부's for each "
                "읍면동. A 읍면동's residents are divided among the hexes it touches in proportion to the WorldPop "
                f"{worldpop.YEAR} 1 km population grid inside each part (by area where the grid shows nobody). The grid "
                "is a model and gives only the shape inside a 읍면동, never a count: every 읍면동, 시군구 and 시도 "
                "keeps its official total.",
                "육각형 육지 1 km²당 주민등록인구이며 koreaciv가 계산한 값입니다. 인구는 행정안전부의 읍면동별 집계입니다. "
                f"한 읍면동의 주민은 그 읍면동이 걸친 육각형마다, 그 부분 안의 WorldPop {worldpop.YEAR}년 1 km 인구 격자 값에 "
                "비례해 나누었습니다(격자가 비어 있는 곳은 면적 비례). 격자는 모형이며 읍면동 안의 분포 모양만 정할 뿐 "
                "수치로 쓰지 않으므로, 읍면동, 시군구, 시도의 합계는 공식 수치 그대로입니다."), pop_field.description]),
            "values": density,
        }
    ]
    for spec in COUNTY_LENSES:
        f = county_table.BY_KEY[spec["key"]]
        cvals = [c[spec["key"]] for c in cols]
        own = spec["key"] in HEX_RATIOS
        values = (ratio_values(residents, world, spec["key"], digits_for(f.format, cvals)) if own
                  else weighted_mean(weights, cvals, digits_for(f.format, cvals)))
        lens = {
            "id": spec["id"], "group": spec["group"], "name": spec["name"], "icon": spec["icon"], "emoji": spec["emoji"],
            "unit": f.unit, "format": f.format, "scale": spec["scale"], "ramp": spec["ramp"], "higher_is": f.higher_is,
            "source": f.source,
            "description": join([f.description, HEX_OWN if own else HEX_MEAN, spec["how"]]),
            "values": values,
        }
        if spec["note"]:
            lens["note"] = spec["note"]
        if spec["domain"] == "symmetric":
            lens["domain"] = symmetric_domain(values)
            lens["description"] = join([lens["description"], SYMMETRIC_NOTE])
        elif spec["domain"]:
            lens["domain"] = list(spec["domain"])
        lenses.append(lens)
        if spec["id"] == "religious":
            lenses.append(religion_lens(weights, raws, pops))

    pct = world.get("pct")
    if pct:
        cover = world.get("cover") or [1] * grid.size  # cover 0 = no land-cover samples: no data, not 0%
        for lid, (keys, meta) in LAND_LENSES.items():
            values = [
                round(sum(pct[k][i] for k in keys) / 100, 2) if owner[i] >= 0 and cover[i] else None
                for i in range(grid.size)
            ]
            lenses.append(
                {
                    "id": lid, "group": "land", **meta, "unit": bi("share of land", "육지 대비 비율"), "format": "pct",
                    "scale": "linear", "higher_is": "neutral", "source": "modis_landcover", "values": values,
                }
            )
    else:
        print("    _world has no land-cover shares (pct) yet: land lenses skipped")

    lenses.append({**SUBWAY_LENS, "values": load_interim("_transit")["hex_station_km"]})

    for key, per_residents, emoji, ramp in SHOP_LENSES:
        per_hex = {int(cell): n for cell, n in shops["kinds"][key]["hex"].items()}
        values = shop_values(per_hex, residents["residents"], owner, per_residents)
        lens = shop_lens(sbiz_shops.BY_KEY[key], per_residents, emoji, ramp, values, shops)
        if not per_residents:  # a count of zero has no place on a log scale: the scale starts at one shop
            lens["domain"] = [1, max(percentile_domain(values, True)[1], 2)]
            lens["description"] = join([lens["description"], bi(
                "Colours run on a log scale from 1 shop to the 98th percentile of the hexes that have any.",
                "색상은 1곳부터 업소가 있는 육각형의 98 백분위까지 로그 눈금입니다.")])
        lenses.append(lens)

    for lens in lenses:
        if "domain" in lens:  # fixed by the lens itself (categorical, symmetric, or a named threshold)
            continue
        lens["domain"] = percentile_domain(lens["values"], lens["scale"] == "log")
        lens["description"] = join([lens["description"], DOMAIN_NOTE])

    groups = [g for g in GROUPS if any(l["group"] == g["id"] for l in lenses)]
    doc = {"vintage": pop_payload["vintage"], "groups": groups, "lenses": lenses}
    write_web("lenses.json", doc)
    write_web("lenses2.json", compact(doc, owner))
    print(f"    {len(lenses)} lenses in {len(groups)} groups")


def check(web_dir) -> list[tuple[str, str]]:
    """The 시군구 lenses: every one present, with the caveats their sources need, and how many hexes each covers
    (pipeline.check validates the general shape)."""
    import json
    from pathlib import Path

    path = Path(web_dir) / "lenses.json"
    if not path.exists():
        return [("NOTE", "lenses.json missing (pipeline.check reports it)")]
    doc = json.loads(path.read_text())
    by_id = {l.get("id"): l for l in doc.get("lenses", []) if isinstance(l, dict)}
    out = []
    if not any(spec["id"] in by_id for spec in COUNTY_LENSES):
        return [("NOTE", "lenses.json has none of the 시군구 lenses (only density or land lenses were built)")]
    for spec in COUNTY_LENSES:
        lens = by_id.get(spec["id"])
        if lens is None:
            out.append(("FAIL", f"lens {spec['id']}: missing from lenses.json"))
            continue
        if spec["note"] and not lens.get("note"):
            out.append(("FAIL", f"lens {spec['id']}: the legend caveat (note) is required"))
        if spec["domain"] == "symmetric" and (lens.get("domain") or [0, 0])[0] != -(lens.get("domain") or [0, 1])[1]:
            out.append(("FAIL", f"lens {spec['id']}: domain must be centred on zero, got {lens.get('domain')}"))
        nums = sorted(v for v in lens.get("values") or [] if v is not None)
        if nums:
            out.append(("PASS", f"lens {spec['id']}: {len(nums)} hexes, median {nums[len(nums) // 2]}, range {nums[0]} to {nums[-1]}"))
    rel = by_id.get("religion")
    if rel:
        cats = rel.get("categories") or []
        counts = Counter(v for v in rel.get("values") or [] if v is not None)
        out.append(("PASS", "lens religion: " + ", ".join(f"{cats[i]['id']} {c} hexes" for i, c in counts.most_common() if i < len(cats))))
    else:
        out.append(("FAIL", "lens religion: missing from lenses.json"))
    for key, _, _, _ in SHOP_LENSES:
        if key not in by_id:
            out.append(("FAIL", f"lens {key}: missing from lenses.json"))
    world_path, compact_path = Path(web_dir) / "world.json", Path(web_dir) / "lenses2.json"
    if not world_path.exists():
        return out
    world = json.loads(world_path.read_text())
    owner = world["owner"]
    if compact_path.exists():
        small = json.loads(compact_path.read_text())
        back = {l["id"]: l["values"] for l in expand(small, len(owner))}
        off = [l["id"] for l in doc["lenses"] if back.get(l["id"]) != l["values"]]
        whole = all(v is None or isinstance(v, int) for l in small["lenses"] for v in l["values"])
        out.append(("FAIL", f"lenses2.json does not expand to lenses.json for {', '.join(off)}") if off or not whole
                   else ("PASS", f"lenses2.json expands to the {len(back)} lenses of lenses.json, value for value"))
    else:
        out.append(("FAIL", "lenses2.json missing (lenses.py writes it beside lenses.json)"))
    density = (by_id.get("density") or {}).get("values") or []
    if len(density) == len(owner):
        abbr = [st["abbr"] for st in world["states"]]
        ranked = sorted((v, i) for i, v in enumerate(density) if v is not None)
        top = Counter(abbr[owner[i]] for _, i in ranked[-DENSEST:])
        elsewhere = sorted(set(top) - URBAN_SIDO)
        out.append(("WARN" if elsewhere else "PASS",
                    f"density: the {DENSEST} densest hexes are in " + ", ".join(f"{a} {n}" for a, n in top.most_common())
                    + (f"; expected only {', '.join(sorted(URBAN_SIDO))}" if elsewhere else "")))
        mountain = sorted(v for v, i in ranked if abbr[owner[i]] == MOUNTAIN_SIDO)
        if mountain:
            sparse = sum(1 for v in mountain if v < SPARSE_PER_KM2)
            out.append(("PASS" if sparse else "WARN",
                        f"density: {sparse} of {len(mountain)} {MOUNTAIN_SIDO} hexes are under {SPARSE_PER_KM2} people per km² "
                        f"(lowest {mountain[0]})"))
    for key in HEX_RATIOS:
        values = (by_id.get(key) or {}).get("values") or []
        if len(values) == len(owner):
            blank = sum(1 for i, v in enumerate(values) if v is None and owner[i] >= 0)
            out.append(("PASS", f"lens {key}: {blank} land hexes under {RATIO_FLOOR} residents show no value"))
    return out
