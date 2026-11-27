"""One crosswalk from the region members of a KOSIS table to the 229 units of the 2025-12-31 map.

Agencies number their regions differently (Statistics Korea's census codes, an older variant of them in the
e-지방지표 tables, 질병관리청's serials, 건강보험심사평가원's opaque ids), so a code alone does not say which
unit a row is. What every table does have is its member tree (kosis.download_tree): each member's id, name
and parent. `Crosswalk` places every member once, from that tree, and data rows are then joined by member id.

How a member is placed, in this order:

* 전국, a 시도 (by any of its names) and 전남광주통합특별시 are recognised by name;
* under a 시도, a member whose id is the unit's or an 일반구's Statistics Korea code is placed by that code
  (only for a table declared `scheme=KOSTAT`), otherwise by its name inside that 시도 (ALIASES holds the few
  spellings that differ); "수원시 권선구" is a part of 수원시;
* a member below a unit (an 일반구, or a 보건소 district such as 평택시 > 송탄) is a part of that unit;
* a 시군구 directly under 전남광주통합특별시 (2026-07 map) is the 광주 구 or 전남 시군 of the same name;
* anything else has no unit on this map: `fold` leaves it out and reports it by name when it carries a value.
  The four 인천 구 created in 2026-07 are of this kind: they cut across 2025 구, so nothing is guessed.

`fold` turns rows keyed by member id into values by unit. Counts of parts are summed into their unit when
the unit has no row of its own (`combine_parts=True`); a published rate is never combined from parts.

Helper module: no Source here.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..core import kosis
from . import _units

KOSTAT = "kostat"
NATION, STATE, UNIT, PART, UNIFIED, AGGREGATE, NONE = "nation", "state", "unit", "part", "unified", "aggregate", "none"
NATION_NAMES = ("전국", "전체", "계", "합계")
UNIFIED_NAME = "전남광주통합특별시"
GWANGJU, JEONNAM = "29", "46"
# (시도, the name a table uses) → the unit's name on the map.
ALIASES = {("26", "진구"): "부산진구"}
# Names that exist only on a later map than 2025-12-31 → the month that map took effect.
LATER_MAP = {
    UNIFIED_NAME: "2026-07",
    "제물포구": "2026-07", "영종구": "2026-07", "검단구": "2026-07", "서해구": "2026-07",
    "만세구": "2026-02", "효행구": "2026-02", "병점구": "2026-02", "동탄구": "2026-02",
}
BASE_MAP = "2025-12-31"


@dataclass(frozen=True)
class Place:
    kind: str
    code: str = ""  # unit geoid for UNIT and PART, 시도 code for STATE


@dataclass
class Folded:
    """Rows of one table on the map's units, with everything the crosswalk did to get there."""

    counties: dict[str, dict] = field(default_factory=dict)
    states: dict[str, dict] = field(default_factory=dict)
    nation: dict | None = None
    from_parts: list[str] = field(default_factory=list)      # units whose value is the sum of their parts
    parts_only: list[str] = field(default_factory=list)      # units with part rows only, left without a value
    part_mismatch: dict[str, float] = field(default_factory=dict)  # unit → largest gap between its row and Σ parts
    unplaced: dict[str, dict] = field(default_factory=dict)  # "id name" → the record of a member with no unit
    without_value: list[str] = field(default_factory=list)   # units of the map with no value

    def report(self, what: str, total: int) -> str:
        line = f"{what}: {len(self.counties)} of {total} units have a value"
        if self.from_parts:
            line += f"; summed from parts ({len(self.from_parts)}): {', '.join(self.from_parts)}"
        if self.parts_only:
            line += f"; parts only, no value: {', '.join(self.parts_only)}"
        if self.part_mismatch:
            line += "; own row differs from the sum of its parts: " + ", ".join(
                f"{name} (by {gap:g})" for name, gap in self.part_mismatch.items())
        if self.unplaced:
            line += f"; rows with a value and no unit on this map: {', '.join(self.unplaced)}"
        if self.without_value:
            line += f"; units without a value: {', '.join(self.without_value)}"
        return line

    def summary(self) -> dict:
        """The part of the report an interim keeps."""
        return {"units_with_value": len(self.counties), "from_parts": self.from_parts, "parts_only": self.parts_only,
                "part_mismatch": self.part_mismatch, "unplaced": sorted(self.unplaced),
                "without_value": self.without_value}


def has_value(rec: dict | None) -> bool:
    """True when a record holds a number other than zero (KOSIS writes "-" for nothing, read as 0)."""
    return bool(rec) and any(v for v in rec.values())


class Crosswalk:
    def __init__(self, members: list[kosis.Member], bounds: dict, scheme: str | None = None):
        self.members = {m.id: m for m in members}
        self.scheme = scheme
        self._sido = _units.sido_codes(bounds)
        self._state_name = {s["fips"]: s["name"] for s in bounds["states"]}
        self._unit_name = {c["geoid"]: f"{self._state_name[c['state_fips']]} {c['name']}" for c in bounds["counties"]}
        self._by_name: dict[str, dict[str, str]] = {}
        self._kostat_unit: dict[str, str] = {}
        self._kostat_part: dict[str, str] = {}
        for c in bounds["counties"]:
            self._by_name.setdefault(c["state_fips"], {})[kosis.squash(c["name"])] = c["geoid"]
            self._kostat_unit[c["kostat"]] = c["geoid"]
            for part in c["sgg"]:
                if part["kostat"] != c["kostat"]:
                    self._kostat_part[part["kostat"]] = c["geoid"]
        self.places: dict[str, Place] = {}
        for m in members:
            self._place(m)

    # ------------------------------------------------------------ placing members

    def _place(self, m: kosis.Member) -> Place:
        if m.id not in self.places:
            self.places[m.id] = Place(NONE)  # a member that names itself as parent must not recurse
            self.places[m.id] = self._resolve(m)
        return self.places[m.id]

    def _resolve(self, m: kosis.Member) -> Place:
        name = _units.clean(m.name)
        if m.name.strip() in self._sido:
            return Place(STATE, self._sido[m.name.strip()])
        if name == UNIFIED_NAME:
            return Place(UNIFIED)
        parent = self._place(self.members[m.parent]) if m.parent in self.members else None
        if parent is None:
            return Place(NATION if name in NATION_NAMES else AGGREGATE if name in _units.NOT_PLACES else NONE)
        if parent.kind in (UNIT, PART):
            return Place(PART, parent.code)
        if parent.kind == UNIFIED:
            return self._unit_by_name(GWANGJU if name.endswith("구") else JEONNAM, name) or Place(NONE)
        if parent.kind != STATE:
            return Place(NONE)
        fips = parent.code
        if name in _units.NOT_PLACES:
            return Place(AGGREGATE)
        if self.scheme == KOSTAT and (m.id in self._kostat_unit or m.id in self._kostat_part):
            unit = self._kostat_unit.get(m.id)
            geoid = unit or self._kostat_part[m.id]
            # A code of another 시도 would mean the table is not on this code scheme after all.
            return Place(UNIT if unit else PART, geoid) if geoid[:2] == fips else Place(NONE)
        if place := self._unit_by_name(fips, name):
            return place
        head = m.name.strip().split(" ", 1)[0]
        whole = self._unit_by_name(fips, _units.clean(head)) if " " in m.name.strip() else None
        return Place(PART, whole.code) if whole else Place(NONE)

    def _unit_by_name(self, fips: str, name: str) -> Place | None:
        units = self._by_name.get(fips, {})
        geoid = units.get(ALIASES.get((fips, name), name))
        return Place(UNIT, geoid) if geoid else None

    def place(self, member_id: str) -> Place:
        return self.places.get(member_id, Place(NONE))

    def label(self, member_id: str) -> str:
        """"id 시도 name" of a member, for reports: 중구 and 동구 repeat across 시도."""
        m = self.members.get(member_id)
        if m is None:
            return f"{member_id} ?"
        names = [m.name.strip()]
        while m.parent in self.members and m.parent != m.id:
            m = self.members[m.parent]
            names.append(m.name.strip())
        return f"{member_id} {' '.join(reversed(names))}"

    # ------------------------------------------------------------ which map the table is on

    @property
    def later_names(self) -> dict[str, str]:
        """Member names that exist only on a map later than 2025-12-31 → the month it took effect."""
        out = {}
        for m in self.members.values():
            last = m.name.strip().split(" ")[-1]
            if last in LATER_MAP:
                out[m.name.strip()] = LATER_MAP[last]
        return out

    @property
    def edition(self) -> str:
        """The map the member list is drawn on: 2025-12-31, or the latest later month it shows a name of."""
        return max(self.later_names.values(), default=BASE_MAP)

    def map_note(self) -> dict:
        return {"edition": self.edition, "later_names": sorted(self.later_names)}

    # ------------------------------------------------------------ folding rows onto units

    def fold(self, rows: dict[str, dict], *, combine_parts: bool) -> Folded:
        """`rows`: member id → {key: number or None}. A unit takes its own row; where it has none and
        `combine_parts` is set, the sum of its parts (None for a key any part lacks). A 시도 with a single unit
        and no unit row (세종) gives that unit the 시도's row."""
        out = Folded()
        parts: dict[str, list[dict]] = {}
        for member_id, rec in rows.items():
            p = self.place(member_id)
            if p.kind == NATION:
                out.nation = rec
            elif p.kind == STATE:
                out.states[p.code] = rec
            elif p.kind == UNIT and has_value(rec):
                out.counties[p.code] = rec
            elif p.kind == PART and has_value(rec):
                parts.setdefault(p.code, []).append(rec)
            elif p.kind == NONE and has_value(rec):
                out.unplaced[self.label(member_id)] = rec
        for geoid, recs in parts.items():
            total = {k: (None if any(r.get(k) is None for r in recs) else sum(r[k] for r in recs)) for k in recs[0]}
            if geoid in out.counties:
                own = out.counties[geoid]
                gaps = [abs(v - own[k]) for k, v in total.items() if v is not None and own.get(k) is not None]
                if combine_parts and any(gaps):
                    out.part_mismatch[self._unit_name[geoid]] = max(gaps)
            elif combine_parts:
                out.counties[geoid] = total
                out.from_parts.append(self._unit_name[geoid])
            else:
                out.parts_only.append(self._unit_name[geoid])
        for fips, units in self._by_name.items():
            only = next(iter(units.values()))
            if len(units) == 1 and only not in out.counties and has_value(out.states.get(fips)):
                out.counties[only] = out.states[fips]
        out.without_value = [name for geoid, name in self._unit_name.items() if geoid not in out.counties]
        return out


def read_rows(grid: kosis.Grid, region_class: str) -> list[tuple[str, tuple[str, ...], dict[str, float | None]]]:
    """(region member id, ids of the row's other classification members, {item id: value}) for every row of a
    `codes=True` download with one period. A classification with levels fills one label column per level and
    writes 소계 in the levels below the row's own: the member is the deepest level that names one."""
    region = [k for k, head in enumerate(grid.classes) if kosis.split_code(head)[0] == region_class]
    if not region:
        raise ValueError(f"KOSIS grid has no label column of classification {region_class!r}: {grid.classes}")
    items = [kosis.split_code(item)[0] for _, item in grid.columns]
    if len(set(items)) != len(items):
        raise ValueError(f"KOSIS grid: more than one period per item in {grid.columns}")
    out = []
    for labels, values in grid.rows:
        named = [labels[k] for k in region if labels[k] not in _units.TOTAL_LABELS]
        others = tuple(kosis.split_code(labels[k])[0] for k in range(len(labels)) if k not in region)
        out.append((kosis.split_code(named[-1])[0], others, dict(zip(items, values))))
    return out
