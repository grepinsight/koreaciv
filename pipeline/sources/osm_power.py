"""Korean names of power plants from OpenStreetMap (`power=plant`), through the Overpass API.

The plant database the map draws (WRI) names plants in romanised English. OSM maps the same plants with
their Korean names, a point, their energy sources and usually their capacity, which is enough to match the
two by position, fuel and size (see build/resources.py). Only plants with a Hangul name are kept: the rest cannot name anything.
"""

from __future__ import annotations

import re

from ..core import overpass
from ..core.source import Source, SourceInfo
from ..core.text import bi
from ._licences import ODBL

FILE = "power_plants.json"
QUERY = overpass.korea_query('nwr["power"="plant"](area.kr);out tags center;', timeout_s=120)
_HANGUL = re.compile(r"[가-힣]")
_OUTPUT = re.compile(r"^\s*([\d.]+)\s*(kW|MW|GW)\s*$", re.I)
_TO_MW = {"kw": 0.001, "mw": 1.0, "gw": 1000.0}


def output_mw(text: str | None) -> float | None:
    """`plant:output:electricity` ('5350 MW', '300 kW') in MW; None when absent or not a plain number."""
    m = _OUTPUT.match(text or "")
    return round(float(m.group(1)) * _TO_MW[m.group(2).lower()], 3) if m else None


def named_plants(elements: list[dict]) -> list[dict]:
    """Overpass elements → [{name, name_en, sources, mw, lon, lat}] for the plants with a Hangul name and a point."""
    out = []
    for e in elements:
        tags = e.get("tags") or {}
        at = e if "lat" in e else e.get("center") or {}
        name = (tags.get("name:ko") or tags.get("name") or "").strip()
        if not _HANGUL.search(name) or "lat" not in at:
            continue
        sources = sorted({s.strip() for s in (tags.get("plant:source") or "").split(";") if s.strip()})
        out.append({"name": name, "name_en": tags.get("name:en"), "sources": sources,
                    "mw": output_mw(tags.get("plant:output:electricity")),
                    "lon": round(at["lon"], 5), "lat": round(at["lat"], 5)})
    return out


class OsmPower(Source):
    info = SourceInfo(
        id="osm_power",
        title=bi("OpenStreetMap power plants of South Korea (power=plant)", "OpenStreetMap 국내 발전소 (power=plant)"),
        publisher="OpenStreetMap contributors (via the Overpass API)",
        homepage="https://www.openstreetmap.org/",
        license=ODBL,
        description=bi(
            "Korean name, position and energy sources of the power plants mapped in OpenStreetMap. Used only "
            "to give the plants of the WRI database their Korean names; capacity and position stay WRI's.",
            "OpenStreetMap에 그려진 발전소의 한국어 이름, 위치, 에너지원입니다. WRI 데이터베이스의 발전소에 한국어 이름을 "
            "붙이는 데만 쓰며 용량과 위치는 WRI 값을 그대로 씁니다."),
        used_for=[bi("Resources: Korean plant names", "자원: 발전소 한국어 이름")],
    )

    def fetch(self, force=False):
        overpass.download(self.id, QUERY, FILE, force=force)

    def process(self):
        elements, when = overpass.load(self.raw_dir / FILE)
        plants = named_plants(elements)
        print(f"    {len(elements)} plants mapped, {len(plants)} with a Korean name and a point")
        return {"vintage": bi(f"OpenStreetMap, data of {when}", f"OpenStreetMap, {when} 기준 자료"), "_files": [FILE], "plants": plants}
