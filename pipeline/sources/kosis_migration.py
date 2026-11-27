"""Internal migration between every pair of 시군구, from Statistics Korea's 국내인구이동통계.

The table (KOSIS 101/DT_1B26003_A02) counts registered moves (전입신고) by the 시군구 a person left and the
one they moved to, monthly, quarterly and yearly since 2012. Three downloads:

* the member tree (treeInfo.do): the table page lists the 시도 only, the tree names every 시군구 member;
* the full matrix of YEAR, both levels on both sides, so the 전국 and 시도 rows come along as the
  published totals the matrix is checked against;
* the 전국 row and the 전국 column for every year since FIRST_YEAR: each unit's total arrivals and
  departures per year, which is all a net-migration series needs.

Member ids are the 행정안전부 5-digit codes the map uses (41110 수원시; a 시 with 일반구 is one member), so
units are joined by code. The table also lists codes of other maps, which `Crosswalk` places:

* a unit renamed, merged or moved before the 2025-12-31 map is counted in its successor (SUCCESSOR);
* an 일반구 code (41111 수원시 장안구) is counted in its 시. The table lists such a 시 as one member today, so
  no row needs this, but the admin table knows the codes and a later edition may list them;
* a 시군구 of 전남광주통합특별시 (2026-07 map, codes 12xxx) is its 광주 or 전남 unit of the same name;
* any other code that carries movers has no unit here and is reported (`unplaced`), never dropped
  silently: the four 인천 구 created in 2026 cut across 2025 구.

YEAR is the latest full year. The table also carries months of the current year, which are not a year.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..core import kosis
from ..core.source import Source, SourceInfo
from ..core.store import load_interim
from ..core.text import bi
from ._licences import KOSIS_GUIDE

ORG, TABLE = "101", "DT_1B26003_A02"
YEAR = 2025
FIRST_YEAR = 2012
YEARS = tuple(range(FIRST_YEAR, YEAR + 1))
FROM_CLASS, TO_CLASS, SEX_CLASS = "B", "C", "SBB"
MOVERS = "T70"  # 이동자수; the table's other item, 순이동자수, is arrivals minus departures of the same rows
BOTH_SEXES = "0"
NATION = "00"
UNIT_LEVEL = 2
TREE_FILE = "members.json"
MATRIX_FILE = f"matrix_{YEAR}.csv"
ARRIVALS_FILE = f"arrivals_{FIRST_YEAR}_{YEAR}.csv"
DEPARTURES_FILE = f"departures_{FIRST_YEAR}_{YEAR}.csv"

# Table code → unit geoid on the 2025-12-31 map, for units the table lists under the code they had
# earlier in the series: 인천 남구 (renamed 미추홀구 2018-07), 여주군 (여주시 2013-09), 청원군 (merged into 청주시
# 2014-07), 경북 군위군 (moved to 대구 2023-07).
SUCCESSOR = {"28170": "28177", "41730": "41670", "43710": "43110", "47720": "27720"}
UNIFIED_SIDO = "12"  # 전남광주통합특별시, on the 2026-07 map
GWANGJU, JEONNAM = "29", "46"


@dataclass
class Crosswalk:
    """Table member code → unit geoid, and a tally of the movers of every code that is not a unit itself:
    `folded` (counted in its unit) and `unplaced` (no unit on this map, so left out)."""

    units: set[str]
    names: dict[str, str]                                   # every 시군구 member code → its name
    parts: dict[str, str] = field(default_factory=dict)     # 일반구 code → the geoid of its 시
    unified: dict[str, str] = field(default_factory=dict)   # 12xxx → geoid
    folded: dict[str, int] = field(default_factory=dict)
    unplaced: dict[str, int] = field(default_factory=dict)

    @classmethod
    def from_tree(cls, members: list[kosis.Member], counties: list[dict]) -> "Crosswalk":
        """`members`: the tree of one region classification; `counties`: the admin table's units. A member
        of the unified 시도 takes the unit of the same name in the 시도 it came from: its 구 were 광주's, its
        시 and 군 전남's."""
        units = {c["geoid"] for c in counties}
        parts = {m["code"]: c["geoid"] for c in counties for m in c.get("sgg", ()) if m["code"] != c["geoid"]}
        level2 = [m for m in members if m.level == UNIT_LEVEL]
        by_parent_name = {(m.parent, kosis.squash(m.name)): m.id for m in level2}
        unified = {}
        for m in level2:
            name = kosis.squash(m.name)
            old = by_parent_name.get((GWANGJU if name.endswith("구") else JEONNAM, name))
            if m.parent == UNIFIED_SIDO and old in units:
                unified[m.id] = old
        return cls(units=units, names={m.id: kosis.squash(m.name) for m in level2}, parts=parts, unified=unified)

    def place(self, code: str) -> str | None:
        if code in self.units:
            return code
        target = SUCCESSOR.get(code) or self.parts.get(code) or self.unified.get(code)
        return target if target in self.units else None

    def tally(self, code: str, movers: int) -> None:
        """Record what a code that is not a unit carried."""
        if code in self.units or not movers:
            return
        book = self.unplaced if self.place(code) is None else self.folded
        book[code] = book.get(code, 0) + movers

    def label(self, code: str) -> str:
        return f"{code} {self.names.get(code, '?')}"


def is_unit_code(code: str) -> bool:
    return len(code) == 5


def read_cells(grid: kosis.Grid) -> list[tuple[str, str, int, int]]:
    """(from code, to code, year, movers) for every 이동자수 cell of a `codes=True` download."""
    columns = [(int(kosis.split_code(p)[1]), kosis.split_code(i)[0]) for p, i in grid.columns]
    out = []
    for labels, values in grid.rows:
        a, b = kosis.split_code(labels[0])[0], kosis.split_code(labels[1])[0]
        for (year, item), v in zip(columns, values):
            if item != MOVERS:
                continue
            if v is None:
                raise ValueError(f"KOSIS {ORG}/{TABLE}: no number for {labels[0]} → {labels[1]}, {year}")
            out.append((a, b, year, round(v)))
    return out


@dataclass
class Folded:
    """One year's matrix on the map's units, beside the totals the table publishes for the same year."""

    matrix: list[list[int]]             # [from][to], in the order of the units given
    arrivals: dict[str, int]            # published: the 전국 row, by destination geoid
    departures: dict[str, int]          # published: the 전국 column, by origin geoid
    nation: int | None                  # published: the 전국 to 전국 cell
    states: dict[str, dict[str, int]]   # published: 시도 code → 시도 code → movers


def fold_matrix(cells, walk: Crosswalk, order: list[str]) -> Folded:
    """A cell between two 시군구 codes goes to the pair of units they stand for; a cell with a code that has
    no unit is left out and tallied under that code (the origin's, when both have none)."""
    index = {g: k for k, g in enumerate(order)}
    out = Folded([[0] * len(order) for _ in order], dict.fromkeys(order, 0), dict.fromkeys(order, 0), None, {})
    for a, b, _, movers in cells:
        if is_unit_code(a) and is_unit_code(b):
            ga, gb = walk.place(a), walk.place(b)
            if ga is None or gb is None:
                walk.tally(a if ga is None else b, movers)
                continue
            out.matrix[index[ga]][index[gb]] += movers
            walk.tally(a, movers)
        elif a == NATION and b == NATION:
            out.nation = movers
        elif a == NATION and is_unit_code(b):
            if (g := walk.place(b)) is not None:
                out.arrivals[g] += movers
        elif b == NATION and is_unit_code(a):
            if (g := walk.place(a)) is not None:
                out.departures[g] += movers
        elif NATION not in (a, b) and not is_unit_code(a) and not is_unit_code(b):
            out.states.setdefault(a, {})[b] = movers
    return out


def fold_series(cells, walk: Crosswalk, order: list[str], side: int) -> tuple[dict[str, list[int]], list[int | None]]:
    """({geoid: movers per year of YEARS}, the 전국 cell per year) from the 전국 row (side=1: arrivals by
    destination) or the 전국 column (side=0: departures by origin)."""
    out = {g: [0] * len(YEARS) for g in order}
    nation: list[int | None] = [None] * len(YEARS)
    for cell in cells:
        code, k, movers = cell[side], cell[2] - FIRST_YEAR, cell[3]
        if code == NATION:
            nation[k] = movers
        elif is_unit_code(code):
            walk.tally(code, movers)
            if (g := walk.place(code)) is not None:
                out[g][k] += movers
    return out, nation


class KosisMigration(Source):
    needs = ("kr_boundaries",)
    info = SourceInfo(
        id="kosis_migration",
        title=bi(f"국내인구이동통계 (internal migration), {FIRST_YEAR} to {YEAR}: movers between every pair of 시군구",
                 f"국내인구이동통계 {FIRST_YEAR}~{YEAR}년: 시군구 간 전출지, 전입지별 이동자수"),
        publisher=f"통계청 (Statistics Korea); KOSIS {ORG}/{TABLE}",
        homepage="https://kosis.kr/",
        license=KOSIS_GUIDE,
        description=bi(
            f"People who registered a move (전입신고) across an 읍면동 border, by the 시군구 they left and the one "
            f"they moved to: the full matrix for {YEAR}, and each 시군구's arrivals and departures for every year "
            f"from {FIRST_YEAR}. A year's flow of registered moves, not a count of where people were born or live. "
            "Moves abroad and people who move without registering are not in it.",
            f"읍면동 경계를 넘어 전입신고한 사람을 전출 시군구와 전입 시군구별로 센 통계입니다. {YEAR}년은 전체 행렬을, "
            f"{FIRST_YEAR}년부터는 해마다 시군구별 전입자와 전출자 수를 씁니다. 한 해 동안 신고된 이동이며 출생지나 "
            "거주 인구를 센 것이 아닙니다. 국외 이동과 전입신고 없이 옮긴 사람은 들어 있지 않습니다."),
        used_for=[bi("Migration arcs between cities", "도시 간 인구이동 곡선"),
                  bi("Net migration lens and Explorer columns", "순이동 렌즈와 탐색기 열"),
                  bi("Net migration by year", "연도별 순이동")],
    )

    def fetch(self, force=False):
        tree = kosis.download_tree(self.id, ORG, TABLE, TREE_FILE, force=force)
        units = tuple(dict.fromkeys(m.id for m in kosis.load_tree(tree) if m.class_id == FROM_CLASS and m.level == UNIT_LEVEL))
        both = {SEX_CLASS: (BOTH_SEXES,)}
        years = tuple(str(y) for y in YEARS)

        def request(periods, keep, add):
            return kosis.TableRequest(ORG, TABLE, periods=periods, items=(MOVERS,), keep={**both, **keep}, add=add,
                                      ptype="Y", codes=True)

        kosis.download(self.id, request((str(YEAR),), {}, {FROM_CLASS: units, TO_CLASS: units}), MATRIX_FILE, force=force)
        kosis.download(self.id, request(years, {FROM_CLASS: (NATION,)}, {TO_CLASS: units}), ARRIVALS_FILE, force=force)
        kosis.download(self.id, request(years, {TO_CLASS: (NATION,)}, {FROM_CLASS: units}), DEPARTURES_FILE, force=force)

    def process(self):
        bounds = load_interim("kr_boundaries")
        order = [c["geoid"] for c in bounds["counties"]]
        members = [m for m in kosis.load_tree(self.raw_dir / TREE_FILE) if m.class_id == FROM_CLASS]

        def cells(name: str):
            return read_cells(kosis.parse_csv((self.raw_dir / name).read_bytes()))

        walk = Crosswalk.from_tree(members, bounds["counties"])
        year_cells = cells(MATRIX_FILE)
        year = fold_matrix(year_cells, walk, order)
        listed = {m.id for m in members if m.level == UNIT_LEVEL}
        in_matrix = sorted({a for a, _, _, _ in year_cells if is_unit_code(a)})
        kept = sum(map(sum, year.matrix))
        report = {
            "members_listed": len(listed), "regions_in_matrix": len(in_matrix), "units": len(order),
            "units_with_a_row": sum(1 for g in order if g in in_matrix),
            "folded": {walk.label(c): n for c, n in sorted(walk.folded.items())},
            "unplaced": {walk.label(c): n for c, n in sorted(walk.unplaced.items())},
            "empty": [walk.label(c) for c in in_matrix if c not in order and c not in walk.folded and c not in walk.unplaced],
            "not_in_year": [walk.label(c) for c in sorted(listed - set(in_matrix))],
            "published": year.nation, "kept": kept, "difference": kept - (year.nation or 0),
        }
        print(f"    {ORG}/{TABLE} {YEAR}: {len(listed)} 시군구 members listed, {len(in_matrix)} in the matrix; "
              f"{report['units_with_a_row']} of {len(order)} units have a row")
        print(f"    in the matrix without a mover, no unit of this map ({len(report['empty'])}): {', '.join(report['empty'])}")
        print(f"    listed, not in the {YEAR} matrix ({len(report['not_in_year'])}): {', '.join(report['not_in_year'])}")
        for what in ("folded", "unplaced"):
            if report[what]:
                print(f"    {what}: " + ", ".join(f"{k} ({n:,})" for k, n in report[what].items()))
        print(f"    movers kept {kept:,} of {year.nation:,} published (difference {report['difference']:+,})")

        series_walk = Crosswalk.from_tree(members, bounds["counties"])
        arr_series, arr_nation = fold_series(cells(ARRIVALS_FILE), series_walk, order, 1)
        dep_series, dep_nation = fold_series(cells(DEPARTURES_FILE), series_walk, order, 0)
        if arr_nation != dep_nation:
            raise ValueError(f"KOSIS {ORG}/{TABLE}: the 전국 totals of the two yearly downloads differ")
        folded = {series_walk.label(c): series_walk.place(c) for c in sorted(series_walk.folded)}
        print("    series, counted in the successor unit: " + (", ".join(f"{k} → {g}" for k, g in folded.items()) or "none"))
        if series_walk.unplaced:
            print("    ! series codes with movers and no unit: "
                  + ", ".join(f"{series_walk.label(c)} ({n:,})" for c, n in sorted(series_walk.unplaced.items())))
        return {
            "vintage": bi(f"국내인구이동통계 {YEAR} (KOSIS {ORG}/{TABLE})", f"국내인구이동통계 {YEAR}년 (KOSIS {ORG}/{TABLE})"),
            "_files": [TREE_FILE, MATRIX_FILE, ARRIVALS_FILE, DEPARTURES_FILE],
            "year": YEAR,
            "units": order,
            "matrix": year.matrix,
            "arrivals": year.arrivals,
            "departures": year.departures,
            "states": year.states,
            "nation": year.nation,
            "report": report,
            "series": {
                "years": list(YEARS), "nation": arr_nation, "arrivals": arr_series, "departures": dep_series,
                "folded": folded,
                "unplaced": {series_walk.label(c): n for c, n in sorted(series_walk.unplaced.items())},
            },
        }
