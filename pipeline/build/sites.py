"""Where a site stands on the map, and how a statistics row finds its coordinate.

Helper module (no build()) shared by the builders that put points on tiles: infrastructure (ports,
airports), resources (power plants) and wonders.

* `SiteLocator.place(lon, lat)` answers the hex, the 시군구, the city and the 시도 of a point.
* `join_names(names, rows, labels)` joins the names of a statistics table to rows that carry a
  coordinate, and reports every name it could not match.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Callable, Iterable

from ..core.admin import AdminIndex
from ..core.geo import MapProjection, units
from ..core.hexgrid import SQRT3, HexGrid
from .city_model import cities_of

# A point on water (a quay, a tidal barrage, an offshore wind farm, a marine park) is drawn on the nearest
# land hex within this distance. usaciv allowed two 25 km hexes; two 3 km hexes cover the same cases here.
SNAP_KM = 10.0
_PAREN = re.compile(r"\s*\([^)]*\)")
_SPACE = re.compile(r"\s+")


class SiteLocator:
    """lon/lat → {x, y, cell, county, cbsa, state, place}; None when no Korean land hex is near."""

    def __init__(self, world: dict, bounds: dict):
        self.grid = HexGrid(**world["grid"])
        self.proj = MapProjection(**world["projection"])
        self.owner: list[int] = world["owner"]
        self._cell_county: list[int] = world["county"]
        self._geoids: list[str] = world["counties"]
        self.admin = AdminIndex(bounds, self.proj)
        self._abbr = {s["fips"]: s["abbr"] for s in bounds["states"]}
        self._county = {c["geoid"]: c for c in bounds["counties"]}
        self._city = {geoid: city for city in cities_of(bounds) for geoid in city.counties}
        self.rings = max(1, math.ceil(units(SNAP_KM) / (SQRT3 * self.grid.radius)))

    def land_cell(self, x: float, y: float) -> int:
        """The Korean land cell at x/y, else the nearest one in the first ring (up to `rings`) holding any; -1 if none."""
        grid, owner = self.grid, self.owner
        cell = grid.cell_at(x, y)
        if cell < 0:
            return -1
        if owner[cell] >= 0:
            return cell
        seen, frontier = {cell}, [cell]
        for _ in range(self.rings):
            ring = list(dict.fromkeys(n for c in frontier for n in grid.neighbours(c) if n not in seen))
            seen.update(ring)
            land = [n for n in ring if owner[n] >= 0]
            if land:
                return min(land, key=lambda n: math.dist(grid.center(*grid.col_row(n)), (x, y)))
            frontier = ring
        return -1

    def county_at(self, x: float, y: float, cell: int) -> str | None:
        """The 시군구 holding the point; for a point outside every 행정동 (on water), the one its hex belongs to."""
        k = self.admin.county_at(x, y)
        if k >= 0:
            return self.admin.counties[k]["geoid"]
        k = self._cell_county[cell]
        return self._geoids[k] if k >= 0 else None

    def place(self, lon: float | None, lat: float | None, *, settle: bool = False) -> dict | None:
        """`settle`: when the point is not inside its hex (it was snapped to land), report the hex centre
        as x/y, for layers that draw a site exactly at x/y. Otherwise x/y stay the true position."""
        if lon is None or lat is None:
            return None
        x, y = self.proj(lon, lat)
        cell = self.land_cell(x, y)
        if cell < 0:
            return None
        geoid = self.county_at(x, y, cell)
        county = self._county.get(geoid) if geoid else None
        city = self._city.get(geoid) if geoid else None
        abbr = self._abbr.get(county["state_fips"]) if county else None
        x, y = round(x, 1), round(y, 1)
        if settle and self.grid.cell_at(x, y) != cell:
            x, y = (round(v, 1) for v in self.grid.center(*self.grid.col_row(cell)))
        return {"x": x, "y": y, "cell": cell, "county": geoid, "cbsa": city.id if city else None, "state": abbr,
                "place": place_name(abbr, county, city)}


def place_name(abbr: str | None, county: dict | None, city) -> str | None:
    """'충남 보령시', '부산 강서구'; a 시도 that is one unit (세종) is just its short name."""
    if not county or not abbr:
        return None
    if city is not None and city.whole_sido and len(city.counties) == 1:
        return abbr
    return f"{abbr} {county['name']}"


def norm_label(text: str | None) -> str:
    """A name as it is compared: no bracketed qualifier ('고현항 (거제시)'), no spaces."""
    return _SPACE.sub("", _PAREN.sub("", text or ""))


@dataclass
class Join:
    """Result of a name join: `matched` maps each name to its row; the rest is reported by name."""

    what: str
    matched: dict[str, dict] = field(default_factory=dict)
    unmatched: list[str] = field(default_factory=list)

    @property
    def rate(self) -> float:
        total = len(self.matched) + len(self.unmatched)
        return len(self.matched) / total if total else 0.0

    def report(self) -> str:
        total = len(self.matched) + len(self.unmatched)
        line = f"{self.what}: {len(self.matched)} of {total} names matched to a coordinate"
        return line + (f"; not matched: {', '.join(self.unmatched)}" if self.unmatched else "")


def join_names(
    what: str, names: Iterable[str], rows: Iterable[dict], labels: Callable[[str], Iterable[str]],
    key: Callable[[dict], str | None] = lambda row: row.get("ko"),
) -> Join:
    """Join each name to the first row whose label (`key`, normalised) equals one of `labels(name)`.

    Rows without a coordinate cannot place anything and are ignored. Where several rows share a label
    the first one wins, so pass rows in a stable order.
    """
    by_label: dict[str, dict] = {}
    for row in rows:
        label = norm_label(key(row))
        if label and row.get("lon") is not None and row.get("lat") is not None:
            by_label.setdefault(label, row)
    out = Join(what)
    for name in names:
        row = next((by_label[c] for c in map(norm_label, labels(name)) if c in by_label), None)
        if row is None:
            out.unmatched.append(name)
        else:
            out.matched[name] = row
    return out


def tier_of(value: float | None, tiers: list[dict], key: str) -> int:
    """Index of the first tier whose minimum `value` reaches; tiers are listed largest first and the last
    one has a minimum of 0, so every value has a tier (an unknown value takes the last)."""
    if value is None:
        return len(tiers) - 1
    return next(k for k, t in enumerate(tiers) if value >= t[key])
