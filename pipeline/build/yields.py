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

from ..sources import kosis_farm, kosis_grdp, kosis_jobs

JOB_SECTIONS = {key: label for key, label in kosis_jobs.SECTIONS.values()}
GDP_INDUSTRIES = kosis_grdp.INDUSTRIES
FARM_WORK = ["farming", "forestry", "fishing"]

_JOBS = f"사업체노동실태현황 {kosis_jobs.YEAR}, KOSIS {kosis_jobs.ORG}/{kosis_jobs.PROVINCES_TABLE} and {kosis_jobs.ORG}/{kosis_jobs.METROS_TABLE}"
_JOBS_CAVEAT = ("Counted where the establishment is. The survey covers about three quarters of the workers in Statistics "
                "Korea's full establishment census: public administration is outside it, and it counts far fewer workers "
                "in education, trade and transport.")

# `industries`: job sections summed into the yield. `gdp_industries`: the GRDP industries that are the same
# activity (reports quote their output beside the workers). `per`: what a share of this yield is taken of:
# "employed" (workers at establishments) or "population" (Food is not a subset of establishment workers).
YIELDS = [
    {
        "key": "food",
        "icon": "y-food",
        "emoji": "🌾",
        "label": "Food",
        "color": "#7fbf3f",
        "unit": "workers",
        "industries": [],
        "gdp_industries": ["agriculture"],
        "per": "population",
        "description": "People aged 15 and over in farm households whose main work is farming, forestry or fishing, "
        f"counted where they live (농림어업총조사 {kosis_farm.YEAR}, KOSIS {kosis_farm.ORG}/{kosis_farm.TABLE}). The "
        "establishment survey behind the other yields counts only farm companies and cooperatives, so it is not "
        "used here. Fishing households are a separate census and are not included.",
    },
    {
        "key": "production",
        "icon": "y-production",
        "emoji": "⚙️",
        "label": "Production",
        "color": "#d9823b",
        "unit": "workers",
        "industries": ["manufacturing", "construction", "mining"],
        "gdp_industries": ["manufacturing", "construction", "mining"],
        "per": "employed",
        "description": f"Workers in manufacturing, construction and mining (KSIC sections C, F, B; {_JOBS}). {_JOBS_CAVEAT}",
    },
    {
        "key": "gold",
        "icon": "y-gold",
        "emoji": "💰",
        "label": "Gold",
        "color": "#f2c94c",
        "unit": "krw",
        "industries": [],
        "gdp_industries": [],
        "per": "population",
        "description": f"Gross regional domestic product (지역내총생산) in {kosis_grdp.YEAR}, in won at current prices, "
        f"counted where the work is done (KOSIS {'/'.join(kosis_grdp.NATIONAL)} for the 시도 and the nation; the 16 "
        "provincial 시군구 tables for cities). A 특별시 or 광역시 is the sum of its 구 and 군; 세종 has no 시군구 table "
        "and takes its 시도 figure. 군위군 is counted in 대구, where it has been since July 2023, although the 2023 "
        "accounts list it under 경북.",
    },
    {
        "key": "science",
        "icon": "y-science",
        "emoji": "🔬",
        "label": "Science",
        "color": "#4fa3e0",
        "unit": "workers",
        "industries": ["professional", "information"],
        "gdp_industries": [],
        "per": "employed",
        "description": "Workers in professional, scientific and technical services and in information and "
        f"communications (KSIC sections M, J; {_JOBS}). {_JOBS_CAVEAT}",
    },
    {
        "key": "culture",
        "icon": "y-culture",
        "emoji": "🎭",
        "label": "Culture",
        "color": "#b07ce0",
        "unit": "workers",
        "industries": ["arts"],
        "gdp_industries": [],
        "per": "employed",
        "description": f"Workers in arts, sports and recreation (KSIC section R; {_JOBS}). {_JOBS_CAVEAT}",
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
