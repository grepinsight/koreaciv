"""Homes and households by 시군구 from the 2025 census (인구주택총조사): what kind of home, how old, whether
anyone lives in it, how many live together and whether they own it.

Five KOSIS tables of Statistics Korea, each for every 시군구:

* homes      101/DT_1JU1501  주택의 종류별 주택: homes by type (register census, every home)
* old_homes  101/DT_1JU1521  건축 경과연수별 주택: homes built 20 to 30 years ago, and 30 years ago or more
* vacant     101/DT_1JU1512  미거주 주택(빈집): homes nobody lived in on the census day
* households 101/DT_1JC1505  가구원수별 일반가구: households by size
* tenure     101/DT_1PE2502  점유형태별 일반가구: owner, 전세, 월세 (20% sample)

A table page lists the 시도 only, so the 시군구 members come from the table's member tree. Member ids are
Statistics Korea's codes; rows are joined to units by code (_crosswalk). The tables list a 시 with 일반구 as
one row and its 구 as further rows, which lets `process` check that the parts add up to the city.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..core import kosis
from ..core.source import Source, SourceInfo
from ..core.store import load_interim
from ..core.text import bi
from ._crosswalk import KOSTAT, Crosswalk, read_rows
from ._licences import KOSIS_GUIDE

YEAR = 2025
ORG = "101"
UNIT_LEVEL = 2
OLD_FROM_YEARS = 30
ALL = None  # every member the page lists for a classification


@dataclass(frozen=True)
class HousingTable:
    key: str
    tbl: str
    region: str                       # id of the region classification
    items: dict[str, str]             # item id → output key
    other: dict[str, dict[str, str]]  # other classification id → {member id: suffix of the output key}
    says: str                         # a sentence of the table's footnote that the descriptions rest on
    ptype: str = "Y"

    @property
    def file(self) -> str:
        return f"{self.key}_{YEAR}.csv"

    @property
    def tree_file(self) -> str:
        return f"{self.key}_members.json"

    @property
    def note_file(self) -> str:
        return f"{self.key}_note.txt"

    @property
    def ref(self) -> str:
        return f"KOSIS {ORG}/{self.tbl}"


TABLES = [
    HousingTable("homes", "DT_1JU1501", "A", {"T10": "total", "T20": "detached", "T30": "apartment",
                                               "T40": "rowhouse", "T50": "multiplex", "T60": "in_nonresidential"}, {},
                 "주택을 대상으로 집계. 미거주 주택(빈집)* 포함"),
    HousingTable("old_homes", "DT_1JU1521", "SGG", {"T00": ""}, {"B": {"90": "years_20_29", "130": "years_30_plus"}},
                 "건축 경과연수 20년 이상 주택을 대상으로 집계"),
    HousingTable("vacant", "DT_1JU1512", "A", {"T000": ""}, {"B": {"00": "vacant", "20": "vacant_apartment"}},
                 "미거주 주택(빈집)은 11월 1일 기준 사람이 살지 않는 주택을 말하며"),
    HousingTable("households", "DT_1JC1505", "A", {"T00": ""}, {"B": {"0": "total", "1": "one_person"}},
                 "집단가구(6인 이상 비친족 가구, 집단시설가구(기숙사, 사회시설 등)) 및 외국인가구 제외"),
    HousingTable("tenure", "DT_1PE2502", "A", {"T10": "total", "T11": "owned", "T12": "jeonse", "T13": "monthly_deposit",
                                                "T14": "monthly_no_deposit", "T15": "sagulse", "T16": "free"},
                 {"H": {"00": ""}}, "주택은 단독주택, 아파트, 연립주택, 다세대주택, 비주거용 건물 내 주택을 의미함",
                 ptype="F"),
]
BY_KEY = {t.key: t for t in TABLES}


def records(t: HousingTable, grid: kosis.Grid) -> dict[str, dict]:
    """Region member id → {output key: count}. An output key is the item's key joined with the suffix of the
    row's other member ("" on either side drops out)."""
    out: dict[str, dict] = {}
    for member, others, values in read_rows(grid, t.region):
        suffixes = [t.other[cls].get(m) for cls, m in zip(t.other, others)]
        if any(s is None for s in suffixes):
            continue
        rec = out.setdefault(member, {})
        for item, key in t.items.items():
            name = "_".join(x for x in (key, *suffixes) if x)
            rec[name] = round(values[item]) if values.get(item) is not None else None
    return out


class KosisHousing(Source):
    needs = ("kr_boundaries",)
    info = SourceInfo(
        id="kosis_housing",
        title=bi(f"인구주택총조사 (population and housing census), {YEAR}: homes and households by 시군구",
                 f"인구주택총조사 {YEAR}년: 시군구별 주택과 가구"),
        publisher=f"통계청 (Statistics Korea); KOSIS {ORG}/" + f", {ORG}/".join(t.tbl for t in TABLES),
        homepage="https://kosis.kr/",
        license=KOSIS_GUIDE,
        description=bi(
            f"Five tables of the {YEAR} census for every 시군구: homes by type, homes by years since they were "
            "built, homes nobody lived in on the census day (1 November), households by size, and households by "
            "whether they own or rent. The first four come from the register census, which counts every home and "
            "household; the tenure table is a 20% sample. A home (주택) is one of the five kinds the census lists "
            "(단독주택, 아파트, 연립주택, 다세대주택, 비주거용 건물 내 주택); 오피스텔 and other 주택 이외의 거처 are not "
            "homes. Each description rests on the table's own footnote, kept beside the download.",
            f"{YEAR}년 인구주택총조사의 시군구별 표 다섯 개입니다. 주택의 종류별 주택, 건축 경과연수별 주택, 조사 "
            "기준일(11월 1일)에 사람이 살지 않은 주택(빈집), 가구원수별 일반가구, 점유형태별 일반가구를 담고 있습니다. "
            "앞의 네 표는 모든 주택과 가구를 세는 등록센서스 결과이고 점유형태 표는 20% 표본 결과입니다. 주택은 "
            "총조사가 꼽는 다섯 종류(단독주택, 아파트, 연립주택, 다세대주택, 비주거용 건물 내 주택)이며 오피스텔 등 주택 "
            "이외의 거처는 주택이 아닙니다. 각 설명은 내려받은 자료와 함께 보관한 표의 주석을 근거로 합니다."),
        used_for=[bi("Housing lenses: apartments, one-person households, vacant homes, old homes, home ownership",
                     "주거 렌즈: 아파트, 1인 가구, 빈집, 노후주택, 자가 점유"),
                  bi("Explorer columns: 전세 and 월세 shares", "탐색기 열: 전세, 월세 비율")],
    )

    def fetch(self, force=False):
        for t in TABLES:
            tree = kosis.download_tree(self.id, ORG, t.tbl, t.tree_file, force=force)
            units = tuple(m.id for m in kosis.load_tree(tree) if m.class_id == t.region and m.level == UNIT_LEVEL)
            req = kosis.TableRequest(ORG, t.tbl, periods=(str(YEAR),), items=tuple(t.items),
                                     keep={cls: tuple(members) for cls, members in t.other.items()},
                                     add={t.region: units}, ptype=t.ptype, codes=True)
            kosis.download(self.id, req, t.file, force=force)
            kosis.download_note(self.id, ORG, t.tbl, t.note_file, force=force)

    def process(self):
        bounds = load_interim("kr_boundaries")
        total = len(bounds["counties"])
        out: dict = {
            "vintage": bi(f"인구주택총조사 {YEAR} (KOSIS {ORG}/" + f", {ORG}/".join(t.tbl for t in TABLES) + ")",
                          f"인구주택총조사 {YEAR}년 (KOSIS {ORG}/" + f", {ORG}/".join(t.tbl for t in TABLES) + ")"),
            "_files": [f for t in TABLES for f in (t.tree_file, t.file, t.note_file)],
            "year": YEAR, "units": total, "tables": {t.key: f"{ORG}/{t.tbl}" for t in TABLES},
        }
        for t in TABLES:
            note = (self.raw_dir / t.note_file).read_text()
            if kosis.squash(t.says) not in kosis.squash(note):
                raise ValueError(f"{t.ref}: the table's footnote no longer says what the descriptions rest on.\n"
                                 f"  expected: {t.says}\n  footnote: {note}")
            members = [m for m in kosis.load_tree(self.raw_dir / t.tree_file) if m.class_id == t.region]
            walk = Crosswalk(members, bounds, scheme=KOSTAT)
            folded = walk.fold(records(t, kosis.parse_csv((self.raw_dir / t.file).read_bytes())), combine_parts=True)
            print(f"    {folded.report(f'{t.ref} {t.key}', total)}")
            print(f"      map {walk.edition}" + (f" (later names: {', '.join(sorted(walk.later_names))})" if walk.later_names else ""))
            first = next(iter(folded.nation or {}), None)
            if first and folded.nation.get(first):
                parts = sum(c.get(first) or 0 for c in folded.counties.values())
                print(f"      Σ units {first} {parts:,} vs the national row {folded.nation[first]:,} "
                      f"({(parts / folded.nation[first] - 1) * 100:+.3f}%)")
            out[t.key] = {"counties": folded.counties, "states": folded.states, "nation": folded.nation,
                          "map": walk.map_note(), "report": folded.summary()}
        return out
