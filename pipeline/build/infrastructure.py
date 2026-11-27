"""Tile improvements: expressways, national highways and railways rasterised onto hex links, plus ports and airports.

Lines are never shipped as polylines. OpenStreetMap ways of one route are chained end to end, each chain is
sampled every SAMPLE_KM along its length, each sample is mapped to its hex, repeats in a row are dropped, a
cell whose neighbours on the line already touch is dropped (the line only clipped its corner; this keeps a
road along a row boundary from zigzagging), and every step between two cells becomes a link between
neighbouring cells. The browser draws a link as a road or rail segment from hex centre to hex centre.

A pair of hexes appears once per network, with its best class: an expressway link is never also a national
highway link, and a high-speed rail link is never also an ordinary railway link. Links may cross water
(bridges and tunnels are real); a link with an end on foreign land is dropped.

Ports are the trade ports of the port cargo table, airports those of the airport table; both tables carry
names only, so each is joined to a coordinate by name and every name without one is listed in the file.
"""

from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from ..core.geo import MapProjection, km, units
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, load_interim_payload, write_web
from ..core.text import bi
from .sites import SiteLocator, SNAP_KM, join_names, tier_of

REQUIRES = ["_world", "kr_boundaries", "osm_roads", "osm_rail", "kosis_ports", "kosis_airports", "unlocode",
            "wikidata_points"]
PRODUCES = ["infrastructure.json"]

# usaciv sampled every 4 km on 25 km hexes, a sixth of a hex radius. The same sixth of a 3 km hex.
SAMPLE_KM = 0.5
FOREIGN = -2
EAGER_BUDGET_BYTES = 300_000

ROAD_CLASSES = [{"id": "expressway", "name": bi("Expressway", "고속국도")},
                {"id": "national", "name": bi("National highway", "일반국도")}]
RAIL_CLASSES = [{"id": "high_speed", "name": bi("High-speed rail", "고속철도")},
                {"id": "main", "name": bi("Railway", "일반철도")}]
# Tiers, largest first; the last has no minimum. Cargo in revenue tons a year, passengers a year.
PORT_TIERS = [
    {"id": "major", "name": bi("Major port", "거점 항만"), "min_tons": 100_000_000},
    {"id": "large", "name": bi("Large port", "대형 항만"), "min_tons": 10_000_000},
    {"id": "port", "name": bi("Port", "항만"), "min_tons": 0},
]
AIRPORT_TIERS = [
    {"id": "hub", "name": bi("Hub airport", "중추 공항"), "min_passengers": 10_000_000},
    {"id": "major", "name": bi("Major airport", "거점 공항"), "min_passengers": 1_000_000},
    {"id": "regional", "name": bi("Regional airport", "일반 공항"), "min_passengers": 0},
]

DOT = "\u00b7"  # the table joins two port names with a middle dot
# The port cargo table's name → that port's name in UN/LOCODE (revised romanisation, as UN/LOCODE spells it).
# Typed by hand: the table has Korean names only and UN/LOCODE has romanised names only.
PORT_ROMAN = {
    "부산": "Busan", "인천": "Incheon", f"평택{DOT}당진": "Pyeongtaek", "경인항": "Gyeongin", f"동해{DOT}묵호": "Donghae",
    "삼척": "Samcheok", "속초": "Sokcho", "옥계": "Okgye", "대산": "Daesan", "보령": "Boryeong", "호산": "Hosan",
    "태안": "Taean", "군산": "Gunsan", "장항": "Janghang", "목포": "Mokpo", "완도": "Wando", "여수": "Yeosu",
    "광양": "Gwangyang", "포항": "Pohang", "마산": "Masan", "삼천포": "Samcheonpo", "옥포": "Okpo",
    "장승포": "Jangseungpo", "진해": "Jinhae", "통영": "Tongyeong", "고현": "Gohyeon", "하동": "Hadong",
    "울산": "Ulsan", "제주": "Jeju", "서귀포": "Seogwipo",
}
PORT_SUFFIX = "항"
SUFFIXED_NAMES = {"경인항"}  # the one port the table already names with 항 (포항 and 장항 merely end in the syllable)
LOCODE_SUFFIXES = ("-gun", "-si")


def _million(n: int) -> str:
    return f"{n / 1e6:g} million"


def _man(n: int) -> str:
    """A count in Korean units: 100,000,000 → '1억', 10,000,000 → '1,000만'."""
    return f"{n / 1e8:g}억" if n % 100_000_000 == 0 else f"{n // 10_000:,}만"


RULES = {
    "roads": bi(
        "OpenStreetMap ways in South Korea, chained by route, sampled every "
        f"{SAMPLE_KM:g} km and snapped to hex-centre links. Expressway: every way tagged highway=motorway "
        "(고속국도). National highway: every way tagged highway=trunk (일반국도 and the urban expressways mapped "
        "at the same level), where no expressway already joins the same two hexes. Slip roads are left out. "
        "A link is named after the route most of its samples belong to.",
        f"국내 OpenStreetMap 도로를 노선별로 이어 {SAMPLE_KM:g} km마다 표본을 뽑고 육각형 중심을 잇는 선으로 "
        "옮겼습니다. 고속국도는 highway=motorway로 표시된 모든 도로입니다. 일반국도는 highway=trunk로 표시된 모든 "
        "도로(일반국도와 같은 등급으로 그려진 도시고속도로)이며, 같은 두 육각형을 이미 고속국도가 잇고 있으면 그리지 "
        "않습니다. 연결로는 뺐습니다. 선의 이름은 표본이 가장 많이 속한 노선에서 따옵니다."),
    "rail": bi(
        f"OpenStreetMap tracks tagged railway=rail with usage=main or highspeed=yes, sampled every {SAMPLE_KM:g} km "
        "and snapped to hex-centre links; sidings and yards are left out. High-speed rail: the dedicated lines "
        "Korea names 고속선 (경부고속선, 호남고속선, 수서평택고속선) and their link lines, where KTX and SRT trains run "
        "at up to 300 km/h. Railway: every other main line, including upgraded lines where KTX-이음 runs at up "
        "to 250 km/h (중앙선, 경강선, 동해선). Subways and light rail are not included.",
        f"OpenStreetMap에서 railway=rail이면서 usage=main이거나 highspeed=yes인 선로를 {SAMPLE_KM:g} km마다 표본으로 "
        "뽑아 육각형 중심을 잇는 선으로 옮겼습니다. 측선과 조차장은 뺐습니다. 고속철도는 고속선(경부고속선, 호남고속선, "
        "수서평택고속선)과 그 연결선으로, KTX와 SRT가 최고 시속 300 km로 달립니다. 일반철도는 그 밖의 모든 간선이며 "
        "KTX-이음이 최고 시속 250 km로 달리는 개량 노선(중앙선, 경강선, 동해선)도 여기에 듭니다. 지하철과 경전철은 "
        "포함하지 않습니다."),
    "ports": bi(
        "The trade ports (무역항) of the port cargo table, ranked by cargo handled in the year, in revenue tons "
        f"(R/T). Tiers: major port {_million(PORT_TIERS[0]['min_tons'])} R/T or more, large port "
        f"{_million(PORT_TIERS[1]['min_tons'])} or more, port below that. The table has names only. A port is "
        "placed at the Wikidata port of the same Korean name when that point falls in a land hex, else at the "
        "UN/LOCODE port location of the same romanised name (to the minute of arc, and sometimes the town rather than "
        "the quay). A port with neither is not drawn and is listed under `unplaced`.",
        "항만 화물 표의 무역항을 연간 화물 처리량(운임톤, R/T) 순으로 줄 세웠습니다. 등급은 "
        f"{_man(PORT_TIERS[0]['min_tons'])} R/T 이상이면 거점 항만, {_man(PORT_TIERS[1]['min_tons'])} R/T 이상이면 대형 "
        "항만, 그 아래는 항만입니다. 표에는 이름만 있습니다. 항만은 한국어 이름이 같은 Wikidata 항만의 좌표가 육지 "
        "육각형에 들면 그곳에 놓고, 아니면 로마자 이름이 같은 UN/LOCODE 항만 지점에 놓습니다(분 단위 좌표이며 부두가 "
        "아니라 시가지인 경우도 있습니다). 둘 다 없는 항만은 그리지 않고 `unplaced`에 적습니다."),
    "airports": bi(
        "Every airport with traffic in the year in the airport statistics table, ranked by passengers "
        f"(arrivals plus departures, domestic plus international). Tiers: hub {_million(AIRPORT_TIERS[0]['min_passengers'])} "
        f"passengers or more, major airport {_million(AIRPORT_TIERS[1]['min_passengers'])} or more, regional "
        "airport below that. Placed at the Wikidata airport whose Korean name is the table's name plus "
        "국제공항 or 공항; its id is that airport's IATA code.",
        "공항별 통계에서 그해 운항 실적이 있는 모든 공항을 여객 수(도착과 출발, 국내선과 국제선 합계) 순으로 줄 "
        f"세웠습니다. 등급은 여객 {_man(AIRPORT_TIERS[0]['min_passengers'])} 명 이상이면 중추 공항, "
        f"{_man(AIRPORT_TIERS[1]['min_passengers'])} 명 이상이면 거점 공항, 그 아래는 일반 공항입니다. 표의 이름에 "
        "국제공항이나 공항을 붙인 한국어 이름의 Wikidata 공항 좌표에 놓으며, id는 그 공항의 IATA 코드입니다."),
}


# ------------------------------------------------------------------ hex helpers


def _axial(grid: HexGrid, cell: int) -> tuple[int, int]:
    col, row = grid.col_row(cell)
    return col - (row - (row & 1)) // 2, row


def _from_axial(grid: HexGrid, q: int, r: int) -> int:
    col = q + (r - (r & 1)) // 2
    if 0 <= col < grid.cols and 0 <= r < grid.rows:
        return grid.index(col, r)
    return -1


def hex_distance(grid: HexGrid, a: int, b: int) -> int:
    (q1, r1), (q2, r2) = _axial(grid, a), _axial(grid, b)
    return (abs(q1 - q2) + abs(r1 - r2) + abs((q1 + r1) - (q2 + r2))) // 2


def hex_walk(grid: HexGrid, a: int, b: int) -> list[int]:
    """Cells on the hex line from a to b, both included (cube lerp with a tiny nudge to break ties)."""
    n = hex_distance(grid, a, b)
    if n <= 1:
        return [a, b] if a != b else [a]
    (q1, r1), (q2, r2) = _axial(grid, a), _axial(grid, b)
    out = []
    for i in range(n + 1):
        t = i / n
        x = q1 + (q2 - q1) * t + 1e-6
        z = r1 + (r2 - r1) * t + 1e-6
        y = -x - z
        rx, ry, rz = round(x), round(y), round(z)
        dx, dy, dz = abs(rx - x), abs(ry - y), abs(rz - z)
        if dx > dy and dx > dz:
            rx = -ry - rz
        elif dy <= dz:
            rz = -rx - ry
        c = _from_axial(grid, rx, rz)
        if c >= 0 and (not out or out[-1] != c):
            out.append(c)
    return out


def sample_cells(grid: HexGrid, pts: list[tuple[float, float]], step: float | None = None) -> list[int]:
    """Distinct consecutive cells along a line in map units, sampled every `step` map units
    (default: SAMPLE_KM). Samples outside the grid are skipped."""
    step = units(SAMPLE_KM) if step is None else step
    run: list[int] = []

    def add(x, y):
        c = grid.cell_at(x, y)
        if c >= 0 and (not run or run[-1] != c):
            run.append(c)

    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        steps = max(1, math.ceil(math.hypot(x1 - x0, y1 - y0) / step))
        for i in range(steps):
            t = i / steps
            add(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t)
    if pts:
        add(*pts[-1])
    return run


def straighten(grid: HexGrid, run: list[int]) -> list[int]:
    """Drop detour cells: where the cells before and after a cell are neighbours themselves, the line only clipped
    that cell's corner. Without this, a road running along a row boundary zigzags between two rows."""
    out: list[int] = []
    for c in run:
        while len(out) >= 2 and c in grid.neighbours(out[-2]):
            out.pop()
        if not out or out[-1] != c:
            out.append(c)
    return out


def links_of(grid: HexGrid, run: list[int]) -> list[tuple[int, int]]:
    """Neighbour links (a < b) along a run of cells; a step that skips cells is filled with a hex line walk."""
    if len(run) < 2:
        return []
    filled = [c for path in ([run[0]], *(hex_walk(grid, a, b)[1:] for a, b in zip(run, run[1:]))) for c in path]
    out = []
    for a, b in zip(straight := straighten(grid, filled), straight[1:]):
        for u, v in zip(path := hex_walk(grid, a, b), path[1:]):
            if u != v:
                out.append((u, v) if u < v else (v, u))
    return out


# ------------------------------------------------------------------ roads and rail


def chain(lines: list[list[tuple[float, float]]]) -> list[list[tuple[float, float]]]:
    """Join polylines end to end wherever exactly the same point ends one and starts (or ends) another.

    OSM draws a route as thousands of short ways. Sampled one way at a time, no run would be long enough
    for straighten() to see a clipped corner.
    """
    ends: dict[tuple[float, float], list[int]] = defaultdict(list)
    for k, line in enumerate(lines):
        ends[line[0]].append(k)
        ends[line[-1]].append(k)
    used = [False] * len(lines)

    def extend(path: list[tuple[float, float]]) -> None:
        while True:
            nxt = next((k for k in ends[path[-1]] if not used[k]), None)
            if nxt is None:
                return
            used[nxt] = True
            line = lines[nxt]
            path.extend(line[1:] if line[0] == path[-1] else line[-2::-1])

    out = []
    for k, line in enumerate(lines):
        if used[k]:
            continue
        used[k] = True
        path = list(line)
        extend(path)
        path.reverse()
        extend(path)
        out.append(path)
    return out


def build_links(grid: HexGrid, proj, owner: list[int], ways: list[dict], class_ids: list[str]) -> dict:
    """{(a, b): (class index, Counter of route names seen at that class)} for a network's ways
    ([{class, name, line}], line in lon/lat). The best (lowest) class on a pair of hexes wins."""
    grouped: dict[tuple[int, str | None], list] = defaultdict(list)
    for w in ways:
        grouped[(class_ids.index(w["class"]), w["name"])].append([tuple(p) for p in w["line"]])
    best: dict[tuple[int, int], tuple[int, Counter]] = {}
    for (cls, name), lines in sorted(grouped.items(), key=lambda kv: (kv[0][0], kv[0][1] or "")):
        for path in chain(lines):
            pts = [proj(lon, lat) for lon, lat in path]
            # straighten() resolves a line on a hex boundary by the direction it is walked in. The two
            # carriageways of a road run in opposite directions, so every line is walked west to east.
            if pts[0] > pts[-1]:
                pts.reverse()
            run = sample_cells(grid, pts)
            for a, b in links_of(grid, run):
                if owner[a] == FOREIGN or owner[b] == FOREIGN:
                    continue
                have = best.get((a, b))
                if have is None or cls < have[0]:
                    have = best[(a, b)] = (cls, Counter())
                if cls == have[0] and name:
                    have[1][name] += 1
    prune_clipped_cells(best)
    return best


def prune_clipped_cells(best: dict) -> int:
    """Drop cells that one carriageway passed through and the other did not; returns how many links went.

    The two carriageways of an expressway, or the two tracks of a railway, are separate lines a few
    metres apart, and near a hex corner they can fall in different cells. Two shapes result, both cut
    back to one line here, inside one class, and only at cells with no other link of that class:

    * a triangle u, v, w: v is a clipped corner, so its two links go and the direct link u-w stays;
    * a diamond u-v-x and u-w-x: the two carriageways took different cells between u and x, so the
      higher-numbered of v and w goes.
    """
    removed = 0
    for cls in sorted({c for c, _ in best.values()}):
        nbrs: dict[int, set[int]] = defaultdict(set)
        for (a, b), (c, _) in best.items():
            if c == cls:
                nbrs[a].add(b)
                nbrs[b].add(a)

        def drop(v: int) -> None:
            nonlocal removed
            for other in list(nbrs[v]):
                del best[(min(v, other), max(v, other))]
                nbrs[other].discard(v)
                removed += 1
            nbrs[v].clear()

        for v in sorted(nbrs, reverse=True):
            if len(nbrs[v]) != 2:
                continue
            u, x = sorted(nbrs[v])
            if x in nbrs[u] or any(w != v and nbrs[w] == {u, x} for w in nbrs[u] & nbrs[x]):
                drop(v)
    return removed


def link_rows(best: dict, names: list[str]) -> list[list]:
    """[a, b, class index, index into `names` or None] per link, sorted; new names are appended to `names`."""
    index = {n: k for k, n in enumerate(names)}
    rows = []
    for (a, b), (cls, seen) in sorted(best.items()):
        name = min(seen, key=lambda n: (-seen[n], n)) if seen else None
        if name is not None and name not in index:
            index[name] = len(names)
            names.append(name)
        rows.append([a, b, cls, index[name] if name is not None else None])
    return rows


def connected(links: list[tuple[int, int]], start: set[int], goal: set[int]) -> bool:
    """True when some cell of `goal` can be reached from some cell of `start` along `links`."""
    nbrs: dict[int, list[int]] = defaultdict(list)
    for a, b in links:
        nbrs[a].append(b)
        nbrs[b].append(a)
    seen = set(c for c in start if c in nbrs)
    frontier = list(seen)
    while frontier:
        c = frontier.pop()
        if c in goal:
            return True
        for n in nbrs[c]:
            if n not in seen:
                seen.add(n)
                frontier.append(n)
    return False


# ------------------------------------------------------------------ sites


def port_name(name: str) -> str:
    """The port's full name: 부산 → 부산항, 포항 → 포항항; 경인항 already has it."""
    return name if name in SUFFIXED_NAMES else name + PORT_SUFFIX


def port_labels(name: str) -> list[str]:
    return [port_name(name)]


def locode_name(name: str) -> str:
    """'Janghang/Seocheon-gun' → 'Janghang', 'Taean-gun' → 'Taean': the port's own name as UN/LOCODE writes it."""
    head = name.split("/")[0].strip()
    for suffix in LOCODE_SUFFIXES:
        if head.endswith(suffix):
            head = head[: -len(suffix)]
    return head


def airport_labels(name: str) -> list[str]:
    return [name + "국제공항", name + "공항"]


def in_land_hex(loc: SiteLocator, row: dict | None) -> bool:
    """True when the row's point falls in a Korean land hex (a quay does; the middle of a bay does not)."""
    if row is None:
        return False
    cell = loc.grid.cell_at(*loc.proj(row["lon"], row["lat"]))
    return cell >= 0 and loc.owner[cell] >= 0


def pick_port_point(loc: SiteLocator, wikidata: dict | None, locode: dict | None) -> tuple[dict | None, str | None]:
    """(row, which source) for a port that one or both sources can place.

    Wikidata marks the port itself and UN/LOCODE the location, which can be the town centre, so Wikidata
    goes first. But a Wikidata point typed to a tenth of a degree can sit in the middle of a bay and would
    snap to whichever shore is nearer (광양항 lands in 남해군): a point outside every land hex gives way to
    one inside a land hex.
    """
    if in_land_hex(loc, wikidata) or locode is None:
        return (wikidata, "wikidata") if wikidata else (None, None)
    if in_land_hex(loc, locode) or wikidata is None:
        return locode, "unlocode"
    return wikidata, "wikidata"


def build_ports(loc: SiteLocator, table: dict, wd_ports: list[dict], locodes: list[dict]) -> tuple[list[dict], list[dict], list[str]]:
    """(ports by rank, unplaced [{name, tons, rank}], report lines)."""
    names = list(table["ports"])
    by_wikidata = join_names("ports by Korean name (Wikidata)", names, wd_ports, port_labels)
    by_locode = join_names(
        "ports by romanised name (UN/LOCODE)", names, locodes,
        lambda n: [PORT_ROMAN[n]] if n in PORT_ROMAN else [], key=lambda row: locode_name(row["name"]),
    )
    ranked = sorted(names, key=lambda n: -table["ports"][n]["tons"])
    ports, unplaced = [], []
    for rank, name in enumerate(ranked, 1):
        row = table["ports"][name]
        hit, via = pick_port_point(loc, by_wikidata.matched.get(name), by_locode.matched.get(name))
        at = loc.place(hit["lon"], hit["lat"]) if hit else None
        if at is None:
            unplaced.append({"name": port_name(name), "tons": row["tons"], "rank": rank})
            continue
        ports.append({
            "id": name, "name": port_name(name), "rank": rank,
            "tier": tier_of(row["tons"], PORT_TIERS, "min_tons"),
            "tons": row["tons"], "foreign": row.get("foreign"), "coastal": row.get("coastal"),
            "imports": row.get("imports"), "exports": row.get("exports"), "year": table["year"],
            "located_by": via, "ref": hit.get("qid") or hit.get("code"), **at,
        })
    used = Counter(p["located_by"] for p in ports)
    lines = [by_wikidata.report(), by_locode.report(),
             f"ports: {len(ports)} of {len(names)} placed ({len(ports) / len(names):.0%}), {used['wikidata']} at the "
             f"Wikidata point and {used['unlocode']} at the UN/LOCODE point; not placed: "
             f"{', '.join(u['name'] for u in unplaced) or 'none'}"]
    return ports, unplaced, lines


def build_airports(loc: SiteLocator, table: dict, wd_airports: list[dict]) -> tuple[list[dict], list[dict], list[str]]:
    names = list(table["airports"])
    joined = join_names("airports by Korean name (Wikidata)", names, wd_airports, airport_labels)
    ranked = sorted(names, key=lambda n: -table["airports"][n]["passengers"])
    airports, unplaced = [], []
    for rank, name in enumerate(ranked, 1):
        row = table["airports"][name]
        hit = joined.matched.get(name)
        at = loc.place(hit["lon"], hit["lat"]) if hit else None
        if at is None:
            unplaced.append({"name": name, "passengers": row["passengers"], "rank": rank})
            continue
        airports.append({
            "id": hit["iata"], "name": hit["ko"], "short": name, "rank": rank,
            "tier": tier_of(row["passengers"], AIRPORT_TIERS, "min_passengers"),
            "passengers": row["passengers"], "cargo_tons": row["cargo_tons"], "flights": row["flights"],
            "year": table["year"], "ref": hit["qid"], **at,
        })
    return airports, unplaced, [joined.report()]


# ------------------------------------------------------------------ build


def build() -> None:
    world = load_interim("_world")
    bounds = load_interim("kr_boundaries")
    grid, proj, owner = HexGrid(**world["grid"]), MapProjection(**world["projection"]), world["owner"]
    roads_p, rail_p = load_interim_payload("osm_roads"), load_interim_payload("osm_rail")
    names: list[str] = []
    roads = link_rows(build_links(grid, proj, owner, roads_p["data"]["roads"], [c["id"] for c in ROAD_CLASSES]), names)
    rail = link_rows(build_links(grid, proj, owner, rail_p["data"]["rail"], [c["id"] for c in RAIL_CLASSES]), names)

    loc = SiteLocator(world, bounds)
    points = load_interim("wikidata_points")
    ports_p, airports_p = load_interim_payload("kosis_ports"), load_interim_payload("kosis_airports")
    ports, ports_out, port_lines = build_ports(loc, ports_p["data"], points["ports"], load_interim("unlocode")["ports"])
    airports, airports_out, airport_lines = build_airports(loc, airports_p["data"], points["airports"])
    for line in (*port_lines, *airport_lines):
        print(f"    {line}")

    doc = {
        "version": 1,
        "vintage": {"roads": roads_p["vintage"], "rail": rail_p["vintage"], "ports": ports_p["vintage"],
                    "airports": airports_p["vintage"]},
        "sources": ["osm_roads", "osm_rail", "kosis_ports", "kosis_airports", "wikidata_points", "unlocode"],
        "rules": RULES,
        "road_classes": ROAD_CLASSES,
        "rail_classes": RAIL_CLASSES,
        "port_tiers": PORT_TIERS,
        "airport_tiers": AIRPORT_TIERS,
        "names": names,
        "roads": roads,
        "rail": rail,
        "ports": ports,
        "airports": airports,
        "unplaced": {"ports": ports_out, "airports": airports_out},
    }
    write_web("infrastructure.json", doc)
    land = sum(1 for o in owner if o >= 0)
    for key, links, classes in (("roads", roads, ROAD_CLASSES), ("rail", rail, RAIL_CLASSES)):
        n = Counter(r[2] for r in links)
        cells = {c for a, b, *_ in links for c in (a, b) if owner[c] >= 0}
        print(f"    {key}: " + ", ".join(f"{n[k]} {c['name']}" for k, c in enumerate(classes))
              + f" links on {len(cells)} of {land} land hexes")
    print(f"    {len(ports)} ports, {len(airports)} airports, {len(names)} route names")


# ------------------------------------------------------------------ check


def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def check_sites(sites: list[dict], world: dict, city_ids: set[str] | None, numeric: tuple[str, ...], n_tiers: int) -> list[str]:
    """Problems with a list of placed sites (shared with the other site builders' checks)."""
    grid = HexGrid(**world["grid"])
    owner = world.get("owner") or []
    county_ids = {c["geoid"] for c in world.get("counties", [])}
    reach = units(SNAP_KM) + 2 * grid.radius
    probs = []
    for s in sites:
        tag, c = s.get("id") or s.get("name"), s.get("cell")
        if not isinstance(c, int) or not 0 <= c < grid.size or (len(owner) == grid.size and owner[c] < 0):
            probs.append(f"{tag}: cell {c!r} is not Korean land")
            continue
        if any(s.get(k) is not None and not _is_num(s.get(k)) for k in numeric):
            probs.append(f"{tag}: non-numeric value")
        if not (_is_num(s.get("x")) and _is_num(s.get("y"))) or \
                math.dist(grid.center(*grid.col_row(c)), (s["x"], s["y"])) > reach:
            probs.append(f"{tag}: x/y more than {km(reach):.0f} km from its cell")
        if s.get("county") is None or (county_ids and s["county"] not in county_ids):
            probs.append(f"{tag}: 시군구 {s.get('county')!r} missing or unknown")
        if s.get("cbsa") is None or (city_ids is not None and s["cbsa"] not in city_ids):
            probs.append(f"{tag}: city {s.get('cbsa')!r} missing or unknown")
        if not isinstance(s.get("state"), str) or not isinstance(s.get("place"), str):
            probs.append(f"{tag}: state/place missing")
        if n_tiers and not (isinstance(s.get("tier"), int) and 0 <= s["tier"] < n_tiers):
            probs.append(f"{tag}: tier {s.get('tier')!r} out of range")
    ids = [s.get("id") for s in sites]
    if len(ids) != len(set(ids)):
        probs.append("duplicate ids")
    return probs


def check(web_dir: Path) -> list[tuple[str, str]]:
    path = Path(web_dir) / "infrastructure.json"
    if not path.exists():
        return [("NOTE", "infrastructure.json not built (optional; run: build infrastructure --deps)")]
    out = []
    doc = json.loads(path.read_text())
    keys = ("version", "vintage", "sources", "rules", "road_classes", "rail_classes", "port_tiers", "airport_tiers",
            "names", "roads", "rail", "ports", "airports", "unplaced")
    for k in keys:
        if k not in doc:
            out.append(("FAIL", f"infrastructure.json lacks '{k}'"))
    if out:
        return out
    if doc["version"] != 1:
        out.append(("FAIL", f"infrastructure.json version {doc['version']!r} (expected 1)"))
    wpath = Path(web_dir) / "world.json"
    world = json.loads(wpath.read_text()) if wpath.exists() else None
    if not world or "grid" not in world:
        return out + [("NOTE", "infrastructure.json: world.json unavailable, cell checks skipped")]
    grid = HexGrid(**world["grid"])
    owner = world.get("owner") or []
    n = grid.size
    cpath = Path(web_dir) / "cities.json"
    city_ids = {c["id"] for c in json.loads(cpath.read_text())} if cpath.exists() else None
    names = doc["names"]
    if not all(isinstance(x, str) and x for x in names) or len(names) != len(set(names)):
        out.append(("FAIL", "infrastructure.json names: must be distinct non-empty strings"))

    def bad_link(link, ncls):
        if not isinstance(link, list) or len(link) != 4:
            return "shape"
        a, b, c, name = link
        if not all(isinstance(v, int) and not isinstance(v, bool) for v in (a, b, c)):
            return "types"
        if not (0 <= a < b < n):
            return "order/range"
        if b not in grid.neighbours(a):
            return "not neighbours"
        if len(owner) == n and FOREIGN in (owner[a], owner[b]):
            return "an end on foreign land"
        if not 0 <= c < ncls:
            return "class"
        if name is not None and not (isinstance(name, int) and 0 <= name < len(names)):
            return "name index"
        return None

    for key, classes in (("roads", doc["road_classes"]), ("rail", doc["rail_classes"])):
        links = doc[key]
        bad = [(l, why) for l in links if (why := bad_link(l, len(classes)))]
        pairs = [tuple(l[:2]) for l in links if isinstance(l, list)]
        dup = len(pairs) - len(set(pairs))
        if bad or dup:
            out.append(("FAIL", f"infrastructure.json {key}: {len(bad)} bad links (e.g. {bad[:2]}), {dup} duplicates"))
            continue
        per = Counter(l[2] for l in links)
        sea = sum(1 for a, b, *_ in links if len(owner) == n and owner[a] < 0 and owner[b] < 0)
        named = sum(1 for l in links if l[3] is not None)
        out.append(("PASS", f"infrastructure.json {key}: {len(links)} neighbour links ("
                            + ", ".join(f"{per[k]} {c['name']}" for k, c in enumerate(classes))
                            + f"), {named} named, {sea} over water"))
        if not links:
            out.append(("WARN", f"infrastructure.json {key}: no links"))

    for key, nums, tiers, top in (
        ("ports", ("tons", "foreign", "coastal", "imports", "exports", "rank"), doc["port_tiers"], "tons"),
        ("airports", ("passengers", "cargo_tons", "flights", "rank"), doc["airport_tiers"], "passengers"),
    ):
        sites = doc[key]
        probs = check_sites(sites, world, city_ids, nums, len(tiers))
        values = [s.get(top) for s in sites]
        if any(not _is_num(v) for v in values) or values != sorted(values, reverse=True):
            probs.append(f"not sorted by {top}, largest first")
        missing = doc["unplaced"].get(key) or []
        if probs:
            out.append(("FAIL", f"infrastructure.json {key}: {len(probs)} problems, e.g. {probs[:3]}"))
        else:
            per = Counter(s["tier"] for s in sites)
            lead = ", ".join(s["name"] for s in sites[:4])
            out.append(("PASS", f"infrastructure.json {key}: {len(sites)} sites ("
                                + ", ".join(f"{per[k]} {t['name']['en'].lower()}" for k, t in enumerate(tiers))
                                + f"), every one tagged with a 시군구 and city; largest: {lead}"))
        if missing:
            out.append(("NOTE", f"infrastructure.json {key}: {len(missing)} not placed (no coordinate matched): "
                                + ", ".join(str(u.get("name")) for u in missing)))
    size = path.stat().st_size
    out.append(("WARN" if size > EAGER_BUDGET_BYTES else "PASS",
                f"infrastructure.json is {size / 1e3:.0f} kB (eager files should stay under ~{EAGER_BUDGET_BYTES // 1000} kB)"))
    return out
