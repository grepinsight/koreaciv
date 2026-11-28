"""transit.json: subway lines as paths over the hexes, stations as points, and how many people ride.

Lines come from OpenStreetMap route relations grouped by the osm_subway source; `transit_lines.LINES` names
them. A line is drawn once: of the tracks its relations list (two per double track, more where express
and local trains have their own), one per corridor is kept, chained into polylines and simplified.

A stretch of a line on national main-line track (railway=rail that infrastructure.json already draws as a
Railway or High-speed rail link) is a path with `shared: 1`. `rail_links_covered` lists the
infrastructure.json rail links that carry nothing but such track, so the railway layer can leave them out
while the subway layer is on and a reader never sees a grey railway under a coloured line of the same track.

Stations are the stop positions of the relations: one per name within a line, then merged across lines by
name and distance. Ridership joins by name to the KRIC station list (which names lines the way the
ridership files do), then by coordinate to the merged stations.

Also writes the `_transit` interim: the distance from every hex to its nearest station and the per-시군구
station counts and boardings, which lenses.py and counties.py turn into a lens and two columns.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from ..core.geo import haversine_km, km, units
from ..core.hexgrid import HexGrid
from ..core.romanize import name_en as romanized_name
from ..core.store import load_interim, load_interim_payload, save_interim, write_web
from ..core.text import Bi, bi, is_bi
from . import transit_lines as table
from .infrastructure import RAIL_CLASSES, build_links, chain
from .sites import SiteLocator

REQUIRES = ["_world", "kr_boundaries", "osm_subway", "osm_rail", "kric_stations", "seoul_subway_card", "korail_metro",
            "metro_operators", "kosis_rail_lines", "wikidata_subway"]
PRODUCES = ["transit.json", "_transit"]

SOURCES = ["osm_subway", "osm_rail", "kric_stations", "seoul_subway_card", "korail_metro", "metro_operators",
           "kosis_rail_lines", "wikidata_subway"]
EAGER_BUDGET_BYTES = 300_000
TOLERANCE_M = 30          # a path vertex is dropped when it lies within this of the line through its neighbours
COORD_STEP_M = 12         # path coordinates are rounded to 0.1 map unit
CORRIDOR_M = 60           # tracks of one line closer than about this are one corridor (the two directions)
COVERED_SHARE = 0.8       # a track with this share of its length inside a corridor already drawn is not drawn again
STOP_SPLIT_KM = 0.4       # stop positions of one name on one line further apart than this are two stations
MISNAMED_KM = 0.1         # ... unless the stray one sits on another stop of the line (a mistagged platform)
MERGE_KM = 0.55           # same name on two lines: one station when the stops are this close
JOIN_KM = 0.5             # a KRIC row finds the station of its name within this distance of its coordinate
SAME_SPOT_KM = 0.25       # a ridership row finds a stop the map spells differently this close to the KRIC coordinate
TOP_N = 5
THOUSAND = 1000
CSS_COLOURS = {"yellow": "#ffff00"}
_HEX = re.compile(r"^#[0-9a-f]{6}$")
STATION_ID = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)+$")  # always holds a hyphen, so it never reads as the index form s247
_PAREN = re.compile(r"[(（]([^)）]*)[)）]")
_NOT_NAME = re.compile(r"[^0-9A-Za-z가-힣]")

KINDS = [
    {"id": "subway", "name": bi("Subway", "지하철")},
    {"id": "light_rail", "name": bi("Light rail", "경전철")},
    {"id": "monorail", "name": bi("Monorail", "모노레일")},
    {"id": "train", "name": bi("Commuter rail", "광역전철")},
]
RULES = {
    "lines": bi(
        "A line is what a rider calls one: every direction, express pattern and branch that OpenStreetMap maps as "
        "its own route relation is grouped under the line's name, per system. The colour is the relation's own "
        f"`colour` tag. Of the tracks a line runs on, one per corridor is drawn (tracks within about {CORRIDOR_M} m "
        f"of each other are one corridor) and simplified to within {TOLERANCE_M} m. A line's length is the length of "
        "that drawing, branches included.",
        "노선은 승객이 부르는 이름 하나로 묶습니다. OpenStreetMap이 방향, 급행 계통, 지선마다 따로 그린 노선 관계를 권역별로 "
        "노선 이름 아래 koreaciv가 합쳤습니다. 색은 노선 관계의 `colour` 태그입니다. 노선이 달리는 선로 가운데 통로 하나에 "
        f"선로 하나만 그리고(서로 약 {CORRIDOR_M} m 안에 있는 선로는 한 통로로 봅니다) {TOLERANCE_M} m 오차 안에서 단순화했습니다. "
        "노선 길이는 이렇게 그린 선의 길이이며 지선을 포함합니다."),
    "shared_track": bi(
        "Commuter lines run on national main-line track that the railway layer also draws. A path with `shared` 1 "
        "is such track. A railway link is listed as covered when every main-line track on it belongs to a subway "
        "line and to no long-distance train route in OpenStreetMap: with the subway layer on, the railway layer "
        "leaves those links out. Where long-distance trains share the corridor (경부선 beside 1호선) the railway "
        "link stays.",
        "광역전철은 철도 레이어에도 그려지는 간선 철도 선로 위를 달립니다. `shared`가 1인 경로가 그런 선로입니다. 철도 "
        "링크 위의 모든 간선 선로가 지하철 노선에 속하고 OpenStreetMap의 장거리 열차 노선에는 속하지 않으면 그 링크를 "
        "지하철이 덮는 링크로 적었습니다. 지하철 레이어를 켜면 철도 레이어는 그 링크를 그리지 않습니다. 장거리 열차가 "
        "함께 다니는 통로(1호선 옆 경부선)의 철도 링크는 그대로 둡니다."),
    "stations": bi(
        "One point per physical station. Stops of one name on one line are one station; stations of the same "
        f"name on different lines are merged when they are within {round(MERGE_KM * 1000)} m of each other (서울역 is one "
        "station with five lines; 시청 in 서울 and 시청 in 대전 stay two; 신촌 on 2호선 and 신촌 on 경의중앙선, 680 m apart "
        "and not a transfer, stay two). A station's 시군구, city and hex are where its point falls.",
        f"역은 실제 역 하나에 점 하나입니다. 한 노선에서 이름이 같은 정차 위치는 한 역이고, 서로 다른 노선의 같은 이름 역은 "
        f"{round(MERGE_KM * 1000)} m 안에 있으면 한 역으로 합쳤습니다(서울역은 다섯 노선이 서는 한 역이고, 서울 시청과 대전 "
        "시청은 다른 역이며, 680 m 떨어져 환승이 안 되는 2호선 신촌과 경의중앙선 신촌도 다른 역입니다). 역의 시군구, 도시, "
        "육각형은 점이 놓인 곳을 따릅니다."),
    "inferred": bi(
        "Two repairs are made where the sources disagree with the official station list, and the build prints each. "
        "Stop positions that OpenStreetMap maps far enough apart to read as two stations are one station when the "
        f"list names it once on that line and both lie within {round(JOIN_KM * 1000)} m of its row (서해선 원종). The list has no "
        "rows for GTX-A, so a stop its OpenStreetMap relations leave out is taken from the list's transfer mark: a "
        "station the list calls a transfer station, where the map has one line and the list names no other, gains "
        f"the unlisted line whose track passes within {round(JOIN_KM * 1000)} m (성남 on GTX-A). That stop is inferred by koreaciv; "
        "neither source states it.",
        "자료가 공식 역 목록과 어긋나는 곳 두 가지를 바로잡았고, 빌드할 때마다 그 내용을 출력합니다. OpenStreetMap의 정차 "
        f"위치가 서로 멀어 두 역으로 읽히더라도, 목록이 그 노선에 역을 한 번만 싣고 둘 다 그 행에서 {round(JOIN_KM * 1000)} m 안에 "
        "있으면 한 역으로 합쳤습니다(서해선 원종). 목록에는 GTX-A 행이 없어서 OpenStreetMap 노선 관계에 빠진 정차역은 "
        "목록의 환승역 표시로 채웠습니다. 목록이 환승역이라고 적었는데 지도에는 노선이 하나뿐이고 목록에도 다른 노선이 "
        f"없으면, 선로가 {round(JOIN_KM * 1000)} m 안을 지나는 목록 밖 노선이 그 역에 서는 것으로 보았습니다(GTX-A 성남). 이 정차역은 "
        "koreaciv가 추정한 것이며 두 자료 어디에도 적혀 있지 않습니다."),
    "ridership": bi(
        "Riders are boardings plus alightings at the station's gates per day, averaged over every day of the "
        "period. A transfer inside the gates is not counted, so a transfer station reads lower than its "
        "platforms feel. A station on several lines adds up the lines that have a figure; `uncounted` names the "
        "lines there that no file covers. The files name lines by track, so at a station where services share "
        "gates the split between lines follows the operator's bookkeeping, not the train a rider took.",
        "승객 수는 역 개찰구의 하루 승차와 하차를 더한 값이며 기간의 모든 날로 나눈 평균입니다. 개찰구 안에서 갈아타는 "
        "승객은 세지 않으므로 환승역은 승강장의 체감보다 낮게 나옵니다. 여러 노선이 서는 역은 수치가 있는 노선을 모두 "
        "더했고, 파일이 없는 노선은 `uncounted`에 적었습니다. 파일이 노선을 선로 이름으로 적기 때문에 개찰구를 함께 쓰는 "
        "역에서 노선별 몫은 승객이 탄 열차가 아니라 운영기관의 집계 구분을 따릅니다."),
    "period": bi(
        "Each system has one period, written on it: calendar 2025 where its files hold all of 2025 (수도권, 부산), "
        "otherwise the latest whole months its operator's file holds (인천, 대구, 광주, 대전). A Korail line inside "
        "a system (동해선, 대경선) is added up over that system's months. One exception: the eleven 7호선 stations "
        "that 인천교통공사 runs are counted over the 인천 period, and each count row names its period.",
        "권역마다 기간은 하나이며 권역에 적혀 있습니다. 파일에 2025년 전체가 있으면 2025년(수도권, 부산), 없으면 운영기관 "
        "파일의 최근 온전한 달들(인천, 대구, 광주, 대전)입니다. 권역 안의 한국철도공사 노선(동해선, 대경선)은 그 권역의 "
        "달에 맞춰 더했습니다. 예외가 하나 있습니다. 인천교통공사가 운영하는 7호선 역 열한 곳은 인천 기간으로 셌으며, "
        "수치 행마다 기간이 적혀 있습니다."),
    "yearly": bi(
        "Passengers per line and year are boardings from 한국철도통계 on KOSIS, the rows named in `yearly_rows` added "
        "up by koreaciv. A boarding belongs to the line whose gate the rider entered, and Korail books by track: "
        "the 용산 to 회기 stations that 경의중앙선 serves are booked under 경원선 and so under 1호선 here, and the 안산선 "
        "stations that 수인분당선 shares under 4호선. Official length is given only where the KOSIS rows cover the "
        "whole line.",
        "노선별 연간 승객은 KOSIS 한국철도통계의 승차인원이며 `yearly_rows`에 적힌 행을 koreaciv가 더한 값입니다. "
        "승차는 승객이 통과한 개찰구의 노선에 집계되고 한국철도공사는 선로별로 집계합니다. 그래서 경의중앙선이 서는 "
        "용산~회기 구간 역은 경원선, 곧 여기서는 1호선에 들어가고, 수인분당선이 함께 쓰는 안산선 역은 4호선에 들어갑니다. "
        "공식 길이는 KOSIS 행이 노선 전체를 덮을 때만 적었습니다."),
    "opened": bi(
        "Opening year is the earliest official opening date of the Wikidata item that the line's OpenStreetMap "
        "relations link to. For a commuter service on an old railway the item can be the railway itself.",
        "개통 연도는 노선의 OpenStreetMap 관계가 가리키는 Wikidata 항목의 가장 이른 공식 개통일입니다. 오래된 철도 위를 "
        "달리는 광역전철은 그 항목이 철도 자체일 수 있습니다."),
}
NOTES = [
    bi("No station figures for 신분당선, 김포골드라인, 의정부경전철, GTX-A, 부산김해경전철 and 인천공항 자기부상철도: no "
       "key-free file was found. Their stations are on the map without a figure, and at a transfer station their "
       "riders are missing from the total. All but the maglev have a yearly line total from KOSIS.",
       "신분당선, 김포골드라인, 의정부경전철, GTX-A, 부산김해경전철, 인천공항 자기부상철도는 역별 수치가 없습니다. 인증키 없이 "
       "받을 수 있는 파일을 찾지 못했습니다. 이 노선의 역은 수치 없이 지도에 표시되고, 환승역 합계에는 이 노선 승객이 빠져 "
       "있습니다. 자기부상철도를 뺀 노선에는 KOSIS의 연간 노선 합계가 있습니다."),
    bi("No station figures for the 구리 and 남양주 stations of 8호선 (별내선) and for 진접선 on 4호선: their operators "
       "are outside the Seoul card files.",
       "8호선 구리, 남양주 구간(별내선) 역과 4호선 진접선 역은 수치가 없습니다. 운영기관이 서울 교통카드 파일에 들어 있지 "
       "않습니다."),
    bi("Station figures of different systems cover different periods, so compare stations across systems with "
       "that in mind.",
       "권역마다 역별 수치의 기간이 다르므로 권역 사이의 역을 견줄 때는 이를 감안해야 합니다."),
]


# ------------------------------------------------------------------ names


def station_key(name: str) -> str:
    """A station name as it is compared: no bracketed sub-name, no punctuation or spaces, no trailing 역."""
    key = _NOT_NAME.sub("", _PAREN.sub("", name or ""))
    return key[:-1] if key.endswith("역") and len(key) > 2 else key


def sub_keys(name: str) -> set[str]:
    """Keys of the bracketed sub-names: 총신대입구(이수) is also 이수."""
    return {k for k in (station_key(part) for part in _PAREN.findall(name or "")) if k}


def display_name(names) -> str:
    """The most common spelling without its bracketed sub-name."""
    counts = Counter(" ".join(_PAREN.sub("", n).split()) for n in names if n)
    return min(counts, key=lambda n: (-counts[n], len(n), n))


def line_colour(osm_colour: str | None) -> str | None:
    colour = (osm_colour or "").strip().lower()
    colour = CSS_COLOURS.get(colour, colour)
    return colour if _HEX.match(colour) else None


# Operators in English, as each writes its own name (an operator missing here is a build error, not a Hangul name).
OPERATOR_EN = {
    "공항철도주식회사": "AREX", "광주교통공사": "Gwangju Transportation Corporation", "구리도시공사": "Guri Urban Corporation",
    "김포골드라인에스알에스㈜": "Gimpo Goldline SRS", "남서울경전철 주식회사": "Nam Seoul LRT", "남양주도시공사": "Namyangju Urban Corporation",
    "대구교통공사": "Daegu Transportation Corporation", "대전교통공사": "Daejeon Transportation Corporation",
    "부산-김해경전철㈜": "Busan-Gimhae Light Rail", "부산교통공사": "Busan Transportation Corporation",
    "서울교통공사": "Seoul Metro", "서울시메트로9호선㈜": "Seoul Line9 Operation", "신분당선": "Shinbundang Line",
    "용인경전철": "Yongin EverLine", "우이신설경전철운영㈜": "Ui LRT", "의정부경량전철㈜": "Uijeongbu LRT",
    "인천교통공사": "Incheon Transit Corporation", "인천국제공항공사": "Incheon International Airport Corporation",
    "지티엑스에이운영주식회사": "GTX-A Operation", "한국철도공사": "Korail",
}


def operators_en(operators: str) -> str:
    """The English for a comma-joined operator list."""
    names = [o.strip() for o in operators.split(",") if o.strip()]
    missing = [o for o in names if o not in OPERATOR_EN]
    if missing:
        raise ValueError(f"transit: no English name for operator(s) {missing}: add them to OPERATOR_EN")
    return ", ".join(OPERATOR_EN[o] for o in names)


def operator_name(kric_operator: str) -> str:
    """An operator as the KRIC list writes it, without the 시도 some rows put in front (부산광역시 부산교통공사)."""
    first, _, rest = kric_operator.partition(" ")
    return rest if rest and first.endswith(("특별시", "광역시", "도")) else kric_operator


# ------------------------------------------------------------------ stations


def _centre(points: list[dict]) -> tuple[float, float]:
    return sum(p["lon"] for p in points) / len(points), sum(p["lat"] for p in points) / len(points)


def line_stops(stops: list[dict]) -> list[dict]:
    """A line's stop nodes → its stations: [{key, names, subs, name_en, lon, lat}].

    Nodes of one name are one station (a node per platform). Nodes of one name more than STOP_SPLIT_KM apart
    are two stations, unless the stray group sits on a differently named stop of the line: then it is that
    stop's platform under the wrong name and joins it.
    """
    groups: dict[str, list[list[dict]]] = defaultdict(list)
    for s in stops:
        key = station_key(s["name"])
        home = next((g for g in groups[key] if haversine_km(_centre(g), (s["lon"], s["lat"])) <= STOP_SPLIT_KM), None)
        if home is None:
            groups[key].append([s])
        else:
            home.append(s)
    out, strays = [], []
    for key, clusters in groups.items():
        clusters.sort(key=len, reverse=True)
        out.append((key, clusters[0]))
        strays += [(key, c) for c in clusters[1:]]
    for key, cluster in strays:
        near = next((g for k, g in out if k != key and haversine_km(_centre(g), _centre(cluster)) <= MISNAMED_KM), None)
        if near is None:
            out.append((key, cluster))
    stations = []
    for key, cluster in out:
        lon, lat = _centre(cluster)
        stations.append({"key": key, "names": [s["name"] for s in cluster], "subs": set().union(*(sub_keys(s["name"]) for s in cluster)),
                         "name_en": next((s["name_en"] for s in cluster if s.get("name_en")), None), "lon": lon, "lat": lat})
    return stations


def merge_stations(per_line: dict[str, list[dict]], merge_km: float = MERGE_KM) -> list[dict]:
    """Stations of every line → physical stations: [{name, key, name_en, lon, lat, lines: [line id]}].

    Two line stations are one station when they are within `merge_km` and carry the same name, or one
    carries the other's name as its bracketed sub-name. Names alone never merge (시청 repeats across cities).
    """
    flat = [(line, s) for line, stops in per_line.items() for s in stops]
    parent = list(range(len(flat)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    by_key: dict[str, list[int]] = defaultdict(list)
    for i, (_, s) in enumerate(flat):
        for k in {s["key"], *s["subs"]}:
            by_key[k].append(i)
    for members in by_key.values():
        for n, i in enumerate(members):
            for j in members[n + 1:]:
                a, b = flat[i][1], flat[j][1]
                if flat[i][0] != flat[j][0] and haversine_km((a["lon"], a["lat"]), (b["lon"], b["lat"])) <= merge_km:
                    parent[find(i)] = find(j)
    groups: dict[int, list[int]] = defaultdict(list)
    for i in range(len(flat)):
        groups[find(i)].append(i)
    out = []
    for members in groups.values():
        parts = [flat[i][1] for i in members]
        lon, lat = _centre(parts)
        keys = Counter(p["key"] for p in parts)
        out.append({
            "name": display_name(n for p in parts for n in p["names"]),
            "key": min(keys, key=lambda k: (-keys[k], k)), "keys": set(keys) | set().union(*(p["subs"] for p in parts)),
            "name_en": next((p["name_en"] for p in parts if p["name_en"]), None), "lon": lon, "lat": lat,
            "lines": sorted({flat[i][0] for i in members}),
        })
    return sorted(out, key=lambda s: (s["lines"][0], s["name"], s["lon"]))


def complete_from_list(stations: list[dict], kric: list[dict], kric_lines: dict[str, str]) -> tuple[list[str], list[str]]:
    """Fill what the OpenStreetMap relations leave out, from the official station list; returns
    (corrections, stations added) as text for the build log.

    A relation's stop list can miss a station (공항철도 has no stop at 디지털미디어시티) or carry an old or
    misspelt name. For a list row whose line name means one service and whose station that service has no
    stop for: a stop of the service within SAME_SPOT_KM is that station under another spelling (it takes the
    official name when the list has its spelling nowhere); else the station of that name within JOIN_KM of
    the row's coordinate gets the line; else the row becomes a station. A service that already has a stop of
    that name is left alone, whatever the list's coordinate says.
    """
    has = {(line, key) for s in stations for line in s["lines"] for key in s["keys"]}
    listed = {station_key(row["name"]) for row in kric}
    gained, added = [], []
    for row in kric:
        line, key = kric_lines.get(row["line"]), station_key(row["name"])
        if line is None or (line, key) in has:
            continue
        at = (row["lon"], row["lat"])
        official = display_name([row["name"][:-1] if row["name"].endswith("역") and len(row["name"]) > 2 else row["name"]])

        def nearest(indices, limit):
            near = [(haversine_km(at, (stations[i]["lon"], stations[i]["lat"])), i) for i in indices]
            return min((d for d in near if d[0] <= limit), default=(None, None))[1]

        same_spot = nearest([i for i, s in enumerate(stations) if line in s["lines"]], SAME_SPOT_KM)
        hit = nearest([i for i, s in enumerate(stations) if key in s["keys"]], JOIN_KM)
        if same_spot is not None:
            # The service stops here under another spelling. A spelling the list has nowhere is out of date.
            station = stations[same_spot]
            station["keys"] = station["keys"] | {key}
            if station["key"] not in listed:
                gained.append(f"{station['name']} renamed {official}")
                station["name"], station["key"], station["name_en"] = official, key, row.get("name_en") or station["name_en"]
        elif hit is not None:
            stations[hit]["lines"] = sorted({*stations[hit]["lines"], line})
            gained.append(f"{row['line']} stops at {stations[hit]['name']}")
        else:
            stations.append({"name": official, "key": key, "keys": {key} | sub_keys(row["name"]), "name_en": row.get("name_en") or None,
                             "lon": row["lon"], "lat": row["lat"], "lines": [line]})
            added.append(f"{row['line']} {official}")
        has.add((line, key))
    return gained, added


def merge_listed_once(stations: list[dict], kric: list[dict], kric_lines: dict[str, str]) -> list[str]:
    """Stations of one name on one line that the official list names once on that line become one station;
    returns what was merged, for the build log.

    OpenStreetMap maps one stop position per direction, and where the two lie further apart than STOP_SPLIT_KM
    (서해선 원종: 412 m) line_stops() takes them for two stations. The list is the arbiter: one row for that
    line and name, and every such station within JOIN_KM of the row, means one station. Its point is the mean
    of the parts."""
    listed: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for row in kric:
        line = kric_lines.get(row["line"])
        if line is not None:
            listed[(line, station_key(row["name"]))].append(row)
    gone: set[int] = set()
    merged = []
    for (line, key), rows in sorted(listed.items()):
        if len(rows) != 1:
            continue
        at = (rows[0]["lon"], rows[0]["lat"])
        same = [i for i, s in enumerate(stations) if i not in gone and line in s["lines"] and key in s["keys"]
                and haversine_km(at, (s["lon"], s["lat"])) <= JOIN_KM]
        if len(same) < 2:
            continue
        parts = [stations[i] for i in same]
        lon, lat = _centre(parts)
        stations[same[0]] = {**parts[0], "keys": set().union(*(p["keys"] for p in parts)), "lon": lon, "lat": lat,
                             "name_en": next((p["name_en"] for p in parts if p["name_en"]), None),
                             "lines": sorted(set().union(*(p["lines"] for p in parts)))}
        gone.update(same[1:])
        merged.append(f"{rows[0]['line']} {parts[0]['name']} ({len(parts)} stop groups up to "
                      f"{max(haversine_km((a['lon'], a['lat']), (b['lon'], b['lat'])) for a in parts for b in parts) * 1000:.0f} m apart)")
    stations[:] = [s for i, s in enumerate(stations) if i not in gone]
    return merged


def km_to_track(at: tuple[float, float], ways: list[dict]) -> float:
    """Distance in km from a lon/lat point to the nearest of a line's track ways ({line: [(lon, lat)]})."""
    lon0, lat0 = at
    kx, ky = 111.32 * math.cos(math.radians(lat0)), 110.57
    best = math.inf
    for way in ways:
        pts = [((lon - lon0) * kx, (lat - lat0) * ky) for lon, lat in way["line"]]
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            dx, dy = bx - ax, by - ay
            t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / (dx * dx + dy * dy)))
            best = min(best, math.hypot(ax + t * dx, ay + t * dy))
    return best


def is_transfer(row: dict) -> bool:
    return "환승" in (row.get("transfer") or "")


def complete_transfers(stations: list[dict], kric: list[dict], kric_lines: dict[str, str],
                       unlisted: dict[str, list[dict]]) -> list[str]:
    """A stop that neither source states, inferred from two facts they do state; returns what was added.

    The official list has no rows for some lines (GTX-A), so complete_from_list() cannot fill a stop their
    OpenStreetMap relations leave out. But the list marks a station as a transfer station (환승역). Where it
    does, the map has one line there, and every row of the list at that station is for that line, the other
    line must be one the list does not cover: the station gains the line of `unlisted` ({line id: its track
    ways}) whose track passes nearest, within JOIN_KM. Today: 성남 on 경강선 gains GTX-A."""
    by_key: dict[str, list[dict]] = defaultdict(list)
    for row in kric:
        by_key[station_key(row["name"])].append(row)
    added = []
    for s in stations:
        if len(s["lines"]) != 1:
            continue
        at = (s["lon"], s["lat"])
        rows = [r for key in s["keys"] for r in by_key.get(key, []) if haversine_km((r["lon"], r["lat"]), at) <= JOIN_KM]
        if not any(is_transfer(r) for r in rows) or {kric_lines.get(r["line"]) for r in rows} != set(s["lines"]):
            continue
        near = sorted((km_to_track(at, ways), line) for line, ways in unlisted.items() if line not in s["lines"])
        if near and near[0][0] <= JOIN_KM:
            s["lines"] = sorted({*s["lines"], near[0][1]})
            added.append(f"{s['name']} gains {near[0][1]} (a transfer station in the list, {near[0][0] * 1000:.0f} m from its track)")
    return added


_NOT_SLUG = re.compile(r"[^0-9a-z]+")


def station_ids(stations: list[dict], kric: list[dict], system_of: list[str]) -> list[str]:
    """An id per station that a rebuild keeps: it is derived from the station's own facts, never from its
    place in the list.

    1. The official list's line number and station number, `<노선번호>-<역번호>` in lower case (`i41ws-1981`),
       of the smallest such pair among the list rows of the station's name within JOIN_KM. A row belongs to
       the nearest station of its name only, so two stations never read one row.
    2. A station the list does not have (GTX-A's own stations): `<system id>-<romanised name>`
       (`capital-kintex`), the system being that of `system_of[i]`.
    3. Two stations left with one id (the same name twice in one system without list rows, or two stations
       claiming rows with one number) each take their 시군구 code as a suffix (`-41190`); two in one 시군구 are
       then numbered from the south (`-1`, `-2`).

    Same-named stations in different cities differ by rule 1 (their line numbers) or rule 2 (their system)."""
    by_key: dict[str, list[dict]] = defaultdict(list)
    for row in kric:
        if row.get("line_code") and row.get("code"):
            by_key[station_key(row["name"])].append(row)
    owner_of: dict[int, tuple[float, float, float, int]] = {}  # row id → (km, lat, lon, station) of its nearest station
    for i, s in enumerate(stations):
        for key in s["keys"]:
            for row in by_key.get(key, []):
                d = haversine_km((row["lon"], row["lat"]), (s["lon"], s["lat"]))
                if d <= JOIN_KM:
                    owner_of[id(row)] = min(owner_of.get(id(row), (math.inf, 0, 0, -1)), (d, s["lat"], s["lon"], i))
    pairs: dict[int, list[tuple[str, str]]] = defaultdict(list)
    for rows in by_key.values():
        for row in rows:
            if id(row) in owner_of:
                pairs[owner_of[id(row)][3]].append((row["line_code"], row["code"]))
    ids = []
    for i, s in enumerate(stations):
        if pairs.get(i):
            ids.append("-".join(min(pairs[i])).lower())
        else:
            ids.append(f"{system_of[i]}-{_NOT_SLUG.sub('-', romanized_name(s['name']).lower()).strip('-')}")
    for suffix in ("county", "south"):
        shared = defaultdict(list)
        for i, sid in enumerate(ids):
            shared[sid].append(i)
        for sid, members in shared.items():
            if len(members) < 2:
                continue
            members.sort(key=lambda i: (stations[i]["lat"], stations[i]["lon"]))
            for n, i in enumerate(members):
                ids[i] = f"{sid}-{stations[i]['county']}" if suffix == "county" else f"{sid}-{n + 1}"
    if len(set(ids)) != len(ids):
        raise ValueError("station ids are not unique: " + ", ".join(k for k, n in Counter(ids).items() if n > 1))
    return ids


def english_names(stations: list[dict], kric: list[dict]) -> tuple[list[str], Counter]:
    """(English name per station, how many came from where). The official station list's English name of the
    rows of that name within JOIN_KM comes first (the most common, the longer of two equally common: Seoul
    Station over Seoul), then the OpenStreetMap `name:en` of its stops, then the romanised Korean name."""
    by_key: dict[str, list[dict]] = defaultdict(list)
    for row in kric:
        if row.get("name_en"):
            by_key[station_key(row["name"])].append(row)
    names, origin = [], Counter()
    for s in stations:
        listed = Counter(r["name_en"].strip() for key in s["keys"] for r in by_key.get(key, [])
                         if haversine_km((r["lon"], r["lat"]), (s["lon"], s["lat"])) <= JOIN_KM)
        if listed:
            official = min(listed, key=lambda n: (-listed[n], -len(n), n))
            names.append(official[:1].upper() + official[1:])  # the list writes three names without a capital
            origin["kric"] += 1
        elif s["name_en"]:
            names.append(s["name_en"])
            origin["osm"] += 1
        else:
            names.append(romanized_name(s["name"]))
            origin["romanized"] += 1
    return names, origin


# ------------------------------------------------------------------ the order of stations along a line


def stop_station(line: str, stop: dict, stations: list[dict]) -> int | None:
    """The station a line's stop node belongs to: the line's station of that name nearest to the node, or, for a
    platform under another name, the line's station within MISNAMED_KM."""
    at, key = (stop["lon"], stop["lat"]), station_key(stop["name"])
    own = [i for i, s in enumerate(stations) if line in s["lines"]]
    near = sorted((haversine_km(at, (stations[i]["lon"], stations[i]["lat"])), i) for i in own)
    named = [(d, i) for d, i in near if key in stations[i]["keys"]]
    if named:
        return named[0][1]
    return near[0][1] if near and near[0][0] <= MISNAMED_KM else None


def is_subsequence(short: list, long: list) -> bool:
    """True when `long` holds every entry of `short` in the same order (not necessarily side by side)."""
    rest = iter(long)
    return all(x in rest for x in short)


ONE_WAY = 1.25  # two stretches are one way when a path through the stations of both is at most this much longer


def woven(own: list[int], other: list[int], before: int, after: int, dist) -> list[int] | None:
    """The stations of two stretches between the same two stations as one stretch, each station of the shorter
    put where it lengthens the longer least; None when that path is more than ONE_WAY times the longer stretch
    (they are two ways)."""
    def length(path: list[int]) -> float:
        return sum(dist(x, y) for x, y in zip(path, path[1:]))

    base, extra = (own, other) if len(own) >= len(other) else (other, own)
    path = [before, *base, after]
    longest = max(length(path), length([before, *extra, after]))
    for x in extra:
        path.insert(min((dist(p, x) + dist(x, q) - dist(p, q), k + 1) for k, (p, q) in enumerate(zip(path, path[1:])))[1], x)
    return path[1:-1] if length(path) <= ONE_WAY * longest else None


def merged_pattern(a: list[int], b: list[int], dist=None) -> list[int] | None:
    """One pattern calling at every station of `a` and `b`, when they are one route: they share a station, agree
    on the order of the stations they share, and never part ways: before the first shared station and after the
    last only one of them has stations of its own, and between two shared stations either only one has, or (with
    `dist(i, j)` in km) the stations of both lie along one way (woven). So a stop one direction's relation misses
    is filled in and a shuttle beyond a terminal is added on, while a fork stays two patterns. None otherwise."""
    if len(set(a)) != len(a) or len(set(b)) != len(b):
        return None
    at = {x: k for k, x in enumerate(b)}
    shared = [x for x in a if x in at]
    if not shared or any(at[x] >= at[y] for x, y in zip(shared, shared[1:])):
        return None

    def gaps(seq: list[int]) -> list[list[int]]:
        cuts = [-1, *(seq.index(x) for x in shared), len(seq)]
        return [seq[i + 1:j] for i, j in zip(cuts, cuts[1:])]

    out: list[int] = []
    for k, (own, other) in enumerate(zip(gaps(a), gaps(b))):
        if own and other:
            if not dist or k == 0 or k == len(shared):  # past the shared stations two ways mean two terminals
                return None
            both = woven(own, other, shared[k - 1], shared[k], dist)
            if not both:
                return None
            out += both
        else:
            out += own or other
        if k < len(shared):
            out.append(shared[k])
    return out


def straightened(seq: list[int], stations: list[dict]) -> tuple[list[int], list[int]]:
    """(`seq` with each misplaced stop moved, the stops moved). A relation can list a newly opened stop last
    instead of where trains call: a stop that makes the way more than 2 km and three times longer where it is
    listed than where it lies between two neighbours is moved there."""
    def d(a: int, b: int) -> float:
        return haversine_km((stations[a]["lon"], stations[a]["lat"]), (stations[b]["lon"], stations[b]["lat"]))

    def added(run: list[int], k: int, x: int) -> float:
        """What calling at x before run[k] adds to the way."""
        if k == 0:
            return d(x, run[0])
        return d(run[-1], x) if k == len(run) else d(run[k - 1], x) + d(x, run[k]) - d(run[k - 1], run[k])

    moved = []
    if len(set(seq)) != len(seq) or len(seq) < 4:
        return seq, moved
    for x in list(seq):
        k = seq.index(x)
        rest = seq[:k] + seq[k + 1:]
        here = added(rest, k, x)
        best = min(range(1, len(rest)), key=lambda j: added(rest, j, x))
        if best != k and here > 2 + 3 * added(rest, best, x):
            seq = rest[:best] + [x] + rest[best:]
            moved.append(x)
    return seq, moved


def line_runs(calls: list[list[int]], dist=None) -> list[list[int]]:
    """Calling patterns of one line (station indices in the order trains call) → its runs, longest first.

    A pattern that is another one reversed, or that calls at a subset of another's stations in the same or the
    opposite order (the other direction, an express, a short working), says nothing new and is left out. Two
    patterns that are one route (merged_pattern; `dist(i, j)` gives the km between two stations) become one run.
    What stays is one run per route: the main line and one run per branch, each from terminal to terminal, so a
    forked line has runs that share their trunk and a loop is one run that ends where it starts. A pattern of
    two stations is no run beside longer ones (place_unlisted puts its stations where they lie).
    """
    seen, patterns = set(), []
    for seq in calls:
        seq = [x for k, x in enumerate(seq) if k == 0 or x != seq[k - 1]]
        if len(seq) >= 2 and tuple(seq) not in seen:
            seen.add(tuple(seq))
            patterns.append(seq)

    def within(seq: list[int], run: list[int]) -> bool:
        return is_subsequence(seq, run) or is_subsequence(seq[::-1], run)

    runs: list[list[int]] = []
    for seq in sorted(patterns, key=len, reverse=True):  # stable: of two equal ones the first listed stays
        if any(within(seq, run) for run in runs):
            continue
        for k, run in enumerate(runs):
            both = merged_pattern(run, seq, dist) or merged_pattern(run, seq[::-1], dist)
            if both:
                runs[k] = both
                break
        else:
            runs.append(seq)
    for k in range(len(runs) - 1, 0, -1):  # a run that grew may now continue an earlier one
        for j in range(k):
            both = merged_pattern(runs[j], runs[k], dist) or merged_pattern(runs[j], runs[k][::-1], dist)
            if both:
                runs[j] = both
                del runs[k]
                break
    runs = [run for k, run in enumerate(runs) if not any(within(run, other) for other in runs[:k] + runs[k + 1:] if len(other) > len(run))]
    long = [run for run in runs if len(run) > 2]
    return sorted(long or runs, key=len, reverse=True)


def station_codes(stations: list[dict], kric: list[dict]) -> list[dict[str, str]]:
    """Per station {KRIC line code: station number} from the list rows of its name within JOIN_KM."""
    by_key: dict[str, list[dict]] = defaultdict(list)
    for row in kric:
        by_key[station_key(row["name"])].append(row)
    out = []
    for s in stations:
        rows = [r for key in s["keys"] for r in by_key.get(key, [])
                if haversine_km((r["lon"], r["lat"]), (s["lon"], s["lat"])) <= JOIN_KM]
        out.append({r["line_code"]: r["code"] for r in rows if r.get("line_code") and r.get("code")})
    return out


def numbered_forward(run: list[int], codes: list[dict[str, str]]) -> list[int]:
    """`run` in the direction its station numbers rise, by the numbering most of its stations carry (a loop:
    the direction in which the numbers after the starting station rise). A run with fewer than two numbered
    stations stays as its relation lists it."""
    spaces = Counter(space for i in dict.fromkeys(run) for space in codes[i])
    if not spaces:
        return run
    space = min(spaces, key=lambda k: (-spaces[k], k))
    numbered = [codes[i][space] for i in run if space in codes[i]]
    if run[0] == run[-1] and len(numbered) > 2:
        numbered = numbered[1:-1]
    return run[::-1] if len(numbered) >= 2 and numbered[0] > numbered[-1] else run


def oriented(runs: list[list[int]], codes: list[dict[str, str]]) -> list[list[int]]:
    """Every run in one direction: the first by its station numbers, each later one so that the stations it
    shares with an earlier run come in the order they have there (a branch sharing one station or none: by its
    own numbers)."""
    out: list[list[int]] = []
    for run in runs:
        for earlier in out:
            at = [earlier.index(i) for i in run if i in earlier]
            if len(at) >= 2 and at[0] != at[-1]:
                out.append(run if at[0] < at[-1] else run[::-1])
                break
        else:
            out.append(numbered_forward(run, codes))
    return out


def place_unlisted(runs: list[list[int]], unlisted: list[int], stations: list[dict]) -> None:
    """A station of the line that no run calls at (it comes from the official list, or from a relation that
    lists two stops) goes into the run, and the place in it, where it lengthens the way least: between two
    neighbours, or past a terminal."""
    def d(a: int, b: int) -> float:
        return haversine_km((stations[a]["lon"], stations[a]["lat"]), (stations[b]["lon"], stations[b]["lat"]))

    for i in unlisted:
        spots = []
        for run in runs:
            spots += [(d(a, i) + d(i, b) - d(a, b), run, k + 1) for k, (a, b) in enumerate(zip(run, run[1:]))]
            if run[0] != run[-1]:
                spots += [(d(i, run[0]), run, 0), (d(run[-1], i), run, len(run))]
        _, run, at = min(spots, key=lambda spot: spot[0])
        run.insert(at, i)


# ------------------------------------------------------------------ paths


def _sample(pts: list[tuple[float, float]], step: float):
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        n = max(1, math.ceil(math.hypot(x1 - x0, y1 - y0) / step))
        for i in range(n):
            yield x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n
    yield pts[-1]


def one_track(ways: list[list[tuple[float, float]]], corridor: float, covered_share: float = COVERED_SHARE) -> list[int]:
    """Indices of the ways to draw so that each corridor is drawn once. `ways` are polylines in map units, in
    the order they should win; a way is skipped when `covered_share` of it runs within about `corridor` of
    ways already kept (the opposite direction's track, an express track beside the local one)."""
    marked: set[tuple[int, int]] = set()
    keep = []
    for k, pts in enumerate(ways):
        cells = [(int(x // corridor), int(y // corridor)) for x, y in _sample(pts, corridor / 2)]
        near = sum(1 for cx, cy in cells if any((cx + dx, cy + dy) in marked for dx in (-1, 0, 1) for dy in (-1, 0, 1)))
        if near < covered_share * len(cells):
            keep.append(k)
            marked.update(cells)
    return keep


def simplify(pts: list[tuple[float, float]], tolerance: float) -> list[tuple[float, float]]:
    """Douglas-Peucker: drop vertices closer than `tolerance` to the line through the ones kept."""
    if len(pts) < 3:
        return list(pts)
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        (ax, ay), (bx, by) = pts[a], pts[b]
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy)
        far, far_d = -1, tolerance
        for i in range(a + 1, b):
            px, py = pts[i]
            d = abs(dx * (ay - py) - (ax - px) * dy) / length if length else math.hypot(px - ax, py - ay)
            if d > far_d:
                far, far_d = i, d
        if far >= 0:
            keep[far] = True
            stack += [(a, far), (far, b)]
    return [p for p, k in zip(pts, keep) if k]


def line_paths(ways: list[dict], shared_ids: set[int], proj, corridor: float = units(CORRIDOR_M / 1000),
               tolerance: float = units(TOLERANCE_M / 1000)) -> tuple[list[dict], float, float]:
    """A line's ways ({id, line: lon/lat}) → ([{shared, pts}], km drawn, km of it on shared track).

    One track per corridor, chained end to end separately for shared and own track (a path has one flag),
    simplified, as flat [x, y, x, y, …] in map units like the rivers of world.json.
    """
    xy = [[proj(lon, lat) for lon, lat in w["line"]] for w in ways]
    kept = one_track(xy, corridor)
    paths, total, shared_len = [], 0.0, 0.0
    for flag in (0, 1):
        lines = [[tuple(p) for p in ways[k]["line"]] for k in kept if (ways[k]["id"] in shared_ids) == bool(flag)]
        for path in chain(lines):
            pts = [proj(lon, lat) for lon, lat in path]
            length = sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
            total += length
            shared_len += length * flag
            flat = [round(v, 1) for p in simplify(pts, tolerance) for v in p]
            if len(flat) >= 4:
                paths.append({"shared": flag, "pts": flat})
    return paths, km(total), km(shared_len)


def covered_rail_links(grid: HexGrid, proj, owner: list[int], rail: list[dict], subway_only: set[int]) -> list[list[int]]:
    """Rail links of infrastructure.json that exist only because of track in `subway_only`: [[a, b]], a < b.

    The links are rebuilt the way infrastructure.py builds them, once with every way and once without the
    subway-only ways; a link in the first set and not in the second carries nothing else.
    """
    classes = [c["id"] for c in RAIL_CLASSES]
    full = build_links(grid, proj, owner, rail, classes)
    rest = build_links(grid, proj, owner, [w for w in rail if w["id"] not in subway_only], classes)
    return sorted([a, b] for a, b in full if (a, b) not in rest)


# ------------------------------------------------------------------ ridership


@dataclass
class Count:
    source: str   # table.COUNT_SOURCES key
    line: str     # the line name the file uses
    station: str  # the station name the file uses
    on: float     # boardings a day
    off: float    # alightings a day
    period: int   # index into the periods list


@dataclass
class JoinReport:
    source: str
    rows: int = 0
    matched: int = 0
    riders: float = 0.0
    riders_matched: float = 0.0
    unmatched: list[dict] = field(default_factory=list)


def daily_counts(source: str, counts: list[dict], days: int, period: int) -> list[Count]:
    """A file's totals per (line, station) → daily averages over `days`. Rows that are the same station under
    two spellings (a rename during the period, a sub-name added) are added together first."""
    acc: dict[tuple[str, str], list] = {}
    for c in counts:
        name = table.file_station(source, c["line"], c["station"])
        name = table.RENAMED.get((source, station_key(name)), name)
        a = acc.setdefault((c["line"], station_key(name)), [name, 0, 0])
        a[0] = name if len(name) < len(a[0]) else a[0]
        a[1] += c["on"]
        a[2] += c["off"]
    return [Count(source, line, name, on / days, off / days, period) for (line, _), (name, on, off) in sorted(acc.items())]


def korail_counts(years: dict, first: str, last: str) -> list[dict]:
    """Korail's monthly station rows added up over the whole months from `first` to `last` (ISO dates)."""
    y0, m0, y1, m1 = int(first[:4]), int(first[5:7]), int(last[:4]), int(last[5:7])
    months = [(y, m) for y in range(y0, y1 + 1) for m in range(1, 13) if (y0, m0) <= (y, m) <= (y1, m1)]
    acc: dict[tuple[str, str], list] = defaultdict(lambda: [0.0, 0.0])
    for y, m in months:
        rows = years.get(str(y))
        if rows is None:
            raise ValueError(f"Korail workbook for {y} is missing (period {first} to {last})")
        for r in rows:
            if r["on"][m - 1] is None or r["off"][m - 1] is None:
                raise ValueError(f"Korail {r['line']} {r['station']}: no figure for {y}-{m:02d}")
            acc[(r["line"], r["station"])][0] += r["on"][m - 1]
            acc[(r["line"], r["station"])][1] += r["off"][m - 1]
    return [{"line": line, "station": station, "on": on, "off": off} for (line, station), (on, off) in acc.items()]


def join_counts(counts: list[Count], kric: list[dict], stations: list[dict]) -> tuple[dict[int, list], dict[str, JoinReport]]:
    """Ridership rows → stations. Returns ({station index: [(line id, on, off, period, source)]}, {source: report}).

    A row belongs to the station of its name on one of the map lines its file line counts for. Where that
    name is on those lines twice, the KRIC row of the same line name and station name says which, by
    coordinate. Where the map spells the name differently, the KRIC coordinate finds the stop of that line
    within SAME_SPOT_KM. A row that finds nothing is reported.
    """
    kric_by: dict[tuple[str, str], dict] = {}
    for k in kric:
        kric_by.setdefault((k["line"], station_key(k["name"])), k)
    by_key: dict[str, list[int]] = defaultdict(list)
    for i, s in enumerate(stations):
        for key in s["keys"]:
            by_key[key].append(i)
    out: dict[int, list] = defaultdict(list)
    reports = {source: JoinReport(source) for source in dict.fromkeys(c.source for c in counts)}
    for c in counts:
        rep, key, riders = reports[c.source], station_key(c.station), c.on + c.off
        rep.rows += 1
        rep.riders += riders
        track = table.TRACK_BY_KEY.get((c.source, c.line))
        hit = None
        if track is not None:
            candidates = by_key.get(key, [])
            row = next((kric_by[(ln, key)] for ln in track.kric if (ln, key) in kric_by), None)
            at = (row["lon"], row["lat"]) if row is not None else None

            def nearest(indices, limit):
                near = [(haversine_km(at, (stations[i]["lon"], stations[i]["lat"])), i) for i in indices]
                return min((d for d in near if d[0] <= limit), default=(None, None))[1]

            on_line = [i for i in candidates if set(stations[i]["lines"]) & set(track.lines)]
            if len(on_line) == 1:
                hit = on_line[0]
            elif on_line and at is not None:
                hit = nearest(on_line, math.inf)
            elif at is not None:  # the map spells the name differently: the stop of that line at the coordinate
                hit = nearest([i for i, s in enumerate(stations) if set(s["lines"]) & set(track.lines)], SAME_SPOT_KM)
        line = next((ln for ln in track.lines if ln in stations[hit]["lines"]), None) if hit is not None else None
        if line is None:
            rep.unmatched.append({"line": c.line, "station": c.station, "riders": round(riders)})
            continue
        out[hit].append((line, c.on, c.off, c.period, c.source))
        rep.matched += 1
        rep.riders_matched += riders
    return out, reports


# ------------------------------------------------------------------ periods, yearly, summaries


def undated_note(lines: list[dict]) -> list[Bi]:
    """The note naming the lines without an opening year, or nothing when every line has one."""
    names = [ln["name"] for ln in lines if ln["opened"] is None]
    if not names:
        return []
    return [bi(f"No opening year for {', '.join(names)}: their OpenStreetMap relations link to no Wikidata item that "
               "states a date of official opening. An OpenStreetMap `start_date` is not used, because on the lines "
               "that have both it is the date of an extension.",
               f"{', '.join(names)}에는 개통 연도가 없습니다. 이 노선의 OpenStreetMap 관계가 가리키는 Wikidata 항목에 공식 "
               "개통일이 없거나 가리키는 항목이 없습니다. OpenStreetMap의 `start_date`는 쓰지 않았습니다. 둘 다 있는 "
               "노선에서 그 값은 연장 구간의 개통일이었습니다.")]


def period_label(p: dict) -> Bi:
    y0, y1 = p["from"][:4], p["to"][:4]
    if y0 == y1 and p["from"][4:] == "-01-01" and p["to"][4:] == "-12-31":
        return bi(f"{y0}, the whole year", f"{y0}년 전체")
    return bi(f"{p['from']} to {p['to']}", f"{p['from']}부터 {p['to']}까지")


def yearly_passengers(line: table.Line, kosis: dict) -> tuple[list, list[str]]:
    """([passengers per year or None], the KOSIS rows used) for one line. A year in which no row has a
    figure above zero (the line was not open) is None."""
    rows = {(t, tuple(r["path"])): r["values"] for t in (table.URBAN, table.REGIONAL) for r in kosis[t]}
    used, series = [], []
    for key in line.kosis:
        if key not in rows:
            raise ValueError(f"line {line.id}: KOSIS has no row {key}")
        used.append(" ".join(key[1][-2:]))
        series.append(rows[key])
    out = []
    for year in kosis["years"]:
        values = [s.get(year) or 0 for s in series]
        out.append(round(sum(values) * THOUSAND) if any(values) else None)
    return (out if series else []), used


def official_km(line: table.Line, kosis: dict) -> float | None:
    year = kosis["years"][-1]
    total = sum(r["values"].get(year) or 0 for r in kosis["length"] for operator, prefix in line.length
                if r["path"][0] == operator and r["path"][-1].startswith(prefix))
    return round(total, 1) if total else None


def count_files(indices: list[int], stations: list[dict], lines: set[int] | None = None) -> list[list[int]]:
    """[[ridership index, period index, stations]]: the files and periods behind the figures of these stations
    (on `lines` only, when given), the one with the most stations first."""
    seen = Counter((row[4], row[3]) for i in indices for row in stations[i]["by_line"] if lines is None or row[0] in lines)
    per_station = Counter(pair for i in indices
                          for pair in {(row[4], row[3]) for row in stations[i]["by_line"] if lines is None or row[0] in lines})
    return [[src, period, per_station[(src, period)]] for src, period in sorted(seen, key=lambda k: (-per_station[k], k))]


def place_summary(indices: list[int], stations: list[dict]) -> dict:
    counted = [i for i in indices if stations[i]["riders"] is not None]
    return {
        "stations": len(indices), "counted": len(counted),
        "lines": sorted({ln for i in indices for ln in stations[i]["lines"]}),
        "riders": sum(stations[i]["riders"] for i in counted) if counted else None,
        "top": sorted(counted, key=lambda i: (-stations[i]["riders"], i))[:TOP_N],
        "ridership": count_files(indices, stations),
    }


def place_facts(summary: dict) -> dict:
    """What a panel needs to decide on a subway section, from a place's summary: {stations, lines, riders}."""
    return {"stations": summary["stations"], "lines": len(summary["lines"]), "riders": summary["riders"]}


# ------------------------------------------------------------------ build


def build() -> None:
    world = load_interim("_world")
    bounds = load_interim("kr_boundaries")
    osm_p = load_interim_payload("osm_subway")
    osm = osm_p["data"]
    rail = load_interim("osm_rail")["rail"]
    kric_p = load_interim_payload("kric_stations")
    kric = kric_p["data"]["stations"]
    kosis_p = load_interim_payload("kosis_rail_lines")
    kosis = kosis_p["data"]
    opened = load_interim("wikidata_subway")["opened"]
    seoul = load_interim("seoul_subway_card")
    korail = load_interim("korail_metro")
    operators = load_interim("metro_operators")["operators"]
    loc = SiteLocator(world, bounds)
    grid, proj, owner = loc.grid, loc.proj, loc.owner

    # --- lines -----------------------------------------------------------------------------------
    spec_of = {(table.LINE_BY_ID[ln.id].system, ln.osm): ln for ln in table.LINES}
    osm_lines = {}
    for ln in osm["lines"]:
        spec = spec_of.get((table.SYSTEM_BY_NAME[ln["system"]].id, ln["name"]))
        if spec is None:
            raise ValueError(f"OpenStreetMap has a line that pipeline/build/transit_lines.py does not name: "
                             f"{ln['system']} {ln['name']} ({ln['relations']} relations). Add it to LINES.")
        osm_lines[spec.id] = ln
    missing = [ln.id for ln in table.LINES if ln.id not in osm_lines]
    if missing:
        raise ValueError(f"lines named in transit_lines.py that OpenStreetMap did not return: {missing}")
    line_ids = [ln.id for ln in table.LINES]
    line_index = {lid: k for k, lid in enumerate(line_ids)}
    system_index = {s.id: k for k, s in enumerate(table.SYSTEMS)}

    rail_ids = {w["id"] for w in rail}
    subway_ways = {w["id"] for ln in osm["lines"] for w in ln["ways"]}
    subway_only = (subway_ways & rail_ids) - set(osm["long_distance_ways"])
    covered = covered_rail_links(grid, proj, owner, rail, subway_only)

    # --- stations --------------------------------------------------------------------------------
    stations = merge_stations({lid: line_stops(osm_lines[lid]["stops"]) for lid in line_ids})
    kric_lines = table.kric_line_ids()
    merged_once = merge_listed_once(stations, kric, kric_lines)
    gained, added = complete_from_list(stations, kric, kric_lines)
    transfers = complete_transfers(stations, kric, kric_lines,
                                   {lid: osm_lines[lid]["ways"] for lid in table.unlisted_lines()})
    placed = []
    for s in stations:
        at = loc.place(s["lon"], s["lat"])
        if at is None:
            raise ValueError(f"station {s['name']} ({s['lon']:.4f}, {s['lat']:.4f}) is on no Korean land hex")
        placed.append({**s, **at})
    stations = placed

    # --- ridership -------------------------------------------------------------------------------
    periods: list[dict] = []

    def period_index(p: dict) -> int:
        entry = {"from": p["from"], "to": p["to"], "days": p["days"]}
        if entry not in periods:
            periods.append(entry)
        return periods.index(entry)

    source_period = {"seoul": seoul["period"], **{key: op["period"] for key, op in operators.items()}}
    counts: list[Count] = []
    for source, p in source_period.items():
        rows = seoul["counts"] if source == "seoul" else operators[source]["counts"]
        counts += daily_counts(source, rows, p["days"], period_index(p))
    system_period = {s.id: source_period[s.counts] for s in table.SYSTEMS}
    for track in table.TRACKS:
        if track.source == "korail":
            p = system_period[table.LINE_BY_ID[track.lines[0]].system]
            rows = [r for r in korail_counts(korail["years"], p["from"], p["to"]) if r["line"] == track.line]
            counts += daily_counts("korail", rows, p["days"], period_index(p))
    joined, reports = join_counts(counts, kric, stations)
    counted_lines = table.counted_lines()

    source_index = {source: k for k, source in enumerate(reports)}  # the order of the `ridership` list
    for i, s in enumerate(stations):
        rows = joined.get(i, [])
        s["by_line"] = sorted(
            [line_index[line], round(sum(r[1] for r in rows if r[0] == line and r[3] == p and r[4] == src)),
             round(sum(r[2] for r in rows if r[0] == line and r[3] == p and r[4] == src)), p, source_index[src]]
            for line, p, src in {(r[0], r[3], r[4]) for r in rows})
        s["on"] = sum(r[1] for r in s["by_line"]) if rows else None
        s["off"] = sum(r[2] for r in s["by_line"]) if rows else None
        s["riders"] = s["on"] + s["off"] if rows else None
        s["uncounted"] = [line_index[ln] for ln in s["lines"] if ln not in counted_lines]

    # A station of the official list with no stop on the map: none of its name anywhere, none within reach.
    all_keys = {key for s in stations for key in s["keys"]}
    missing_stations = [
        {"line": k["line"], "name": k["name"]} for k in kric
        if station_key(k["name"]) not in all_keys
        and not any(haversine_km((k["lon"], k["lat"]), (s["lon"], s["lat"])) <= SAME_SPOT_KM for s in stations)]

    # --- lines, assembled --------------------------------------------------------------------------
    codes = station_codes(stations, kric)
    lines_out, unlisted_report, moved_report = [], [], []
    for spec in table.LINES:
        ln = osm_lines[spec.id]
        node = {stop["id"]: stop for stop in ln["stops"]}
        calls, misplaced = [], set()
        for route in ln["routes"]:
            seq = [i for i in (stop_station(spec.id, node[n], stations) for n in route["stops"]) if i is not None]
            seq, moved = straightened([x for k, x in enumerate(seq) if k == 0 or x != seq[k - 1]], stations)
            calls.append(seq)
            misplaced.update(moved)
        if misplaced:
            moved_report.append(f"{spec.name} {', '.join(stations[i]['name'] for i in sorted(misplaced))}")
        runs = oriented(line_runs(calls, lambda i, j: haversine_km((stations[i]["lon"], stations[i]["lat"]),
                                                                    (stations[j]["lon"], stations[j]["lat"]))), codes)
        if not runs:
            raise ValueError(f"line {spec.id}: no OpenStreetMap relation lists two of its stations in order")
        called = {i for run in runs for i in run}
        unlisted = [i for i, s in enumerate(stations) if spec.id in s["lines"] and i not in called]
        place_unlisted(runs, unlisted, stations)
        if unlisted:
            unlisted_report.append(f"{spec.name} {', '.join(stations[i]['name'] for i in unlisted)}")
        paths, length, shared_len = line_paths(ln["ways"], rail_ids, proj)
        colour = line_colour(ln["colour"])
        if colour is None:
            raise ValueError(f"line {spec.id}: OpenStreetMap gives no usable colour ({ln['colour']!r})")
        k = line_index[spec.id]
        own = [i for i, s in enumerate(stations) if spec.id in s["lines"]]
        rows = [(i, r) for i in own for r in stations[i]["by_line"] if r[0] == k]
        list_names = {name for t in table.TRACKS if t.lines[0] == spec.id for name in t.kric} | set(spec.kric)
        operators_of = Counter(kr["operator"] for kr in kric if kr["line"] in list_names)
        yearly, yearly_rows = yearly_passengers(spec, kosis)
        operator = ", ".join(dict.fromkeys(operator_name(op) for op, _ in operators_of.most_common())) or ln["operator"]
        lines_out.append({
            "id": spec.id, "system": system_index[spec.system], "name": spec.name, "name_en": spec.name_en,
            "full": ln["name"], "color": colour, "kind": ln["route"],
            "operator": operator, "operator_en": operators_en(operator),
            "opened": opened.get(ln["wikidata"]) if ln["wikidata"] else None,
            "km": round(length, 1), "shared_km": round(shared_len, 1), "official_km": official_km(spec, kosis),
            "stations": len(own), "counted": spec.id in counted_lines,
            "riders": sum(r[1] + r[2] for _, r in rows) if rows else None,
            "top": [i for i, _ in sorted(rows, key=lambda ir: (-(ir[1][1] + ir[1][2]), ir[0]))[:TOP_N]],
            "order": runs,
            "yearly": yearly, "yearly_rows": yearly_rows, "paths": paths,
        })

    # --- systems -----------------------------------------------------------------------------------
    systems_out = []
    for sysk, system in enumerate(table.SYSTEMS):
        members = [k for k, ln in enumerate(lines_out) if ln["system"] == sysk]
        own = [i for i, s in enumerate(stations) if any(line_index[ln] in members for ln in s["lines"])]
        rows = [r for i in own for r in stations[i]["by_line"] if r[0] in members]
        main = period_index(system_period[system.id])
        with_official = [lines_out[k] for k in members if lines_out[k]["official_km"]]
        systems_out.append({
            "id": system.id, "name": system.name, "name_en": system.name_en, "lines": members,
            "stations": len(own), "counted": sum(1 for i in own if any(r[0] in members for r in stations[i]["by_line"])),
            "riders": sum(r[1] + r[2] for r in rows) if rows else None,
            "period": main, "periods": sorted({r[3] for r in rows} | {main}, key=lambda p: (p != main, p)),
            "km": round(sum(lines_out[k]["km"] for k in members), 1),
            "shared_km": round(sum(lines_out[k]["shared_km"] for k in members), 1),
            "official_km": round(sum(ln["official_km"] for ln in with_official), 1) if with_official else None,
            "km_of_lines_with_official": round(sum(ln["km"] for ln in with_official), 1) if with_official else None,
            "ridership": count_files(own, stations, set(members)),
        })
    for p in periods:
        p["label"] = period_label(p)

    # --- summaries ---------------------------------------------------------------------------------
    by_city: dict[str, list[int]] = defaultdict(list)
    by_state: dict[str, list[int]] = defaultdict(list)
    for i, s in enumerate(stations):
        if s["cbsa"]:
            by_city[s["cbsa"]].append(i)
        if s["state"]:
            by_state[s["state"]].append(i)

    def summarise(groups: dict[str, list[int]]) -> dict:
        out = {}
        for key in sorted(groups):
            row = place_summary(groups[key], stations)
            row["lines"] = sorted(line_index[ln] for ln in row["lines"])
            out[key] = row
        return out

    names_en, name_origin = english_names(stations, kric)
    ids = station_ids(stations, kric, [table.LINE_BY_ID[s["lines"][0]].system for s in stations])
    stations_out = [{
        "id": ids[i], "name": s["name"], "name_en": names_en[i], "x": s["x"], "y": s["y"], "cell": s["cell"],
        "county": s["county"], "cbsa": s["cbsa"], "state": s["state"], "place": s["place"],
        "lines": sorted(line_index[ln] for ln in s["lines"]), "on": s["on"], "off": s["off"], "riders": s["riders"],
        "by_line": s["by_line"], "uncounted": s["uncounted"],
    } for i, s in enumerate(stations)]

    doc = {
        "version": 1,
        "vintage": {"lines": osm_p["vintage"], "stations": osm_p["vintage"], "station_list": kric_p["vintage"],
                    "yearly": kosis_p["vintage"]},
        "sources": SOURCES,
        "rules": RULES,
        "notes": NOTES + undated_note(lines_out),
        "geometry": {"tolerance_m": TOLERANCE_M, "coordinate_step_m": COORD_STEP_M, "corridor_m": CORRIDOR_M,
                     "merge_m": round(MERGE_KM * 1000)},
        "kinds": KINDS,
        "periods": periods,
        "years": [int(y) for y in kosis["years"]],
        "systems": systems_out,
        "lines": lines_out,
        "stations": stations_out,
        "rail_links_covered": covered,
        "missing_stations": missing_stations,
        "summary": {"cities": summarise(by_city), "states": summarise(by_state)},
        "ridership": [{
            "source": source, "cite": table.CATALOGUE_ID.get(source, "metro_operators"),
            "name": table.COUNT_SOURCES[source], "rows": rep.rows, "matched": rep.matched,
            "riders_matched": round(rep.riders_matched / rep.riders, 4) if rep.riders else None,
            "unmatched": sorted(rep.unmatched, key=lambda u: -u["riders"]),
        } for source, rep in reports.items()],
    }
    write_web("transit.json", doc)

    # --- the interim for the lens and the 시군구 columns -------------------------------------------
    points = [(s["x"], s["y"]) for s in stations_out]
    hex_km = [None] * grid.size
    for cell in range(grid.size):
        if owner[cell] >= 0:
            cx, cy = grid.center(*grid.col_row(cell))
            hex_km[cell] = round(km(min(math.hypot(cx - x, cy - y) for x, y in points)), 2)
    per_county: dict[str, dict] = {}
    for s in stations_out:
        if s["county"]:
            c = per_county.setdefault(s["county"], {"stations": 0, "counted": 0, "on": 0})
            c["stations"] += 1
            if s["on"] is not None:
                c["counted"] += 1
                c["on"] += s["on"]
    save_interim("_transit", {"hex_station_km": hex_km, "counties": per_county,
                              "cities": {key: place_facts(row) for key, row in doc["summary"]["cities"].items()},
                              "states": {key: place_facts(row) for key, row in doc["summary"]["states"].items()}})

    # --- report ------------------------------------------------------------------------------------
    for sysk, system in enumerate(systems_out):
        p = periods[system["period"]]
        print(f"    {system['name']}: {len(system['lines'])} lines, {system['stations']} stations ({system['counted']} with a "
              f"figure), {system['km']:.1f} km drawn ({system['shared_km']:.1f} km on main-line track), official "
              f"{system['official_km']} km against {system['km_of_lines_with_official']} km drawn for the same lines, "
              f"{(system['riders'] or 0):,.0f} riders a day over {p['from']} to {p['to']}")
    for rep in reports.values():
        share = rep.riders_matched / rep.riders if rep.riders else 0
        print(f"    ridership {rep.source}: {rep.matched} of {rep.rows} rows joined ({share:.2%} of riders); not joined: "
              + (", ".join(f"{u['line']} {u['station']} ({u['riders']:,})" for u in rep.unmatched) or "none"))
    near_kric = sum(1 for k in kric if any(
        haversine_km((k["lon"], k["lat"]), (s["lon"], s["lat"])) <= JOIN_KM for s in stations))
    print(f"    {len(stations)} stations from {sum(len(osm_lines[lid]['stops']) for lid in line_ids)} stop positions; "
          f"{near_kric} of {len(kric)} KRIC line-stations have a station within {JOIN_KM} km")
    print("    one station where OpenStreetMap's stop positions read as two: " + ("; ".join(merged_once) or "none"))
    print("    stops neither source states, taken from the list's transfer mark: " + ("; ".join(transfers) or "none"))
    print(f"    station ids: {sum(1 for i in ids if i.split('-')[0] not in system_index)} from the KRIC list's numbers, "
          f"{sum(1 for i in ids if i.split('-')[0] in system_index)} from system and name")
    print(f"    from the KRIC list: {len(gained)} stations corrected ({', '.join(gained) or 'none'}); "
          f"{len(added)} stations added ({', '.join(added) or 'none'})")
    print(f"    English station names: {name_origin['kric']} from the KRIC list, {name_origin['osm']} from OpenStreetMap "
          f"name:en, {name_origin['romanized']} romanised")
    print("    line order: " + ", ".join(f"{ln['name']} {'+'.join(str(len(run)) for run in ln['order'])}" for ln in lines_out))
    print("    placed in a run by position (no relation calls there): " + ("; ".join(unlisted_report) or "none"))
    print("    moved from where a relation lists them to where they lie: " + ("; ".join(moved_report) or "none"))
    print("    stations of the KRIC list with no stop on the map: "
          + (", ".join(f"{m['line']} {m['name']}" for m in missing_stations) or "none"))
    print(f"    {len(covered)} railway links carry only subway track; "
          f"{sum(len(p['pts']) // 2 for ln in lines_out for p in ln['paths'])} path points")


# ------------------------------------------------------------------ check


BUSIEST = ("서울역", "잠실", "홍대입구", "고속터미널", "강남")
BUSIEST_WITHIN = 10  # each of them must be among this many busiest stations


def check(web_dir: Path) -> list[tuple[str, str]]:
    """transit.json: its shape, every station in a 시군구, every line with a colour and both names, counts
    that are not negative, and the facts a reader would check first (the busiest stations and line)."""
    path = Path(web_dir) / "transit.json"
    if not path.exists():
        return [("NOTE", "transit.json missing (optional layer file)")]
    doc = json.loads(path.read_text())
    out: list[tuple[str, str]] = []
    world_path = Path(web_dir) / "world.json"
    world = json.loads(world_path.read_text()) if world_path.exists() else None
    lines, stations, systems = doc.get("lines") or [], doc.get("stations") or [], doc.get("systems") or []
    if not lines or not stations or not systems:
        return [("FAIL", "transit.json needs lines, stations and systems")]
    fails = []
    for ln in lines:
        what = f"line {ln.get('id')}"
        if not _HEX.match(str(ln.get("color"))):
            fails.append(f"{what}: colour {ln.get('color')!r} is not #rrggbb")
        if not ln.get("name") or not ln.get("name_en"):
            fails.append(f"{what}: needs a Korean and an English name")
        if not ln.get("paths") or any(len(p["pts"]) < 4 or len(p["pts"]) % 2 or p["shared"] not in (0, 1) for p in ln["paths"]):
            fails.append(f"{what}: every path needs shared 0 or 1 and at least two points")
        if not 0 <= ln.get("system", -1) < len(systems):
            fails.append(f"{what}: system index out of range")
        if ln.get("yearly") and len(ln["yearly"]) != len(doc.get("years") or []):
            fails.append(f"{what}: yearly has {len(ln['yearly'])} values for {len(doc.get('years') or [])} years")
        if any(v is not None and v < 0 for v in ln.get("yearly") or []):
            fails.append(f"{what}: negative yearly passengers")
        k = lines.index(ln)
        own = {i for i, s in enumerate(stations) if k in (s.get("lines") or [])}
        runs = ln.get("order")
        if not (isinstance(runs, list) and runs and all(isinstance(run, list) and len(run) >= 2 for run in runs)):
            fails.append(f"{what}: order must be one run or more, each of at least two stations")
        elif {i for run in runs for i in run} != own:
            fails.append(f"{what}: order must list every station of the line and no other")
    geoids = {c["geoid"] for c in world["counties"]} if world else None
    n_cells = len(world["owner"]) if world else None
    for i, s in enumerate(stations):
        what = f"station {s.get('name')} (#{i})"
        if not s.get("county") or (geoids is not None and s["county"] not in geoids):
            fails.append(f"{what}: not in a 시군구 ({s.get('county')!r})")
        if n_cells is not None and not (0 <= s.get("cell", -1) < n_cells and world["owner"][s["cell"]] >= 0):
            fails.append(f"{what}: cell {s.get('cell')} is not South Korean land")
        if not s.get("lines") or any(not 0 <= k < len(lines) for k in s["lines"]):
            fails.append(f"{what}: needs lines that exist")
        numbers = [s.get("on"), s.get("off"), s.get("riders"), *(v for row in s.get("by_line") or [] for v in row[1:3])]
        if any(v is not None and v < 0 for v in numbers):
            fails.append(f"{what}: negative ridership")
        if s.get("riders") is not None and s["riders"] != s["on"] + s["off"]:
            fails.append(f"{what}: riders is not boardings plus alightings")
        if any(not 0 <= row[3] < len(doc["periods"]) or row[0] not in s["lines"] for row in s.get("by_line") or []):
            fails.append(f"{what}: a by_line row names a period or a line the station does not have")
        if any(len(row) != 5 or not 0 <= row[4] < len(doc.get("ridership") or []) for row in s.get("by_line") or []):
            fails.append(f"{what}: a by_line row must end with the index of its ridership source")
        if not s.get("name_en") or s["name_en"][:1].islower():
            fails.append(f"{what}: the English name {s.get('name_en')!r} must start with a capital or a digit")
    if world:
        links = {(a, b) for a, b in doc.get("rail_links_covered") or []}
        infra_path = Path(web_dir) / "infrastructure.json"
        if infra_path.exists():
            rail = {(r[0], r[1]) for r in json.loads(infra_path.read_text()).get("rail", [])}
            stray = links - rail
            out.append(("WARN" if stray else "PASS",
                        f"rail_links_covered: {len(links)} links, {len(stray)} of them not in infrastructure.json rail"))
    for f in fails[:15]:
        out.append(("FAIL", f))
    if len(fails) > 15:
        out.append(("FAIL", f"{len(fails) - 15} more transit.json problems"))
    if fails:
        return out
    out.append(("PASS", f"transit.json: {len(lines)} lines with a colour and two names, {len(stations)} stations each in a "
                        f"시군구 on a land hex, no negative count"))

    per_system = {s["id"]: len(s["lines"]) for s in systems}
    out.append(("PASS" if per_system == table.EXPECTED_LINES else "FAIL",
                "lines per system: " + ", ".join(f"{k} {v}" for k, v in per_system.items())
                + ("" if per_system == table.EXPECTED_LINES else f" (expected {table.EXPECTED_LINES})")))
    ranked = sorted((i for i, s in enumerate(stations) if s["riders"] is not None), key=lambda i: -stations[i]["riders"])
    top = [stations[i]["name"] for i in ranked[:BUSIEST_WITHIN]]
    absent = [name for name in BUSIEST if name not in top]
    out.append(("FAIL" if absent else "PASS",
                "busiest stations: " + ", ".join(f"{stations[i]['name']} {stations[i]['riders']:,}" for i in ranked[:BUSIEST_WITHIN])
                + (f" (missing from the first {BUSIEST_WITHIN}: {', '.join(absent)})" if absent else "")))
    latest = [(ln["yearly"][-1], ln["id"]) for ln in lines if ln.get("yearly") and ln["yearly"][-1]]
    busiest_line = max(latest)[1] if latest else None
    out.append(("PASS" if busiest_line == "capital-2" else "FAIL",
                f"busiest line by yearly passengers: {busiest_line} ({max(latest)[0]:,} in {doc['years'][-1]})"))
    with_figure = sum(1 for s in stations if s["riders"] is not None)
    out.append(("NOTE", f"{with_figure} of {len(stations)} stations have a ridership figure"))
    for rep in doc.get("ridership") or []:
        level = "PASS" if (rep["riders_matched"] or 0) >= 0.99 else "WARN"
        names = ", ".join(f"{u['line']} {u['station']}" for u in rep["unmatched"]) or "none"
        out.append((level, f"ridership {rep['source']}: {rep['matched']} of {rep['rows']} rows joined, "
                           f"{(rep['riders_matched'] or 0):.2%} of riders; not joined: {names}"))
    ids = [s.get("id") for s in stations]
    bad_ids = [i for i in ids if not (isinstance(i, str) and STATION_ID.match(i))]
    out.append(("FAIL", f"station ids: {len(bad_ids)} missing or not {STATION_ID.pattern}, {len(ids) - len(set(ids))} repeated")
               if bad_ids or len(set(ids)) != len(ids) else
               ("PASS", f"station ids: {len(ids)} stations each with an id of its own, none shaped like the index form s<number>"))
    for name, key, groups in (("cities.json", "id", doc["summary"]["cities"]), ("states.json", "abbr", doc["summary"]["states"])):
        rows_path = Path(web_dir) / name
        if not rows_path.exists():
            continue
        rows = {r[key]: r.get("subway") for r in json.loads(rows_path.read_text())}
        differ = sorted(k for k in set(rows) | set(groups)
                        if rows.get(k) != (place_facts(groups[k]) if k in groups else None))
        out.append(("FAIL", f"{name} `subway` differs from transit.json summary for {', '.join(differ[:8])}") if differ else
                   ("PASS", f"{name}: `subway` on {sum(1 for v in rows.values() if v)} rows equals transit.json's summary"))
    for system in systems:
        files = system.get("ridership")
        used = {(row[4], row[3]) for s in stations for row in s["by_line"] if row[0] in system["lines"]}
        if not isinstance(files, list) or {(f[0], f[1]) for f in files} != used:
            out.append(("FAIL", f"system {system['id']}: `ridership` must name the files and periods of its count rows"))
    out.append(("PASS", "ridership per system: " + "; ".join(
        f"{system['id']} " + ", ".join(f"{doc['ridership'][f[0]]['source']} {doc['periods'][f[1]]['from']} to "
                                        f"{doc['periods'][f[1]]['to']} ({f[2]})" for f in system.get("ridership") or [])
        for system in systems)))
    bad_text = [k for k in ("rules", "notes") if not all(is_bi(v) for v in (doc[k].values() if isinstance(doc[k], dict) else doc[k]))]
    if bad_text:
        out.append(("FAIL", f"transit.json {bad_text}: every entry must be an {{en, ko}} text"))
    size = path.stat().st_size
    out.append(("NOTE", f"transit.json is {size / 1e3:.0f} kB: {'over' if size > EAGER_BUDGET_BYTES else 'under'} the "
                        f"~{EAGER_BUDGET_BYTES // 1000} kB budget of an eager file, so it is loaded "
                        f"{'lazily' if size > EAGER_BUDGET_BYTES else 'eagerly'}"))
    return out
