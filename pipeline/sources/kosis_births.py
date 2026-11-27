"""Total fertility rate (합계출산율) by 시군구, 2025, from Statistics Korea's birth statistics.

The total fertility rate is the number of children a woman would have over her life at this year's
age-specific birth rates. The table lists 전국, then each 시도 followed by its 시군구, names only.
"""

from __future__ import annotations

from ..core import kosis
from ..core.source import Source, SourceInfo
from ..core.store import load_interim
from . import _units

YEAR = 2025
ORG, TABLE = "101", "DT_1B81A17"
FILE = f"fertility_{YEAR}.csv"
REGION_CLASS = "A"
RATE_ITEM = "T1"


class KosisBirths(Source):
    needs = ("kr_boundaries",)
    info = SourceInfo(
        id="kosis_births",
        title=f"인구동향조사 (vital statistics), {YEAR}: total fertility rate by 시군구",
        publisher=f"Statistics Korea; KOSIS {ORG}/{TABLE}",
        homepage="https://kosis.kr/",
        license="KOGL type 1 (공공누리 제1유형, attribution)",
        description=f"Total fertility rate in {YEAR}: the children a woman would have over her life at the year's "
        "age-specific birth rates, by the 시군구 where the mother lives. In a small 군 a few dozen births move the rate.",
        used_for=["Fertility lens and Explorer column", "People advisor"],
    )

    def fetch(self, force=False):
        units = tuple(code for fips in kosis.KOSTAT_SIDO for code in kosis.unit_code_candidates(fips))
        req = kosis.TableRequest(ORG, TABLE, periods=(str(YEAR),), items=(RATE_ITEM,), add={REGION_CLASS: units})
        kosis.download(self.id, req, FILE, force=force)

    def process(self):
        bounds = load_interim("kr_boundaries")
        grid = kosis.parse_csv((self.raw_dir / FILE).read_bytes())
        col = grid.column(str(YEAR), "합계출산율")
        rows = [(labels[0], values[col]) for labels, values in grid.rows]
        placed = _units.place(f"{ORG}/{TABLE}", _units.below_parent(rows, lambda r: r[0], bounds), bounds)
        print(f"    {placed.report()}")
        return {
            "vintage": f"인구동향조사 {YEAR} (KOSIS {ORG}/{TABLE})",
            "_files": [FILE],
            "year": YEAR,
            "counties": {g: r[1] for g, r in placed.counties.items() if r[1] is not None},
            "states": {f: r[1] for f, r in placed.states.items()},
            "nation": placed.nation[1] if placed.nation else None,
        }
