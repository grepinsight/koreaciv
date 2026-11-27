"""Wage and salary income by where the earner lives, 2023, from 국세청's year-end tax settlement (근로소득 연말정산).

One KOSIS table lists every 시도 with its 시군구. Two of its rows are used:

* 급여총계: everyone whose employer filed a settlement (인원) and all the pay reported for them (금액),
  non-taxable allowances included;
* 과세대상근로소득(총급여): the taxable part of that pay, and the people who had any.

Average pay is 총급여 ÷ the people who settled (the 인원 of the 급여총계 row). That is the figure 국세청 and
the press call 1인당 평균 총급여: it reproduces the published 4,213만 for the nation in 2022, and 7,440만 for
강남구, 2,524만 for 부산 중구 and 3,828만 for the nation in 2020 (checked against this table on 2026-11-27).
Two near misses give other numbers from the same table: 급여총계 ÷ 인원 counts non-taxable pay and reads
about 2% higher for 2023, and 총급여 ÷ the 인원 of its own row leaves out the settlers with no taxable pay and
reads 0.1% to 0.7% higher.

It covers employees only: the self-employed, daily workers and people with no earned income are not in it, so
it is not household income. The table's footnote adds that people hired or leaving during the year are
counted with the part of the year they worked, and that a person with two employers can be counted twice.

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
FILE = f"wage_settlement_{YEAR}.csv"
REGION_CLASS, KIND_CLASS = "A", "B"
ALL_PAY, TAXABLE_PAY = "B01", "B02"
ROWS = {"급여총계": ("earners", "gross_pay"), "과세대상근로소득(총급여)": ("taxable_earners", "pay")}  # row → (인원, 금액) keys
SIDO_SERIALS = range(1, 19)
SERIALS = 45
WON_PER_UNIT = 1_000_000  # 금액 is in 백만원


def read_rows(grid: kosis.Grid):
    """(시도, 시군구, {earners, gross_pay, taxable_earners, pay}) per region: `earners` everyone who settled,
    `pay` their 총급여 in won. A region missing either row, or a number in one, is left out."""
    people, money = grid.column(str(YEAR), "인원"), grid.column(str(YEAR), "금액")
    regions: dict[tuple[str, str], dict] = {}
    for labels, values in grid.rows:
        keys = ROWS.get(labels[2])
        if keys is None or values[people] is None or values[money] is None:
            continue
        rec = regions.setdefault((labels[0], labels[1]), {})
        rec[keys[0]], rec[keys[1]] = round(values[people]), values[money] * WON_PER_UNIT
    for (sido, unit), rec in regions.items():
        if len(rec) == 2 * len(ROWS):
            yield sido, unit, rec


def average_pay(rec: dict | None) -> float | None:
    """1인당 평균 총급여 in won: 총급여 ÷ everyone who settled."""
    return rec["pay"] / rec["earners"] if rec and rec.get("earners") else None


class NtsIncome(Source):
    needs = ("kr_boundaries",)
    info = SourceInfo(
        id="nts_income",
        title=bi(f"근로소득 연말정산 신고현황, 주소지 (wage income by residence), {YEAR}", f"근로소득 연말정산 신고현황 (주소지), {YEAR}년"),
        publisher=f"국세청 (National Tax Service), 국세통계 4.2.15; KOSIS {ORG}/{TABLE}",
        homepage="https://kosis.kr/",
        license=KOSIS_GUIDE,
        description=bi(
            f"Employees whose {YEAR} income tax was settled at year end, and their taxable pay (총급여, "
            "과세대상근로소득), by the 시군구 where they live. Average pay is 총급여 divided by everyone who settled, the "
            "figure 국세청 reports as 1인당 평균 총급여; non-taxable allowances are not in it. Employees only: the "
            "self-employed, daily workers and people without earned income are not counted, so this is not household "
            "income. People who worked part of the year are counted with what they earned in it.",
            f"{YEAR}년 귀속 근로소득 연말정산 신고 인원과 총급여(과세대상근로소득)를 주소지 시군구별로 담은 표입니다. 평균 "
            "급여는 koreaciv가 총급여를 연말정산 신고 인원으로 나눈 값으로, 국세청이 1인당 평균 총급여로 발표하는 수치와 같은 "
            "방식입니다. 비과세소득은 들어가지 않습니다. 근로자만 집계하므로 자영업자, 일용근로자, 근로소득이 없는 사람은 "
            "빠져 있고 가구소득이 아닙니다. 한 해의 일부만 일한 사람은 그 기간에 받은 급여로 집계됩니다."),
        used_for=[bi("Wage income lens and Explorer column", "근로소득 렌즈와 탐색기 열"), bi("Prosperity advisor", "번영 조언자")],
    )

    def fetch(self, force=False):
        guesses = tuple(f"A{p:02d}{n:02d}" for p in SIDO_SERIALS for n in range(1, SERIALS + 1))
        req = kosis.TableRequest(ORG, TABLE, periods=(str(YEAR),), keep={KIND_CLASS: (ALL_PAY, TAXABLE_PAY)},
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
        if nation:
            print(f"    national 1인당 평균 총급여 {average_pay(nation) / 10_000:,.1f}만 원 "
                  f"(급여총계 ÷ 인원 would give {nation['gross_pay'] / nation['earners'] / 10_000:,.1f}만, 총급여 ÷ its own "
                  f"인원 {nation['pay'] / nation['taxable_earners'] / 10_000:,.1f}만)")
        return {
            "vintage": bi(f"국세청 근로소득 연말정산 {YEAR} (KOSIS {ORG}/{TABLE})", f"국세청 근로소득 연말정산 {YEAR}년 (KOSIS {ORG}/{TABLE})"),
            "_files": [FILE],
            "year": YEAR,
            "counties": placed.counties,
            "states": placed.states,
            "nation": nation,
        }
