"""Nuclear reactor units of South Korea and their status, from 원자력안전위원회 (the Nuclear Safety and
Security Commission) on data.go.kr. One row is one unit: its plant, type, capacity, dates and whether it
is operating, shut down for good, or under construction. No coordinates.
"""

from __future__ import annotations

import csv
import io

from ..core import datagokr
from ..core.source import Source, SourceInfo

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
        title="국내 원자력발전소 현황 (nuclear power plant units)",
        publisher="원자력안전위원회 (Nuclear Safety and Security Commission); data.go.kr 15046076",
        homepage=datagokr.page_url(PK),
        license="KOGL (공공누리); see the dataset page",
        description="Every nuclear reactor unit in South Korea with its capacity (MWe), the year it entered "
        "commercial operation and its status: operating, permanently shut down (고리 1, 월성 1) or under construction.",
        used_for=["Resources: nuclear plants"],
    )

    def fetch(self, force=False):
        datagokr.download(self.id, PK, FILE, force=force)

    def process(self):
        units = read_units((self.raw_dir / FILE).read_bytes())
        running = [u for u in units if u["status"] == "operating"]
        print(f"    {len(units)} units, {len(running)} operating with {sum(u['mw'] for u in running):,} MW")
        updated = datagokr.manifest_updated(self.id, FILE)
        return {"vintage": f"data.go.kr {PK}, file of {updated or 'unknown date'}", "_files": [FILE], "units": units}
