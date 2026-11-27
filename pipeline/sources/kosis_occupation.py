"""Employed people by occupation group and 시군구, first half of 2026, from 지역별고용조사 (the regional
employment survey), counted where they live.

The table names its regions "서울 종로구" in the metropolitan cities and by the bare name elsewhere (고성군
is in both 강원 and 경남), and the CSV has no codes. The table page lists every region with its id, whose
first two digits are the KOSTAT 시도 code, in the same order as the CSV: each CSV region is paired with the
page's member at the same position (the names must agree), and that gives its 시도.

세종 is not in that table (it has no 시군구). Its row, and the national one, come from the monthly labour
force survey the regional survey extends (경제활동인구조사, 시도 by occupation), averaged over the same six
months. That table is already on the 2026 map, where 광주 and 전남 are one 시도, so nothing else is taken
from it.

Figures are published in thousands and rounded, so a small 군 has groups of 1 or 2 (thousand) with a
large rounding error; RELIABLE_FROM marks the size from which the mix can be read with some confidence.
"""

from __future__ import annotations

from ..core import kosis
from ..core.source import Source, SourceInfo
from ..core.store import load_interim
from ..core.text import bi
from ._licences import KOSIS_GUIDE
from . import _units

PERIOD, PERIOD_LABEL, PERIOD_LABEL_KO = "202601", "2026 H1", "2026년 상반기"
ORG, TABLE = "101", "DT_1ES3A31S"
FILE = f"occupation_{PERIOD}.csv"
EMPLOYED_ITEM = "T1"
SIDO_TABLE, SIDO_FILE = "DT_1DA7E34S_NEW", f"occupation_sido_{PERIOD}.csv"
SIDO_MONTHS = tuple(f"2026{m:02d}" for m in range(1, 7))  # the months of PERIOD
SIDO_REGION_CLASS, SIDO_GROUP_CLASS = "A", "N"
NATION_ID, SEJONG_ID, SEJONG_FIPS = "00", "29", "36"
# Group id of the 시도 table → key. It splits craft workers (7) from machine operators (8); the 시군구 table adds them.
SIDO_GROUPS = {"00": "total", "05": "professional", "30": "office", "35": "service_sales", "60": "farming",
               "70": "craft", "80": "craft", "90": "labourer"}
PEOPLE_PER_UNIT = 1000
RELIABLE_FROM = 50_000  # employed people: under this, a group is a handful of thousands, each rounded
TOTAL = "total"
# Row label (without its separator dots) → (key, English label). The survey's 8th occupation classification,
# in six published groups.
GROUPS = {
    "관리자, 전문가 및 관련종사자": ("professional", "Managers & professionals"),
    "사무 종사자": ("office", "Office workers"),
    "서비스판매 종사자": ("service_sales", "Service & sales workers"),
    "농림어업 숙련종사자": ("farming", "Skilled farm, forestry & fishery workers"),
    "기능기계조작조립 종사자": ("craft", "Craft workers, machine operators & assemblers"),
    "단순노무 종사자": ("labourer", "Elementary workers (labourers)"),
}
ALL = "계"
SEPARATOR = "\u00b7"
FIPS_OF_KOSTAT = {v: k for k, v in kosis.KOSTAT_SIDO.items()}


def read_regions(grid: kosis.Grid) -> list[tuple[str, dict]]:
    """[(region label, {key: employed people})] in table order."""
    col = grid.column(None, "취업자")
    out: list[tuple[str, dict]] = []
    for labels, values in grid.rows:
        if not out or out[-1][0] != labels[0]:
            out.append((labels[0], {}))
        key = TOTAL if labels[1] == ALL else GROUPS.get(labels[1].replace(SEPARATOR, ""), (None,))[0]
        if key and values[col] is not None:
            out[-1][1][key] = round(values[col] * PEOPLE_PER_UNIT)
    return out


def read_sido_table(grid: kosis.Grid, group_ids: dict[str, str]) -> dict[str, dict]:
    """{region label: {key: employed people}}, each cell the mean of the table's months. `group_ids` is
    the page's {id: label} of the occupation class, which tells the rows apart without their punctuation."""
    key_of = {label: SIDO_GROUPS[i] for i, label in group_ids.items() if i in SIDO_GROUPS}
    out: dict[str, dict] = {}
    for labels, values in grid.rows:
        key = key_of.get(labels[1])
        months = [v for v in values if v is not None]
        if key and months:
            rec = out.setdefault(labels[0], {})
            rec[key] = rec.get(key, 0) + round(sum(months) / len(months) * PEOPLE_PER_UNIT)
    return out


def with_sido(regions: list[tuple[str, dict]], members: dict[str, str]) -> list[tuple[str, str, dict]]:
    """Pair each CSV region with the page's member id at the same position → (시도 code, unit name, values).
    Raises when the two lists disagree: a silent shift would file every later region under the wrong 시도."""
    ids = list(members.items())
    if len(ids) < len(regions):
        raise ValueError(f"{ORG}/{TABLE}: the CSV has {len(regions)} regions, the page lists {len(ids)}")
    by_name: dict[str, list[str]] = {}
    for member_id, name in ids:
        by_name.setdefault(name, []).append(member_id)
    out, used = [], {name: 0 for name in by_name}
    for label, values in regions:
        if label not in by_name or used[label] >= len(by_name[label]):
            raise ValueError(f"{ORG}/{TABLE}: CSV region {label!r} is not among the page's members")
        member_id = by_name[label][used[label]]  # regions sharing a name come in the page's order
        used[label] += 1
        out.append((FIPS_OF_KOSTAT[member_id[:2]], label.split()[-1], values))
    return out


class KosisOccupation(Source):
    needs = ("kr_boundaries",)
    info = SourceInfo(
        id="kosis_occupation",
        title=bi(f"지역별고용조사 (regional employment survey), {PERIOD_LABEL}: employed people by occupation and 시군구",
                 f"지역별고용조사 {PERIOD_LABEL_KO}: 시군구별, 직업별 취업자"),
        publisher=f"통계청 (Statistics Korea); KOSIS {ORG}/{TABLE}, and {ORG}/{SIDO_TABLE} (경제활동인구조사) for 세종 and the nation",
        homepage="https://kosis.kr/",
        license=KOSIS_GUIDE,
        description=bi(
            f"Employed people aged 15 and over in {PERIOD_LABEL} by occupation group (six groups of the 8th "
            "standard classification), counted where they live. A sample survey published in thousands: a small 군's "
            "groups are one or two thousand each, rounded.",
            f"{PERIOD_LABEL_KO} 15세 이상 취업자를 직업 대분류(제8차 한국표준직업분류를 여섯 집단으로 묶은 것)별로 나눈 "
            "표이며 거주지 기준입니다. 천 명 단위로 공표하는 표본조사여서 작은 군에서는 한 집단이 반올림한 천 명이나 2천 명에 "
            "그칩니다."),
        used_for=[bi("Citizens: occupation row", "시민: 직업 행"),
                  bi("Occupation columns in the Explorer", "탐색기의 직업 열")],
    )

    def fetch(self, force=False):
        kosis.download(self.id, kosis.TableRequest(ORG, TABLE, periods=(PERIOD,), items=(EMPLOYED_ITEM,)), FILE, force=force)
        req = kosis.TableRequest(ORG, SIDO_TABLE, periods=SIDO_MONTHS, keep={SIDO_REGION_CLASS: (NATION_ID, SEJONG_ID),
                                                                            SIDO_GROUP_CLASS: tuple(SIDO_GROUPS)})
        kosis.download(self.id, req, SIDO_FILE, force=force)

    def process(self):
        bounds = load_interim("kr_boundaries")
        path = self.raw_dir / FILE
        regions = read_regions(kosis.parse_csv(path.read_bytes()))
        members = kosis.load_meta(path)["classes"][0]["members"]
        state_name = {s["fips"]: s["name"] for s in bounds["states"]}
        rows = [(state_name[fips], unit, values) for fips, unit, values in with_sido(regions, members)]
        placed = _units.place(f"{ORG}/{TABLE}", rows, bounds)
        sido_path = self.raw_dir / SIDO_FILE
        classes = {c["id"]: c["members"] for c in kosis.load_meta(sido_path)["classes"]}
        whole = read_sido_table(kosis.parse_csv(sido_path.read_bytes()), classes[SIDO_GROUP_CLASS])
        nation = whole.get(classes[SIDO_REGION_CLASS][NATION_ID])
        sejong = whole.get(classes[SIDO_REGION_CLASS][SEJONG_ID])
        sejong_unit = [c["geoid"] for c in bounds["counties"] if c["state_fips"] == SEJONG_FIPS]
        if sejong and len(sejong_unit) == 1 and sejong_unit[0] not in placed.counties:
            placed.counties[sejong_unit[0]] = sejong
            placed.missing = [m for m in placed.missing if not m.startswith(state_name[SEJONG_FIPS])]
        print(f"    {placed.report()} (세종 from {ORG}/{SIDO_TABLE})")
        total = sum(c.get(TOTAL, 0) for c in placed.counties.values())
        print(f"    Σ units {total:,} employed people vs the national row {nation[TOTAL]:,} ({(total / nation[TOTAL] - 1) * 100:+.2f}%)")
        return {
            "vintage": bi(f"지역별고용조사 {PERIOD_LABEL} (KOSIS {ORG}/{TABLE}, {ORG}/{SIDO_TABLE})",
                          f"지역별고용조사 {PERIOD_LABEL_KO} (KOSIS {ORG}/{TABLE}, {ORG}/{SIDO_TABLE})"),
            "_files": [FILE, SIDO_FILE],
            "period": PERIOD_LABEL,
            "groups": {key: label for key, label in GROUPS.values()},
            "reliable_from": RELIABLE_FROM,
            "counties": placed.counties,
            "nation": nation,
        }
