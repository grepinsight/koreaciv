"""Visitors to each national park in one year, from 국립공원공단 (Korea National Park Service) on KOSIS."""

from __future__ import annotations

from ..core import kosis
from ..core.source import Source, SourceInfo
from ..core.text import bi
from ._licences import KOSIS_GUIDE

YEAR = 2025
ORG, TABLE = "355", "TX_35501_A042"
FILE = f"park_visitors_{YEAR}.csv"
TOTAL_ROW = "총계"


class KnpsVisitors(Source):
    info = SourceInfo(
        id="knps_visitors",
        title=bi(f"국립공원 연간 탐방객 수 (national park visitors), {YEAR}", f"국립공원 연간 탐방객 수, {YEAR}년"),
        publisher=f"국립공원공단 (Korea National Park Service); KOSIS {ORG}/{TABLE}",
        homepage="https://kosis.kr/",
        license=KOSIS_GUIDE,
        description=bi(
            f"Visitors counted at each national park in {YEAR}. The table also has a row for Odongdo, a "
            "district of Hallyeohaesang national park that is counted on its own.",
            f"{YEAR}년 국립공원별 탐방객 수입니다. 표에는 한려해상국립공원의 한 지구인 오동도가 따로 집계된 행도 있습니다."),
        used_for=[bi("Wonders: national parks", "불가사의: 국립공원")],
    )

    def fetch(self, force=False):
        kosis.download(self.id, kosis.TableRequest(ORG, TABLE, periods=(str(YEAR),)), FILE, force=force)

    def process(self):
        grid = kosis.parse_csv((self.raw_dir / FILE).read_bytes())
        col = grid.column(str(YEAR))
        visitors = {labels[0]: round(values[col]) for labels, values in grid.rows if values[col] is not None}
        total = visitors.pop(TOTAL_ROW)
        print(f"    {len(visitors)} rows, {total:,} visitors in {YEAR}")
        return {"vintage": bi(f"{YEAR} (KOSIS {ORG}/{TABLE})", f"{YEAR}년 (KOSIS {ORG}/{TABLE})"), "_files": [FILE], "year": YEAR, "parks": visitors,
                "total": total}
