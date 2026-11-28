"""Nuclear reactor units of South Korea and their status, from 원자력안전위원회 (the Nuclear Safety and
Security Commission) on data.go.kr. One row is one unit: its plant, type, capacity, dates and whether it
is operating, shut down for good, or under construction. No coordinates.
"""

from __future__ import annotations

import csv
import io

from ..core import datagokr
from ..core.source import Source, SourceInfo
from ..core.text import bi
from ._licences import NO_RESTRICTION

PK = "15046076"
FILE = "nuclear_units.csv"
ENCODING = "cp949"
STATUS = {"운영원전": "operating", "정지원전": "shut_down", "건설원전": "building"}


def read_units(raw: bytes) -> list[dict]:
    units = []
    for row in csv.DictReader(io.StringIO(raw.decode(ENCODING))):
        row = {k.strip(): (v or "").strip() for k, v in row.items()}
        started = row["상업운전개시일"]
        units.append({
            "plant": row["발전소명"], "unit": row["호기"].lstrip("#"), "status": STATUS[row["구분"]],
            "reactor": row["노형"], "mw": int(row["용량1(MWe)"]),
            "online": int(started[:4]) if started[:4].isdigit() else None,
        })
    return units


class NsscNuclear(Source):
    info = SourceInfo(
        id="nssc_nuclear",
        title=bi("국내 원자력발전소 현황 (nuclear power plant units)", "국내 원자력발전소 현황"),
        publisher="원자력안전위원회 (Nuclear Safety and Security Commission); data.go.kr 15046076",
        homepage=datagokr.page_url(PK),
        license=NO_RESTRICTION,
        description=bi(
            "Every nuclear reactor unit in South Korea with its capacity (MWe), the year it entered "
            "commercial operation and its status: operating, permanently shut down (Kori 1, Wolsong 1) or under construction.",
            "국내 모든 원자로 호기의 설비 용량(MWe), 상업운전 개시 연도, 상태를 담고 있습니다. 상태는 운영 중, "
            "영구정지(고리 1, 월성 1), 건설 중으로 나뉩니다."),
        used_for=[bi("Resources: nuclear plants", "자원: 원자력발전소")],
    )

    def fetch(self, force=False):
        datagokr.download(self.id, PK, FILE, force=force)

    def process(self):
        units = read_units((self.raw_dir / FILE).read_bytes())
        running = [u for u in units if u["status"] == "operating"]
        print(f"    {len(units)} units, {len(running)} operating with {sum(u['mw'] for u in running):,} MW")
        updated = datagokr.manifest_updated(self.id, FILE)
        return {"vintage": bi(f"data.go.kr {PK}, file of {updated or 'unknown date'}", f"data.go.kr {PK}, {updated or '날짜 미상'} 파일"), "_files": [FILE], "units": units}
