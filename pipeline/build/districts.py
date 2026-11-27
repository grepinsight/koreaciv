"""Districts: real industry specialisation as strategy-game districts, per city and per 시군구.

Jobs are workers at establishments from the 2020 economic census (kosis_economic_census): one definition
for every place, public administration included, and published for the 구 of the metropolitan cities.
A 시 or 군 uses its own row; a 특별시 or 광역시 uses its 시도 row, so nothing a 구 withholds is lost.

Location quotient (LQ) = (jobs in the district's industries ÷ all jobs in the place) ÷ (the same ratio
for the nation).

The rule (published in the file as `rule`):
* A district's score is the LQ of the sum of its industries (`ksic`).
* It **appears** when that LQ is at least MIN_LQ and it has at least MIN_JOBS jobs or MIN_SHARE of the
  place's jobs ("broad"), or when one of its listed specialities (`sub`) has an LQ of at least SPECIALTY_LQ
  with at least SPECIALTY_JOBS jobs or SPECIALTY_SHARE of the place's jobs, and never under MIN_JOBS
  ("specialty": 이천's semiconductors inside an average-sized Industrial zone).
* Districts are ranked by strength = jobs above the national norm (emp - emp / LQ), taking the larger
  of the district's and its qualifying speciality's; up to MAX_PER_CITY are kept. Ranking by jobs rather
  than by LQ stops a small, extreme speciality from outranking what most of a city does. A Harbor needs
  a footprint hex on or next to the sea.
* The Government plaza is held to GOVERNMENT_LQ, not MIN_LQ: every 군 has a county office, a police
  station and a fire station, and with few other employers they alone reach MIN_LQ in most rural 군.
* The Granary is the one district not measured in establishment jobs: a family farm is not an
  establishment. Its people are farm-household members whose main work is farming, forestry or fishing
  (kosis_farm), and its quotient is their share of (establishment jobs + those people), against the same
  national share.
* The city type `badge` comes from the strongest district, unless another listed district is extreme
  (LQ >= BADGE_LQ and >= BADGE_SHARE of the jobs), in which case the strongest such district wins. Its
  label is the speciality's nickname when one qualifies, else the district's generic nickname. A
  Government plaza in the national capital is "Capital city". No district → no badge ("diversified").
* A Granary names the city type only when farm workers are at least FARM_BADGE_SHARE of the place's jobs
  plus farm workers. Farm workers are people and the other districts are jobs, so a Granary's strength
  outranks lodging in 제주 and 강릉, which nobody would call farming towns; below the share the next
  district names the type.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..core.hexgrid import HexGrid
from ..core.paths import WEB_DATA
from ..core.store import load_interim, load_interim_payload, write_web
from ..sources import kosis_economic_census as census
from ..sources import kosis_farm
from .city_model import cities_of
from .world import COAST, OCEAN

REQUIRES = ["kosis_economic_census", "kosis_farm", "kr_boundaries", "_world", "cities.json"]
PRODUCES = ["districts.json"]

MIN_LQ = 1.25
GOVERNMENT_LQ = 2.5
MIN_JOBS = 500
MIN_SHARE = 0.01
SPECIALTY_LQ = 3.0
SPECIALTY_JOBS = 2000      # a speciality alone makes a district only when it is a real share of the place:
SPECIALTY_SHARE = 0.005    # at least this many jobs, or this share of the place's jobs
MAX_PER_CITY = 5
TOP_INDUSTRIES = 8
FARM_WORK = ("farming", "forestry", "fishing")
JOBS, FARM = "jobs", "farm"  # what a district counts: establishment jobs, or people working family farms
BADGE_LQ = 6.0
BADGE_SHARE = 0.03
FARM_BADGE_SHARE = 0.20    # a Granary names the city type only when farm workers are this share of the place

RULE_TEXT = (
    f"Jobs are workers at establishments in the {census.YEAR} economic census, counted where the establishment is. A "
    f"district appears when the jobs in its industries have a location quotient (the place's share of jobs in them "
    f"divided by the national share) of at least {MIN_LQ:g} and number at least {MIN_JOBS:,} or {MIN_SHARE:.0%} of the "
    f"place's jobs, or when one of its listed specialities has a location quotient of at least {SPECIALTY_LQ:g} with at "
    f"least {SPECIALTY_JOBS:,} jobs or {SPECIALTY_SHARE:.1%} of the place's jobs (and never fewer than {MIN_JOBS:,}). "
    f"The Government plaza needs a quotient of {GOVERNMENT_LQ:g}: a county office, police and fire station alone reach "
    f"{MIN_LQ:g} in most rural 군. The Granary counts people instead of jobs: farm-household members whose main work is "
    f"farming, forestry or fishing ({kosis_farm.YEAR} census of agriculture), as a share of establishment jobs plus "
    f"those people, because a family farm is not an establishment. Districts are ranked by how many jobs they have above the national norm (jobs minus "
    f"jobs divided by the quotient); up to {MAX_PER_CITY} per city. A Harbor also needs a city hex on or next to the "
    f"sea. A 특별시 or 광역시 is measured on its 시도 row. The city type is named after the strongest district, or "
    f"after a listed district with a quotient of at least {BADGE_LQ:g} and at least {BADGE_SHARE:.0%} of the jobs when "
    f"there is one, and labelled by its speciality when one passes; 'Capital city' goes only to a Government plaza in "
    f"the national capital. A Granary names the city type only when farm workers are at least {FARM_BADGE_SHARE:.0%} of "
    f"the place's jobs plus farm workers; below that the next district does."
)


def _d(id, name, color, ksic, sub, badge, labels, description, caveat=None, min_lq=MIN_LQ, basis=JOBS):
    return {
        "id": id, "name": name, "icon": "d-" + id.replace("_", "-"), "color": color, "ksic": ksic,
        "sub": sub, "badge": {"id": badge[0], "label": badge[1], "labels": labels}, "min_lq": min_lq,
        "basis": basis, "description": description, "caveat": caveat,
    }


CATALOG = [
    _d("campus", "Campus", "#4a7bd0", ["70", "853", "582", "62", "63"],
       {"70": "Research labs", "853": "Universities", "582": "Software", "62": "IT services", "63": "Information services"},
       ("scientific", "Knowledge city"),
       {"70": "Research city", "853": "College town", "582": "Tech city", "62": "Tech city", "63": "Tech city"},
       "Science and technology: research and development, universities and colleges, software, computer programming "
       "and information services (KSIC 70, 853, 582, 62, 63)."),
    _d("commercial_hub", "Commercial hub", "#d0a23a", ["K"],
       {"64": "Banking", "65": "Insurance", "66": "Securities & financial services"},
       ("commercial", "Finance city"), {"64": "Banking city", "65": "Insurance city", "66": "Finance city"},
       "Finance and insurance: banks, insurers, securities and other financial services (KSIC K)."),
    _d("industrial_zone", "Industrial zone", "#c2643a", ["C", "B"],
       {"261": "Semiconductors", "262": "Electronic components & displays", "30": "Motor vehicles",
        "31": "Ships & other transport equipment", "24": "Steel & primary metals", "20": "Chemicals", "19": "Oil refining",
        "21": "Pharmaceuticals", "28": "Electrical equipment & batteries", "29": "Machinery", "10": "Food products",
        "13": "Textiles", "23": "Cement, glass & ceramics", "05": "Coal mining", "07": "Quarrying & salt"},
       ("industrial", "Factory town"),
       {"261": "Semiconductor city", "262": "Electronics city", "30": "Motor city", "31": "Shipyard city",
        "24": "Steel city", "20": "Chemical city", "19": "Refinery town", "21": "Pharma city",
        "28": "Electrical-works city", "29": "Machinery city", "10": "Food-processing town", "13": "Textile city",
        "23": "Cement & ceramics town", "05": "Coal town", "07": "Quarry & salt-works town"},
       "Manufacturing and mining (KSIC C and B).",
       "Shipyards are read from the whole division 31 (ships, rolling stock, aircraft): the census withholds "
       "shipbuilding alone where one or two yards dominate (거제). Nationally three quarters of the division is shipbuilding."),
    _d("harbor", "Harbor", "#2f8fb0", ["50"], {"50": "Shipping"},
       ("maritime", "Port city"), {"50": "Port city"},
       "Water transport: shipping lines, coastal ferries and inland water transport (KSIC 50).",
       "Only for cities with a hex on or next to the sea. Shipping companies are counted at their offices; cargo "
       "handling in ports is not a separate industry in this table."),
    _d("theater_square", "Theater square", "#a15bc4", ["90", "59", "60"],
       {"90": "Arts, museums & libraries", "59": "Film, video & music", "60": "Broadcasting"},
       ("cultural", "Arts city"), {"90": "Arts city", "59": "Film city", "60": "Media city"},
       "Culture and media: creative arts, museums and libraries, film and music production, broadcasters "
       "(KSIC 90, 59, 60)."),
    _d("entertainment_complex", "Entertainment complex", "#d0508a", ["911", "912", "55"],
       {"912": "Amusement parks & casinos", "911": "Sports facilities", "55": "Lodging"},
       ("entertainment", "Resort city"), {"912": "Amusement town", "911": "Sports & golf town", "55": "Resort town"},
       "Leisure: sports facilities (golf, ski), amusement parks, casinos and other recreation, plus hotels and other "
       "lodging (KSIC 91, 55)."),
    _d("aerodrome", "Aerodrome", "#6a8fb8", ["51", "313"],
       {"51": "Airlines", "313": "Aircraft & spacecraft"},
       ("aviation", "Air hub"), {"51": "Air hub", "313": "Aerospace city"},
       "Aviation: air transport and the making of aircraft, spacecraft and their parts (KSIC 51, 313)."),
    _d("government_plaza", "Government plaza", "#8a9a5b", ["O"], {},
       ("governmental", "Government town"), {},
       "Public administration, defence administration and social security (KSIC O): ministries and agencies, local "
       "government, courts, police and fire services.",
       "Central and local government are not told apart, so the bar is higher than for other districts. Uniformed "
       "troops are not counted.", min_lq=GOVERNMENT_LQ),
    _d("aqueduct", "Aqueduct & dam", "#3aa0a0", ["D"], {},
       ("utility", "Power town"), {},
       "Electricity, gas and steam supply (KSIC D): power plants, the grid and gas utilities.",
       "Many rural 군 stand far above the national share in this section. The table does not say which establishments "
       "they are, so a Power town is not always a town with a power plant."),
    _d("granary", "Granary", "#7fa33a", [], {},
       ("agrarian", "Farming town"), {},
       f"Farming, forestry and fishing: members of farm households aged 15 and over whose main work it is "
       f"(농림어업총조사 {kosis_farm.YEAR}, KOSIS {kosis_farm.ORG}/{kosis_farm.TABLE}), counted where they live.",
       "People, not establishment jobs: the quotient is their share of establishment jobs plus those people. "
       f"The farm census is {kosis_farm.YEAR}, the jobs are {census.YEAR}.", basis=FARM),
]
BY_ID = {d["id"]: d for d in CATALOG}
IDS = [d["id"] for d in CATALOG]
# Industries listed in a place's "most specialised" table: every division and group fetched, plus the sections
# that have none of them inside.
TOP_CODES = census.DETAIL + ["A", "D", "E", "F", "G", "L", "N", "O", "Q", "S"]


def jobs(rec: dict, codes) -> dict:
    """{emp, suppressed}: jobs in `codes`, leaving out the ones the census withholds (`suppressed` counts
    them); emp is None when every code is withheld."""
    known = [rec.get(c) for c in codes if rec.get(c) is not None]
    return {"emp": sum(known) if known else None, "suppressed": len(codes) - len(known)}


def _r(x, nd=3):
    return None if x is None else round(x, nd)


def lq(emp, total, nat_emp, nat_total):
    if emp is None or not total or not nat_emp or not nat_total:
        return None
    return (emp / total) / (nat_emp / nat_total)


def excess(emp, q) -> float:
    """Jobs above the national norm: emp - emp / LQ (0 when LQ <= 1)."""
    return emp * (1 - 1 / q) if emp and q and q > 1 else 0.0


def farm_workers(rec: dict | None) -> int | None:
    """People of a kosis_farm record whose main work is farming, forestry or fishing; None without a row."""
    if not rec or any(rec.get(k) is None for k in FARM_WORK):
        return None
    return sum(rec[k] for k in FARM_WORK)


def evaluate(rec: dict, nation: dict, wet: bool = True, farm: int | None = None, nat_farm: int | None = None) -> list[dict]:
    """Every district that passes the rule for one place's jobs record, strongest first (max MAX_PER_CITY).
    `farm` and `nat_farm` are the place's and the nation's farm workers (the Granary; skipped when unknown)."""
    out = []
    total, nat_total = rec.get(census.TOTAL), nation[census.TOTAL]
    if not total:
        return out
    for d in CATALOG:
        if d["id"] == "harbor" and not wet:
            continue
        if d["basis"] == FARM:
            if farm is None or not nat_farm:
                continue
            v = {"emp": farm, "suppressed": 0}
            base, nat_emp, nat_base = total + farm, nat_farm, nat_total + nat_farm
        else:
            v = jobs(rec, d["ksic"])
            base, nat_emp, nat_base = total, jobs(nation, d["ksic"])["emp"], nat_total
        if not v["emp"]:
            continue
        dlq = lq(v["emp"], base, nat_emp, nat_base)
        share = v["emp"] / base
        broad = dlq is not None and dlq >= d["min_lq"] and (v["emp"] >= MIN_JOBS or share >= MIN_SHARE)
        subs = []
        for code in d["sub"]:
            emp = rec.get(code)
            if emp is None or emp < MIN_JOBS:
                continue
            slq = lq(emp, total, nation.get(code), nat_total)
            if slq is not None and slq > 1:
                subs.append((code, slq, emp, excess(emp, slq)))
        special = [x for x in subs if x[1] >= SPECIALTY_LQ and (x[2] >= SPECIALTY_JOBS or x[2] >= SPECIALTY_SHARE * total)]
        best_sub = max(special or subs, key=lambda x: x[3], default=None)
        specialty = bool(special)
        if not (broad or specialty):
            continue
        strength = max(excess(v["emp"], dlq) if broad else 0, best_sub[3] if specialty else 0)
        out.append({
            "id": d["id"], "lq": _r(dlq, 2), "emp": v["emp"], "share": _r(share, 4),
            "sub": best_sub[0] if best_sub else None, "sub_lq": _r(best_sub[1], 2) if best_sub else None,
            "sub_emp": best_sub[2] if best_sub else None,
            "via": "broad" if broad else "specialty", "strength": round(strength),
            "suppressed": v["suppressed"], "lower_bound": v["suppressed"] > 0,
        })
    out.sort(key=lambda r: -r["strength"])
    return out[:MAX_PER_CITY]


def badge_district(dists: list[dict]) -> dict | None:
    """The district the city type is named after: the strongest, unless a listed district is extreme."""
    dists = [d for d in dists if BY_ID[d["id"]]["basis"] != FARM or (d["share"] or 0) >= FARM_BADGE_SHARE]
    if not dists:
        return None
    extreme = [d for d in dists if d["lq"] is not None and d["lq"] >= BADGE_LQ and (d["share"] or 0) >= BADGE_SHARE]
    return max(extreme, key=lambda d: d["strength"]) if extreme else dists[0]


def badge_for(best: dict | None, capital: bool = False) -> dict | None:
    if not best:
        return None
    d = BY_ID[best["id"]]
    sub = best["sub"]
    use_sub = sub is not None and best["sub_lq"] is not None and best["sub_lq"] >= SPECIALTY_LQ
    label = d["badge"]["labels"].get(sub, d["badge"]["label"]) if use_sub else d["badge"]["label"]
    if capital and d["id"] == "government_plaza":
        label = "Capital city"
    if use_sub:
        text = f"{d['sub'][sub]}: {best['sub_lq']:.1f}× the national share of jobs"
    else:
        ge = "≥" if best.get("lower_bound") else ""
        text = f"{d['name']}: {ge}{best['lq']:.1f}× the national share of " + ("workers" if d["basis"] == FARM else "jobs")
    return {"id": d["badge"]["id"], "label": label, "district": d["id"], "text": text, "basis": "census"}


def top_industries(rec: dict, nation: dict) -> list[dict]:
    total = rec.get(census.TOTAL)
    top = []
    for code in TOP_CODES:
        emp = rec.get(code)
        if emp is None or emp < MIN_JOBS:
            continue
        ilq = lq(emp, total, nation.get(code), nation[census.TOTAL])
        if ilq is not None:
            top.append({"ksic": code, "emp": emp, "lq": _r(ilq, 2)})
    top.sort(key=lambda r: -r["lq"])
    return top[:TOP_INDUSTRIES]


def coastal_cities(cities: list[dict], world: dict) -> set[str]:
    """Ids of cities with a footprint hex that is sea or next to sea."""
    grid = HexGrid(**world["grid"])
    water = world["water"]
    out = set()
    for c in cities:
        cells = c.get("footprint") or ([c["cell"]] if c.get("cell") is not None else [])
        if any(water[n] in (OCEAN, COAST) for cell in cells for n in [cell, *grid.neighbours(cell)]):
            out.add(c["id"])
    return out


def city_row(rec: dict | None, nation: dict, wet: bool, capital: bool, farm: int | None = None,
             nat_farm: int | None = None) -> dict | None:
    """One districts.json city entry from the place's jobs record; None without one."""
    if not rec or not rec.get(census.TOTAL):
        return None
    dists = evaluate(rec, nation, wet, farm, nat_farm)
    return {"emp": rec[census.TOTAL], "farm": farm, "top": top_industries(rec, nation), "districts": dists,
            "badge": badge_for(badge_district(dists), capital)}


def build() -> None:
    payload = load_interim_payload("kosis_economic_census")
    data = payload["data"]
    nation = data["nation"]
    bounds = load_interim("kr_boundaries")
    cities = json.loads((WEB_DATA / "cities.json").read_text())
    by_id = {c["id"]: c for c in cities}
    wet = coastal_cities(cities, load_interim("_world"))
    farms = load_interim("kosis_farm")
    nat_farm = farm_workers(farms["nation"])

    out_cities: dict[str, dict | None] = {}
    for c in cities_of(bounds):
        level = "states" if c.whole_sido else "counties"
        key = c.state_fips if c.whole_sido else c.id
        out_cities[c.id] = city_row(data[level].get(key), nation, c.id in wet, bool(by_id.get(c.id, {}).get("capital")),
                                    farm_workers(farms[level].get(key)), nat_farm)

    out_counties = {}
    for geoid, rec in sorted(data["counties"].items()):
        if rec.get(census.TOTAL):
            dists = evaluate(rec, nation, True, farm_workers(farms["counties"].get(geoid)), nat_farm)
            out_counties[geoid] = {"emp": rec[census.TOTAL], "districts": [[d["id"], d["lq"], d["emp"]] for d in dists]}

    doc = {
        "version": 1,
        "vintage": payload["vintage"],
        "year": data["year"],
        "sources": ["kosis_economic_census", "kosis_farm"],
        "rule": {"min_lq": MIN_LQ, "government_lq": GOVERNMENT_LQ, "min_jobs": MIN_JOBS, "min_share": MIN_SHARE,
                 "specialty_lq": SPECIALTY_LQ, "specialty_jobs": SPECIALTY_JOBS, "specialty_share": SPECIALTY_SHARE,
                 "max_per_city": MAX_PER_CITY, "harbor_needs_sea": True, "badge_lq": BADGE_LQ,
                 "badge_share": BADGE_SHARE, "text": RULE_TEXT,
                 "county_note": "A 시군구's districts use the same rule on its own row, without the Harbor sea test."},
        "catalog": [dict(d, ksic=list(d["ksic"])) for d in CATALOG],
        "industries": {code: {"title": title, "kr_emp": nation.get(code)} for code, title in data["industries"].items()
                       if code != census.TOTAL},
        "national": {"emp": nation[census.TOTAL], "farm": nat_farm},
        "cities": out_cities,
        "counties": out_counties,
    }
    write_web("districts.json", doc)
    badges: dict[str, int] = {}
    for r in out_cities.values():
        label = r["badge"]["label"] if r and r["badge"] else "Diversified"
        badges[label] = badges.get(label, 0) + 1
    print(f"    {len(out_cities)} cities, {len(out_counties)} 시군구; city types: "
          + ", ".join(f"{k} {v}" for k, v in sorted(badges.items(), key=lambda kv: -kv[1])))


# ---------------------------------------------------------------------------------------------- check


def check(web_dir: Path) -> list[tuple[str, str]]:
    web_dir = Path(web_dir)
    p = web_dir / "districts.json"
    if not p.exists():
        return [("NOTE", "districts.json: missing (optional, skipped)")]
    out: list[tuple[str, str]] = []
    bad = lambda m: out.append(("FAIL", f"districts.json: {m}"))  # noqa: E731
    try:
        doc = json.loads(p.read_text())
    except ValueError as exc:
        return [("FAIL", f"districts.json: invalid JSON ({exc})")]
    if not isinstance(doc, dict):
        return [("FAIL", "districts.json: top level is not an object")]
    for k in ("version", "vintage", "year", "sources", "rule", "catalog", "industries", "national", "cities", "counties"):
        if k not in doc:
            bad(f"missing key {k!r}")
    if out:
        return out
    sp = web_dir / "sources.json"
    if sp.exists() and isinstance(doc["sources"], list):
        try:
            known = {x.get("id") for x in json.loads(sp.read_text()) if isinstance(x, dict)}
        except (ValueError, AttributeError):
            known = None
        if known is not None and set(doc["sources"]) - known:
            out.append(("WARN", f"districts.json: sources missing from sources.json: {sorted(set(doc['sources']) - known)}"))
    if doc["version"] != 1:
        bad(f"version {doc['version']!r} != 1")
    if not isinstance(doc["sources"], list) or not doc["sources"]:
        bad("sources must be a non-empty list")
    if not isinstance(doc["rule"], dict) or not isinstance(doc["rule"].get("text"), str):
        bad("rule.text missing")
    cat = doc["catalog"]
    ids = [d.get("id") for d in cat] if isinstance(cat, list) else []
    if ids != IDS:
        bad(f"catalog ids {ids} != {IDS}")
    industries = doc["industries"] if isinstance(doc["industries"], dict) else {}
    for d in cat if isinstance(cat, list) else []:
        for k in ("name", "icon", "color", "ksic", "sub", "badge", "description"):
            if k not in d:
                bad(f"catalog {d.get('id')}: missing {k!r}")
        for code in [*d.get("ksic", []), *d.get("sub", {})]:
            if code not in industries:
                bad(f"catalog {d.get('id')}: KSIC {code!r} is not in industries")
    cities_path = web_dir / "cities.json"
    city_ids = None
    if cities_path.exists():
        try:
            city_ids = {c.get("id") for c in json.loads(cities_path.read_text()) if isinstance(c, dict)}
        except (ValueError, TypeError, AttributeError):
            city_ids = None
    cities = doc["cities"] if isinstance(doc["cities"], dict) else {}
    if city_ids is not None:
        missing = city_ids - set(cities)
        extra = set(cities) - city_ids
        if missing:
            bad(f"{len(missing)} cities.json ids missing, e.g. {sorted(missing)[:3]}")
        if extra:
            bad(f"{len(extra)} ids not in cities.json, e.g. {sorted(extra)[:3]}")
    n_null = n_badge = n_lower = 0
    counts = {i: 0 for i in IDS}
    for cid, row in cities.items():
        if row is None:
            n_null += 1
            continue
        if not isinstance(row.get("emp"), (int, float)) or row["emp"] <= 0:
            bad(f"city {cid}: emp must be a positive number")
        dl = row.get("districts")
        if not isinstance(dl, list) or len(dl) > MAX_PER_CITY:
            bad(f"city {cid}: districts must be a list of at most {MAX_PER_CITY}")
            continue
        for d in dl:
            if d.get("id") not in counts:
                bad(f"city {cid}: unknown district {d.get('id')!r}")
                continue
            counts[d["id"]] += 1
            if d.get("emp") is None or d["emp"] <= 0:
                bad(f"city {cid}: district {d['id']} without jobs")
            if d.get("lower_bound") != (d.get("suppressed", 0) > 0):
                bad(f"city {cid}: district {d['id']} lower_bound disagrees with suppressed")
            if d.get("lower_bound"):
                n_lower += 1
        for t in row.get("top") or []:
            if t.get("ksic") not in industries:
                bad(f"city {cid}: top industry {t.get('ksic')!r} not in industries")
        b = row.get("badge")
        if b is not None:
            n_badge += 1
            if not dl or b.get("district") not in {d.get("id") for d in dl}:
                bad(f"city {cid}: badge does not name one of its districts")
        elif badge_district(dl) is not None:
            bad(f"city {cid}: districts but no badge")
    for geoid, row in (doc["counties"] or {}).items():
        if not isinstance(row, dict) or not isinstance(row.get("districts"), list):
            bad(f"시군구 {geoid}: needs a districts list (empty when none passes)")
    if any(lv == "FAIL" for lv, _ in out):
        return out[:50]
    out.append(("PASS", f"districts.json: {len(cities)} cities ({n_null} without jobs data), {n_badge} with a city "
                        f"type, {len(doc['counties'])} 시군구"))
    out.append(("NOTE", "districts.json: cities per district: " + ", ".join(f"{k} {v}" for k, v in counts.items())))
    out.append(("NOTE", f"districts.json: {n_lower} city districts are lower bounds (a withheld industry left out)"))
    return out
