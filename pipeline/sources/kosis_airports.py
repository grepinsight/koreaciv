"""Flights, passengers and cargo at each airport in one calendar year, from 한국공항공사 (Korea Airports
Corporation) on KOSIS. The table is monthly and includes 인천, which another operator runs.

process() adds the twelve months of YEAR. An airport with no traffic all year has no row (무안 in 2025).
"""

from __future__ import annotations

from ..core import kosis
from ..core.source import Source, SourceInfo
from ..core.text import bi
from ._licences import KOSIS_GUIDE

YEAR = 2025
ORG, TABLE = "381", "DT_920005_B001"
FILE = f"airports_{YEAR}.csv"
DIRECTION_CLASS, BOTH_WAYS = "B", "B01"
TOTAL_ROW = "합계"
# A fragment of each item's column label → key.
ITEMS = {"운항": "flights", "여객": "passengers", "화물": "cargo_tons"}


def yearly(grid: kosis.Grid, year: int = YEAR) -> dict[str, dict[str, int]]:
    """Airport name → {flights, passengers, cargo_tons}, each the sum over the months of `year`."""
    cols = {}
    for label, key in ITEMS.items():
        cols[key] = [k for k, (period, item) in enumerate(grid.columns) if period.startswith(f"{year}.") and label in item]
        if len(cols[key]) != 12:
            raise ValueError(f"KOSIS {ORG}/{TABLE}: {len(cols[key])} monthly '{label}' columns for {year}, expected 12")
    return {labels[0]: {key: round(sum(values[c] or 0 for c in cs)) for key, cs in cols.items()}
            for labels, values in grid.rows}


class KosisAirports(Source):
    info = SourceInfo(
        id="kosis_airports",
        title=bi(f"공항별 통계 (airport statistics), {YEAR}", f"공항별 통계, {YEAR}년"),
        publisher=f"한국공항공사 (Korea Airports Corporation); KOSIS {ORG}/{TABLE}",
        homepage="https://kosis.kr/",
        license=KOSIS_GUIDE,
        description=bi(
            f"Flights, passengers and cargo (tons) at each airport with scheduled traffic in {YEAR}, "
            "arrivals and departures together, domestic and international together, the twelve monthly figures "
            "added up. A passenger is counted at both ends of a domestic flight.",
            f"{YEAR}년에 정기 운항이 있었던 공항별 운항 편수, 여객, 화물(톤)입니다. 도착과 출발, 국내선과 국제선을 합친 "
            "값이며 열두 달 수치를 koreaciv가 합산했습니다. 국내선 여객은 출발 공항과 도착 공항에서 각각 한 번씩 집계됩니다."),
        used_for=[bi("Airports", "공항")],
    )

    def fetch(self, force=False):
        months = tuple(f"{YEAR}{m:02d}" for m in range(1, 13))
        req = kosis.TableRequest(ORG, TABLE, periods=months, keep={DIRECTION_CLASS: (BOTH_WAYS,)})
        kosis.download(self.id, req, FILE, force=force)

    def process(self):
        airports = yearly(kosis.parse_csv((self.raw_dir / FILE).read_bytes()))
        total = airports.pop(TOTAL_ROW)
        print(f"    {len(airports)} airports, {total['passengers'] / 1e6:,.1f} million passengers, "
              f"{total['cargo_tons'] / 1e6:,.2f} million tons of cargo")
        return {
            "vintage": bi(f"{YEAR}, twelve months (KOSIS {ORG}/{TABLE})", f"{YEAR}년 1~12월 합계 (KOSIS {ORG}/{TABLE})"),
            "_files": [FILE],
            "year": YEAR,
            "airports": airports,
            "total": total,
        }
