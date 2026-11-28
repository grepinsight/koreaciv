"""The city model: which 시군구 units make up each city on the map, as one table.

Korea publishes no metro-area definition, so cities follow administrative borders:

* each 특별시, 광역시 and 특별자치시 is ONE city whose members are all its 구 and 군 (세종: itself);
* every other 시 and every 군 is a city with itself as the only member.

Every builder that needs to know what a city is asks `cities_of()`. Helper module (no build()).
"""

from __future__ import annotations

from dataclasses import dataclass

from ..core.text import bi
from ..sources.kr_boundaries import METRO

CAPITAL_SIDO = "11"  # 서울특별시
WHOLE_SIDO_SUFFIX = "000"  # a city that is a whole 시도 has the 시도 code + 000 as its id (서울 "11000")
# Longest first: "세종특별자치시" must lose "특별자치시", not "시".
NAME_SUFFIXES = ("특별자치시", "특별시", "광역시", "시", "군")
CITY_RULE = bi(
    "Each 특별시, 광역시 and 특별자치시 is one city made of all its 구 and 군. Every other 시 and every 군 is a city of "
    "its own (a 시 with 일반구, such as Suwon, is one city). Korea publishes no metro-area definition, so a city's "
    "numbers stop at its administrative border. Names drop the suffix: Seoul, not Seoul Special City; Suwon, not Suwon-si.",
    "특별시, 광역시, 특별자치시는 소속 구와 군을 모두 합쳐 도시 하나로 봅니다. 그 밖의 시와 군은 각각 도시 하나입니다"
    "(수원시처럼 일반구가 있는 시도 도시 하나입니다). 한국에는 공식 대도시권 정의가 없어서 도시의 수치는 행정구역 경계까지만 "
    "집계합니다. 이름에서는 행정구역 접미사를 뺍니다(서울, 수원, 평창).",
)


@dataclass(frozen=True)
class City:
    id: str                    # 시도 code + "000", or the unit's 5-digit geoid
    name: str                  # without the suffix: 서울, 수원, 평창
    full: str                  # 서울특별시; 경기도 수원시
    state_fips: str
    metro: bool                # a 시 or a metropolitan city (True), or a 군 (False)
    capital: bool
    counties: tuple[str, ...]  # member unit geoids, sorted
    whole_sido: bool           # the city is its whole 시도, so 시도-level tables describe it


def short_name(name: str) -> str:
    for suffix in NAME_SUFFIXES:
        if name.endswith(suffix) and len(name) > len(suffix):
            return name[: -len(suffix)]
    return name


def cities_of(bounds: dict) -> list[City]:
    """The cities of the admin table (`kr_boundaries` interim), in id order."""
    state_name = {s["fips"]: s["name"] for s in bounds["states"]}
    members: dict[str, list[str]] = {}
    for c in bounds["counties"]:
        members.setdefault(c["state_fips"], []).append(c["geoid"])
    out = []
    for fips in sorted(state_name):
        if fips in METRO:
            out.append(City(
                id=fips + WHOLE_SIDO_SUFFIX, name=short_name(state_name[fips]), full=state_name[fips], state_fips=fips,
                metro=True, capital=fips == CAPITAL_SIDO, counties=tuple(sorted(members[fips])), whole_sido=True,
            ))
    for c in bounds["counties"]:
        if c["state_fips"] in METRO:
            continue
        out.append(City(
            id=c["geoid"], name=short_name(c["name"]), full=f"{state_name[c['state_fips']]} {c['name']}",
            state_fips=c["state_fips"], metro=c["name"].endswith("시"), capital=False, counties=(c["geoid"],),
            whole_sido=False,
        ))
    return sorted(out, key=lambda c: c.id)
