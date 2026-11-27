"""Foreign residents (외국인주민) by 시군구, November 2024, from 행정안전부's yearly count.

외국인주민 are people living in Korea for 90 days or more who do not hold Korean nationality, people who
acquired it, and the children of both. The table gives them beside the census population (총인구) of the
same date, so the share needs no second source.

The table page lists the 시도 only; a 시군구 member is the class prefix + its KOSTAT code.
"""

from __future__ import annotations

from ..core import kosis
from ..core.source import Source, SourceInfo
from ..core.store import load_interim
from . import _units

YEAR = 2024
ORG, TABLE = "110", "TX_11025_A001_A"
FILE = f"foreign_residents_{YEAR}.csv"
REGION_CLASS, KIND_CLASS, SEX_CLASS = "11101HJG", "15110AA0", "C01"
POPULATION, FOREIGN = "15110AA0AA", "15110AA000"  # 총인구; 합계 (all 외국인주민)
BOTH_SEXES = "C001"
KINDS = {"총인구": "population", "합계": "foreign"}


def read_rows(grid: kosis.Grid):
    """(시도, unit, {population, foreign}) per region, from the two rows the table gives each one."""
    col = grid.column(str(YEAR), None)
    merged: dict[tuple[str, str], dict] = {}
    for labels, values in grid.rows:
        key = next((k for label, k in KINDS.items() if labels[2].startswith(label)), None)
        if key and values[col] is not None:
            merged.setdefault((labels[0], labels[1]), {})[key] = round(values[col])
    for (sido, unit), rec in merged.items():
        if len(rec) == len(KINDS):
            yield sido, unit, rec


class KosisForeign(Source):
    needs = ("kr_boundaries",)
    info = SourceInfo(
        id="kosis_foreign",
        title=f"지방자치단체 외국인주민 현황 (foreign residents by 시군구), {YEAR}",
        publisher=f"행정안전부 (Ministry of the Interior and Safety); KOSIS {ORG}/{TABLE}",
        homepage="https://kosis.kr/",
        license="KOGL type 1 (공공누리 제1유형, attribution)",
        description=f"Foreign residents in November {YEAR}: people staying 90 days or more without Korean nationality, "
        "people who acquired it, and their children, beside the census population of the same date. Registered-resident "
        "counts elsewhere on the map leave foreigners out; this table is where they appear.",
        used_for=["Foreign residents lens and Explorer column"],
    )

    def fetch(self, force=False):
        units = tuple(REGION_CLASS + code for fips in kosis.KOSTAT_SIDO for code in kosis.unit_code_candidates(fips))
        req = kosis.TableRequest(ORG, TABLE, periods=(str(YEAR),), keep={KIND_CLASS: (POPULATION, FOREIGN), SEX_CLASS: (BOTH_SEXES,)},
                                 add={REGION_CLASS: units})
        kosis.download(self.id, req, FILE, force=force)

    def process(self):
        bounds = load_interim("kr_boundaries")
        placed = _units.place(f"{ORG}/{TABLE}", read_rows(kosis.parse_csv((self.raw_dir / FILE).read_bytes())), bounds)
        print(f"    {placed.report()}")
        return {
            "vintage": f"행정안전부 외국인주민 현황 {YEAR} (KOSIS {ORG}/{TABLE})",
            "_files": [FILE],
            "year": YEAR,
            "counties": placed.counties,
            "states": placed.states,
            "nation": placed.nation,
        }
