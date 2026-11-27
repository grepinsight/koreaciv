"""Visitors to each national park in one year, from 국립공원공단 (Korea National Park Service) on KOSIS."""

from __future__ import annotations

from ..core import kosis
from ..core.source import Source, SourceInfo

YEAR = 2025
ORG, TABLE = "355", "TX_35501_A042"
FILE = f"park_visitors_{YEAR}.csv"
TOTAL_ROW = "총계"


class KnpsVisitors(Source):
    info = SourceInfo(
        id="knps_visitors",
        title=f"국립공원 연간 탐방객 수 (national park visitors), {YEAR}",
        publisher=f"국립공원공단 (Korea National Park Service); KOSIS {ORG}/{TABLE}",
        homepage="https://kosis.kr/",
        license="KOGL (공공누리); see the table page on KOSIS",
        description=f"Visitors counted at each national park in {YEAR}. The table also has a row for 오동도, a "
        "district of 한려해상 national park that is counted on its own.",
        used_for=["Wonders: national parks"],
    )

    def fetch(self, force=False):
        kosis.download(self.id, kosis.TableRequest(ORG, TABLE, periods=(str(YEAR),)), FILE, force=force)

    def process(self):
        grid = kosis.parse_csv((self.raw_dir / FILE).read_bytes())
        col = grid.column(str(YEAR))
        visitors = {labels[0]: round(values[col]) for labels, values in grid.rows if values[col] is not None}
        total = visitors.pop(TOTAL_ROW)
        print(f"    {len(visitors)} rows, {total:,} visitors in {YEAR}")
        return {"vintage": f"{YEAR} (KOSIS {ORG}/{TABLE})", "_files": [FILE], "year": YEAR, "parks": visitors,
                "total": total}
