"""Flows: where people moved in one year, between the cities on the map.

The `kosis_migration` interim holds the year's matrix of registered moves between the 229 시군구 units. Here
the units are added up to the 161 cities of city_model.py (a 특별시 or 광역시 is one city), which splits every
move three ways:

* inside one 시군구, or between two 시군구 of one city (서울 강남구 to 송파구): `within`, never an arc;
* between two cities: one record per pair in `flows` when the pair is large enough, and in each city's
  `to` and `from` lists when the other city is among its largest partners.

A pair is written once, pointing the way more people went, with the count back and the difference: the net
flow says which of the two gains. The yearly series carries net migration only, because moves inside a unit
and between units of one city cancel out of a net figure, so it needs no matrix for the earlier years.

`check` proves the identities the file rests on: nobody is lost between the published totals and the kept
matrix, every net sums to zero over the country, and no record is a move from a city to itself.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from ..core.store import load_interim, write_web
from ..core.text import bi
from ..sources import kosis_migration as source
from ..sources import mois_population
from .city_model import cities_of

REQUIRES = ["kr_boundaries", "kosis_migration", "mois_population"]
PRODUCES = ["flows.json"]

MIN_MOVERS = 1000  # a pair is an arc when this many people moved one way in the year
HOME_RANK = 40     # the arcs a whole-country view can show before they cross into a blur
PARTNERS = 5
PER_1000 = 1000
RATE_DIGITS = 2
_TABLE = f"KOSIS {source.ORG}/{source.TABLE}"
_MONTH = f"{mois_population.MONTH[0]}-{mois_population.MONTH[1]:02d}"


def rules(year: int, n_flows: int, first_year: int) -> dict:
    return {
        "flows": bi(
            f"Every pair of cities between which at least {MIN_MOVERS:,} people moved in one direction in {year}: "
            f"{n_flows} pairs. A pair is listed once, from the city more people left to the city they moved to, "
            f"with the number who moved back and the difference. Pairs are ranked by the larger direction; the "
            f"first {HOME_RANK} are the set for a view of the whole country.",
            f"{year}년에 한쪽 방향으로 {MIN_MOVERS:,}명 이상이 옮긴 도시 쌍 {n_flows}개입니다. 한 쌍은 더 많은 사람이 "
            f"떠난 도시에서 옮겨 간 도시 방향으로 한 번만 싣고, 반대 방향 이동자 수와 그 차이를 함께 적습니다. 순위는 "
            f"더 큰 방향의 이동자 수 순이며, 앞의 {HOME_RANK}개가 전국을 한눈에 볼 때 그리는 묶음입니다."),
        "partners": bi(
            f"For each city, the {PARTNERS} cities most of its leavers moved to and the {PARTNERS} most of its "
            f"arrivals came from in {year}, each with the count in the opposite direction.",
            f"도시마다 {year}년에 전출자가 가장 많이 간 도시 {PARTNERS}곳과 전입자가 가장 많이 온 도시 {PARTNERS}곳이며, "
            "각각 반대 방향 이동자 수를 함께 적습니다."),
        "city": bi(
            "Arrivals and departures count moves between cities only. A move inside one 시군구, or between two "
            "시군구 of one city (Gangnam-gu to Songpa-gu in Seoul), counts as moved within the city and is never an arc. Net is arrivals minus "
            f"departures; the rate is net per {PER_1000:,} registered residents of {_MONTH}.",
            "전입과 전출은 도시 사이의 이동만 셉니다. 한 시군구 안의 이동이나 한 도시에 속한 두 시군구 사이의 "
            "이동(서울 강남구에서 송파구)은 도시 안 이동으로 세고 곡선으로 그리지 않습니다. 순이동은 전입에서 전출을 뺀 "
            f"값이고, 순이동률은 {_MONTH} 주민등록인구 {PER_1000:,}명당 순이동입니다."),
        "series": bi(
            f"Net migration (arrivals minus departures) of each city and each 시군구 for every year from "
            f"{first_year} to {year}, on the 2025-12-31 map: a unit renamed, merged or moved since {first_year} "
            "(Nam-gu of Incheon, Yeoju-gun, Cheongwon-gun, Gunwi-gun) is counted in the unit it became. Each year's figures sum to zero "
            "over the country.",
            f"{first_year}년부터 {year}년까지 해마다 도시와 시군구의 순이동(전입에서 전출을 뺀 값)이며 2025-12-31 "
            f"행정구역 기준입니다. {first_year}년 이후 이름이 바뀌거나 통합되거나 옮겨진 곳(인천 남구, 여주군, 청원군, "
            "군위군)은 지금의 시군구에 넣어 셉니다. 해마다 전국 합계는 0입니다."),
        "caveat": bi(
            f"Registered moves (전입신고) during {year}: a year's flow, not a count of who lives where. One "
            "person who moves twice is counted twice, and a move without a registration, or to or from another "
            "country, is not counted.",
            f"{year}년 한 해 동안 신고된 전입(전입신고)입니다. 한 해의 흐름이며 어디에 누가 사는지를 센 값이 "
            "아닙니다. 두 번 옮긴 사람은 두 번 세고, 전입신고 없이 옮기거나 국외로 오간 이동은 세지 않습니다."),
        "derived": bi(
            f"City totals, net flows, rates and the series are computed by koreaciv from {_TABLE} (통계청, "
            "국내인구이동통계) and are not the agency's own figures.",
            f"도시별 합계, 순이동, 순이동률, 연도별 수치는 {_TABLE}(통계청, 국내인구이동통계)에서 koreaciv가 "
            "계산한 값이며 통계청의 공식 수치가 아닙니다."),
    }


@dataclass
class CityMoves:
    """One year's moves on the city map: `between[(from, to)]` for two different cities, `within[city]` for
    moves that stay inside one (its diagonal cells and the cells between its member units)."""

    between: Counter
    within: Counter
    within_unit: int

    @classmethod
    def of(cls, matrix: list[list[int]], units: list[str], city_of: dict[str, str]) -> "CityMoves":
        out = cls(Counter(), Counter(), 0)
        cities = [city_of[g] for g in units]
        for i, row in enumerate(matrix):
            a = cities[i]
            out.within_unit += row[i]
            for j, movers in enumerate(row):
                if not movers:
                    continue
                if cities[j] == a:
                    out.within[a] += movers
                else:
                    out.between[a, cities[j]] += movers
        return out

    def arrivals(self) -> Counter:
        out: Counter = Counter()
        for (_, b), n in self.between.items():
            out[b] += n
        return out

    def departures(self) -> Counter:
        out: Counter = Counter()
        for (a, _), n in self.between.items():
            out[a] += n
        return out


def state_of(city_id: str) -> str:
    """A city id starts with its 시도 code, whether it is a whole 시도 (11000) or one unit (41110)."""
    return city_id[:2]


def pair_flows(between: Counter, min_movers: int = MIN_MOVERS) -> list[dict]:
    """One record per pair of cities whose larger direction reaches `min_movers`, largest first."""
    out = []
    for (a, b), n in between.items():
        back = between.get((b, a), 0)
        if n < back or (n == back and a > b):  # the record is written from the other side
            continue
        if n >= min_movers:
            out.append({"from": a, "to": b, "count": n, "back": back, "net": n - back, "total": n + back,
                        "same_state": state_of(a) == state_of(b)})
    out.sort(key=lambda f: (-f["count"], -f["net"], f["from"], f["to"]))
    return [{"rank": k, **f} for k, f in enumerate(out, 1)]


def partners(between: Counter, city: str, outward: bool, n: int = PARTNERS) -> list[list]:
    """[other city, movers in this direction, movers back], the `n` largest: where the city's leavers went
    (outward) or where its arrivals came from."""
    rows = [(b if outward else a, movers) for (a, b), movers in between.items() if (a if outward else b) == city and movers]
    rows.sort(key=lambda r: (-r[1], r[0]))
    return [[other, movers, between.get((other, city) if outward else (city, other), 0)] for other, movers in rows[:n]]


def net_series(arrivals: dict, departures: dict, groups: dict[str, tuple[str, ...]]) -> dict[str, list[int]]:
    """{group id: arrivals minus departures per year, summed over its units}."""
    out = {}
    for gid, members in groups.items():
        years = len(arrivals[members[0]])
        out[gid] = [sum(arrivals[g][k] - departures[g][k] for g in members) for k in range(years)]
    return out


def state_matrix(matrix: list[list[int]], units: list[str], order: list[str]) -> list[list[int]]:
    index = {fips: k for k, fips in enumerate(order)}
    out = [[0] * len(order) for _ in order]
    for i, row in enumerate(matrix):
        a = index[units[i][:2]]
        for j, movers in enumerate(row):
            out[a][index[units[j][:2]]] += movers
    return out


def conservation(mig: dict) -> dict:
    """How far the kept matrix is from the totals the table publishes beside it (all zero when nobody is lost)."""
    units, matrix = mig["units"], mig["matrix"]
    col = [sum(row[j] for row in matrix) for j in range(len(units))]
    order = sorted({g[:2] for g in units})
    states = state_matrix(matrix, units, order)
    published = mig["states"]
    return {
        "published": mig["nation"], "matrix": sum(col), "difference": sum(col) - mig["nation"],
        "unplaced": sum(mig["report"]["unplaced"].values()) + sum(mig["series"]["unplaced"].values()),
        "units_arrivals_off": sum(1 for j, g in enumerate(units) if col[j] != mig["arrivals"][g]),
        "units_departures_off": sum(1 for i, g in enumerate(units) if sum(matrix[i]) != mig["departures"][g]),
        "state_cells_off": sum(1 for i, a in enumerate(order) for j, b in enumerate(order)
                               if states[i][j] != (published.get(a) or {}).get(b)),
    }


def build() -> None:
    bounds = load_interim("kr_boundaries")
    mig = load_interim("kosis_migration")
    population = load_interim("mois_population")["counties"]
    cities = cities_of(bounds)
    city_of = {g: c.id for c in cities for g in c.counties}
    year, units, matrix = mig["year"], mig["units"], mig["matrix"]

    moves = CityMoves.of(matrix, units, city_of)
    arrivals, departures = moves.arrivals(), moves.departures()
    flows = pair_flows(moves.between)
    city_rows = {}
    for c in cities:
        residents = sum(population[g]["total"] for g in c.counties)
        net = arrivals[c.id] - departures[c.id]
        city_rows[c.id] = {
            "arrivals": arrivals[c.id], "departures": departures[c.id], "net": net,
            "net_rate": round(net / residents * PER_1000, RATE_DIGITS), "within": moves.within[c.id],
            "to": partners(moves.between, c.id, outward=True), "from": partners(moves.between, c.id, outward=False),
        }

    series = mig["series"]
    states = sorted({g[:2] for g in units})
    by_state = state_matrix(matrix, units, states)
    between_cities = sum(moves.between.values())
    within_state = sum(by_state[k][k] for k in range(len(states)))
    audit = conservation(mig)
    first = series["years"][0]
    doc = {
        "version": 1,
        "vintage": {
            "flows": bi(f"국내인구이동통계 {year} ({_TABLE}), full year", f"국내인구이동통계 {year}년({_TABLE}), 연간"),
            "series": bi(f"국내인구이동통계 {first} to {year} ({_TABLE}), yearly",
                         f"국내인구이동통계 {first}~{year}년({_TABLE}), 연도별"),
            "population": bi(f"행정안전부 주민등록 인구통계, {_MONTH}", f"행정안전부 주민등록 인구통계, {_MONTH}"),
        },
        "sources": ["kosis_migration", "mois_population"],
        "year": year,
        "min_movers": MIN_MOVERS,
        "home_rank": HOME_RANK,
        "rules": rules(year, len(flows), first),
        "totals": {
            "movers": mig["nation"], "within_unit": moves.within_unit, "within_city": sum(moves.within.values()),
            "between_cities": between_cities, "within_state": within_state,
            "between_states": mig["nation"] - within_state,
        },
        "conservation": audit,
        "flows": flows,
        "cities": city_rows,
        "states": {"order": states, "matrix": by_state},
        "series": {
            "years": series["years"], "movers": series["nation"],
            "cities": net_series(series["arrivals"], series["departures"], {c.id: c.counties for c in cities}),
            "counties": net_series(series["arrivals"], series["departures"], {g: (g,) for g in units}),
        },
    }
    write_web("flows.json", doc)
    t = doc["totals"]
    print(f"    {year}: {t['movers']:,} movers; inside a city {t['within_city']:,} ({t['within_city'] / t['movers']:.1%}), "
          f"of which inside one 시군구 {t['within_unit']:,}; between cities {between_cities:,}")
    print(f"    inside a 시도 {within_state:,} ({within_state / t['movers']:.1%}), between 시도 {t['between_states']:,}")
    print(f"    {len(flows)} pairs of at least {MIN_MOVERS:,} movers one way hold "
          f"{sum(f['total'] for f in flows) / between_cities:.1%} of the moves between cities; "
          f"the first {HOME_RANK} hold {sum(f['total'] for f in flows[:HOME_RANK]) / between_cities:.1%}")
    print(f"    conservation: {audit}")


def _fail_unless_equal(out: list, what: str, got, want) -> bool:
    if got != want:
        out.append(("FAIL", f"flows.json {what}: {got} != {want}"))
    return got == want


def check(web_dir) -> list[tuple[str, str]]:
    path = Path(web_dir) / "flows.json"
    if not path.exists():
        return [("NOTE", "flows.json missing (optional)")]
    doc = json.loads(path.read_text())
    out: list[tuple[str, str]] = []
    missing = [k for k in ("version", "vintage", "sources", "year", "min_movers", "home_rank", "rules", "totals",
                           "conservation", "flows", "cities", "states", "series") if k not in doc]
    if missing:
        return [("FAIL", f"flows.json: missing keys {missing}")]
    flows, cities, totals, series = doc["flows"], doc["cities"], doc["totals"], doc["series"]

    lost = {k: v for k, v in doc["conservation"].items() if k not in ("published", "matrix") and v}
    if lost:
        out.append(("FAIL", f"flows.json conservation: the matrix does not match the published totals: {lost}"))
    else:
        out.append(("PASS", f"flows.json conservation: {doc['conservation']['matrix']:,} movers kept of "
                            f"{doc['conservation']['published']:,} published; every unit's row and column and every "
                            "시도 pair match the published totals"))

    for k, f in enumerate(flows, 1):
        what = f"flows[{k - 1}] {f.get('from')}→{f.get('to')}"
        if f["from"] == f["to"]:
            out.append(("FAIL", f"flows.json {what}: a flow from a city to itself"))
        if f["from"] not in cities or f["to"] not in cities:
            out.append(("FAIL", f"flows.json {what}: not a city of this file"))
            continue
        ok = f["rank"] == k and f["count"] >= f["back"] and f["net"] == f["count"] - f["back"] \
            and f["total"] == f["count"] + f["back"] and f["count"] >= doc["min_movers"] \
            and f["same_state"] == (state_of(f["from"]) == state_of(f["to"])) \
            and (k == 1 or flows[k - 2]["count"] >= f["count"])
        if not ok:
            out.append(("FAIL", f"flows.json {what}: rank, order, net, total, threshold or same_state is wrong"))
    if len({frozenset((f["from"], f["to"])) for f in flows}) != len(flows):
        out.append(("FAIL", "flows.json flows: a pair of cities appears twice"))

    by_pair = {(f["from"], f["to"]): (f["count"], f["back"]) for f in flows}
    by_pair.update({(f["to"], f["from"]): (f["back"], f["count"]) for f in flows})
    for cid, c in cities.items():
        if c["net"] != c["arrivals"] - c["departures"]:
            out.append(("FAIL", f"flows.json cities.{cid}: net is not arrivals minus departures"))
        for key, outward in (("to", True), ("from", False)):
            rows = c[key]
            if len(rows) > PARTNERS or any(r[0] == cid or r[0] not in cities for r in rows) \
                    or any(a[1] < b[1] for a, b in zip(rows, rows[1:])):
                out.append(("FAIL", f"flows.json cities.{cid}.{key}: more than {PARTNERS}, itself, an unknown city, or not sorted"))
            for other, movers, back in rows:
                pair = (cid, other) if outward else (other, cid)
                if pair in by_pair and by_pair[pair] != (movers, back):
                    out.append(("FAIL", f"flows.json cities.{cid}.{key}: {other} disagrees with the flows list"))
    net_sum = sum(c["net"] for c in cities.values())
    _fail_unless_equal(out, "sum of city net migration", net_sum, 0)
    _fail_unless_equal(out, "sum of city arrivals", sum(c["arrivals"] for c in cities.values()), totals["between_cities"])
    _fail_unless_equal(out, "sum of city departures", sum(c["departures"] for c in cities.values()), totals["between_cities"])
    _fail_unless_equal(out, "sum of moves within a city", sum(c["within"] for c in cities.values()), totals["within_city"])
    _fail_unless_equal(out, "within a city + between cities", totals["within_city"] + totals["between_cities"], totals["movers"])
    matrix = doc["states"]["matrix"]
    _fail_unless_equal(out, "sum of the 시도 matrix", sum(map(sum, matrix)), totals["movers"])
    _fail_unless_equal(out, "diagonal of the 시도 matrix", sum(matrix[k][k] for k in range(len(matrix))), totals["within_state"])
    if flows and cities:
        largest = max((r[1], cid, r[0]) for cid, c in cities.items() for r in c["to"])
        _fail_unless_equal(out, "largest flow against the largest partner", (flows[0]["count"], flows[0]["from"], flows[0]["to"]), largest)

    years = series["years"]
    _fail_unless_equal(out, "series: last year", years[-1], doc["year"])
    _fail_unless_equal(out, "series: years in a row", years, list(range(years[0], years[0] + len(years))))
    for level in ("cities", "counties"):
        rows = series[level]
        if any(len(v) != len(years) for v in rows.values()):
            out.append(("FAIL", f"flows.json series.{level}: a row is not one figure per year"))
            continue
        off = [y for k, y in enumerate(years) if sum(v[k] for v in rows.values())]
        if off:
            out.append(("FAIL", f"flows.json series.{level}: net migration does not sum to zero in {off}"))
    _fail_unless_equal(out, "series.cities ids", sorted(series["cities"]), sorted(cities))
    for cid, c in cities.items():
        if series["cities"].get(cid, [None])[-1] != c["net"]:
            out.append(("FAIL", f"flows.json series.cities.{cid}: the last year is not the city's net migration"))
            break

    world_path, cities_path, counties_path = (Path(web_dir) / n for n in ("world.json", "cities.json", "counties.json"))
    names = {}
    if cities_path.exists():
        listed = json.loads(cities_path.read_text())
        names = {c["id"]: c["name"] for c in listed}
        _fail_unless_equal(out, "cities against cities.json", sorted(cities), sorted(names))
        for c in listed:
            got = [sum(series["counties"].get(g, [0] * len(years))[k] for g in c["counties"]) for k in range(len(years))]
            if cid_series := series["cities"].get(c["id"]):
                if got != cid_series:
                    out.append(("FAIL", f"flows.json series: {c['id']} is not the sum of its 시군구"))
                    break
    if world_path.exists():
        geoids = [c["geoid"] for c in json.loads(world_path.read_text())["counties"]]
        _fail_unless_equal(out, "series.counties against world.json counties", sorted(series["counties"]), sorted(geoids))
    if counties_path.exists():
        out += _check_county_columns(json.loads(counties_path.read_text()), series)

    if not any(level == "FAIL" for level, _ in out):
        def name(cid: str) -> str:
            return names.get(cid, cid)

        top = ", ".join(f"{name(f['from'])}→{name(f['to'])} {f['count']:,} (back {f['back']:,})" for f in flows[:3])
        out.append(("PASS", f"flows.json: {len(flows)} pairs, {len(cities)} cities, {years[0]} to {years[-1]}; no self-flow; "
                            f"city nets sum to zero; largest: {top}"))
        t = totals
        out.append(("PASS", f"flows.json {doc['year']}: {t['within_city'] / t['movers']:.1%} of {t['movers']:,} movers stayed "
                            f"inside a city, {t['within_state'] / t['movers']:.1%} inside a 시도, "
                            f"{t['between_states'] / t['movers']:.1%} crossed a 시도 border"))
    return out


def _check_county_columns(counties: dict, series: dict) -> list[tuple[str, str]]:
    """counties.json's net migration rate is the series' last year over the unit's residents."""
    cols = counties.get("columns", [])
    if "net_migration" not in cols:
        return [("NOTE", "counties.json has no net_migration column yet")]
    g, p, r = cols.index("geoid"), cols.index("population"), cols.index("net_migration")
    off = []
    for row in counties["rows"]:
        net = series["counties"].get(row[g], [None])[-1]
        if net is None or row[p] is None or row[r] is None:
            off.append(row[g])
        # the column is rounded to 3 decimals under 10 per 1,000 and to 1 above
        elif abs(row[r] - net / row[p] * PER_1000) > 0.051:
            off.append(row[g])
    if off:
        return [("FAIL", f"counties.json net_migration: {len(off)} units disagree with flows.json series ({off[:5]})")]
    return [("PASS", f"counties.json net_migration: all {len(counties['rows'])} units match the last year of the series")]
