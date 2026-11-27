"""Expressways and national highways of South Korea from OpenStreetMap, through the Overpass API.

Two queries, one per road class, each fetched once: `highway=motorway` (고속국도, the tolled expressway
network) and `highway=trunk` (일반국도 and the urban expressways OSM maps at the same level). Slip roads
(`*_link`) are not asked for. process() keeps each way's class, a route name and a thinned centre line.
"""

from __future__ import annotations

import re
from collections import Counter

from ..core import overpass
from ..core.geo import haversine_km
from ..core.source import Source, SourceInfo

EXPRESSWAY, NATIONAL = "expressway", "national"
FILES = {EXPRESSWAY: ("motorway.json", "motorway"), NATIONAL: ("trunk.json", "trunk")}
MIN_VERTEX_KM = 0.15  # a twentieth of a hex radius: finer bends cannot change which hex a road crosses
# 일반국도 route numbers (일반국도 노선 지정령). A numbered trunk road outside this list is a provincial or
# city route, and is named by its road name instead.
NATIONAL_ROUTES = frozenset({
    1, 2, 3, 4, 5, 6, 7, 13, 14, 15, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36,
    37, 38, 39, 40, 42, 43, 44, 45, 46, 47, 48, 56, 58, 59, 67, 75, 77, 79, 82, 87, 88,
})
_NUMBER = re.compile(r"^\d+$")


def _numbers(ref: str | None) -> list[int]:
    return sorted(int(tok) for tok in (t.strip() for t in (ref or "").split(";")) if _NUMBER.match(tok))


def _first_name(name: str | None, suffix: str = "") -> str | None:
    parts = [p.strip() for p in (name or "").split(";") if p.strip()]
    return next((p for p in parts if p.endswith(suffix)), parts[0] if parts else None)


def route_name(cls: str, tags: dict) -> str | None:
    """The Korean name a reader knows the road by, from the way's tags.

    Expressways carry their name (경부고속도로); one without a name is 고속국도 N호선 from its number.
    A national highway is N번 국도 from its route number. A motor-vehicle-only road (`motorroad=yes`:
    올림픽대로, 강변북로) keeps its own name even when it has a number, because city routes reuse
    national route numbers (서울 올림픽대로 is city route 88, not 국도 88).
    """
    numbers = _numbers(tags.get("ref"))
    if cls == EXPRESSWAY:
        name = _first_name(tags.get("name"), "고속도로")
        return name or (f"고속국도 {numbers[0]}호선" if numbers else None)
    name = _first_name(tags.get("name"))
    if tags.get("motorroad") == "yes" and name:
        return name
    national = [n for n in numbers if n in NATIONAL_ROUTES]
    if national:
        return f"{national[0]}번 국도"
    if name:
        return name
    return f"{numbers[0]}번 지방도" if numbers and numbers[0] >= 100 else None


def thin(line: list[tuple[float, float]], min_km: float = MIN_VERTEX_KM) -> list[tuple[float, float]]:
    out = [line[0]]
    for p in line[1:-1]:
        if haversine_km(p, out[-1]) >= min_km:
            out.append(p)
    out.append(line[-1])
    return out


def ways_to_lines(elements: list[dict], name_of) -> list[dict]:
    """Overpass way elements → [{name, line}] with thinned (lon, lat) lines; ways without geometry are dropped."""
    out = []
    for e in elements:
        geom = e.get("geometry") or []
        if e.get("type") != "way" or len(geom) < 2:
            continue
        line = thin([(round(p["lon"], 5), round(p["lat"], 5)) for p in geom])
        out.append({"name": name_of(e.get("tags") or {}), "line": line})
    return out


class OsmRoads(Source):
    info = SourceInfo(
        id="osm_roads",
        title="OpenStreetMap expressways and national highways of South Korea",
        publisher="OpenStreetMap contributors (via the Overpass API)",
        homepage="https://www.openstreetmap.org/",
        license="ODbL 1.0. © OpenStreetMap contributors",
        description="Centre lines of every way tagged highway=motorway (expressways, 고속국도) and highway=trunk "
        "(national highways, 일반국도, and the urban expressways mapped at the same level) in South Korea. "
        "Slip roads are left out. Route names come from the ways' own name and number tags.",
        used_for=["Roads on the map"],
    )

    def fetch(self, force=False):
        for file, highway in FILES.values():
            query = overpass.korea_query(f'way["highway"="{highway}"](area.kr);out tags geom qt;')
            overpass.download(self.id, query, file, force=force)

    def process(self):
        roads, dates = [], []
        for cls, (file, _) in FILES.items():
            elements, when = overpass.load(self.raw_dir / file)
            lines = ways_to_lines(elements, lambda tags, cls=cls: route_name(cls, tags))
            for ln in lines:
                ln["class"] = cls
            roads += lines
            dates.append(when)
            named = Counter(ln["name"] for ln in lines if ln["name"])
            km = sum(haversine_km(a, b) for ln in lines for a, b in zip(ln["line"], ln["line"][1:]))
            print(f"    {cls}: {len(lines)} ways, {km:,.0f} km of carriageway, {len(named)} route names, "
                  f"{sum(1 for ln in lines if not ln['name'])} ways unnamed")
        return {"vintage": f"OpenStreetMap, data of {min(dates)}", "_files": [f for f, _ in FILES.values()], "roads": roads}
