"""People in farm households by their main field of work, 2025, from 농림어업총조사 (the census of agriculture,
forestry and fisheries, every five years).

The economic census behind the other worker counts (kosis_economic_census) hardly sees farming, because a
family farm is not an establishment. This census counts the people: members of farm households aged 15 and over,
by whether their main work is farming, forestry or fishing.

The table lists 전국, then each 시도 followed by its 시군구, by name only. Each 시군구 row is placed by the 시도
row above it and joined to the admin table by name inside that 시도.
"""

from __future__ import annotations

from ..core import kosis
from ..core.source import Source, SourceInfo
from ..core.store import load_interim
from ..core.text import bi
from ._licences import KOSIS_GUIDE

YEAR = 2025
ORG, TABLE = "101", "DT_1AG25204"
FILE = f"farm_work_{YEAR}.csv"
REGION_CLASS, TRAIT_CLASS = "A", "B"
ALL_TRAITS = "000"  # 계: every age band together
# The page's default regions also hold 동부, 읍부 and 면부 (urban and rural totals): only 전국 and the 17 시도 are kept.
SIDO_IDS = ("00", "11", "21", "22", "23", "24", "25", "26", "29", "31", "32", "33", "34", "35", "36", "37", "38", "39")
NATION_ROW = "전국"
# Item id → (key, a fragment of its column label).
ITEMS = {
    "T00": ("members_15_plus", "15세 이상 농가 인구:계"),
    "T03": ("farming", "농업_소계"),
    "T06": ("forestry", "임업_소계"),
    "T09": ("fishing", "어업_소계"),
}


def read_rows(grid: kosis.Grid) -> list[tuple[str, dict[str, int | None]]]:
    cols = {key: grid.column(str(YEAR), label) for key, label in ITEMS.values()}
    return [(labels[0], {key: (round(values[c]) if values[c] is not None else None) for key, c in cols.items()})
            for labels, values in grid.rows]


class KosisFarm(Source):
    needs = ("kr_boundaries",)
    info = SourceInfo(
        id="kosis_farm",
        title=bi(f"농림어업총조사 (census of agriculture, forestry and fisheries), {YEAR}: farm-household members by main work",
                 f"농림어업총조사 {YEAR}년: 주종사 분야별 농가 인구"),
        publisher=f"통계청 (Statistics Korea); KOSIS {ORG}/{TABLE}",
        homepage="https://kosis.kr/",
        license=KOSIS_GUIDE,
        description=bi(
            f"Members of farm households aged 15 and over in {YEAR}, by the field they mainly work in "
            "(farming, forestry, fishing), for every 시군구, counted where the household lives. Fishing households "
            "are a separate part of the census and are not in this table.",
            f"{YEAR}년 농가의 15세 이상 가구원을 주로 종사하는 분야(농업, 임업, 어업)별로 나눈 표이며 모든 시군구의 "
            "가구 거주지 기준입니다. 어가는 총조사의 별도 부문이라 이 표에 없습니다."),
        used_for=[bi("The Granary district of City View, which counts the people who farm",
                     "도시 보기의 곡창 지구: 농림어업에 종사하는 사람 수"),
                  bi("Farm workers per 1,000 residents in city and 시도 panels",
                     "도시와 시도 패널의 인구 1,000명당 농림어업 종사자")],
    )

    def fetch(self, force=False):
        units = tuple(code for fips in kosis.KOSTAT_SIDO for code in kosis.unit_code_candidates(fips))
        req = kosis.TableRequest(
            ORG, TABLE, periods=(str(YEAR),), items=tuple(ITEMS),
            keep={REGION_CLASS: SIDO_IDS, TRAIT_CLASS: (ALL_TRAITS,)}, add={REGION_CLASS: units},
        )
        kosis.download(self.id, req, FILE, force=force)

    def process(self):
        bounds = load_interim("kr_boundaries")
        state_code = {s["name"]: s["fips"] for s in bounds["states"]}
        rows = read_rows(kosis.parse_csv((self.raw_dir / FILE).read_bytes()))
        groups = kosis.split_by_parent(rows, lambda r: r[0], set(state_code))

        top = dict(groups.pop(""))
        m = kosis.match_names(f"{ORG}/{TABLE} 시도", list(top), state_code, ignore=(NATION_ROW,))
        print(f"    {m.report()}")
        states = {fips: top[name] for name, fips in m.codes.items()}

        counties: dict[str, dict] = {}
        matched = unplaced = 0
        problems = []
        for sido, below in groups.items():
            fips = state_code[sido]
            known = {c["name"]: c["geoid"] for c in bounds["counties"] if c["state_fips"] == fips}
            # 세종 has no 시군구 below it in the table: its one unit is the 시도 row itself.
            if not below and len(known) == 1:
                counties[next(iter(known.values()))] = states[fips]
                matched += 1
                continue
            m = kosis.match_names(sido, [name for name, _ in below], known)
            matched += len(m.codes)
            unplaced += len(m.unmatched)
            if m.unmatched or m.missing:
                problems.append(m.report())
            values = dict(below)
            for name, geoid in m.codes.items():
                counties[geoid] = values[name]
        print(f"    {ORG}/{TABLE} 시군구, by 시도 and name: {matched} of {len(bounds['counties'])} units matched, "
              f"{unplaced} rows not matched")
        for line in problems:
            print(f"      {line}")
        for fips, s in states.items():
            parts = sum(c["farming"] or 0 for g, c in counties.items() if g[:2] == fips)
            if s["farming"] and abs(parts / s["farming"] - 1) > 0.001:
                print(f"      시도 {fips}: Σ units farming {parts:,} vs its own row {s['farming']:,}")
        return {
            "vintage": bi(f"농림어업총조사 {YEAR} (KOSIS {ORG}/{TABLE})", f"농림어업총조사 {YEAR}년 (KOSIS {ORG}/{TABLE})"),
            "_files": [FILE],
            "year": YEAR,
            "counties": counties,
            "states": states,
            "nation": top[NATION_ROW],
        }
