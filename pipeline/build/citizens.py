"""Citizens: each city's mix of people for the City View's person icons.

Five rows per city, each from the table that publishes it for every 시군구:

* workforce  employed residents by occupation group (지역별고용조사)
* age        registered residents by age (행정안전부 주민등록, five-year bands)
* commute    people travelling to work by the means they use (인구주택총조사)
* education  people aged 15 and over by the highest school attended (인구주택총조사)
* religion   Korean nationals by religion (인구주택총조사)

A city's row is the sum of its member 시군구, so a metropolitan city is the sum of its 구 and 군. The
census publishes birthplace by 시도 only, so there is no "origin" row; religion takes its place.

Icon counts (`figures`) are computed here with largest-remainder rounding, so each row's figures add up
exactly to its icon count and the frontend only draws them. A row is null (never zeros) when a member
unit has no row in its table.

`specialists` lists the categories whose share is at least SPECIALIST_HIGH or at most SPECIALIST_LOW
times the national share (up to MAX_HIGH over-represented, strongest first, then up to MAX_LOW
under-represented; categories under MIN_SHARE in both the city and the nation are skipped as noise).
`reliable` is false for a city with fewer than RELIABLE_FROM employed residents: its occupation groups
are published as one or two thousand each, and its census rows are a 20% sample of few people.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from ..core.store import load_interim, write_web
from ..core.text import Bi, bi, same
from ..sources import kosis_census, kosis_occupation, mois_population
from .city_model import cities_of
from .counties import band_range

REQUIRES = ["kr_boundaries", "mois_population", "kosis_census", "kosis_occupation", "cities.json"]
PRODUCES = ["citizens.json"]

FIGURES = {"workforce": 20, "age": 10, "commute": 10}
SPECIALIST_HIGH = 1.5
SPECIALIST_LOW = 0.67
MIN_SHARE = 0.01
MAX_HIGH, MAX_LOW = 4, 2  # specialists kept: the strongest over- and under-represented categories
RELIABLE_FROM = kosis_occupation.RELIABLE_FROM

_OCC_TABLE = f"KOSIS {kosis_occupation.ORG}/{kosis_occupation.TABLE}"
_OCC = bi(f"지역별고용조사 {kosis_occupation.PERIOD_LABEL}, {_OCC_TABLE}",
          f"지역별고용조사 {kosis_occupation.PERIOD_LABEL_KO}, {_OCC_TABLE}")
_CENSUS = bi(f"인구주택총조사 {kosis_census.YEAR}", f"인구주택총조사 {kosis_census.YEAR}년")
_MOIS = same(f"행정안전부, {mois_population.MONTH[0]}-{mois_population.MONTH[1]:02d}")


def _census(key: str) -> Bi:
    table = f"KOSIS {kosis_census.ORG}/{kosis_census.BY_KEY[key].tbl}"
    return bi(f"{_CENSUS.en}, {table}", f"{_CENSUS.ko}, {table}")


def _g(key, label, icon, parts, lines):
    """A category: `parts` are the keys of its source table that it adds up; `lines` names those table rows
    (the table's own Korean labels, so the same in both languages) or, for age, says the range in words."""
    return {"key": key, "label": label, "icon": icon, "lines": lines if isinstance(lines, Bi) else same(lines),
            "_parts": tuple(parts)}


AGE_GROUPS = (("child", 0, 14), ("young", 15, 34), ("midlife", 35, 64), ("elder", 65, None))
GROUPS = {
    "workforce": [
        _g("professional", bi("Managers & professionals", "관리자, 전문가"), "c-executive", ["professional"],
           "관리자, 전문가 및 관련종사자"),
        _g("office", bi("Office workers", "사무 종사자"), "c-clerk", ["office"], "사무 종사자"),
        _g("service_sales", bi("Service & sales workers", "서비스, 판매 종사자"), "c-service", ["service_sales"],
           "서비스, 판매 종사자"),
        _g("farming", bi("Farm, forestry & fishery workers", "농림어업 숙련 종사자"), "c-farmer", ["farming"],
           "농림어업 숙련종사자"),
        _g("craft", bi("Craft workers & machine operators", "기능, 기계조작, 조립 종사자"), "c-maker", ["craft"],
           "기능, 기계조작, 조립 종사자"),
        _g("labourer", bi("Labourers", "단순노무 종사자"), "c-builder", ["labourer"], "단순노무 종사자"),
    ],
    "age": [
        _g("child", bi("Children (under 15)", "어린이 (15세 미만)"), "c-child", [], bi("ages 0 to 14", "0~14세")),
        _g("young", bi("Young adults (15-34)", "청년 (15-34세)"), "c-young", [], bi("ages 15 to 34", "15~34세")),
        _g("midlife", bi("Middle-aged (35-64)", "중장년 (35-64세)"), "c-midlife", [], bi("ages 35 to 64", "35~64세")),
        _g("elder", bi("Elders (65+)", "고령자 (65세 이상)"), "c-elder", [], bi("ages 65 and over", "65세 이상")),
    ],
    "commute": [
        _g("car", bi("Car or truck", "승용차, 화물차"), "c-car", ["car", "truck"], "승용차, 승합차 + 화물차"),
        _g("transit", bi("Bus, subway or rail", "버스, 지하철, 철도"), "c-transit", ["bus", "coach", "subway", "rail"],
           "광역, 시내, 마을버스 + 고속, 시외버스 + 전철, 지하철 + 철도"),
        _g("mixed", bi("Two or more means", "복합수단"), "c-mixed", ["mixed"], "복합수단"),
        _g("walk", bi("On foot", "도보"), "c-walk", ["walk"], "걸어서만 이동"),
        _g("shuttle", bi("Company or school shuttle", "통근, 통학 차량"), "c-carpool", ["shuttle"], "통근, 통학차량"),
        _g("other", bi("Bicycle, scooter, taxi & other", "자전거, 개인형 이동장치, 택시, 기타"), "c-bike",
           ["bicycle", "scooter", "taxi", "other"], "자전거 + 개인형 이동장치 + 택시 + 기타"),
    ],
    "education": [
        _g("lower", bi("Middle school or less", "중학교 이하"), "c-edu0", ["none", "primary", "middle"],
           "받지 않았음 + 초등학교 + 중학교"),
        _g("high", bi("High school", "고등학교"), "c-edu1", ["high"], "고등학교"),
        _g("college", bi("College (under 4 years)", "대학 (4년제 미만)"), "c-edu2", ["college"], "대학(4년제 미만)"),
        _g("university", bi("University (4 years)", "대학교 (4년제 이상)"), "c-edu3", ["university"], "대학교(4년제 이상)"),
        _g("graduate", bi("Graduate school", "대학원"), "c-edu4", ["masters", "doctorate"], "대학원 석사 + 박사 과정"),
    ],
    "religion": [
        _g("none", bi("No religion", "종교 없음"), "c-secular", ["none"], "종교없음"),
        _g("protestant", bi("Protestant", "개신교"), "c-protestant", ["protestant"], "기독교(개신교)"),
        _g("buddhist", bi("Buddhist", "불교"), "c-buddhist", ["buddhist"], "불교"),
        _g("catholic", bi("Catholic", "천주교"), "c-catholic", ["catholic"], "기독교(천주교)"),
        _g("other", bi("Other religions", "기타 종교"), "c-faith-other",
           ["won_buddhist", "confucian", "cheondoist", "daesun", "daejong", "other"],
           "원불교 + 유교 + 천도교 + 대순진리회 + 대종교 + 기타"),
    ],
}
ROW_LABELS = {
    "workforce": bi(f"Employed residents by occupation ({_OCC.en})", f"직업별 취업자 ({_OCC.ko})"),
    "age": bi(f"Registered residents by age ({_MOIS.en})", f"연령별 주민등록인구 ({_MOIS.ko})"),
    "commute": bi(f"People travelling to work, by means ({_census('commute_mode').en})",
                  f"이용 교통수단별 통근 인구 ({_census('commute_mode').ko})"),
    "education": bi(f"People aged 15 and over by the highest school attended ({_census('education').en})",
                    f"교육 정도별 15세 이상 인구 ({_census('education').ko})"),
    "religion": bi(f"Korean nationals by religion ({_census('religion').en})", f"종교별 내국인 ({_census('religion').ko})"),
}
SOURCES = {"workforce": "kosis_occupation", "age": "mois_population", "commute": "kosis_census",
           "education": "kosis_census", "religion": "kosis_census"}
RULE_TEXT = bi(
    f"A city's row adds up its member 시군구. Figures are rounded with the largest-remainder method so "
    f"each row adds up exactly. A specialist is a category whose share is at least {SPECIALIST_HIGH:g}× "
    f"or at most {SPECIALIST_LOW:g}× the national share (categories under {MIN_SHARE:.0%} both here and "
    f"nationally are skipped); up to {MAX_HIGH} over- and {MAX_LOW} under-represented are listed. A city "
    f"with fewer than {RELIABLE_FROM:,} employed residents is marked unreliable: its occupation groups "
    f"are published in thousands and its census rows are a 20% sample of few people. Commute shares are "
    f"of people who travel to work, not of all residents. Shares and ratios are computed by koreaciv.",
    f"도시의 행은 소속 시군구를 합산한 값입니다. 아이콘 수는 최대잉여법으로 반올림해 행마다 합이 정확히 맞습니다. "
    f"특화 항목은 비중이 전국의 {SPECIALIST_HIGH:g}배 이상이거나 {SPECIALIST_LOW:g}배 이하인 항목입니다. 도시와 전국에서 "
    f"모두 {MIN_SHARE:.0%}에 못 미치는 항목은 건너뜁니다. 비중이 높은 항목 {MAX_HIGH}개와 낮은 항목 {MAX_LOW}개까지 "
    f"보여 줍니다. 취업자가 {RELIABLE_FROM:,}명에 못 미치는 도시는 신뢰도가 낮다고 표시합니다. 직업 집단이 천 명 단위로 "
    f"공표되고 총조사 행은 적은 인구의 20% 표본이기 때문입니다. 통근 비중은 전체 주민이 아니라 통근하는 사람 대비입니다. "
    f"비중과 배율은 koreaciv가 계산한 값입니다.",
)


def largest_remainder(values: dict[str, float], n: int) -> dict[str, int]:
    """Integer counts summing exactly to n, proportional to `values` (Hamilton's method).

    Ties in the remainders go to the larger value, then to the earlier key, so the result is deterministic.
    Negative values count as 0. All-zero input → all zeros.
    """
    keys = list(values)
    vals = [max(0.0, float(values[k] or 0)) for k in keys]
    total = sum(vals)
    if total <= 0 or n <= 0:
        return {k: 0 for k in keys}
    quotas = [v * n / total for v in vals]
    base = [math.floor(q) for q in quotas]
    left = n - sum(base)
    order = sorted(range(len(keys)), key=lambda i: (-(quotas[i] - base[i]), -vals[i], i))
    for i in order[:left]:
        base[i] += 1
    return dict(zip(keys, base))


def add_records(records: list[dict | None]) -> dict | None:
    """Key-by-key sum of the members' table rows. None when a member has no row; a key that any member
    withholds is None in the sum."""
    if not records or any(r is None for r in records):
        return None
    out: dict = {}
    for key in records[0]:
        vals = [r.get(key) for r in records]
        out[key] = None if any(v is None for v in vals) else sum(vals)
    return out


def age_record(five: list[dict | None], bands: list[str]) -> dict | None:
    """{child, young, midlife, elder, total} from the members' five-year age bands."""
    if not five or any(f is None for f in five):
        return None
    ages = [sum(f["age"][k] for f in five) for k in range(len(bands))]
    out = {key: sum(ages[k] for k in band_range(bands, lo, hi)) for key, lo, hi in AGE_GROUPS}
    out["total"] = sum(ages)
    return out


def row(name: str, rec: dict | None) -> dict | None:
    """One citizens row from a summed table record (its categories add `_parts`; age records are ready-made).

    The categories of a row partition the record's total. When the table withholds a part of exactly one
    category, that category is the total minus the others; with two or more unknown the row is null."""
    if not rec:
        return None
    counts: dict = {}
    for g in GROUPS[name]:
        parts = g["_parts"] or (g["key"],)
        counts[g["key"]] = None if any(rec.get(p) is None for p in parts) else round(sum(rec[p] for p in parts))
    unknown = [k for k, v in counts.items() if v is None]
    if unknown:
        if len(unknown) > 1 or rec.get("total") is None:
            return None
        counts[unknown[0]] = max(0, round(rec["total"]) - sum(v for v in counts.values() if v is not None))
    total = sum(counts.values())
    if total <= 0:
        return None
    out = {"total": total, "counts": counts, "shares": {k: round(v / total, 3) for k, v in counts.items()}}
    if name in FIGURES:
        out["figures"] = largest_remainder(counts, FIGURES[name])
    if name == "education":
        out["bachelors_plus"] = round((counts["university"] + counts["graduate"]) / total, 4)
    if name == "religion":
        out["religious"] = round(1 - counts["none"] / total, 4)
    return out


def specialists(r: dict, nat: dict) -> list[dict]:
    hi, lo = [], []
    for name in GROUPS:
        a, b = r.get(name), nat.get(name)
        if not a or not b:
            continue
        for k, n in a["counts"].items():
            s, ns = n / a["total"], b["counts"][k] / b["total"]
            if not ns or (s < MIN_SHARE and ns < MIN_SHARE):
                continue
            ratio = s / ns
            item = {"row": name, "key": k, "share": round(s, 3), "national": round(ns, 3), "ratio": round(ratio, 2)}
            if ratio >= SPECIALIST_HIGH:
                hi.append(item)
            elif ratio <= SPECIALIST_LOW:
                lo.append(item)
    hi.sort(key=lambda x: -x["ratio"])
    lo.sort(key=lambda x: x["ratio"])
    return hi[:MAX_HIGH] + lo[:MAX_LOW]


def full_row(records: dict[str, dict | None], nat: dict | None) -> dict | None:
    """A city's five rows from its summed records, with its specialists and the `reliable` flag."""
    parts = {name: row(name, records.get(name)) for name in GROUPS}
    if all(v is None for v in parts.values()):
        return None
    if nat is not None:
        parts["specialists"] = specialists(parts, nat)
    employed = (parts["workforce"] or {}).get("total")
    parts["reliable"] = employed is not None and employed >= RELIABLE_FROM
    return parts


class Tables:
    """The per-시군구 tables behind the rows; `records(geoids)` sums them over a city's members."""

    def __init__(self, population: dict, census: dict, occupation: dict):
        self.bands = population["five_year"]["bands"]
        self.five = population["five_year"]
        self.census = census
        self.occupation = occupation

    def records(self, geoids) -> dict[str, dict | None]:
        return {
            "workforce": add_records([self.occupation["counties"].get(g) for g in geoids]),
            "age": age_record([self.five["counties"].get(g) for g in geoids], self.bands),
            "commute": add_records([self.census["commute_mode"]["counties"].get(g) for g in geoids]),
            "education": add_records([self.census["education"]["counties"].get(g) for g in geoids]),
            "religion": add_records([self.census["religion"]["counties"].get(g) for g in geoids]),
        }

    def nation(self) -> dict[str, dict | None]:
        return {
            "workforce": self.occupation.get("nation"),
            "age": age_record([self.five["nation"]], self.bands),
            "commute": self.census["commute_mode"]["nation"],
            "education": self.census["education"]["nation"],
            "religion": self.census["religion"]["nation"],
        }


def build() -> None:
    bounds = load_interim("kr_boundaries")
    tables = Tables(load_interim("mois_population"), load_interim("kosis_census"), load_interim("kosis_occupation"))
    national = full_row(tables.nation(), None)
    if national is None:
        raise ValueError("no national row in any citizen table")
    national.pop("reliable", None)
    national["specialists"] = []
    out = {c.id: full_row(tables.records(c.counties), national) for c in cities_of(bounds)}
    groups = {name: [{k: v for k, v in g.items() if not k.startswith("_")} for g in gs] for name, gs in GROUPS.items()}
    doc = {
        "version": 1,
        "vintage": {"workforce": _OCC, "age": _MOIS,
                    "census": bi(f"{_CENSUS.en}, 20% sample", f"{_CENSUS.ko}, 20% 표본")},
        "year": kosis_census.YEAR,
        "sources": sorted(set(SOURCES.values())),
        "row_sources": dict(SOURCES),
        "figures": dict(FIGURES),
        "rows": dict(ROW_LABELS),
        "groups": groups,
        "rule": {
            "specialist_high": SPECIALIST_HIGH, "specialist_low": SPECIALIST_LOW, "min_share": MIN_SHARE,
            "max_high": MAX_HIGH, "max_low": MAX_LOW, "reliable_from": RELIABLE_FROM,
            "text": RULE_TEXT,
        },
        "national": national,
        "cities": out,
    }
    write_web("citizens.json", doc)
    unreliable = sum(1 for r in out.values() if r and not r["reliable"])
    missing = {name: sum(1 for r in out.values() if r and r.get(name) is None) for name in GROUPS}
    print(f"    {len(out)} cities, {unreliable} marked unreliable (under {RELIABLE_FROM:,} employed residents); "
          f"rows missing: {', '.join(f'{k} {v}' for k, v in missing.items())}")


# ---------------------------------------------------------------------------------------------- check


def _check_row(cid: str, r: dict, bad) -> None:
    for name in GROUPS:
        if name not in r:
            bad(f"{cid}: missing row {name!r}")
            continue
        v = r[name]
        if v is None:
            continue
        keys = [g["key"] for g in GROUPS[name]]
        if list(v.get("counts", {})) != keys or list(v.get("shares", {})) != keys:
            bad(f"{cid}: {name} categories differ from groups")
            continue
        if any(x is None or x < 0 for x in v["counts"].values()):
            bad(f"{cid}: {name} has negative or null counts")
        if sum(v["counts"].values()) != v["total"]:
            bad(f"{cid}: {name} counts sum {sum(v['counts'].values())} != total {v['total']}")
        if name in FIGURES:
            f = v.get("figures") or {}
            if list(f) != keys or sum(f.values()) != FIGURES[name]:
                bad(f"{cid}: {name} figures must cover every category and sum to {FIGURES[name]}")


def check(web_dir: Path) -> list[tuple[str, str]]:
    web_dir = Path(web_dir)
    p = web_dir / "citizens.json"
    if not p.exists():
        return [("NOTE", "citizens.json: missing (optional, skipped)")]
    out: list[tuple[str, str]] = []
    bad = lambda m: out.append(("FAIL", f"citizens.json: {m}"))  # noqa: E731
    try:
        doc = json.loads(p.read_text())
    except ValueError as exc:
        return [("FAIL", f"citizens.json: invalid JSON ({exc})")]
    if not isinstance(doc, dict):
        return [("FAIL", "citizens.json: top level is not an object")]
    for k in ("version", "vintage", "year", "sources", "figures", "groups", "national", "cities"):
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
            out.append(("WARN", f"citizens.json: sources missing from sources.json: {sorted(set(doc['sources']) - known)}"))
    if doc["version"] != 1:
        bad(f"version {doc['version']!r} != 1")
    if doc["figures"] != FIGURES:
        bad(f"figures {doc['figures']} != {FIGURES}")
    for name, gs in GROUPS.items():
        got = [g.get("key") for g in doc["groups"].get(name, [])]
        if got != [g["key"] for g in gs]:
            bad(f"groups.{name} keys {got} differ from the contract")
        for g in doc["groups"].get(name, []):
            if not g.get("label") or not g.get("lines"):
                bad(f"groups.{name}.{g.get('key')}: label and lines are required")
    if not isinstance(doc["national"], dict):
        bad("national row missing")
    else:
        _check_row("national", doc["national"], bad)
    cities = doc["cities"] if isinstance(doc["cities"], dict) else {}
    cp = web_dir / "cities.json"
    if cp.exists():
        try:
            ids = {c.get("id") for c in json.loads(cp.read_text()) if isinstance(c, dict)}
        except (ValueError, TypeError, AttributeError):
            ids = None
        if ids is not None:
            if ids - set(cities):
                bad(f"{len(ids - set(cities))} cities.json ids missing, e.g. {sorted(ids - set(cities))[:3]}")
            if set(cities) - ids:
                bad(f"{len(set(cities) - ids)} ids not in cities.json")
    n_null = n_unreliable = 0
    row_null = {name: 0 for name in GROUPS}
    for cid, r in cities.items():
        if r is None:
            n_null += 1
            continue
        _check_row(cid, r, bad)
        for name in GROUPS:
            if r.get(name) is None:
                row_null[name] += 1
        if not isinstance(r.get("reliable"), bool):
            bad(f"{cid}: reliable must be a boolean")
        elif not r["reliable"]:
            n_unreliable += 1
    if any(lv == "FAIL" for lv, _ in out[:50]):
        return out[:50]
    out.append(("PASS", f"citizens.json: {len(cities)} cities, {n_null} with no citizen row at all, "
                        f"{n_unreliable} marked unreliable"))
    out.append(("NOTE", "citizens.json: cities without a row: " + ", ".join(f"{k} {v}" for k, v in row_null.items())))
    return out
