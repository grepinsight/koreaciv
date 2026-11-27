"""Health behaviour by 시군구 from 질병관리청's 지역사회건강조사 (Korea Community Health Survey), 2025.

Every public health centre (보건소) interviews about 900 adults aged 19 and over each year, so each figure is
a survey estimate and the table publishes its standard error beside it. One KOSIS table per indicator
(org 177), all on the same region classification: 시도 > 시군구 > the 일반구 or 보건소 districts of a larger 시.

The crude rate (조율) is used: the share of the adults who live there. The table also carries a rate
standardised to the national age structure (표준화율), kept in the interim for comparison.

A 시 with several 보건소 has a row of its own, which is used as published. Its district rows are never
averaged into a city figure: a survey estimate needs the survey's weights.

The survey states each indicator's definition in the table's footnote. INDICATORS quotes it, with the
standard error of the median 시군구 that the descriptions cite. `process` stops when the footnote no longer
contains the quoted sentence or the downloaded table no longer gives that standard error, so the copy cannot
drift from the data.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass

from ..core import kosis
from ..core.source import Source, SourceInfo
from ..core.store import load_interim
from ..core.text import bi
from ._crosswalk import Crosswalk, read_rows
from ._licences import KOSIS_GUIDE

YEAR = 2025
ORG = "177"
REGION_CLASS = "CHS_CT"
ITEMS = {"N": "respondents", "CR": "rate", "CR_SE": "se", "SR": "std_rate", "SR_SE": "std_se"}
ADULT_FROM = 19
RESPONDENTS = 900  # adults interviewed per 시군구, to the nearest hundred
Z95 = 1.96


@dataclass(frozen=True)
class Indicator:
    key: str
    tbl: str
    definition: str    # the survey's own sentence, as the table's footnote states it
    typical_se: float  # standard error of the crude rate at the median 시군구, in percentage points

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


INDICATORS = [
    Indicator("smoking", "DT_H_SM",
              '평생 일반담배(궐련)를 5갑(100개비) 이상 흡연한 사람으로서 현재 흡연("매일 피움" 또는 "가끔 피움")하는 분율(%)', 1.4),
    Indicator("obesity", "DT_H_OBE_OBE", "자가보고 체질량지수(kg/㎡)가 25 이상인 분율(%)", 1.7),
    Indicator("depression", "DT_H_MENTAL_DEPRESS",
              "최근 1년 동안 연속적으로 2주 이상 일상생활에 지장이 있을 정도의 우울감(슬픔이나 절망감 등)을 경험한 사람의 분율(%)", 0.9),
    Indicator("drinking", "DT_117075_H_DR_HIGH_WH",
              "최근 1년 동안 남자는 한 번의 술자리에서 7잔 이상(또는 맥주 5캔 정도), 여자는 5잔 이상(또는 맥주 3캔 정도)를 주 2회 이상 "
              "음주하는 분율(%)", 1.1),
    Indicator("walking", "DT_H_EX_WALK", "최근 1주일 동안 1회 10분 이상, 1일 30분 이상 걷기를 주 5일 이상 실천한 분율(%)", 1.9),
]
BY_KEY = {i.key: i for i in INDICATORS}


def records(grid: kosis.Grid) -> dict[str, dict]:
    """Region member id → {respondents, rate, se, std_rate, std_se}. A cell KOSIS writes as "-" reads as 0;
    no 시군구 has a rate of zero, so a rate of 0 is a row without a figure and the row is dropped."""
    out = {}
    for member, _, values in read_rows(grid, REGION_CLASS):
        rec = {key: values.get(item) for item, key in ITEMS.items()}
        if rec["rate"]:
            out[member] = rec
    return out


def margin95(se: float) -> float:
    """Half-width of the 95% interval of an estimate with standard error `se`, in the same unit."""
    return Z95 * se


class KdcaHealth(Source):
    needs = ("kr_boundaries",)
    info = SourceInfo(
        id="kdca_health",
        title=bi(f"지역사회건강조사 (Korea Community Health Survey), {YEAR}: smoking, obesity, depression, drinking and walking by 시군구",
                 f"지역사회건강조사 {YEAR}년: 시군구별 흡연, 비만, 우울감, 음주, 걷기"),
        publisher=f"질병관리청 (Korea Disease Control and Prevention Agency); KOSIS {ORG}/" + f", {ORG}/".join(i.tbl for i in INDICATORS),
        homepage="https://kosis.kr/",
        license=KOSIS_GUIDE,
        description=bi(
            f"The {YEAR} round of the yearly health interview survey run by every public health centre: about 900 "
            f"adults aged {ADULT_FROM} and over per 시군구, answering for themselves. Five indicators are taken, each "
            "with the crude rate, its standard error and the number of respondents. Height and weight are "
            "self-reported. A figure is an estimate from a sample, not a count.",
            f"전국 보건소가 해마다 실시하는 건강 면접조사의 {YEAR}년 결과입니다. 시군구마다 만 {ADULT_FROM}세 이상 성인 "
            "약 900명이 본인에 대해 답합니다. 다섯 지표의 조율, 조율의 표준오차, 응답자 수를 가져왔습니다. 키와 몸무게는 "
            "본인이 답한 값입니다. 수치는 표본에서 추정한 값이며 전수 집계가 아닙니다."),
        used_for=[bi("Health lenses: current smoking, obesity, depressive mood", "건강 렌즈: 현재흡연율, 비만율, 우울감 경험률"),
                  bi("Explorer columns: high-risk drinking and walking", "탐색기 열: 고위험음주율, 걷기 실천율")],
    )

    def fetch(self, force=False):
        for i in INDICATORS:
            tree = kosis.download_tree(self.id, ORG, i.tbl, i.tree_file, force=force)
            members = tuple(m.id for m in kosis.load_tree(tree) if m.class_id == REGION_CLASS)
            req = kosis.TableRequest(ORG, i.tbl, periods=(str(YEAR),), items=tuple(ITEMS), add={REGION_CLASS: members},
                                     codes=True)
            kosis.download(self.id, req, i.file, force=force)
            kosis.download_note(self.id, ORG, i.tbl, i.note_file, force=force)

    def process(self):
        bounds = load_interim("kr_boundaries")
        total = len(bounds["counties"])
        out: dict = {
            "vintage": bi(f"지역사회건강조사 {YEAR} (KOSIS {ORG}/" + f", {ORG}/".join(i.tbl for i in INDICATORS) + ")",
                          f"지역사회건강조사 {YEAR}년 (KOSIS {ORG}/" + f", {ORG}/".join(i.tbl for i in INDICATORS) + ")"),
            "_files": [f for i in INDICATORS for f in (i.tree_file, i.file, i.note_file)],
            "year": YEAR, "units": total, "tables": {i.key: f"{ORG}/{i.tbl}" for i in INDICATORS},
        }
        for i in INDICATORS:
            note = (self.raw_dir / i.note_file).read_text()
            if kosis.squash(i.definition) not in kosis.squash(note):
                raise ValueError(f"{i.ref}: the table's footnote no longer states the quoted definition.\n"
                                 f"  quoted:   {i.definition}\n  footnote: {note}")
            members = [m for m in kosis.load_tree(self.raw_dir / i.tree_file) if m.class_id == REGION_CLASS]
            walk = Crosswalk(members, bounds)
            folded = walk.fold(records(kosis.parse_csv((self.raw_dir / i.file).read_bytes())), combine_parts=False)
            rates = [c["rate"] for c in folded.counties.values()]
            ses = [c["se"] for c in folded.counties.values() if c["se"]]
            people = [c["respondents"] for c in folded.counties.values() if c["respondents"]]
            summary = {"median_rate": statistics.median(rates), "median_se": statistics.median(ses), "max_se": max(ses),
                       "median_respondents": statistics.median(people), "min_respondents": min(people)}
            if round(summary["median_se"], 1) != i.typical_se or round(summary["median_respondents"], -2) != RESPONDENTS:
                raise ValueError(f"{i.ref}: the descriptions cite a standard error of {i.typical_se} and about "
                                 f"{RESPONDENTS} respondents; the table gives {summary['median_se']} and "
                                 f"{summary['median_respondents']:.0f}. Update INDICATORS.")
            print(f"    {folded.report(f'{i.ref} {i.key}', total)}")
            print(f"      map {walk.edition}; median of the units {summary['median_rate']}%; standard error median "
                  f"{summary['median_se']}, largest {summary['max_se']} points; respondents median "
                  f"{summary['median_respondents']:.0f}, fewest {summary['min_respondents']:.0f}")
            out[i.key] = {"counties": folded.counties, "states": folded.states, "definition": i.definition,
                          "summary": summary, "map": walk.map_note(), "report": folded.summary()}
        return out
