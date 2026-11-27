"""Wage and salary income by where the earner lives, 2023, from 국세청's year-end tax settlement (근로소득 연말정산).

One KOSIS table lists every 시도 with its 시군구: the number of employees who settled their income tax and
the total pay they reported. Average pay is total pay ÷ employees. It covers employees only: the
self-employed, daily workers and people with no earned income are not in it, so it is not household income.

The table page lists the 시도 only. A 시군구 member is "A" + the 시도's two-digit serial + a serial in
가나다 order; every serial up to SERIALS is offered and the server ignores those it does not know.
"""

from __future__ import annotations

from ..core import kosis
from ..core.source import Source, SourceInfo
from ..core.store import load_interim
from ..core.text import bi
from ._licences import KOSIS_GUIDE
from . import _units

YEAR = 2023
ORG, TABLE = "133", "DT_133001N_4215"
FILE = f"wage_income_{YEAR}.csv"
REGION_CLASS, KIND_CLASS = "A", "B"
TOTAL_PAY = "B01"  # 급여총계
SIDO_SERIALS = range(1, 19)
SERIALS = 45
WON_PER_UNIT = 1_000_000  # 금액 is in 백만원


def read_rows(grid: kosis.Grid):
    earners, pay = grid.column(str(YEAR), "인원"), grid.column(str(YEAR), "금액")
    for labels, values in grid.rows:
        if values[earners] is None or values[pay] is None:
            continue
        yield labels[0], labels[1], {"earners": round(values[earners]), "pay": values[pay] * WON_PER_UNIT}


class NtsIncome(Source):
    needs = ("kr_boundaries",)
    info = SourceInfo(
        id="nts_income",
        title=bi(f"근로소득 연말정산 신고현황, 주소지 (wage income by residence), {YEAR}", f"근로소득 연말정산 신고현황 (주소지), {YEAR}년"),
        publisher=f"국세청 (National Tax Service), 국세통계 4.2.15; KOSIS {ORG}/{TABLE}",
        homepage="https://kosis.kr/",
        license=KOSIS_GUIDE,
        description=bi(
            f"Employees who settled their {YEAR} income tax and the total pay (급여총계) they reported, by the "
            "시군구 where they live. Average pay is total pay divided by employees. Employees only: the self-employed, "
            "daily workers and people without earned income are not counted, so this is not household income.",
            f"{YEAR}년 귀속 근로소득 연말정산을 신고한 근로자 수와 급여총계를 주소지 시군구별로 담은 표입니다. 평균 급여는 "
            "koreaciv가 급여총계를 인원으로 나눈 값입니다. 근로자만 집계하므로 자영업자, 일용근로자, 근로소득이 없는 사람은 "
            "빠져 있고 가구소득이 아닙니다."),
        used_for=[bi("Wage income lens and Explorer column", "근로소득 렌즈와 탐색기 열"), bi("Prosperity advisor", "번영 조언자")],
    )

    def fetch(self, force=False):
        guesses = tuple(f"A{p:02d}{n:02d}" for p in SIDO_SERIALS for n in range(1, SERIALS + 1))
        req = kosis.TableRequest(ORG, TABLE, periods=(str(YEAR),), keep={KIND_CLASS: (TOTAL_PAY,)},
                                 add={REGION_CLASS: guesses})
        kosis.download(self.id, req, FILE, force=force)

    def process(self):
        bounds = load_interim("kr_boundaries")
        placed = _units.place(f"{ORG}/{TABLE}", read_rows(kosis.parse_csv((self.raw_dir / FILE).read_bytes())), bounds)
        print(f"    {placed.report()}")
        nation = placed.nation
        parts = sum(c["earners"] for c in placed.counties.values())
        if nation:
            print(f"    Σ units {parts:,} employees vs the national row {nation['earners']:,} "
                  f"({(parts / nation['earners'] - 1) * 100:+.2f}%; the national row also holds employees with no address in a 시군구)")
        return {
            "vintage": bi(f"국세청 근로소득 연말정산 {YEAR} (KOSIS {ORG}/{TABLE})", f"국세청 근로소득 연말정산 {YEAR}년 (KOSIS {ORG}/{TABLE})"),
            "_files": [FILE],
            "year": YEAR,
            "counties": placed.counties,
            "states": placed.states,
            "nation": nation,
        }
