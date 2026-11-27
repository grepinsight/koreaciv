"""The official list of urban and commuter railway stations with coordinates: 도시광역철도 역사정보 of the
KRIC 철도 데이터 포털 (국가철도공단), one workbook, one row per line and station.

It names lines the way the operators' ridership files do (경부선, 경원선, 안산과천선: the track, not the
service a rider knows as 1호선 or 4호선), so the transit builder joins ridership to this list by line and
station name, and this list to the map by coordinate.
"""

from __future__ import annotations

from collections import Counter
from datetime import date, timedelta

from ..core import xlsx
from ..core.source import Source, SourceInfo
from ..core.text import bi
from ._licences import NO_RESTRICTION

URL = "https://data.kric.go.kr/rips/dataset/download.file?type=filedata&id=32&operation=1"
PAGE = "https://data.kric.go.kr/rips/M_01_01/detail.do?id=32"
FILE = "stations.xlsx"
COLUMNS = {"역번호": "code", "역사명": "name", "노선번호": "line_code", "노선명": "line", "영문역사명": "name_en",
           "환승역구분": "transfer", "역위도": "lat", "역경도": "lon", "운영기관명": "operator", "데이터기준일자": "as_of"}
_EXCEL_DAY_ZERO = date(1899, 12, 30)


def as_date(value: str) -> str:
    """A cell of the 데이터기준일자 column as an ISO date: the column mixes ISO dates, YYYYMMDD and Excel day
    numbers ('46191')."""
    if value.isdigit() and len(value) == 8:
        return f"{value[:4]}-{value[4:6]}-{value[6:]}"
    if value.replace(".", "", 1).isdigit():
        return (_EXCEL_DAY_ZERO + timedelta(days=int(float(value)))).isoformat()
    return value


def parse(rows: list[list[str]]) -> list[dict]:
    header = [h.strip() for h in rows[0]]
    missing = [h for h in COLUMNS if h not in header]
    if missing:
        raise ValueError(f"KRIC station list: columns {missing} not in {header}")
    at = {key: header.index(h) for h, key in COLUMNS.items()}
    out = []
    for r in rows[1:]:
        if len(r) <= max(at.values()) or not r[at["name"]].strip():
            continue
        rec = {key: " ".join(r[i].split()) for key, i in at.items()}
        rec["lat"], rec["lon"] = round(float(rec["lat"]), 6), round(float(rec["lon"]), 6)
        rec["as_of"] = as_date(rec["as_of"])
        out.append(rec)
    return out


class KricStations(Source):
    info = SourceInfo(
        id="kric_stations",
        title=bi("도시광역철도 역사정보 (urban and commuter railway stations)", "도시광역철도 역사정보"),
        publisher="국가철도공단 철도 데이터 포털 (KRIC); data.go.kr 15093755",
        homepage=PAGE,
        license=NO_RESTRICTION,
        description=bi(
            "Every station of the urban railways and commuter lines, once per line it is on: station number and "
            "name, line number and name, operator, latitude and longitude. GTX-A is not in it.",
            "도시철도와 광역철도의 모든 역을 노선마다 한 줄씩 실은 목록입니다. 역번호, 역사명, 노선번호, 노선명, "
            "운영기관, 위도와 경도가 들어 있습니다. GTX-A는 없습니다."),
        used_for=[bi("Joining station ridership to the map", "역별 승하차 인원을 지도에 연결")],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self):
        stations = parse(xlsx.rows(self.raw_dir / FILE, 0))
        as_of = max(s["as_of"] for s in stations)
        lines = Counter((s["operator"], s["line"]) for s in stations)
        print(f"    {len(stations)} line-stations on {len(lines)} operator lines, as of {as_of}")
        return {"vintage": bi(f"as of {as_of}", f"{as_of} 기준"), "_files": [FILE], "as_of": as_of, "stations": stations}
