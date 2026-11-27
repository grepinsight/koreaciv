"""Subway, light-rail and commuter-rail services of South Korea from OpenStreetMap, through the Overpass API.

OpenStreetMap maps a service as a route relation: one per direction and per stopping pattern (수도권 전철
1호선 alone has about a hundred). A relation lists the track it runs on (member ways) and where it stops
(member nodes with a `stop` role). process() groups the relations into lines a rider knows, one per system
and name, and keeps for each line its tags, its track ways with geometry and its stops.

Two queries, sent one after the other with a pause:

* lines.json   the service relations, their member ways with geometry, their member nodes;
* trains.json  every `route=train` relation with its member ids and no geometry. The ones that are not
               commuter services (KTX, ITX, 무궁화호) say which main-line track long-distance trains use too.
"""

from __future__ import annotations

import re
import time
from collections import Counter, defaultdict

from ..core import overpass
from ..core.geo import haversine_km
from ..core.source import Source, SourceInfo
from ..core.text import bi
from ._licences import ODBL

LINES_FILE, TRAINS_FILE = "lines.json", "trains.json"
PAUSE_S = 20  # between the two queries: the public servers ask for one request at a time
DOT = chr(0xB7)  # OpenStreetMap writes 경의중앙 and 수인분당 with a middle dot between the halves
_SERVICE = (
    'relation["route"~"^(subway|light_rail|monorail)$"](area.kr);'
    'relation["route"="train"]["network"~"수도권 전철|부산 도시철도"](area.kr);'
    'relation["route"="train"]["service"~"^commute"](area.kr);'
    'relation["route"="train"]["name"~"대경선|공항철도"](area.kr);'
)
LINES_QUERY = (f"({_SERVICE})->.r;.r out body;"
               'way(r.r)["railway"~"^(rail|subway|light_rail|monorail)$"];out tags geom qt;'
               "node(r.r);out body qt;")
TRAINS_QUERY = 'relation["route"="train"](area.kr);out body;'

TRACK = ("rail", "subway", "light_rail", "monorail")
MAIN_LINE = "rail"  # railway=rail: national main-line track, as opposed to a metro's own track
SYSTEMS = ("수도권", "인천", "부산", "대구", "광주", "대전")
# A line belongs to the first system whose pattern its name matches.
_SYSTEM_OF = (("부산|동해선", "부산"), ("대구|대경", "대구"), ("광주", "광주"), ("대전", "대전"),
              ("인천 도시철도|인천 [12]호선", "인천"), ("", "수도권"))
# What a relation name carries after the line's own name: a stopping pattern, a branch, a direction.
_PATTERN = re.compile(
    r"\s*(급행|특급|셔틀|경인.?경원 계통|경부.?장항 계통|성수지선|신정지선|일반열차|직통열차|내선순환|외선순환|광역전철)$")
# Not urban rail transit: an airside shuttle between airport terminals and a sightseeing monorail.
NOT_TRANSIT = ("셔틀트레인", "월미바다열차")
HANGUL = re.compile(r"[가-힣]")


def line_name(tags: dict) -> str:
    """The line's own name from a relation name: without the direction, the pattern or the branch."""
    name = re.split(r"[:(]", tags.get("name") or "")[0].strip().replace(DOT, "")
    while (shorter := _PATTERN.sub("", name).strip()) != name:
        name = shorter
    return name


def system_of(name: str) -> str:
    return next(system for pattern, system in _SYSTEM_OF if re.search(pattern, name))


def in_service(tags: dict) -> bool:
    """A relation of a line that carries passengers today, in Korea (the area filter also returns a few
    relations of neighbouring countries)."""
    name = tags.get("name") or ""
    if not HANGUL.search(name) or any(word in name for word in NOT_TRANSIT):
        return False
    if tags.get("state") in ("proposed", "construction") or tags.get("route") is None:
        return False
    return not any(key.startswith(("proposed", "construction", "disused", "abandoned")) for key in tags)


def most_common(values) -> str | None:
    counts = Counter(v for v in values if v)
    return min(counts, key=lambda v: (-counts[v], v)) if counts else None


def group_lines(relations: list[dict], ways: dict[int, dict], nodes: dict[int, dict]) -> list[dict]:
    """Relations → lines: [{system, name, name_en, colour, operator, route, ref, wikidata, relations, ways, stops,
    routes}].

    Every relation of one line in one system lands in one line, whatever its direction or pattern; the same
    name in two systems (부산 1호선, 대구 1호선) stays two lines because the system is part of the key.
    `ways` are the line's distinct track ways ({id, railway, line}), those of its longest relation first;
    `stops` its distinct stop nodes ({id, name, name_en, lon, lat}); `routes` the stop node ids of each relation
    in the order the relation lists them, which is the order its trains call (a relation with fewer than two
    named stops gives none).
    """
    grouped: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for rel in relations:
        tags = rel.get("tags") or {}
        if in_service(tags):
            name = line_name(tags)
            grouped[(system_of(name), name)].append(rel)
    lines = []
    for (system, name), rels in sorted(grouped.items()):
        way_ids, stop_ids, lengths, routes = {}, {}, {}, []
        for rel in rels:
            track = [ways[m["ref"]] for m in rel.get("members", [])
                     if m["type"] == "way" and m["ref"] in ways and m.get("role", "") in ("", "forward", "backward")]
            track = [w for w in track if (w.get("tags") or {}).get("railway") in TRACK
                     and "service" not in w["tags"] and len(w.get("geometry") or []) >= 2]
            lengths[rel["id"]] = (sum(haversine_km((a["lon"], a["lat"]), (b["lon"], b["lat"]))
                                      for w in track for a, b in zip(w["geometry"], w["geometry"][1:])), track)
        # Longest relation first: the builder keeps the first track it meets on a corridor, so the full-length
        # pattern of one direction draws the line and the other relations only add their branches.
        for rel in sorted(rels, key=lambda r: (-lengths[r["id"]][0], r["id"])):
            for way in lengths[rel["id"]][1]:
                way_ids[way["id"]] = None
            calls = []
            for m in rel.get("members", []):
                if m["type"] == "node" and m.get("role", "").startswith("stop") and m["ref"] in nodes:
                    tags = nodes[m["ref"]].get("tags") or {}
                    if tags.get("name") and tags.get("railway") != "construction":
                        stop_ids[m["ref"]] = None
                        calls.append(m["ref"])
            if len(calls) >= 2:
                routes.append({"relation": rel["id"], "stops": calls})
        longest = max(km for km, _ in lengths.values())
        if not way_ids or not stop_ids:
            continue
        tags = [r.get("tags") or {} for r in rels]
        lines.append({
            "system": system, "name": name,
            "name_en": most_common(line_name({"name": t.get("name:en")}) for t in tags),
            "colour": most_common((t.get("colour") or "").lower() for t in tags),
            "operator": most_common(t.get("operator") for t in tags),
            "route": most_common(t.get("route") for t in tags),
            "ref": most_common(t.get("ref") for t in tags),
            "wikidata": most_common(t.get("wikidata") for t in tags),
            "start_date": most_common(t.get("start_date") for t in tags),
            "relations": len(rels), "longest_relation_km": round(longest, 2),
            "ways": [{"id": i, "railway": ways[i]["tags"]["railway"],
                      "line": [(round(p["lon"], 6), round(p["lat"], 6)) for p in ways[i]["geometry"]]} for i in way_ids],
            "stops": [{"id": i, "name": nodes[i]["tags"]["name"], "name_en": nodes[i]["tags"].get("name:en"),
                       "lon": round(nodes[i]["lon"], 6), "lat": round(nodes[i]["lat"], 6)} for i in stop_ids],
            "routes": sorted(routes, key=lambda r: r["relation"]),
        })
    return lines


def long_distance_ways(trains: list[dict], service_ids: set[int]) -> set[int]:
    """Ids of ways that a `route=train` relation outside the subway layer runs on: track shared with KTX,
    ITX and other long-distance trains."""
    return {m["ref"] for rel in trains if rel.get("type") == "relation" and rel["id"] not in service_ids
            for m in rel.get("members", []) if m["type"] == "way"}


class OsmSubway(Source):
    info = SourceInfo(
        id="osm_subway",
        title=bi("OpenStreetMap subway, light-rail and commuter-rail lines of South Korea",
                 "OpenStreetMap 국내 지하철, 경전철, 광역전철 노선"),
        publisher="OpenStreetMap contributors (via the Overpass API)",
        homepage="https://www.openstreetmap.org/",
        license=ODBL,
        description=bi(
            "Route relations tagged route=subway, light_rail or monorail, and the commuter train services of the "
            "수도권 전철 and 부산 도시철도 networks and 대경선, with the track each runs on and the stop positions it "
            "lists. One relation per direction and stopping pattern; koreaciv groups them into lines by system and "
            "name. Lines under construction, the airport's airside shuttle and 월미바다열차 are left out. The other "
            "train route relations are read only for which track long-distance trains share.",
            "route=subway, light_rail, monorail로 표시된 노선 관계와 수도권 전철, 부산 도시철도, 대경선의 광역전철 "
            "노선 관계입니다. 각 관계가 달리는 선로와 정차 위치를 함께 받습니다. 관계는 방향과 운행 계통마다 하나씩 "
            "있으며 koreaciv가 권역과 이름으로 묶어 노선 하나로 만듭니다. 공사 중인 노선, 공항 셔틀트레인, "
            "월미바다열차는 뺐습니다. 그 밖의 열차 노선 관계는 장거리 열차가 함께 쓰는 선로를 가리는 데만 씁니다."),
        used_for=[bi("Subway lines and stations", "지하철 노선과 역")],
    )

    def fetch(self, force=False):
        fresh = force or not (self.raw_dir / LINES_FILE).exists()
        overpass.download(self.id, overpass.korea_query(LINES_QUERY), LINES_FILE, force=force)
        if fresh and not self.offline and (force or not (self.raw_dir / TRAINS_FILE).exists()):
            time.sleep(PAUSE_S)
        overpass.download(self.id, overpass.korea_query(TRAINS_QUERY, timeout_s=180), TRAINS_FILE, force=force)

    def process(self):
        elements, when = overpass.load(self.raw_dir / LINES_FILE)
        trains, trains_when = overpass.load(self.raw_dir / TRAINS_FILE)
        relations = [e for e in elements if e["type"] == "relation"]
        ways = {e["id"]: e for e in elements if e["type"] == "way"}
        nodes = {e["id"]: e for e in elements if e["type"] == "node"}
        lines = group_lines(relations, ways, nodes)
        kept = {r["id"] for r in relations if in_service(r.get("tags") or {})}
        shared = long_distance_ways(trains, {r["id"] for r in relations})
        by_system = Counter(ln["system"] for ln in lines)
        print(f"    {len(relations)} relations ({len(kept)} in service), {len(ways)} ways, {len(nodes)} nodes → "
              f"{len(lines)} lines: " + ", ".join(f"{s} {by_system[s]}" for s in SYSTEMS))
        for ln in lines:
            rail = sum(1 for w in ln["ways"] if w["railway"] == MAIN_LINE)
            print(f"      {ln['system']} {ln['name']}: {ln['relations']} relations, {len(ln['ways'])} ways "
                  f"({rail} main-line), {len(ln['stops'])} stop nodes, {ln['longest_relation_km']} km, {ln['colour']}")
        return {"vintage": bi(f"OpenStreetMap, data of {min(when, trains_when)}", f"OpenStreetMap, {min(when, trains_when)} 기준 자료"),
                "_files": [LINES_FILE, TRAINS_FILE], "lines": lines,
                "long_distance_ways": sorted(shared & {w["id"] for ln in lines for w in ln["ways"]})}
