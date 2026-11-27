"""National generating capacity by source, from the 발전설비현황 statistics on KOSIS (전력거래소, Korea Power
Exchange): the published totals that the mapped power plants are compared against.
"""

from __future__ import annotations

from ..core import kosis
from ..core.source import Source, SourceInfo
from ..core.text import bi
from ._licences import KOSIS_GUIDE

ORG, TABLE = "388", "TX_38803_A006"
YEARS = (2019, 2025)  # the year the mapped fleet describes, and the newest year
FILE = "capacity_by_source.csv"
TOTAL_ROW = "합계"


class KpxCapacity(Source):
    info = SourceInfo(
        id="kpx_capacity",
        title=bi("연료원별 발전설비 구성 (generating capacity by source)", "연료원별 발전설비 구성"),
        publisher=f"전력거래소 (Korea Power Exchange), 발전설비현황; KOSIS {ORG}/{TABLE}",
        homepage="https://kosis.kr/",
        license=KOSIS_GUIDE,
        description=bi(
            "Installed generating capacity of South Korea in MW at the end of each year, by source: "
            "hydro, nuclear, thermal (coal, gas and oil together), pumped storage, renewables and other.",
            "연말 기준 전국 발전설비 용량(MW)을 연료원별로 나눈 표입니다. 수력, 원자력, 화력(석탄, 가스, 유류 합계), "
            "양수, 신재생, 기타로 구분합니다."),
        used_for=[bi("Resources: national capacity the mapped plants are compared with",
                     "자원: 지도에 표시한 발전소와 견주는 전국 설비 용량")],
    )

    def fetch(self, force=False):
        kosis.download(self.id, kosis.TableRequest(ORG, TABLE, periods=tuple(map(str, YEARS))), FILE, force=force)

    def process(self):
        grid = kosis.parse_csv((self.raw_dir / FILE).read_bytes())
        years = {}
        for year in YEARS:
            col = grid.column(str(year))
            by_source = {labels[0]: round(values[col]) for labels, values in grid.rows if values[col] is not None}
            years[str(year)] = {"total": by_source.pop(TOTAL_ROW), "by_source": by_source}
        print("    " + "; ".join(f"{y}: {v['total']:,} MW" for y, v in years.items()))
        return {"vintage": bi(f"{YEARS[0]} and {YEARS[-1]}, year end (KOSIS {ORG}/{TABLE})",
                              f"{YEARS[0]}년과 {YEARS[-1]}년 연말 (KOSIS {ORG}/{TABLE})"), "_files": [FILE],
                "unit": "MW", "years": years}
