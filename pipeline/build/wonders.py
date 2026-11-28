"""Wonders: national parks, UNESCO World Heritage sites and the largest universities, each picked by a
published rule. Nothing is hand-picked.

* national_park: the N_PARKS most-visited national parks (국립공원공단 visitor counts, one year).
* world_heritage: every South Korean World Heritage site in Wikidata, one wonder per World Heritage number.
* university: the N_UNIVERSITIES universities with the most enrolled students, at most PER_CITY per city.

The visitor and enrolment tables carry names only. Each name is joined to a Wikidata point; a name without
one cannot be drawn and is listed in the file with the rank it would have had.

Writes web/data/wonders.json (loaded eagerly; a few tens of kB).
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

from ..core.hexgrid import HexGrid
from ..core.store import load_interim, load_interim_payload, write_web
from ..core.text import bi, is_bi
from .sites import SiteLocator, join_names

REQUIRES = ["_world", "kr_boundaries", "knps_visitors", "academyinfo", "wikidata_points"]
PRODUCES = ["wonders.json"]

N_PARKS, N_UNIVERSITIES, PER_CITY = 12, 15, 2
PARK_SUFFIX = "국립공원"
COASTAL_SUFFIXES = ("해상", "해안", "반도")  # 한려해상, 다도해해상, 태안해안, 변산반도: shore and island parks
CAMPUS_KINDS = ("대학교", "산업대학", "교육대학")  # schools students attend in person; not 사이버대학 or 방송통신대학
NATIONAL_PREFIX = "국립"
UNIVERSITY_SUFFIX = "대학교"
_WHS_NUMBER = re.compile(r"^(\d+)(bis|ter)?$")
EAGER_BUDGET_BYTES = 300_000
KINDS = {"natural", "university", "landmark"}

NO_LANDMARKS = bi(
    "No landmark family: the candidate was 국보 (National Treasures) from 국가유산청, but its open data gives "
    "no size or visitor figure to rank by, only a designation number that the agency itself stopped "
    "using in 2021 because it reads as a ranking and is not one. With no honest rule, none are shown.",
    "명소 계열은 두지 않았습니다. 후보는 국가유산청의 국보였지만, 공개 자료에는 순위를 매길 규모나 관람객 수가 없고 "
    "지정번호만 있습니다. 지정번호는 서열처럼 읽히지만 서열이 아니어서 국가유산청도 2021년에 쓰지 않기로 했습니다. "
    "정직하게 적용할 규칙이 없으므로 하나도 표시하지 않습니다.")


def _rules(park_year: int, univ_year: int) -> list[dict]:
    return [
        {"id": "national_park", "kind": "natural", "year": park_year, "name": bi("National parks", "국립공원"),
         "text": bi(
             f"The {N_PARKS} national parks with the most visitors in {park_year} (국립공원공단 visitor counts on "
             "KOSIS), among the parks that can be placed. Each stands at the point Wikidata gives the park, "
             "which for a park of many islands or peaks is one spot inside it. Odongdo, a district of Hallyeohaesang "
             "that the table counts on its own, is not a park and is left out.",
             f"{park_year}년 탐방객이 가장 많은 국립공원 {N_PARKS}곳입니다(KOSIS의 국립공원공단 탐방객 수). 지도에 놓을 "
             "수 있는 공원 가운데서 골랐습니다. 공원은 Wikidata가 주는 좌표에 놓는데, 섬이나 봉우리가 여럿인 공원은 그 "
             "안의 한 지점입니다. 표에 따로 집계된 오동도는 한려해상의 한 지구일 뿐 공원이 아니어서 뺐습니다.")},
        {"id": "world_heritage", "kind": "landmark", "name": bi("World Heritage sites", "세계유산"),
         "text": bi(
             "Every UNESCO World Heritage site in South Korea, one wonder per World Heritage number, ordered by "
             "that number (the order of inscription). A site made of many places (조선왕릉, 산사, 서원, 갯벌) "
             "stands at the one point Wikidata gives the site as a whole; its components are not drawn "
             "separately.",
             "한국의 모든 유네스코 세계유산입니다. 세계유산 번호 하나가 불가사의 하나이며 번호순(등재순)으로 늘어놓습니다. "
             "여러 곳으로 이루어진 유산(조선왕릉, 산사, 서원, 갯벌)은 Wikidata가 유산 전체에 주는 한 지점에 놓고 "
             "구성 요소는 따로 그리지 않습니다.")},
        {"id": "university", "kind": "university", "year": univ_year, "name": bi("Universities", "대학교"),
         "text": bi(
             f"The {N_UNIVERSITIES} universities with the most enrolled students at their main campus in the "
             f"{univ_year} 대학알리미 disclosure, at most {PER_CITY} per city, among those that can be placed. "
             "Distance universities (사이버대학, 방송통신대학) are left out: their students are not on a campus. "
             "Placed at the Wikidata university of the same Korean name. Size is the only measure available: "
             "research spending by university is not published in a key-free file.",
             f"{univ_year}년 대학알리미 공시에서 본교 재학생이 가장 많은 대학교 {N_UNIVERSITIES}곳입니다. 도시마다 "
             f"{PER_CITY}곳까지만 두고, 지도에 놓을 수 있는 대학 가운데서 골랐습니다. 원격대학(사이버대학, 방송통신대학)은 "
             "학생이 캠퍼스에 있지 않아서 뺐습니다. 한국어 이름이 같은 Wikidata 대학교의 좌표에 놓습니다. 쓸 수 있는 "
             "기준은 규모뿐입니다. 대학별 연구비는 인증키 없이 받을 수 있는 파일로 공개되지 않습니다.")},
    ]


def _site(wid, name, short, kind, rule, rank, metrics, at, **extra) -> dict:
    return {"id": wid, "name": name, "short": short, "kind": kind, "rule": rule, "rank": rank, "metrics": metrics,
            **at, "cells": None, "curated": False, **extra}


# ------------------------------------------------------------------ national parks


def park_labels(name: str) -> list[str]:
    return [name + PARK_SUFFIX, name]


def select_parks(visitors: dict[str, int], placed: dict[str, dict], n: int = N_PARKS) -> list[tuple[str, int]]:
    """The n most-visited parks among those with a point: [(name, visitors)], largest first."""
    ranked = sorted(((name, v) for name, v in visitors.items() if name in placed), key=lambda t: (-t[1], t[0]))
    return ranked[:n]


def parks(loc: SiteLocator, table: dict, wd_parks: list[dict]) -> tuple[list[dict], list[dict], str]:
    joined = join_names("national parks by Korean name (Wikidata)", list(table["parks"]), wd_parks, park_labels)
    spot = {}
    for name, row in joined.matched.items():
        at = loc.place(row["lon"], row["lat"])
        if at is None:
            joined.unmatched.append(name)
        else:
            spot[name] = (row, at)
    out = []
    for rank, (name, visits) in enumerate(select_parks(table["parks"], spot), 1):
        row, at = spot[name]
        metrics = {"visits": visits, "year": table["year"], "coastal": name.endswith(COASTAL_SUFFIXES)}
        out.append(_site(f"park-{row['qid']}", name + PARK_SUFFIX, name, "natural", "national_park", rank, metrics, at,
                         name_en=row.get("en"), ref=row["qid"]))
    unplaced = [{"name": n, "visits": table["parks"][n]} for n in joined.unmatched]
    return out, unplaced, joined.report()


# ------------------------------------------------------------------ world heritage


# World Heritage number → Korean name, for a site whose Wikidata item has no Korean label. Typed by hand (the
# Korean rendering of the UNESCO inscription name), not read from a file; Wikidata's label wins once it exists.
KOREAN_NAME = {736: "석굴암과 불국사"}


def whs_number(whs: str | None) -> int | None:
    """The World Heritage number of a site item: '816' → 816, '1264bis' → 1264 (an extended site).
    None for a component ('1498-001') or an item without an id."""
    m = _WHS_NUMBER.match(whs or "")
    return int(m.group(1)) if m else None


def select_heritage(rows: list[dict]) -> tuple[list[tuple[int, dict]], list[str]]:
    """One row per World Heritage number, in number order; and the names of site items without a point."""
    sites: dict[int, dict] = {}
    no_point = []
    for row in rows:
        number = whs_number(row.get("whs"))
        if number is None or number in sites:
            continue
        if row.get("lon") is None or row.get("lat") is None:
            no_point.append(row.get("ko") or row.get("en") or row["qid"])
            continue
        sites[number] = row
    return sorted(sites.items()), no_point


def heritage(loc: SiteLocator, rows: list[dict]) -> tuple[list[dict], list[dict]]:
    picked, no_point = select_heritage(rows)
    out, unplaced = [], [{"name": n} for n in no_point]
    for number, row in picked:
        name = row.get("ko") or KOREAN_NAME.get(number) or row.get("en")
        at = loc.place(row["lon"], row["lat"])
        if at is None:
            unplaced.append({"name": name})
            continue
        metrics = {"whs_id": number, "korean_name": name != row.get("en") or row.get("ko") is not None}
        out.append(_site(f"whs-{number}", name, name, "landmark", "world_heritage", len(out) + 1, metrics, at,
                         name_en=row.get("en"), ref=row["qid"]))
    return out, unplaced


# ------------------------------------------------------------------ universities


def university_labels(name: str) -> list[str]:
    """A school's name and, for one that put 국립 in front of its name, the name without it."""
    return [name] + ([name[len(NATIONAL_PREFIX):]] if name.startswith(NATIONAL_PREFIX) else [])


def short_university(name: str) -> str:
    return name[: -len(UNIVERSITY_SUFFIX)] + "대" if name.endswith(UNIVERSITY_SUFFIX) else name


def select_universities(schools: list[dict], city_of, n: int = N_UNIVERSITIES, per_city: int = PER_CITY):
    """Walk campus schools from the largest down, keeping at most `per_city` per city until `n` are kept.

    `city_of(school)` answers the school's city id, or None when it cannot be placed. Returns
    (kept schools, names skipped by the city cap, names that could not be placed), the last two only
    for schools that ranked above the last one kept.
    """
    kept, capped, unplaced, per = [], [], [], Counter()
    for s in sorted((s for s in schools if s["kind"] in CAMPUS_KINDS), key=lambda s: (-s["students"], s["name"])):
        if len(kept) == n:
            break
        city = city_of(s)
        if city is None:
            unplaced.append(s["name"])
        elif per[city] >= per_city:
            capped.append(s["name"])
        else:
            per[city] += 1
            kept.append(s)
    return kept, capped, unplaced


def universities(loc: SiteLocator, table: dict, wd_univ: list[dict]) -> tuple[list[dict], list[dict], list[str], str]:
    campus = [s for s in table["schools"] if s["kind"] in CAMPUS_KINDS]
    joined = join_names("universities by Korean name (Wikidata)", [s["name"] for s in campus], wd_univ, university_labels)
    spot = {}
    for name, row in joined.matched.items():
        at = loc.place(row["lon"], row["lat"])
        if at is not None and at["cbsa"]:
            spot[name] = (row, at)
    students = {s["name"]: s["students"] for s in campus}
    kept, capped, unplaced = select_universities(campus, lambda s: spot[s["name"]][1]["cbsa"] if s["name"] in spot else None)
    out = []
    for rank, s in enumerate(kept, 1):
        row, at = spot[s["name"]]
        metrics = {"students": s["students"], "year": table["year"], "school_kind": s["kind"]}
        out.append(_site(f"univ-{row['qid']}", s["name"], short_university(s["name"]), "university", "university", rank,
                         metrics, at, name_en=row.get("en"), ref=row["qid"]))
    return out, [{"name": n, "students": students[n]} for n in unplaced], capped, joined.report()


# ------------------------------------------------------------------ build


def build() -> None:
    world = load_interim("_world")
    loc = SiteLocator(world, load_interim("kr_boundaries"))
    visits_p, univ_p, points_p = (load_interim_payload(n) for n in ("knps_visitors", "academyinfo", "wikidata_points"))
    points = points_p["data"]

    park_sites, parks_out, park_line = parks(loc, visits_p["data"], points["national_parks"])
    whs_sites, whs_out = heritage(loc, points["world_heritage"])
    univ_sites, univ_out, capped, univ_line = universities(loc, univ_p["data"], points["universities"])
    wonders = park_sites + whs_sites + univ_sites
    doc = {
        "version": 1,
        "vintage": {"parks": visits_p["vintage"], "universities": univ_p["vintage"], "points": points_p["vintage"]},
        "sources": ["knps_visitors", "academyinfo", "wikidata_points"],
        "rules": _rules(visits_p["data"]["year"], univ_p["data"]["year"]),
        "notes": NO_LANDMARKS,
        "national": {"park_visits": visits_p["data"]["total"], "park_visits_year": visits_p["data"]["year"],
                     "world_heritage_sites": len(whs_sites) + len(whs_out),
                     "campus_universities": sum(1 for s in univ_p["data"]["schools"] if s["kind"] in CAMPUS_KINDS)},
        "wonders": wonders,
        "unplaced": {"national_park": parks_out, "world_heritage": whs_out, "university": univ_out},
        "capped": {"university": capped},
    }
    write_web("wonders.json", doc)
    print(f"    {park_line}")
    print(f"    {univ_line.split(';')[0]} (every campus school is tried; only the top of the list matters)")
    print(f"    {len(wonders)} wonders: {dict(Counter(x['rule'] for x in wonders))}")
    print(f"    universities skipped by the per-city cap: {', '.join(capped) or 'none'}; "
          f"ranked high but not placed: {', '.join(u['name'] for u in univ_out) or 'none'}")
    if whs_out:
        print(f"    World Heritage sites not placed: {', '.join(u['name'] for u in whs_out)}")
    no_korean = [x["name"] for x in whs_sites if not x["metrics"]["korean_name"]]
    if no_korean:
        print(f"    World Heritage sites without a Korean name in Wikidata (English shown): {', '.join(no_korean)}")


# ------------------------------------------------------------------ check


def check(web_dir) -> list[tuple[str, str]]:
    from .infrastructure import _is_num, check_sites

    path = Path(web_dir) / "wonders.json"
    if not path.exists():
        return [("NOTE", "wonders.json not built (optional; run: build wonders --deps)")]
    d = json.loads(path.read_text())
    bad = []
    if d.get("version") != 1:
        bad.append("version must be 1")
    if not isinstance(d.get("sources"), list) or not d.get("sources"):
        bad.append("sources must be a non-empty list")
    rules = {r.get("id"): r for r in d.get("rules") or []}
    if not rules or not all(is_bi(r.get("text")) and r.get("kind") in KINDS for r in rules.values()):
        bad.append("rules must each have an id, a kind and text")
    wonders = d.get("wonders") or []
    wpath = Path(web_dir) / "world.json"
    world = json.loads(wpath.read_text()) if wpath.exists() else None
    if world and "grid" in world:
        cpath = Path(web_dir) / "cities.json"
        city_ids = {c["id"] for c in json.loads(cpath.read_text())} if cpath.exists() else None
        bad += check_sites(wonders, world, city_ids, (), 0)
        n_cells = HexGrid(**world["grid"]).size
    else:
        n_cells = 0
    ranks = Counter()
    for x in wonders:
        tag = f"wonder {x.get('id')!r}"
        r = rules.get(x.get("rule"))
        if r is None or x.get("kind") != r.get("kind"):
            bad.append(f"{tag}: unknown rule, or kind differs from its rule's")
        if not isinstance(x.get("rank"), int) or x["rank"] < 1:
            bad.append(f"{tag}: rank must be an int >= 1")
        ranks[(x.get("rule"), x.get("rank"))] += 1
        if not isinstance(x.get("name"), str) or not isinstance(x.get("short"), str):
            bad.append(f"{tag}: name/short missing")
        m = x.get("metrics")
        if not isinstance(m, dict):
            bad.append(f"{tag}: metrics must be an object")
            continue
        for k in ("visits", "students"):
            if m.get(k) is not None and not (_is_num(m[k]) and m[k] > 0):
                bad.append(f"{tag}: metrics.{k} must be > 0 or null")
        if x.get("cells") is not None and not (x["cells"] and all(isinstance(c, int) and 0 <= c < n_cells for c in x["cells"])):
            bad.append(f"{tag}: cells must be null or a non-empty list of cells")
        if x.get("curated") is not False:
            bad.append(f"{tag}: curated must be false (no rule here is hand-picked)")
    dup = [k for k, v in ranks.items() if v > 1]
    if dup:
        bad.append(f"duplicate ranks within a rule: {dup[:3]}")
    for rule, key in (("national_park", "visits"), ("university", "students")):
        values = [x["metrics"].get(key) for x in wonders if x.get("rule") == rule and isinstance(x.get("metrics"), dict)]
        if values != sorted(values, reverse=True):
            bad.append(f"{rule} wonders are not in order of {key}")
    out = [("FAIL", f"wonders.json: {m}") for m in bad[:12]]
    if len(bad) > 12:
        out.append(("FAIL", f"wonders.json: … and {len(bad) - 12} more problems"))
    size = path.stat().st_size
    out.append(("WARN" if size > EAGER_BUDGET_BYTES else "PASS",
                f"wonders.json {size / 1e3:.0f} kB (eager budget ~{EAGER_BUDGET_BYTES // 1000} kB)"))
    n = len(wonders)
    by_rule = Counter(x.get("rule") for x in wonders)
    if not bad:
        out.append(("PASS", f"wonders.json: {n} wonders ({', '.join(f'{v} {k}' for k, v in by_rule.items())}), "
                            "every one tagged with a 시군구 and city"))
    for rule, rows in (d.get("unplaced") or {}).items():
        if rows:
            out.append(("NOTE", f"wonders.json {rule}: {len(rows)} named in the source but not placed: "
                                + ", ".join(str(r.get("name")) for r in rows)))
    if not 30 <= n <= 60:
        out.append(("WARN", f"wonders.json: {n} wonders (expected about 30-60)"))
    return out
