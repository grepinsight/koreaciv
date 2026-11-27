"""National generating capacity by source, from the 발전설비현황 statistics on KOSIS (전력거래소, Korea Power
Exchange): the published totals that the mapped power plants are compared against.
"""

from __future__ import annotations

from ..core import kosis
from ..core.source import Source, SourceInfo

ORG, TABLE = "388", "TX_38803_A006"
YEARS = (2019, 2025)  # the year the mapped fleet describes, and the newest year
FILE = "capacity_by_source.csv"
TOTAL_ROW = "합계"


class KpxCapacity(Source):
    info = SourceInfo(
        id="kpx_capacity",
        title="연료원별 발전설비 구성 (generating capacity by source)",
        publisher=f"전력거래소 (Korea Power Exchange), 발전설비현황; KOSIS {ORG}/{TABLE}",
        homepage="https://kosis.kr/",
        license="KOGL (공공누리); see the table page on KOSIS",
        description="Installed generating capacity of South Korea in MW at the end of each year, by source: "
        "hydro, nuclear, thermal (coal, gas and oil together), pumped storage, renewables and other.",
        used_for=["Resources: national capacity the mapped plants are compared with"],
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
        return {"vintage": f"{YEARS[0]} and {YEARS[-1]}, year end (KOSIS {ORG}/{TABLE})", "_files": [FILE],
                "unit": "MW", "years": years}
