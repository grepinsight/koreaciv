"""Station ridership published by the metro operators outside the Seoul card system, as file datasets on
data.go.kr: 부산교통공사, 대구교통공사, 광주교통공사, 대전교통공사, 인천교통공사 and 용인경전철.

Every file has its own layout, grain and period. Each one has a reader here that returns the same thing:
boardings and alightings per station summed over the file's whole months, with the first and last day of
those months. The year of a file that carries none inside (부산, 대구, 대전) is the one its dataset page
states; the reader checks what it can (부산's daily averages must divide its totals by that year's days).
"""

from __future__ import annotations

import csv
import io
from calendar import monthrange
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from typing import Callable

from ..core import datagokr
from ..core.source import Source, SourceInfo
from ..core.text import bi
from ._licences import NO_RESTRICTION

ENCODING = "cp949"
ON, OFF = "승차", "하차"


def _rows(raw: bytes) -> list[list[str]]:
    return [[c.strip() for c in r] for r in csv.reader(io.StringIO(raw.decode(ENCODING))) if r]


def _int(cell: str) -> int:
    return int(float(cell.replace(",", "") or 0))


def _period(first: date, last: date) -> dict:
    return {"from": first.isoformat(), "to": last.isoformat(), "days": (last - first).days + 1}


def whole_months(days: set[date]) -> tuple[date, date]:
    """(first day, last day) of the longest run of complete calendar months that ends with the newest
    complete month: a month counts only when every one of its days is present."""
    months = sorted({(d.year, d.month) for d in days})
    full = [ym for ym in months if all(date(*ym, n) in days for n in range(1, monthrange(*ym)[1] + 1))]
    if not full:
        raise ValueError("no complete month in the file")
    run = [full[-1]]
    for ym in reversed(full[:-1]):
        nxt = (run[0][0], run[0][1] - 1) if run[0][1] > 1 else (run[0][0] - 1, 12)
        if ym != nxt:
            break
        run.insert(0, ym)
    return date(*run[0], 1), date(*run[-1], monthrange(*run[-1])[1])


def _result(acc: dict, first: date, last: date) -> dict:
    return {"period": _period(first, last),
            "counts": [{"line": line, "station": station, "on": on, "off": off} for (line, station), (on, off) in sorted(acc.items())]}


def read_busan(rows: list[list[str]], year: int) -> dict:
    """호선, 역명, 승차(명), 승차 일평균(명), 하차(명), 하차 일평균(명), ...: one row per line and station, a year's totals."""
    days = (date(year, 12, 31) - date(year, 1, 1)).days + 1
    acc = {}
    for r in rows[1:]:
        on, on_daily, off = _int(r[2]), _int(r[3]), _int(r[4])
        # The published daily average is rounded to a whole rider: half a rider either way.
        if on_daily and abs(on / on_daily - days) > days * 0.5 / on_daily + 0.01:
            raise ValueError(f"부산 {r[1]}: {on} boardings at {on_daily} a day is not a year of {days} days ({year})")
        acc[(r[0], r[1])] = (on, off)
    return _result(acc, date(year, 1, 1), date(year, 12, 31))


def read_daegu(rows: list[list[str]], year: int) -> dict:
    """월, 일, 역번호, 역명, 승하차, hourly columns, 일계: one row per day, station and direction."""
    total = rows[0].index("일계")
    days = {date(year, int(r[0]), int(r[1])) for r in rows[1:]}
    first, last = whole_months(days)
    acc: dict = defaultdict(lambda: [0, 0])
    for r in rows[1:]:
        if first <= date(year, int(r[0]), int(r[1])) <= last:
            # The station number's first digit is the line: a transfer station has one number per line.
            acc[(r[2][0], r[3])][0 if r[4] == ON else 1] += _int(r[total])
    return _result({k: tuple(v) for k, v in acc.items()}, first, last)


def read_daejeon(rows: list[list[str]], year: int) -> dict:
    """역번호, 역명, then 'N월 승차', 'N월 하차' per month."""
    header = rows[0]
    months = sorted({int(h.split("월")[0]) for h in header[2:] if "월" in h})
    acc = {}
    for r in rows[1:]:
        on = sum(_int(r[header.index(f"{m}월 {ON}")]) for m in months)
        off = sum(_int(r[header.index(f"{m}월 {OFF}")]) for m in months)
        acc[("1", r[1])] = (on, off)
    return _result(acc, date(year, months[0], 1), date(year, months[-1], monthrange(year, months[-1])[1]))


def read_gwangju(rows: list[list[str]], year: int | None = None) -> dict:
    """일자, 역번호, 역명, 구분, hourly columns: one row per day, station and direction; the hours are added up."""
    days = {date.fromisoformat(r[0]) for r in rows[1:]}
    first, last = whole_months(days)
    acc: dict = defaultdict(lambda: [0, 0])
    for r in rows[1:]:
        if first <= date.fromisoformat(r[0]) <= last:
            acc[("1", r[2])][0 if r[3] == ON else 1] += sum(_int(c) for c in r[4:])
    return _result({k: tuple(v) for k, v in acc.items()}, first, last)


def read_incheon(rows: list[list[str]], year: int | None = None) -> dict:
    """호선, 통행일자, 역명, 이용인원, 승차인원, 하차인원: one row per line, day and station."""
    days = {date.fromisoformat(r[1]) for r in rows[1:]}
    first, last = whole_months(days)
    acc: dict = defaultdict(lambda: [0, 0])
    for r in rows[1:]:
        if first <= date.fromisoformat(r[1]) <= last:
            acc[(r[0], r[2])][0] += _int(r[4])
            acc[(r[0], r[2])][1] += _int(r[5])
    return _result({k: tuple(v) for k, v in acc.items()}, first, last)


def read_yongin(rows: list[list[str]], year: int) -> dict:
    """역사명, then 'YYYY년 승차', 'YYYY년 하차' per year."""
    header = rows[0]
    on, off = header.index(f"{year}년 {ON}"), header.index(f"{year}년 {OFF}")
    return _result({("1", r[0]): (_int(r[on]), _int(r[off])) for r in rows[1:]}, date(year, 1, 1), date(year, 12, 31))


@dataclass(frozen=True)
class Dataset:
    key: str            # the operator, as the builder's line table names it
    pk: str             # data.go.kr dataset number
    title: str
    read: Callable[[list[list[str]], int | None], dict]
    year: int | None    # the year the dataset page states, for a file that carries none inside

    @property
    def file(self) -> str:
        return f"{self.pk}.csv"


DATASETS = (
    Dataset("busan", "3033569", "부산교통공사 역별 수송 수입현황", read_busan, 2025),
    Dataset("daegu", "15002503", "대구교통공사 역별일별시간별 승하차인원", read_daegu, 2026),
    Dataset("gwangju", "15060048", "광주교통공사 역일시간대별 승하차량", read_gwangju, None),
    Dataset("daejeon", "15060761", "대전교통공사 역별 수송실적", read_daejeon, 2026),
    Dataset("incheon", "15004329", "인천교통공사 역별일별 이용인원", read_incheon, None),
    Dataset("yongin", "15114113", "용인경전철 역사별 승하차인원", read_yongin, 2025),
)


class MetroOperators(Source):
    info = SourceInfo(
        id="metro_operators",
        title=bi("Station ridership files of six metro operators on data.go.kr", "도시철도 운영기관 여섯 곳의 역별 승하차 파일"),
        publisher="부산교통공사, 대구교통공사, 광주교통공사, 대전교통공사, 인천교통공사, 용인경전철 (via data.go.kr: "
                  + ", ".join(d.pk for d in DATASETS) + ")",
        homepage="https://www.data.go.kr/",
        license=NO_RESTRICTION,
        description=bi(
            "Boardings and alightings per station from each operator's own file: 부산 1 to 4호선 (a year), 대구 1 to "
            "3호선 and 광주 1호선 (per day and hour), 대전 1호선 (per month), 인천 1 and 2호선 and the 인천 stations of 7호선 "
            "(per day), 용인경전철 (per year). The files cover different periods; each is used over its own whole months.",
            "운영기관별 파일의 역별 승차, 하차 인원입니다. 부산 1~4호선(연간), 대구 1~3호선과 광주 1호선(일별 시간대별), "
            "대전 1호선(월별), 인천 1, 2호선과 7호선 인천 구간(일별), 용인경전철(연간)입니다. 파일마다 기간이 달라서 각 "
            "파일에서 온전한 달만 씁니다."),
        used_for=[bi("Station ridership outside the Seoul card system", "서울 교통카드 체계 밖의 역별 승하차 인원")],
    )

    def fetch(self, force=False):
        for d in DATASETS:
            datagokr.download(self.id, d.pk, d.file, force=force)

    def process(self):
        out = {}
        for d in DATASETS:
            res = d.read(_rows((self.raw_dir / d.file).read_bytes()), d.year)
            res.update(pk=d.pk, title=d.title)
            out[d.key] = res
            p = res["period"]
            daily = sum(c["on"] + c["off"] for c in res["counts"]) / p["days"]
            print(f"    {d.key} ({d.pk}): {len(res['counts'])} line-stations, {p['from']} to {p['to']} ({p['days']} days), "
                  f"{daily:,.0f} boardings and alightings a day")
        return {"vintage": bi("2025 or the latest whole months of each file", "2025년 또는 파일별 최근 온전한 달"),
                "_files": [d.file for d in DATASETS], "operators": out}
