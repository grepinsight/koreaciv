"""Cargo handled by each trade port (무역항) in one calendar year, from the port cargo table of
해양수산부 (the Ministry of Oceans and Fisheries) on KOSIS.

The table is monthly, in revenue tons (R/T), for 30 ports by name plus 기타 (all other ports together):
Korea designates 31 trade ports, and 서울항 has no row of its own. process()
adds the twelve months of YEAR: all cargo, the part to and from abroad, the part between Korean ports
(연안), and imports and exports (the inbound and outbound rows less their coastal cargo).
"""

from __future__ import annotations

from ..core import kosis
from ..core.source import Source, SourceInfo
from ..core.text import bi
from ._licences import KOSIS_GUIDE

YEAR = 2025
ORG, TABLE = "146", "DT_MLTM_1310"
FILE = f"port_cargo_{YEAR}.csv"
CARGO_CLASS, DIRECTION_CLASS = "13101114673B", "13101114673C"
ALL_CARGO = "13102114673B.01"
# Item id → the column label it prints as.
ITEMS = {"13103114673T.0001": "계", "13103114673T.0003": "수출입계", "13103114673T.0002": "연안"}
TOTAL_ROW, OTHER_ROW = "총계", "기타"
ALL, IMPORT, EXPORT = "전체", "수입", "수출"


def yearly(grid: kosis.Grid, year: int = YEAR) -> dict[str, dict[str, int]]:
    """Port name → {tons, foreign, coastal, imports, exports}, each the sum over the months of `year`."""
    def column_sum(values, label):
        cols = [k for k, (period, item) in enumerate(grid.columns) if period.startswith(f"{year}.") and item == label]
        if len(cols) != 12:
            raise ValueError(f"KOSIS {ORG}/{TABLE}: {len(cols)} monthly '{label}' columns for {year}, expected 12")
        return round(sum(values[c] or 0 for c in cols))

    out: dict[str, dict[str, int]] = {}
    for (port, _cargo, direction), values in grid.rows:
        row = out.setdefault(port, {})
        if direction == ALL:
            row.update(tons=column_sum(values, "계"), foreign=column_sum(values, "수출입계"),
                       coastal=column_sum(values, "연안"))
        elif direction in (IMPORT, EXPORT):
            # An inbound or outbound row counts coastal cargo too; without it, what is left crossed the border.
            row["imports" if direction == IMPORT else "exports"] = column_sum(values, "계") - column_sum(values, "연안")
    return out


class KosisPorts(Source):
    info = SourceInfo(
        id="kosis_ports",
        title=bi(f"외내항 품목별 화물 입출항현황 (port cargo by port), {YEAR}", f"외내항 품목별 화물 입출항현황, {YEAR}년"),
        publisher=f"해양수산부 (Ministry of Oceans and Fisheries); KOSIS {ORG}/{TABLE}",
        homepage="https://kosis.kr/",
        license=KOSIS_GUIDE,
        description=bi(
            f"Cargo through each of the 30 trade ports the table lists by name in {YEAR}, in revenue tons (R/T, the unit port "
            "dues are charged on: a ton of weight or a cubic metre of volume, whichever is larger), the twelve "
            "monthly figures added up. Foreign cargo is imports plus exports; coastal cargo moves between Korean ports.",
            f"표에 이름이 실린 무역항 30곳의 {YEAR}년 화물 처리량입니다. 단위는 운임톤(R/T)으로, 항만 사용료를 매기는 "
            "단위이며 무게 1톤과 부피 1세제곱미터 가운데 큰 쪽을 씁니다. 열두 달 수치를 koreaciv가 합산했습니다. "
            "외항 화물은 수입과 수출의 합이고 연안 화물은 국내 항만 사이를 오가는 화물입니다."),
        used_for=[bi("Ports", "항만")],
    )

    def fetch(self, force=False):
        months = tuple(f"{YEAR}{m:02d}" for m in range(1, 13))
        req = kosis.TableRequest(ORG, TABLE, periods=months, items=tuple(ITEMS), keep={CARGO_CLASS: (ALL_CARGO,)})
        kosis.download(self.id, req, FILE, force=force)

    def process(self):
        ports = yearly(kosis.parse_csv((self.raw_dir / FILE).read_bytes()))
        total = ports.pop(TOTAL_ROW)
        other = ports.pop(OTHER_ROW, None)
        named = sum(p["tons"] for p in ports.values())
        print(f"    {len(ports)} ports, {named / 1e6:,.0f} million R/T; national total {total['tons'] / 1e6:,.0f} million "
              f"({(other or {}).get('tons', 0) / 1e6:,.1f} million at other ports)")
        return {
            "vintage": bi(f"{YEAR}, twelve months (KOSIS {ORG}/{TABLE})", f"{YEAR}년 1~12월 합계 (KOSIS {ORG}/{TABLE})"),
            "_files": [FILE],
            "year": YEAR,
            "unit": "R/T",
            "ports": ports,
            "other": other,
            "total": total,
        }
