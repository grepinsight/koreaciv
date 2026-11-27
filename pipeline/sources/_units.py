"""Placing the rows of a statistics table on the admin map: 시도 label + 시군구 name → unit geoid.

KOSIS CSVs carry names only, and 중구, 동구, 서구, 고성군 repeat across 시도, so a unit row is always joined
inside its own 시도. Tables name the 시도 three ways (the official name, the short form, or the name it had
before 2023), and list units either in a column of their own beside the 시도 or below the 시도's row in
one column. `place` takes (시도 label, unit name or None, value) and returns values by geoid and by 시도,
with a report of everything it could not place.

Helper module: no Source here.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..core import kosis

NATION_LABELS = ("전국", "합계", "계")
TOTAL_LABELS = ("소계", "계", "합계")
# 시도 names used by tables older than the 2025-12-31 map.
OLD_SIDO_NAMES = {"강원도": "51", "전라북도": "52", "제주도": "50"}
# Urban and rural totals that census tables list beside 전국.
NOT_PLACES = ("동부", "읍부", "면부", "기타")
# (old 시도, name) → geoid, for a unit that a table of an earlier map still lists under its old 시도.
MOVED = {("47", "군위군"): "27720"}
_PAREN = re.compile(r"\(.*?\)")


def sido_codes(bounds: dict) -> dict[str, str]:
    """Every label a table may use for a 시도 → its code."""
    out = dict(OLD_SIDO_NAMES)
    for s in bounds["states"]:
        out[s["name"]] = s["fips"]
        out[s["abbr"]] = s["fips"]
    return out


def clean(name: str) -> str:
    """'미추홀구(남구)' → '미추홀구'; '서울 종로구' stays (callers split the 시도 off themselves)."""
    return kosis.squash(_PAREN.sub("", name))


@dataclass
class Placed:
    what: str
    counties: dict[str, object] = field(default_factory=dict)
    states: dict[str, object] = field(default_factory=dict)
    nation: object = None
    unmatched: list[str] = field(default_factory=list)   # rows that are no known unit
    missing: list[str] = field(default_factory=list)     # units of the admin table without a row
    total: int = 0

    def report(self) -> str:
        line = f"{self.what}: {len(self.counties)} of {self.total} 시군구 units matched, {len(self.states)} 시도"
        if self.unmatched:
            line += f"; rows not matched: {', '.join(self.unmatched)}"
        if self.missing:
            line += f"; units without a row: {', '.join(self.missing)}"
        return line


def place(what: str, rows, bounds: dict) -> Placed:
    """rows: (시도 label, unit name or None, value). A None unit (or a total label) is the 시도's own row; a
    시도 label that is a nation label is the national row. A 시도 with one unit and no unit rows (세종) gives
    that unit its 시도 value."""
    codes = sido_codes(bounds)
    by_sido: dict[str, dict[str, str]] = {}
    for c in bounds["counties"]:
        by_sido.setdefault(c["state_fips"], {})[kosis.squash(c["name"])] = c["geoid"]
    state_name = {s["fips"]: s["name"] for s in bounds["states"]}
    out = Placed(what, total=len(bounds["counties"]))
    for sido, unit, value in rows:
        if sido in NOT_PLACES:
            continue
        if sido in NATION_LABELS:
            if unit is None or unit in TOTAL_LABELS:
                out.nation = value
            continue
        fips = codes.get(sido)
        if fips is None:
            out.unmatched.append(f"{sido} {unit or ''}".strip())
            continue
        if unit is None or unit in TOTAL_LABELS:
            out.states[fips] = value
            continue
        key = clean(unit)
        geoid = by_sido[fips].get(key) or MOVED.get((fips, key))
        # A single-unit 시도 may list its unit under the 시도's own name (세종특별자치시 for 세종시).
        if geoid is None and len(by_sido[fips]) == 1 and key in (kosis.squash(state_name[fips]), kosis.squash(sido)):
            geoid = next(iter(by_sido[fips].values()))
        if geoid is None:
            out.unmatched.append(f"{sido} {unit}")
        else:
            out.counties[geoid] = value
    for fips, units in by_sido.items():
        if len(units) == 1 and fips in out.states:
            out.counties.setdefault(next(iter(units.values())), out.states[fips])
    out.missing = [f"{state_name[c['state_fips']]} {c['name']}" for c in bounds["counties"] if c["geoid"] not in out.counties]
    return out


def below_parent(rows, name_of, bounds: dict):
    """Rows of a table that lists each 시도 followed by its units in one name column → (시도, unit, row).
    Rows above the first 시도 keep their own name as the 시도 label (전국, 동부)."""
    codes = sido_codes(bounds)
    current = None
    for row in rows:
        name = name_of(row)
        if name in codes:
            current = name
            yield name, None, row
        elif current is None or name in NATION_LABELS or name in NOT_PLACES:
            yield name, None, row
        else:
            yield current, name, row
