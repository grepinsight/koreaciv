"""Passengers per line and year for every urban and commuter railway, and the official length of the urban
lines, from 한국철도통계 on KOSIS (국토교통부, 한국철도공사).

Three tables: boardings on urban railways (도시철도), boardings on commuter railways (광역철도), and route
length by operator and line. Their one classification is a tree (city, operator, line) of which the page
shows only the top level; the page's own metadata lists every member id (`defaultItmList`), and asking for
all of them returns the whole tree.
"""

from __future__ import annotations

from ..core import kosis
from ..core.source import Source, SourceInfo
from ..core.text import bi
from ._licences import KOSIS_GUIDE

ORG = "357"
YEARS = tuple(str(y) for y in range(2016, 2026))
CLASS = "A"
ITEM = "T001"  # 승차인원 in the two ridership tables, 합계 in the length table
TABLES = {  # key → (table id, file)
    "urban": ("DT_357001_CC00101", "urban_boardings.csv"),
    "regional": ("DT_357001_MC00101", "regional_boardings.csv"),
    "length": ("DT_357001_CD008", "track_km.csv"),
}
SUBTOTAL = "소계"


def member_ids(info: dict) -> tuple[str, ...]:
    """Every member id of the table's classification tree, from the page metadata ('A^3#002001001' → '002001001')."""
    cls = next(c for c in info["classInfoList"] if c["classId"] == CLASS)
    return tuple(entry.split("#", 1)[1] for entry in cls.get("defaultItmList", []))


def series(grid: kosis.Grid) -> list[dict]:
    """[{path: labels without 소계, values: {year: number}}] for every row that is a line (not a subtotal)."""
    out = []
    for labels, values in grid.rows:
        if SUBTOTAL in labels:
            continue
        by_year = {period: values[k] for k, (period, _item) in enumerate(grid.columns) if values[k] is not None}
        out.append({"path": list(labels), "values": {y: by_year[y] for y in sorted(by_year)}})
    return out


class KosisRailLines(Source):
    info = SourceInfo(
        id="kosis_rail_lines",
        title=bi(f"한국철도통계: 노선별 승차인원과 철도거리 (boardings and length by line), {YEARS[0]} to {YEARS[-1]}",
                 f"한국철도통계: 노선별 승차인원과 철도거리, {YEARS[0]}~{YEARS[-1]}년"),
        publisher="국토교통부, 한국철도공사 (한국철도통계); KOSIS " + ", ".join(f"{ORG}/{t}" for t, _ in TABLES.values()),
        homepage="https://kosis.kr/",
        license=KOSIS_GUIDE,
        description=bi(
            "Boardings per year in thousands for every urban railway line by city and operator and for every "
            "commuter line (Korail's by track name, 신분당선 by phase, 공항철도, 진접선, GTX-A), and the route length "
            "in km of the urban railway lines. A boarding is counted on the line whose gate the rider entered.",
            "도시철도는 도시와 운영기관별 노선마다, 광역철도는 노선마다(한국철도공사는 선로 이름, 신분당선은 단계별, "
            "공항철도, 진접선, GTX-A) 연간 승차인원을 천 명 단위로 실은 표와 도시철도 노선의 영업거리(km) 표입니다. "
            "승차인원은 승객이 개찰구를 통과한 노선에 집계됩니다."),
        used_for=[bi("Passengers per subway line and year", "지하철 노선별 연간 승객")],
    )

    def fetch(self, force=False):
        session = None
        for table, file in TABLES.values():
            if (self.raw_dir / file).exists() and not force:
                continue
            if self.offline:
                kosis.download(self.id, kosis.TableRequest(ORG, table), file)  # raises OfflineError naming the file
            session = session or kosis.Session()
            ids = member_ids(kosis.stat_info(session.page(ORG, table)))
            request = kosis.TableRequest(ORG, table, periods=YEARS, items=(ITEM,), add={CLASS: ids})
            kosis.download(self.id, request, file, force=force)

    def process(self):
        out = {}
        for key, (table, file) in TABLES.items():
            out[key] = series(kosis.parse_csv((self.raw_dir / file).read_bytes()))
            print(f"    {key} ({ORG}/{table}): {len(out[key])} lines")
        return {"vintage": bi(f"{YEARS[0]} to {YEARS[-1]} (KOSIS {ORG})", f"{YEARS[0]}~{YEARS[-1]}년 (KOSIS {ORG})"),
                "_files": [f for _, f in TABLES.values()], "years": list(YEARS), "unit": "thousand boardings a year",
                **out}
