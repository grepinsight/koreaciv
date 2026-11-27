"""Named rivers of South Korea from OpenStreetMap (waterway=river), through the Overpass API.

OSM draws a river as many short ways. process() groups the ways by name, chains ways that share an end
node, treats chains of one name that lie far apart as different rivers (남대천 exists several times),
and keeps the rivers long enough to show on 3 km hexes, each with a rank the renderer turns into a width.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
from collections import defaultdict

from ..core import fetch
from ..core.geo import haversine_km
from ..core.source import Source, SourceInfo

QUERY = '[out:json][timeout:180];area["ISO3166-1"="KR"][admin_level=2]->.kr;way["waterway"="river"]["name"](area.kr);out geom qt;'
# Public Overpass servers, tried in order. They answer 429 or 504 when busy, so each gets a second
# chance after a pause.
ENDPOINTS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
PAUSE_S = 45
FILE = "waterway_river_kr.json"

MIN_RIVER_KM = 30.0  # about six hexes; shorter streams would be clutter at this scale
SAME_RIVER_GAP_KM = 3.0  # chains of one name whose ends are this close are one river (dams, mapping gaps)
MIN_VERTEX_KM = 0.1
# (minimum length in km, rank). Rank follows Natural Earth's scalerank, which the renderer was written
# for: lower is bigger, and the mouth is drawn (10 - rank) * 0.24 px wide.
RANKS = [(300, 2), (150, 3), (100, 4), (70, 5), (50, 6), (40, 7), (0, 8)]


def rank_for(length_km: float) -> int:
    return next(rank for minimum, rank in RANKS if length_km >= minimum)


def line_km(line: list[tuple[float, float]]) -> float:
    return sum(haversine_km(a, b) for a, b in zip(line, line[1:]))


def chain(lines: list[list[tuple[float, float]]]) -> list[list[tuple[float, float]]]:
    """Join polylines end to end wherever exactly the same point ends one and starts (or ends) another."""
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


def split_rivers(chains: list[list[tuple[float, float]]], gap_km: float = SAME_RIVER_GAP_KM) -> list[list[list[tuple[float, float]]]]:
    """Group one name's chains into rivers: chains whose ends lie within gap_km of each other belong together."""
    parent = list(range(len(chains)))

    def find(k: int) -> int:
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    for a in range(len(chains)):
        for b in range(a + 1, len(chains)):
            if any(haversine_km(p, q) <= gap_km for p in (chains[a][0], chains[a][-1]) for q in (chains[b][0], chains[b][-1])):
                parent[find(a)] = find(b)
    groups: dict[int, list] = defaultdict(list)
    for k, c in enumerate(chains):
        groups[find(k)].append(c)
    return list(groups.values())


def thin(line: list[tuple[float, float]], min_km: float = MIN_VERTEX_KM) -> list[tuple[float, float]]:
    out = [line[0]]
    for p in line[1:-1]:
        if haversine_km(p, out[-1]) >= min_km:
            out.append(p)
    out.append(line[-1])
    return out


def lift_downstream_ranks(rivers: list[dict], mouths: list[list[tuple[float, float]]], touch_km: float = 0.5) -> None:
    """A river is never drawn thinner than one that flows into it.

    Length alone undersells a river whose name covers only its lower course: 한강 is the 85 km below
    the meeting of 남한강 and 북한강. Wherever river A's downstream end lies within touch_km of river B,
    B takes the better (lower) of the two ranks; repeated until nothing changes. mouths[k] holds the
    downstream ends of rivers[k].
    """
    cell = 0.01  # degrees, about 1 km: a coarse hash so each end is compared with nearby vertices only
    near: dict[tuple[int, int], list[tuple[int, tuple[float, float]]]] = defaultdict(list)
    for k, r in enumerate(rivers):
        for line in r["lines"]:
            for p in line:
                near[(int(p[0] // cell), int(p[1] // cell))].append((k, p))
    flows_into: dict[int, set[int]] = defaultdict(set)
    for a, ends in enumerate(mouths):
        for end in ends:
            gx, gy = int(end[0] // cell), int(end[1] // cell)
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for b, p in near.get((gx + dx, gy + dy), ()):
                        if b != a and b not in flows_into[a] and haversine_km(end, p) <= touch_km:
                            flows_into[a].add(b)
    changed = True
    while changed:
        changed = False
        for a, targets in flows_into.items():
            for b in targets:
                if rivers[a]["rank"] < rivers[b]["rank"]:
                    rivers[b]["rank"] = rivers[a]["rank"]
                    changed = True


def rivers_from_ways(ways: list[dict], min_km: float = MIN_RIVER_KM) -> list[dict]:
    """Overpass way elements (tags + geometry) → rivers, longest first."""
    by_name: dict[str, list] = defaultdict(list)
    english: dict[str, str] = {}
    for w in ways:
        tags, geom = w.get("tags") or {}, w.get("geometry") or []
        name = (tags.get("name") or "").strip()
        if not name or len(geom) < 2:
            continue
        by_name[name].append([(round(p["lon"], 5), round(p["lat"], 5)) for p in geom])
        if tags.get("name:en"):
            english.setdefault(name, tags["name:en"])
    rivers, mouths = [], []
    for name, lines in by_name.items():
        # OSM draws waterways in the direction of flow, so a way's last node that starts no other way
        # of the same name is a downstream end.
        starts = {line[0] for line in lines}
        downstream = {line[-1] for line in lines} - starts
        for group in split_rivers(chain(lines)):
            length = sum(line_km(c) for c in group)
            if length >= min_km:
                mouths.append([end for c in group for end in (c[0], c[-1]) if end in downstream])
                rivers.append({
                    "name": name, "name_en": english.get(name), "length_km": round(length, 1), "rank": rank_for(length),
                    "lines": [thin(c) for c in sorted(group, key=line_km, reverse=True)],
                })
    lift_downstream_ranks(rivers, mouths)
    rivers.sort(key=lambda r: (-r["length_km"], r["name"]))
    return rivers


class OsmRivers(Source):
    info = SourceInfo(
        id="osm_rivers",
        title="OpenStreetMap rivers of South Korea (waterway=river)",
        publisher="OpenStreetMap contributors (via the Overpass API)",
        homepage="https://www.openstreetmap.org/",
        license="ODbL 1.0. © OpenStreetMap contributors",
        description="Centre lines of named rivers. Ways are merged by river name; rivers at least "
        f"{MIN_RIVER_KM:g} km long inside South Korea are drawn, with a width that follows their mapped length. "
        "Lengths are of the part mapped in the South, so rivers that rise in the North (임진강, 북한강) read shorter.",
        used_for=["Rivers"],
    )

    def fetch(self, force=False):
        last: Exception | None = None
        for attempt, endpoint in enumerate(ENDPOINTS * 2):
            if attempt and not self.offline:
                time.sleep(PAUSE_S)
            try:
                self.download(f"{endpoint}?data={urllib.parse.quote(QUERY)}", FILE, force=force)
                return
            except fetch.OfflineError:
                raise
            except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
                print(f"      {endpoint} failed ({exc})")
                last = exc
        raise RuntimeError(f"no Overpass server answered the river query: {last}")

    def process(self):
        doc = json.loads((self.raw_dir / FILE).read_text(encoding="utf-8"))
        ways = [e for e in doc.get("elements", []) if e.get("type") == "way"]
        if not ways:
            raise ValueError(f"Overpass answer holds no ways (remark: {doc.get('remark')!r})")
        rivers = rivers_from_ways(ways)
        longest = ", ".join(f"{r['name']} {r['length_km']:.0f} km" for r in rivers[:5])
        print(f"    {len(ways)} named ways → {len(rivers)} rivers of {MIN_RIVER_KM:g} km or more; longest: {longest}")
        return {
            "vintage": f"OpenStreetMap, data of {(doc.get('osm3s') or {}).get('timestamp_osm_base', 'unknown date')}",
            "_files": [FILE],
            "rivers": rivers,
        }
