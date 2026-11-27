"""Expressways and national highways of South Korea from OpenStreetMap, through the Overpass API.

Two queries, one per road class, each fetched once: `highway=motorway` (고속국도, the tolled expressway
network) and `highway=trunk` (일반국도 and the urban expressways OSM maps at the same level). Slip roads
(`*_link`) are not asked for. A third query lists OSM's route relations of the national highway network
(`network=KR:national`): their numbers say which numbered trunk roads are 일반국도. process() keeps each
way's class, a route name and a thinned centre line.
"""

from __future__ import annotations

import re
from collections import Counter

from ..core import overpass
from ..core.geo import haversine_km
from ..core.source import Source, SourceInfo
from ..core.text import bi
from ._licences import ODBL

EXPRESSWAY, NATIONAL = "expressway", "national"
FILES = {EXPRESSWAY: ("motorway.json", "motorway"), NATIONAL: ("trunk.json", "trunk")}
MIN_VERTEX_KM = 0.15  # a twentieth of a hex radius: finer bends cannot change which hex a road crosses
ROUTES_FILE = "national_routes.json"
NATIONAL_NETWORK = "KR:national"
_NUMBER = re.compile(r"^\d+$")


def _numbers(ref: str | None) -> list[int]:
    return sorted(int(tok) for tok in (t.strip() for t in (ref or "").split(";")) if _NUMBER.match(tok))


def _first_name(name: str | None, suffix: str = "") -> str | None:
    parts = [p.strip() for p in (name or "").split(";") if p.strip()]
    return next((p for p in parts if p.endswith(suffix)), parts[0] if parts else None)


def national_route_numbers(relations: list[dict]) -> frozenset[int]:
    """The 일반국도 numbers: the `ref` of every OSM route relation in the national highway network."""
    return frozenset(
        n for r in relations if (r.get("tags") or {}).get("network") == NATIONAL_NETWORK for n in _numbers(r["tags"].get("ref"))
    )


def route_name(cls: str, tags: dict, national_routes: frozenset[int] = frozenset()) -> str | None:
    """The Korean name a reader knows the road by, from the way's tags.

    Expressways carry their name (경부고속도로); one without a name is 고속국도 N호선 from its number.
    A trunk road whose number is in `national_routes` is N번 국도; a numbered trunk road outside it is a
    provincial or city route and goes by its road name. A motor-vehicle-only road (`motorroad=yes`:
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
    national = [n for n in numbers if n in national_routes]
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
        title=bi("OpenStreetMap expressways and national highways of South Korea", "OpenStreetMap 국내 고속국도와 일반국도"),
        publisher="OpenStreetMap contributors (via the Overpass API)",
        homepage="https://www.openstreetmap.org/",
        license=ODBL,
        description=bi(
            "Centre lines of every way tagged highway=motorway (expressways, 고속국도) and highway=trunk "
            "(national highways, 일반국도, and the urban expressways mapped at the same level) in South Korea. "
            "Slip roads are left out. Route names come from the ways' own name and number tags; a numbered road is called "
            "a 국도 when OpenStreetMap has a national-network route relation (network=KR:national) with that number.",
            "국내에서 highway=motorway(고속국도)와 highway=trunk(일반국도, 같은 등급으로 그려진 도시고속도로)로 표시된 "
            "모든 도로의 중심선입니다. 연결로는 뺐습니다. 노선 이름은 도로의 이름 태그와 번호 태그에서 가져옵니다. "
            "OpenStreetMap에 그 번호의 국도 노선 관계(network=KR:national)가 있으면 번호 도로를 국도로 부릅니다."),
        used_for=[bi("Roads on the map", "지도의 도로")],
    )

    def fetch(self, force=False):
        for file, highway in FILES.values():
            query = overpass.korea_query(f'way["highway"="{highway}"](area.kr);out tags geom qt;')
            overpass.download(self.id, query, file, force=force)
        relations = overpass.korea_query(
            f'relation["type"="route"]["route"="road"]["network"="{NATIONAL_NETWORK}"](area.kr);out tags;', timeout_s=120)
        overpass.download(self.id, relations, ROUTES_FILE, force=force)

    def process(self):
        relations, routes_when = overpass.load(self.raw_dir / ROUTES_FILE)
        national = national_route_numbers(relations)
        print(f"    national highway numbers from {len(relations)} route relations: {len(national)} ({min(national)} to {max(national)})")
        roads, dates = [], [routes_when]
        for cls, (file, _) in FILES.items():
            elements, when = overpass.load(self.raw_dir / file)
            lines = ways_to_lines(elements, lambda tags, cls=cls: route_name(cls, tags, national))
            for ln in lines:
                ln["class"] = cls
            roads += lines
            dates.append(when)
            named = Counter(ln["name"] for ln in lines if ln["name"])
            km = sum(haversine_km(a, b) for ln in lines for a, b in zip(ln["line"], ln["line"][1:]))
            print(f"    {cls}: {len(lines)} ways, {km:,.0f} km of carriageway, {len(named)} route names, "
                  f"{sum(1 for ln in lines if not ln['name'])} ways unnamed")
        return {"vintage": bi(f"OpenStreetMap, data of {min(dates)}", f"OpenStreetMap, {min(dates)} 기준 자료"), "_files": [f for f, _ in FILES.values()] + [ROUTES_FILE],
                "national_routes": sorted(national), "roads": roads}
