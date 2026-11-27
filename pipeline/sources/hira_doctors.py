"""Doctors by the 시군구 where they work, from 건강보험심사평가원's register of medical staff.

KOSIS 354/DT_HIRA4T counts the staff that hospitals and clinics report to the health insurance review
agency, by the 시군구 of the institution, every quarter. 의사 (physicians) is taken; 치과의사 and 한의사 are
separate rows of the table and are left out. Interns and residents are 의사.

The region ids are the agency's own, so members are placed by their position and name in the table's tree
(_crosswalk). A 시 with 일반구 is listed by 구 ("수원시 권선구"); the 구 are summed into the city. Some cities
appear both whole and by 구 because their 구 were created or abolished during the series (부천시, 화성시): in any
one quarter only one of the two carries the count.
"""

from __future__ import annotations

from ..core import kosis
from ..core.source import Source, SourceInfo
from ..core.store import load_interim
from ..core.text import bi
from ._crosswalk import Crosswalk, read_rows
from ._licences import KOSIS_GUIDE

ORG, TABLE = "354", "DT_HIRA4T"
QUARTER = "202602"  # KOSIS's label for the second quarter of 2026
YEAR, QUARTER_NO = int(QUARTER[:4]), int(QUARTER[4:])
AS_OF = f"{YEAR}-{QUARTER_NO * 3:02d}"  # the quarter's last month
REGION_CLASS, STAFF_CLASS = "1535413101140072HC3", "1535413101140072B02"
DOCTORS = "1535413102140072B02.1"  # 의사
COUNT = "1635413103140072AAA"      # 인력현황, the table's one item
UNIT_LEVEL = 2
TREE_FILE, FILE = "members.json", f"doctors_{QUARTER}.csv"


def records(grid: kosis.Grid) -> dict[str, dict]:
    """Region member id → {doctors}."""
    out = {}
    for member, others, values in read_rows(grid, REGION_CLASS):
        if others == (DOCTORS,) and values.get(COUNT) is not None:
            out[member] = {"doctors": round(values[COUNT])}
    return out


class HiraDoctors(Source):
    needs = ("kr_boundaries",)
    info = SourceInfo(
        id="hira_doctors",
        title=bi(f"시군구별 의료인력현황 (medical staff by 시군구): doctors, {YEAR} Q{QUARTER_NO}",
                 f"시군구별 의료인력현황: 의사 수, {YEAR}년 {QUARTER_NO}분기"),
        publisher=f"건강보험심사평가원 (Health Insurance Review and Assessment Service); KOSIS {ORG}/{TABLE}",
        homepage="https://kosis.kr/",
        license=KOSIS_GUIDE,
        description=bi(
            f"Physicians (의사) working at hospitals and clinics at the end of {AS_OF}, by the 시군구 of the "
            "institution, as the institutions report their staff to the health insurance review agency. Interns and "
            "residents are included; dentists (치과의사) and doctors of Korean medicine (한의사) are not. Counted "
            "where the doctor works, not where the doctor or the patients live.",
            f"{AS_OF} 말 기준으로 병의원에서 일하는 의사 수를 의료기관 소재지 시군구별로 센 통계입니다. 의료기관이 "
            "건강보험심사평가원에 신고한 인력 현황이며 인턴과 레지던트를 포함하고 치과의사와 한의사는 포함하지 않습니다. "
            "의사나 환자가 사는 곳이 아니라 의사가 일하는 곳 기준입니다."),
        used_for=[bi("Doctors per 1,000 residents lens and Explorer columns", "인구 1,000명당 의사 수 렌즈와 탐색기 열")],
    )

    def fetch(self, force=False):
        tree = kosis.download_tree(self.id, ORG, TABLE, TREE_FILE, force=force)
        units = tuple(m.id for m in kosis.load_tree(tree) if m.class_id == REGION_CLASS and m.level == UNIT_LEVEL)
        req = kosis.TableRequest(ORG, TABLE, periods=(QUARTER,), keep={STAFF_CLASS: (DOCTORS,)}, add={REGION_CLASS: units},
                                 ptype="Q", codes=True)
        kosis.download(self.id, req, FILE, force=force)

    def process(self):
        bounds = load_interim("kr_boundaries")
        total = len(bounds["counties"])
        members = [m for m in kosis.load_tree(self.raw_dir / TREE_FILE) if m.class_id == REGION_CLASS]
        walk = Crosswalk(members, bounds)
        folded = walk.fold(records(kosis.parse_csv((self.raw_dir / FILE).read_bytes())), combine_parts=True)
        print(f"    {folded.report(f'KOSIS {ORG}/{TABLE} 의사', total)}")
        print(f"      map {walk.edition}" + (f" (later names: {', '.join(sorted(walk.later_names))})" if walk.later_names else ""))
        placed = sum(c["doctors"] for c in folded.counties.values())
        nation = (folded.nation or {}).get("doctors")
        if nation:
            print(f"      Σ units {placed:,} doctors vs the national row {nation:,} ({(placed / nation - 1) * 100:+.3f}%)")
        return {
            "vintage": bi(f"의료인력현황 {YEAR} Q{QUARTER_NO} (KOSIS {ORG}/{TABLE})", f"의료인력현황 {YEAR}년 {QUARTER_NO}분기 (KOSIS {ORG}/{TABLE})"),
            "_files": [TREE_FILE, FILE],
            "year": YEAR, "quarter": QUARTER_NO, "as_of": AS_OF, "units": total,
            "counties": folded.counties, "states": folded.states, "nation": folded.nation,
            "map": walk.map_note(), "report": folded.summary(),
        }
