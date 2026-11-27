"""Main-line railways of South Korea from OpenStreetMap, through the Overpass API.

One query: every `railway=rail` way tagged `usage=main` or `highspeed=yes`. Sidings, yards and crossovers
(any `service` tag) are dropped. A way is high-speed rail when it belongs to one of the dedicated
high-speed lines, which Korea names 고속선 (경부고속선, 호남고속선, 수서평택고속선), or to a link line (연결선)
that OSM tags `highspeed=yes`: the tracks KTX and SRT trains run on at up to 300 km/h. Upgraded
conventional lines that OSM also tags `highspeed=yes` (중앙선, 강릉 방면 경강선, 동해선) stay ordinary
railways: their trains share the track with others at up to 250 km/h.
"""

from __future__ import annotations

from collections import Counter

from ..core import overpass
from ..core.geo import haversine_km
from ..core.source import Source, SourceInfo
from ..core.text import bi
from ._licences import ODBL
from .osm_roads import ways_to_lines

FILE = "rail_main.json"
QUERY = ('(way["railway"="rail"]["usage"="main"](area.kr);way["railway"="rail"]["highspeed"="yes"](area.kr););'
         "out tags geom qt;")
HIGH_SPEED, MAIN = "high_speed", "main"
DEDICATED_SUFFIX = "고속선"
LINK_SUFFIX = "연결선"


def rail_class(tags: dict) -> str:
    names = [p.strip() for p in (tags.get("name") or "").split(";")]
    if any(n.endswith(DEDICATED_SUFFIX) for n in names):
        return HIGH_SPEED
    if tags.get("highspeed") == "yes" and any(n.endswith(LINK_SUFFIX) for n in names):
        return HIGH_SPEED
    return MAIN


def line_name(tags: dict) -> str | None:
    return next((p.strip() for p in (tags.get("name") or "").split(";") if p.strip()), None)


class OsmRail(Source):
    info = SourceInfo(
        id="osm_rail",
        title=bi("OpenStreetMap main-line railways of South Korea", "OpenStreetMap 국내 간선 철도"),
        publisher="OpenStreetMap contributors (via the Overpass API)",
        homepage="https://www.openstreetmap.org/",
        license=ODBL,
        description=bi(
            "Tracks tagged railway=rail with usage=main or highspeed=yes in South Korea, without sidings "
            "and yards. The dedicated high-speed lines (경부고속선, 호남고속선, 수서평택고속선 and their link lines) are "
            "a class of their own; subways and light rail are not included.",
            "국내에서 railway=rail이면서 usage=main이거나 highspeed=yes인 선로이며 측선과 조차장은 뺐습니다. 고속철도 "
            "전용선(경부고속선, 호남고속선, 수서평택고속선과 그 연결선)은 따로 분류합니다. 지하철과 경전철은 포함하지 않습니다."),
        used_for=[bi("Railways on the map", "지도의 철도")],
    )

    def fetch(self, force=False):
        overpass.download(self.id, overpass.korea_query(QUERY), FILE, force=force)

    def process(self):
        elements, when = overpass.load(self.raw_dir / FILE)
        tracks = [e for e in elements if e.get("type") == "way" and "service" not in (e.get("tags") or {})]
        classes = [rail_class(e.get("tags") or {}) for e in tracks]
        lines = ways_to_lines(tracks, line_name)
        if len(lines) != len(tracks):
            raise ValueError(f"{len(tracks) - len(lines)} rail ways came without geometry")
        for ln, cls, way in zip(lines, classes, tracks):
            ln["class"] = cls
            ln["id"] = way["id"]  # the transit builder finds by id the track a subway service shares
        by_class = Counter(classes)
        hs_names = Counter(ln["name"] for ln in lines if ln["class"] == HIGH_SPEED)
        km = {c: sum(haversine_km(a, b) for ln in lines if ln["class"] == c for a, b in zip(ln["line"], ln["line"][1:]))
              for c in by_class}
        print(f"    {len(elements)} ways, {len(elements) - len(tracks)} sidings and yards dropped; "
              + ", ".join(f"{c} {n} ways ({km[c]:,.0f} km of track)" for c, n in by_class.items()))
        print(f"    high-speed lines: {', '.join(f'{n} ({k})' for n, k in hs_names.most_common())}")
        return {"vintage": bi(f"OpenStreetMap, data of {when}", f"OpenStreetMap, {when} 기준 자료"), "_files": [FILE], "rail": lines}
