"""The game-concept → real-data mapping, in one place.

All five yields are won of value added in one table, GRDP by industry (kosis_grdp), counted where production
happens. Gold is total GRDP; Food, Production, Science and Culture are the value added by the industries
YIELD_INDUSTRIES gives each, so they are parts of Gold. The industries under no yield (UNASSIGNED) and net
taxes on products make up the rest: Gold = the four yields + the unassigned industries + net taxes.

Each yield is defined once here and exported to the browser, so the UI and the Almanac always describe
exactly what was computed. Workers by industry (the economic census, kosis_economic_census) and farm workers
(kosis_farm) are shown in panels and feed no yield.

Helper module (no build()): used by cities.py and states.py.
"""

from __future__ import annotations

from ..core.text import Bi, bi
from ..sources import kosis_economic_census as census
from ..sources import kosis_grdp

# KSIC section of the economic census → the key a panel's workers are filed under.
JOB_KEYS = {
    "A": "agriculture", "B": "mining", "C": "manufacturing", "D": "utilities", "E": "water_waste", "F": "construction",
    "G": "trade", "H": "transportation", "I": "accommodation", "J": "information", "K": "finance", "L": "real_estate",
    "M": "professional", "N": "admin", "O": "government", "P": "education", "Q": "health", "R": "arts", "S": "other",
}
JOB_SECTIONS = {key: census.title(letter) + bi(f" ({letter})", f" ({letter})") for letter, key in JOB_KEYS.items()}
# The census title of section A already ends in a parenthesis (its caveat): one parenthesis, the letter first.
JOB_SECTIONS["agriculture"] = bi("Agriculture, forestry & fishing (A; companies and cooperatives only)",
                                 "농업, 임업 및 어업 (A, 법인과 조합만)")
GDP_INDUSTRIES = kosis_grdp.INDUSTRIES
FARM_WORK = ["farming", "forestry", "fishing"]

# Yield → the industries of the regional accounts whose value added it is. Gold is the total, not a sum of these.
YIELD_INDUSTRIES = {
    "food": ("agriculture",),
    "production": ("mining", "manufacturing", "construction", "utilities"),
    "science": ("information", "business", "education"),
    "culture": ("culture_other", "accommodation"),
}
UNASSIGNED = tuple(k for k in GDP_INDUSTRIES if not any(k in keys for keys in YIELD_INDUSTRIES.values()))

_KSIC = " ("  # every label ends with its KSIC sections in parentheses
_COUNT = {2: "two", 3: "three", 4: "four"}
_TABLES = bi(
    f"KOSIS {'/'.join(kosis_grdp.NATIONAL)} for the 시도 and the nation; the 16 provincial 시군구 tables for cities",
    f"시도와 전국은 KOSIS {'/'.join(kosis_grdp.NATIONAL)}, 도시는 16개 시도가 작성한 시군구 표")
_PART_OF_GOLD = bi("It is a part of Gold, not an addition to it.", "금의 일부이며 금에 더해지는 값이 아닙니다.")


def industry_name(key: str) -> Bi:
    """An industry as a sentence names it: the accounts' label without its KSIC letters, what it covers in
    parentheses ("business services (professional, scientific, technical & support)")."""
    def parts(label: str) -> tuple[str, str]:
        head, _, covers = label[:label.rindex(_KSIC)].partition(": ")
        return head, covers
    (en, en_covers), (ko, ko_covers) = parts(GDP_INDUSTRIES[key].en), parts(GDP_INDUSTRIES[key].ko)
    return bi(en.lower() + (f" ({en_covers})" if en_covers else ""), ko + (f"({ko_covers})" if ko_covers else ""))


def industry_names(keys) -> Bi:
    """The industries as one list. English separates with semicolons because several names hold commas."""
    names = [industry_name(k) for k in keys]
    return bi("; ".join(n.en for n in names), ", ".join(n.ko for n in names))


def _part(key: str) -> Bi:
    """The description of a yield that is the value added by its YIELD_INDUSTRIES."""
    keys = YIELD_INDUSTRIES[key]
    names = industry_names(keys)
    year = kosis_grdp.YEAR
    if len(keys) == 1:
        return bi(
            f"Value added by {names.en} in {year} gross regional domestic product (지역내총생산, 경제활동별 부가가치), in "
            f"won at current prices, counted where production happens ({_TABLES.en}). {_PART_OF_GOLD.en} A 특별시 or "
            "광역시 is the sum of its 구 and 군, computed by koreaciv from the cited tables.",
            f"{year}년 지역내총생산 가운데 {names.ko}의 부가가치(경제활동별, 당해년가격, 원)이며 생산이 이루어진 곳 "
            f"기준입니다({_TABLES.ko}). {_PART_OF_GOLD.ko} 특별시와 광역시는 인용한 표에서 소속 구와 군을 koreaciv가 "
            "합산한 값입니다.")
    return bi(
        f"Value added by {_COUNT[len(keys)]} industries in {year} gross regional domestic product (지역내총생산, "
        f"경제활동별 부가가치): {names.en}. In won at current prices, counted where production happens ({_TABLES.en}). "
        f"The sum is computed by koreaciv from the cited tables. {_PART_OF_GOLD.en}",
        f"{year}년 지역내총생산 가운데 경제활동 {len(keys)}개, 곧 {names.ko}의 부가가치를 인용한 표에서 koreaciv가 "
        f"합산한 값입니다(당해년가격, 원). 생산이 이루어진 곳 기준입니다({_TABLES.ko}). {_PART_OF_GOLD.ko}")


PARTS_NOTE = bi(
    "Food, Production, Science and Culture are parts of Gold, not additions to it. Each is the value added by some "
    f"of the {len(GDP_INDUSTRIES)} industries of the regional accounts, and no industry is counted under two yields. "
    f"The four do not sum to Gold. The other {len(UNASSIGNED)} industries belong to none of them "
    f"({industry_names(UNASSIGNED).en}), and Gold also includes net taxes on products (순생산물세), which the accounts "
    f"assign to no industry. Gold = the four yields + those {len(UNASSIGNED)} industries + net taxes on products. "
    "Where a 시군구 table leaves an industry blank, its value added is taken as what Gold leaves after net taxes "
    "and every other industry.",
    "식량, 생산력, 과학, 문화는 금의 일부이며 금에 더해지는 값이 아닙니다. 각각 지역소득 통계의 경제활동 "
    f"{len(GDP_INDUSTRIES)}개 가운데 일부의 부가가치이고, 한 경제활동을 두 산출량에 넣지 않았습니다. 네 산출량을 더해도 "
    f"금이 되지 않습니다. 나머지 경제활동 {len(UNASSIGNED)}개({industry_names(UNASSIGNED).ko})는 어느 산출량에도 "
    "속하지 않고, 금에는 어느 경제활동에도 배분되지 않는 순생산물세도 들어 있습니다. 금 = 네 산출량 + 그 경제활동 "
    f"{len(UNASSIGNED)}개 + 순생산물세입니다. 시군구 표가 한 경제활동을 비워 둔 곳에서는 금에서 순생산물세와 나머지 "
    "경제활동을 뺀 값을 그 경제활동의 부가가치로 봅니다.")


def _yield(key: str, emoji: str, label: Bi, color: str, description: Bi | None = None) -> dict:
    """`gdp_industries`: the industries summed into the yield (none for Gold, the total)."""
    return {"key": key, "icon": f"y-{key}", "emoji": emoji, "label": label, "color": color, "unit": "krw",
            "gdp_industries": list(YIELD_INDUSTRIES.get(key, ())), "description": description or _part(key)}


YIELDS = [
    _yield("food", "🌾", bi("Food", "식량"), "#7fbf3f"),
    _yield("production", "⚙️", bi("Production", "생산력"), "#d9823b"),
    _yield("gold", "💰", bi("Gold", "금"), "#f2c94c", bi(
        f"Gross regional domestic product (지역내총생산) in {kosis_grdp.YEAR}, in won at current prices, "
        f"counted where the work is done (KOSIS {'/'.join(kosis_grdp.NATIONAL)} for the 시도 and the nation; the 16 "
        "provincial 시군구 tables for cities). A 특별시 or 광역시 is the sum of its 구 and 군; Sejong has no 시군구 table "
        "and takes its 시도 figure. Gunwi-gun is counted in Daegu, where it has been since July 2023, although the 2023 "
        "accounts list it under Gyeongsangbuk-do.",
        f"{kosis_grdp.YEAR}년 지역내총생산(당해년가격, 원)이며 생산이 이루어진 곳 기준입니다. 시도와 전국은 KOSIS "
        f"{'/'.join(kosis_grdp.NATIONAL)}, 도시는 16개 시도가 작성한 시군구 표를 썼습니다. 특별시와 광역시는 소속 구와 "
        "군을 koreaciv가 합산한 값이고, 세종은 시군구 표가 없어 시도 값을 씁니다. 군위군은 2023년 7월부터 대구에 속하므로 "
        "2023년 통계에는 경북으로 실려 있어도 대구에 넣었습니다.")),
    _yield("science", "🔬", bi("Science", "과학"), "#4fa3e0"),
    _yield("culture", "🎭", bi("Culture", "문화"), "#b07ce0"),
]
YIELD_KEYS = [y["key"] for y in YIELDS]


def add_lines(values: list) -> float | None:
    """The sum, or None when any term is missing: a total with an unknown part is unknown."""
    return None if any(v is None for v in values) else sum(values)


def sum_gdp(profiles: list[dict]) -> dict:
    """GRDP profiles ({total, taxes, by_industry}) of member units added up line by line."""
    return {
        "total": add_lines([p["total"] for p in profiles]),
        "taxes": add_lines([p["taxes"] for p in profiles]),
        "by_industry": {k: add_lines([p["by_industry"][k] for p in profiles]) for k in GDP_INDUSTRIES},
    }


def sum_farm(records: list[dict]) -> dict:
    return {k: add_lines([r[k] for r in records]) for k in FARM_WORK}


def undisclosed(gdp: dict) -> float | None:
    """What GRDP leaves after net taxes and the industries with a figure: the value added of the industries a
    table left blank. None when nothing is blank, or when the total or the taxes are missing."""
    by = gdp["by_industry"]
    if gdp["total"] is None or gdp["taxes"] is None or all(v is not None for v in by.values()):
        return None
    return max(0, round(gdp["total"] - gdp["taxes"] - sum(v for v in by.values() if v is not None)))


def value_added(gdp: dict, keys) -> float | None:
    """Value added by the industries `keys`. A blank one is recovered from the accounts' identity (GRDP = net
    taxes + the industries) when every blank industry is among `keys`; otherwise the sum is unknown."""
    by = gdp["by_industry"]
    blank = {k for k, v in by.items() if v is None}
    if blank.isdisjoint(keys):
        return sum(by[k] for k in keys)
    rest = undisclosed(gdp)
    if rest is None or not blank <= set(keys):
        return None
    return sum(by[k] for k in keys if by[k] is not None) + rest


def yields_of(gdp: dict | None) -> dict:
    """The five yields of a GRDP profile {total, taxes, by_industry}; all null without one."""
    if not gdp:
        return dict.fromkeys(YIELD_KEYS)
    return {key: gdp["total"] if key == "gold" else value_added(gdp, YIELD_INDUSTRIES[key]) for key in YIELD_KEYS}


def economy(population: int | None, jobs: dict | None, farm: dict | None, gdp: dict | None) -> dict:
    """Yields and economic profile of one area: a city, a 시도 or the nation.

    `jobs` is the area's row of the economic census ({section letter or "total": workers}); a section the
    census withholds stays null. `employed` is workers at establishments, not employed residents. `farm` is
    the farm census's people by main field of work ({farming, forestry, fishing}), counted where they live.
    `gdp_undisclosed` is the part of GRDP that is neither net taxes nor an industry with a figure: non-zero
    only when a table left an industry blank.
    """
    return {
        "population": population,
        "yields": yields_of(gdp),
        "jobs": {key: jobs.get(letter) for letter, key in JOB_KEYS.items()} if jobs else None,
        "employed": jobs[census.TOTAL] if jobs else None,
        "farm": {k: farm[k] for k in FARM_WORK} if farm else None,
        "gdp": gdp["total"] if gdp else None,
        "gdp_year": kosis_grdp.YEAR,
        "gdp_by_industry": gdp["by_industry"] if gdp else None,
        "gdp_taxes": gdp["taxes"] if gdp else None,
        "gdp_undisclosed": undisclosed(gdp) if gdp else None,
    }
