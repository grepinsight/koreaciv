"""Administrative boundaries of South Korea on the 2025-12-31 map, and the admin table built from them.

The file holds 행정동 (neighbourhood) polygons. The map's two levels are derived from their codes:

* states   = the 17 시도 (2-digit 행정안전부 code)
* counties = 시군구 units: every 구 and 군 of a 특별시, 광역시 or 세종, and every 시 and 군 of a 도. A 시 that
             is split into 일반구 (수원시 장안구 ...) is one unit, because GRDP and most statistics are
             published for the 시.

Polygons are not dissolved. A point's unit is the unit of the 행정동 that holds it (core/admin.py).
"""

from __future__ import annotations

import re
from typing import Iterable

from ..core.geo import geojson_rings, load_geojson
from ..core.source import Source, SourceInfo
from ..core.text import bi

VERSION = "20251231"
FILE = f"HangJeongDong_ver{VERSION}.geojson"
URL = f"https://raw.githubusercontent.com/vuski/admdongkor/master/ver{VERSION}/{FILE}"

# 2-digit 행정안전부 시도 code → the short name Koreans use for it.
SIDO_ABBR = {
    "11": "서울", "26": "부산", "27": "대구", "28": "인천", "29": "광주", "30": "대전", "31": "울산", "36": "세종",
    "41": "경기", "43": "충북", "44": "충남", "46": "전남", "47": "경북", "48": "경남", "50": "제주", "51": "강원",
    "52": "전북",
}
# 특별시, 광역시 and 세종: their 구 are autonomous (자치구), so each is its own unit.
METRO = {"11", "26", "27", "28", "29", "30", "31", "36"}
GENERAL_GU = re.compile(r"^(.+?시)(.+구)$")  # "수원시장안구": a 일반구 inside a 시 of a 도
MIN_VERTEX_DEG = 0.0002  # about 20 m: vertices closer than this to the last kept one are dropped


def unit_of(sido: str, sgg: str, sgg_name: str, kostat5: str) -> tuple[str, str, str]:
    """(unit geoid, unit name, unit KOSTAT code) for one 행안부 시군구 row."""
    m = GENERAL_GU.match(sgg_name) if sido not in METRO else None
    if m:
        return sgg[:4] + "0", m.group(1), kostat5[:4] + "0"
    return sgg, sgg_name, kostat5


def build_admin(rows: Iterable[dict]) -> tuple[list[dict], list[dict], dict[str, str]]:
    """The admin table from 행정동 rows (keys: adm_cd2, adm_cd, sido, sidonm, sgg, sggnm).

    Returns (states, counties, dong code → county geoid). A county carries `kostat` (the 5-digit
    Statistics Korea code that census and GRDP tables use), its member 행안부 시군구 codes with their
    KOSTAT codes and names (more than one only for a 시 with 일반구, where the name is the 구's: 분당구), and
    its member 행정동 codes.
    """
    states: dict[str, dict] = {}
    counties: dict[str, dict] = {}
    dong_county: dict[str, str] = {}
    for r in rows:
        sido = r["sido"]
        if sido not in SIDO_ABBR:
            raise ValueError(f"시도 code {sido!r} ({r['sidonm']}) is not on the 2025-12-31 map")
        states.setdefault(sido, {"fips": sido, "abbr": SIDO_ABBR[sido], "name": r["sidonm"]})
        kostat5 = r["adm_cd"][:5]
        geoid, name, kostat = unit_of(sido, r["sgg"], r["sggnm"], kostat5)
        c = counties.setdefault(
            geoid, {"geoid": geoid, "name": name, "state_fips": sido, "kostat": kostat, "sgg": {}, "dongs": []}
        )
        gu = GENERAL_GU.match(r["sggnm"]) if sido not in METRO else None
        c["sgg"][r["sgg"]] = (kostat5, gu.group(2).strip() if gu else r["sggnm"])
        c["dongs"].append(r["adm_cd2"])
        dong_county[r["adm_cd2"]] = geoid
    for c in counties.values():
        c["sgg"] = [{"code": code, "kostat": k, "name": n} for code, (k, n) in sorted(c["sgg"].items())]
        c["dongs"].sort()
    return [states[k] for k in sorted(states)], [counties[k] for k in sorted(counties)], dong_county


def thin(ring: list[tuple[float, float]], min_deg: float = MIN_VERTEX_DEG) -> list[tuple[float, float]]:
    """Drop vertices within min_deg (in both axes) of the last kept one. Rings too small to thin are kept whole."""
    out = [ring[0]]
    for p in ring[1:]:
        if abs(p[0] - out[-1][0]) >= min_deg or abs(p[1] - out[-1][1]) >= min_deg:
            out.append(p)
    return out if len(out) >= 4 else ring


class KrBoundaries(Source):
    info = SourceInfo(
        id="kr_boundaries",
        title=bi("행정동 경계 (administrative boundaries), 2025-12-31", "행정동 경계, 2025-12-31"),
        publisher="vuski/admdongkor, from Statistics Korea SGIS boundaries",
        homepage="https://github.com/vuski/admdongkor",
        license=bi("CC BY 4.0 (vuski/admdongkor); source data SGIS, KOGL type 1 (attribution)",
                   "CC BY 4.0 (vuski/admdongkor). 원자료는 통계청 SGIS, 공공누리 제1유형(출처표시)"),
        description=bi(
            "Outlines of the 3,557 행정동 of South Korea as of 2025-12-31, with 행정안전부 and Statistics "
            "Korea codes. The 17 시도 and 229 시군구 on the map are groups of these polygons; each hex belongs to "
            "the 시도 and 시군구 that most of its seven sample points fall in. The polygons also draw the coastline.",
            "2025-12-31 기준 전국 3,557개 행정동의 경계이며 행정안전부 코드와 통계청 코드가 함께 들어 있습니다. 지도의 "
            "17개 시도와 229개 시군구는 이 다각형을 묶은 것입니다. 육각형은 표본점 일곱 개 가운데 가장 많은 점이 놓인 "
            "시도와 시군구에 속합니다. 해안선도 이 다각형으로 그립니다."),
        used_for=[bi("Map: land vs. water", "지도: 육지와 바다 구분"), bi("시도 borders", "시도 경계"),
                  bi("시군구 lookup for lenses", "렌즈용 시군구 판별"),
                  bi("Code crosswalk (행안부 to KOSTAT)", "코드 연계 (행정안전부와 통계청)")],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force)

    def process(self):
        features = load_geojson(self.raw_dir / FILE)
        states, counties, dong_county = build_admin(f["properties"] for f in features)
        dongs = []
        for f in features:
            p = f["properties"]
            rings = [thin(r) for r in geojson_rings(f["geometry"])]
            dongs.append({"code": p["adm_cd2"], "kostat": p["adm_cd"], "name": p["adm_nm"],
                          "county": dong_county[p["adm_cd2"]], "rings": rings})
        points = sum(len(r) for d in dongs for r in d["rings"])
        print(f"    {len(states)} 시도, {len(counties)} 시군구 units, {len(dongs)} 행정동, {points} ring vertices")
        return {
            "vintage": bi("2025-12-31 administrative map (17 시도)", "2025-12-31 기준 행정구역 (17개 시도)"),
            "_files": [FILE],
            "states": states,
            "counties": counties,
            "dongs": dongs,
        }
