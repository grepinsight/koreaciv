"""재정자립도 (fiscal independence) of every local government, from the e-지방지표 table on KOSIS.

The share of a local government's general-account budget that it raises itself: (지방세 + 세외수입) ÷ budget,
on the original budget (당초예산) of the year. 행정안전부 computes it; Statistics Korea republishes it as
101/DT_1YL20921. The table carries two series since the 2014 change of revenue headings; the one after the
change (세입과목개편후) is the figure 행정안전부 has headlined since, and is the one used.

Only a body with its own budget has a figure. 세종 is a single-tier city, so its figure sits on the 시도 row
and the crosswalk gives it to the one unit. 제주시 and 서귀포시 are administrative cities (행정시) inside the
single-tier 제주특별자치도 and have no budget: they get no value, and NO_BUDGET says why.

The table's member list is on the 2026-07 map (전남광주통합특별시, the four new 인천 구). The budget of YEAR was
drawn up before that map took effect, so the figures are still those of the 2025 units, and the new 구 have none.
"""

from __future__ import annotations

from ..core import kosis
from ..core.source import Source, SourceInfo
from ..core.store import load_interim
from ..core.text import bi
from ._crosswalk import Crosswalk, read_rows
from ._licences import KOSIS_GUIDE

YEAR = 2026
ORG, TABLE = "101", "DT_1YL20921"
REGION_CLASS = "SGG"
AFTER_REFORM, BEFORE_REFORM = "T20", "T10"
ITEMS = {AFTER_REFORM: "rate", BEFORE_REFORM: "rate_old_headings"}
TREE_FILE, FILE, NOTE_FILE = "members.json", f"fiscal_{YEAR}.csv", "note.txt"
# Units of the map with no budget of their own, by design: geoid → name.
NO_BUDGET = {"50110": "제주시", "50130": "서귀포시"}
# What the table's footnote must still say for the description to hold.
DEFINITION = "재정자립도: 일반회계의 세입중 지방세와 세외수입의 비율"
BASIS = "산정기준: 일반회계, 당초예산"


def records(grid: kosis.Grid) -> dict[str, dict]:
    """Region member id → {rate, rate_old_headings} in percent. KOSIS writes "-" (read as 0) for a body
    without a figure and no budget is 0% self-raised, so a rate of 0 is a row without a figure."""
    out = {}
    for member, _, values in read_rows(grid, REGION_CLASS):
        rec = {key: values.get(item) for item, key in ITEMS.items()}
        if rec["rate"]:
            out[member] = rec
    return out


class KosisFiscal(Source):
    needs = ("kr_boundaries",)
    info = SourceInfo(
        id="kosis_fiscal",
        title=bi(f"재정자립도 (fiscal independence of local governments), {YEAR}", f"재정자립도, {YEAR}년"),
        publisher=f"행정안전부 (Ministry of the Interior and Safety), republished by 통계청 e-지방지표; KOSIS {ORG}/{TABLE}",
        homepage="https://kosis.kr/",
        license=KOSIS_GUIDE,
        description=bi(
            f"The share of each local government's {YEAR} general-account budget that comes from its own local "
            "taxes and non-tax revenue, on the original budget, after the 2014 change of revenue headings. The rest "
            "comes from the national government and the 시도. A body without a budget of its own has no figure: "
            "Jeju-si and Seogwipo-si are administrative cities of the single-tier Jeju province.",
            f"지방자치단체의 {YEAR}년 일반회계 예산 가운데 지방세와 세외수입이 차지하는 비율입니다. 당초예산 기준이며 "
            "2014년 세입과목 개편 후 기준입니다. 나머지는 국가와 시도에서 받는 재원입니다. 자체 예산이 없는 곳은 수치가 "
            "없습니다. 제주시와 서귀포시는 단층제인 제주특별자치도의 행정시입니다."),
        used_for=[bi("Fiscal independence lens and Explorer column", "재정자립도 렌즈와 탐색기 열")],
    )

    def fetch(self, force=False):
        tree = kosis.download_tree(self.id, ORG, TABLE, TREE_FILE, force=force)
        members = tuple(m.id for m in kosis.load_tree(tree) if m.class_id == REGION_CLASS)
        req = kosis.TableRequest(ORG, TABLE, periods=(str(YEAR),), items=tuple(ITEMS), add={REGION_CLASS: members},
                                 codes=True)
        kosis.download(self.id, req, FILE, force=force)
        kosis.download_note(self.id, ORG, TABLE, NOTE_FILE, force=force)

    def process(self):
        bounds = load_interim("kr_boundaries")
        total = len(bounds["counties"])
        note = kosis.squash((self.raw_dir / NOTE_FILE).read_text())
        for sentence in (DEFINITION, BASIS):
            if kosis.squash(sentence) not in note:
                raise ValueError(f"KOSIS {ORG}/{TABLE}: the table's footnote no longer says {sentence!r}")
        members = [m for m in kosis.load_tree(self.raw_dir / TREE_FILE) if m.class_id == REGION_CLASS]
        walk = Crosswalk(members, bounds)
        folded = walk.fold(records(kosis.parse_csv((self.raw_dir / FILE).read_bytes())), combine_parts=False)
        print(f"    {folded.report(f'KOSIS {ORG}/{TABLE}', total)}")
        print(f"      map {walk.edition} (later names: {', '.join(sorted(walk.later_names))})")
        unexpected = sorted(set(NO_BUDGET) & set(folded.counties))
        if unexpected:
            raise ValueError(f"KOSIS {ORG}/{TABLE}: a figure for {unexpected}, which NO_BUDGET says have no budget")
        return {
            "vintage": bi(f"재정자립도 {YEAR}, original budget (KOSIS {ORG}/{TABLE})", f"재정자립도 {YEAR}년, 당초예산 (KOSIS {ORG}/{TABLE})"),
            "_files": [TREE_FILE, FILE, NOTE_FILE],
            "year": YEAR, "units": total,
            "counties": folded.counties, "states": folded.states, "nation": folded.nation,
            "no_budget": NO_BUDGET, "map": walk.map_note(), "report": folded.summary(),
        }
