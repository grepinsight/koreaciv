"""The game-concept → real-data mapping, in one place.

Each yield is defined once here and exported to the browser, so the UI and the Almanac always describe
exactly what was computed. Three measures feed them:

* Gold is GRDP (kosis_grdp), counted where the work is done.
* Production, Science and Culture count workers at establishments by KSIC section (kosis_jobs), where the
  establishment is.
* Food counts farm-household members whose main work is farming, forestry or fishing (kosis_farm), where
  they live, because the establishment survey does not see family farms.

Helper module (no build()): used by cities.py and states.py.
"""

from __future__ import annotations

from ..core.text import bi
from ..sources import kosis_farm, kosis_grdp, kosis_jobs

JOB_SECTIONS = {key: label for key, label in kosis_jobs.SECTIONS.values()}
GDP_INDUSTRIES = kosis_grdp.INDUSTRIES
FARM_WORK = ["farming", "forestry", "fishing"]

_JOBS_TABLES = f"KOSIS {kosis_jobs.ORG}/{kosis_jobs.PROVINCES_TABLE}, {kosis_jobs.ORG}/{kosis_jobs.METROS_TABLE}"
_JOBS = bi(f"사업체노동실태현황 {kosis_jobs.YEAR}, {_JOBS_TABLES}", f"사업체노동실태현황 {kosis_jobs.YEAR}년, {_JOBS_TABLES}")
_JOBS_CAVEAT = bi(
    "Counted where the establishment is. The survey covers about three quarters of the workers in Statistics "
    "Korea's full establishment census: public administration is outside it, and it counts far fewer workers "
    "in education, trade and transport.",
    "사업체 소재지 기준입니다. 이 조사는 통계청 전국사업체조사 종사자의 약 4분의 3을 포괄합니다. 공공 행정은 조사 대상이 "
    "아니고, 교육, 도소매, 운수 분야 종사자는 전국사업체조사보다 훨씬 적게 집계됩니다.")


def _workers(en: str, ko: str, sections: str):
    return bi(f"Workers in {en} (KSIC sections {sections}; {_JOBS.en}). {_JOBS_CAVEAT.en}",
              f"{ko} 종사자 수입니다(KSIC 대분류 {sections}, {_JOBS.ko}). {_JOBS_CAVEAT.ko}")


# `industries`: job sections summed into the yield. `gdp_industries`: the GRDP industries that are the same
# activity (reports quote their output beside the workers). `per`: what a share of this yield is taken of:
# "employed" (workers at establishments) or "population" (Food is not a subset of establishment workers).
YIELDS = [
    {
        "key": "food",
        "icon": "y-food",
        "emoji": "🌾",
        "label": bi("Food", "식량"),
        "color": "#7fbf3f",
        "unit": "workers",
        "industries": [],
        "gdp_industries": ["agriculture"],
        "per": "population",
        "description": bi(
            "People aged 15 and over in farm households whose main work is farming, forestry or fishing, "
            f"counted where they live (농림어업총조사 {kosis_farm.YEAR}, KOSIS {kosis_farm.ORG}/{kosis_farm.TABLE}). The "
            "establishment survey behind the other yields counts only farm companies and cooperatives, so it is not "
            "used here. Fishing households are a separate census and are not included.",
            "농가의 15세 이상 가구원 가운데 주로 농업, 임업, 어업에 종사하는 사람 수이며 거주지 기준입니다"
            f"(농림어업총조사 {kosis_farm.YEAR}년, KOSIS {kosis_farm.ORG}/{kosis_farm.TABLE}). 다른 산출량에 쓰는 사업체 "
            "조사는 농업 법인과 조합만 집계하므로 여기에는 쓰지 않았습니다. 어가는 별도 조사라서 포함하지 않았습니다."),
    },
    {
        "key": "production",
        "icon": "y-production",
        "emoji": "⚙️",
        "label": bi("Production", "생산력"),
        "color": "#d9823b",
        "unit": "workers",
        "industries": ["manufacturing", "construction", "mining"],
        "gdp_industries": ["manufacturing", "construction", "mining"],
        "per": "employed",
        "description": _workers("manufacturing, construction and mining", "제조업, 건설업, 광업", "C, F, B"),
    },
    {
        "key": "gold",
        "icon": "y-gold",
        "emoji": "💰",
        "label": bi("Gold", "금"),
        "color": "#f2c94c",
        "unit": "krw",
        "industries": [],
        "gdp_industries": [],
        "per": "population",
        "description": bi(
            f"Gross regional domestic product (지역내총생산) in {kosis_grdp.YEAR}, in won at current prices, "
            f"counted where the work is done (KOSIS {'/'.join(kosis_grdp.NATIONAL)} for the 시도 and the nation; the 16 "
            "provincial 시군구 tables for cities). A 특별시 or 광역시 is the sum of its 구 and 군; 세종 has no 시군구 table "
            "and takes its 시도 figure. 군위군 is counted in 대구, where it has been since July 2023, although the 2023 "
            "accounts list it under 경북.",
            f"{kosis_grdp.YEAR}년 지역내총생산(당해년가격, 원)이며 생산이 이루어진 곳 기준입니다. 시도와 전국은 KOSIS "
            f"{'/'.join(kosis_grdp.NATIONAL)}, 도시는 16개 시도가 작성한 시군구 표를 썼습니다. 특별시와 광역시는 소속 구와 "
            "군을 koreaciv가 합산한 값이고, 세종은 시군구 표가 없어 시도 값을 씁니다. 군위군은 2023년 7월부터 대구에 속하므로 "
            "2023년 통계에는 경북으로 실려 있어도 대구에 넣었습니다."),
    },
    {
        "key": "science",
        "icon": "y-science",
        "emoji": "🔬",
        "label": bi("Science", "과학"),
        "color": "#4fa3e0",
        "unit": "workers",
        "industries": ["professional", "information"],
        "gdp_industries": [],
        "per": "employed",
        "description": _workers("professional, scientific and technical services and in information and communications",
                                "전문, 과학 및 기술 서비스업과 정보통신업", "M, J"),
    },
    {
        "key": "culture",
        "icon": "y-culture",
        "emoji": "🎭",
        "label": bi("Culture", "문화"),
        "color": "#b07ce0",
        "unit": "workers",
        "industries": ["arts"],
        "gdp_industries": [],
        "per": "employed",
        "description": bi(f"Workers in arts, sports and recreation (KSIC section R; {_JOBS.en}). {_JOBS_CAVEAT.en}",
                          f"예술, 스포츠 및 여가관련 서비스업 종사자 수입니다(KSIC 대분류 R, {_JOBS.ko}). {_JOBS_CAVEAT.ko}"),
    },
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


def yields_of(jobs: dict | None, farm: dict | None, gdp: dict | None) -> dict:
    """The five yields. `jobs` is {total, by_section}, `farm` {farming, forestry, fishing}, `gdp` {total, ...}."""
    out = {}
    for y in YIELDS:
        if y["key"] == "gold":
            out["gold"] = gdp["total"] if gdp else None
        elif y["key"] == "food":
            out["food"] = add_lines([farm[k] for k in FARM_WORK]) if farm else None
        else:
            out[y["key"]] = add_lines([jobs["by_section"][k] for k in y["industries"]]) if jobs else None
    return out


def economy(population: int | None, jobs: dict | None, farm: dict | None, gdp: dict | None) -> dict:
    """Yields and economic profile of one area: a city, a 시도 or the nation.

    `employed` is workers at establishments (the survey's total), not employed residents. `gdp_undisclosed` is
    the part of GRDP that is neither net taxes nor an industry with a figure: non-zero only when a table left
    an industry blank.
    """
    by = gdp["by_industry"] if gdp else None
    undisclosed = None
    if gdp and gdp["total"] is not None and gdp["taxes"] is not None and any(v is None for v in by.values()):
        undisclosed = max(0, round(gdp["total"] - gdp["taxes"] - sum(v for v in by.values() if v is not None)))
    return {
        "population": population,
        "yields": yields_of(jobs, farm, gdp),
        "jobs": dict(jobs["by_section"]) if jobs else None,
        "employed": jobs["total"] if jobs else None,
        "farm": {k: farm[k] for k in FARM_WORK} if farm else None,
        "gdp": gdp["total"] if gdp else None,
        "gdp_year": kosis_grdp.YEAR,
        "gdp_by_industry": by,
        "gdp_taxes": gdp["taxes"] if gdp else None,
        "gdp_undisclosed": undisclosed,
    }
