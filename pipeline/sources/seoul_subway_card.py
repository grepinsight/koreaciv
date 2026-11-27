"""Boardings and alightings per day, line and station in the capital region, from the transit-card files of
서울 열린데이터광장 (OA-12914, 서울시 지하철호선별 역별 승하차 인원 정보): one CSV per month.

The dataset page lists the monthly files (CARD_SUBWAY_MONTH_YYYYMM.csv) with a sequence number each, and
the number of a given month is not fixed: the list is renumbered as months are added. fetch() therefore
reads the page, takes the number printed beside each wanted file name, downloads the file through the page's
own file route (no key), and checks that the first row of what came back is dated in the wanted month. The
page shows the latest 30 months, so a month older than that can only come from the cache.

The files cover 서울교통공사 1 to 8호선, 9호선, every 한국철도공사 line of the capital region, 공항철도, 우이신설선
and 신림선. Lines are named after the track (경부선, 경원선), not the service (1호선).
"""

from __future__ import annotations

import csv
import io
import re
import time
import urllib.parse
import urllib.request
from collections import defaultdict

from ..core import fetch
from ..core.source import Source, SourceInfo
from ..core.text import bi

YEAR = 2025
MONTHS = tuple(f"{YEAR}{m:02d}" for m in range(1, 13))
DATASET = "OA-12914"
PAGE = f"https://data.seoul.go.kr/dataList/{DATASET}/S/1/datasetView.do"
DOWNLOAD = "https://datafile.seoul.go.kr/bigfile/iot/inf/nio_download.do?&useCache=false"
PAUSE_S = 2
_LISTED = re.compile(r"downloadFile\('(\d+)'\);\"\s*title=\"CARD_SUBWAY_MONTH_(\d{6})\.csv\"")
HEADER = ["사용일자", "노선명", "역명", "승차총승객수", "하차총승객수"]


def file_name(month: str) -> str:
    return f"card_{month}.csv"


def listed_files(html: str) -> dict[str, str]:
    """month 'YYYYMM' → the sequence number the page prints beside that month's file."""
    return {month: seq for seq, month in _LISTED.findall(html)}


def read_month(raw: bytes, month: str) -> list[tuple[str, str, str, int, int]]:
    """(day, line, station, boardings, alightings) rows of one monthly file, which must hold only `month`."""
    try:  # most months are UTF-8 with a BOM; some (2025-02) were posted in CP949
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp949")
    rows = list(csv.reader(io.StringIO(text)))
    if [h.strip() for h in rows[0][:5]] != HEADER:
        raise ValueError(f"Seoul card file {month}: unexpected header {rows[0]}")
    out = [(r[0], r[1].strip(), r[2].strip(), int(r[3]), int(r[4])) for r in rows[1:] if len(r) >= 5 and r[0]]
    wrong = {r[0][:6] for r in out} - {month}
    if wrong or not out:
        raise ValueError(f"Seoul card file for {month} holds days of {sorted(wrong) or 'no month'}")
    return out


def totals(months: dict[str, list]) -> list[dict]:
    """[{line, station, on, off, days}] over all the months: `days` is how many days the station reported."""
    acc: dict[tuple[str, str], list] = defaultdict(lambda: [0, 0, set()])
    for rows in months.values():
        for day, line, station, on, off in rows:
            a = acc[(line, station)]
            a[0] += on
            a[1] += off
            a[2].add(day)
    return [{"line": line, "station": station, "on": on, "off": off, "days": len(days)}
            for (line, station), (on, off, days) in sorted(acc.items())]


class SeoulSubwayCard(Source):
    info = SourceInfo(
        id="seoul_subway_card",
        title=bi(f"서울시 지하철호선별 역별 승하차 인원 정보 (subway boardings by line and station), {YEAR}",
                 f"서울시 지하철호선별 역별 승하차 인원 정보, {YEAR}년"),
        publisher=f"서울특별시, 서울 열린데이터광장 {DATASET}",
        homepage=PAGE,
        license=bi(
            "서울 열린데이터광장 states no use restriction (이용허락범위 제한 없음); the data.go.kr record 15071921 marks it "
            "KOGL type 1 (attribution). Credit 서울특별시.",
            "서울 열린데이터광장에는 이용허락범위 제한 없음으로, data.go.kr 15071921에는 공공누리 제1유형(출처표시)으로 "
            "표시되어 있습니다. 출처는 서울특별시입니다."),
        description=bi(
            f"Transit-card boardings and alightings per day at every station of the capital region's subway and "
            f"commuter lines that the Seoul card system settles, the twelve monthly files of {YEAR}. Not in it: 신분당선, "
            "인천 1 and 2호선, the 부천 and 인천 stations of 7호선, 김포골드라인, 의정부경전철, 용인경전철, GTX-A, and the 구리 "
            "and 남양주 stations of 8호선 and 진접선.",
            f"서울 교통카드 정산 체계에 들어 있는 수도권 지하철과 광역전철 모든 역의 일별 승차, 하차 인원이며 {YEAR}년 열두 달 "
            "파일을 모았습니다. 신분당선, 인천 1, 2호선, 7호선 부천과 인천 구간, 김포골드라인, 의정부경전철, 용인경전철, "
            "GTX-A, 8호선과 진접선의 구리, 남양주 구간 역은 들어 있지 않습니다."),
        used_for=[bi("Station ridership in the capital region", "수도권 역별 승하차 인원")],
    )

    def fetch(self, force=False):
        wanted = [m for m in MONTHS if force or not (self.raw_dir / file_name(m)).exists()]
        if not wanted:
            return
        if self.offline:
            raise fetch.OfflineError(f"--offline: {self.id}/{file_name(wanted[0])} is not cached ({PAGE})")
        with urllib.request.urlopen(urllib.request.Request(PAGE, headers={"User-Agent": fetch.USER_AGENT}), timeout=120) as r:
            listed = listed_files(r.read().decode("utf-8", "ignore"))
        if not listed:
            raise fetch.UnexpectedContentError(f"{PAGE} lists no CARD_SUBWAY_MONTH files (the page changed)")
        for month in wanted:
            if month not in listed:
                raise fetch.UnexpectedContentError(
                    f"{PAGE} no longer lists CARD_SUBWAY_MONTH_{month}.csv (it shows {min(listed)} to {max(listed)})")
            time.sleep(PAUSE_S)
            form = {"infId": DATASET, "seqNo": "", "seq": listed[month], "infSeq": "3"}
            path = self.download(DOWNLOAD, file_name(month), force=force, headers={"Referer": PAGE}, expect_binary=True,
                                 data=urllib.parse.urlencode(form).encode(),
                                 extra={"page": PAGE, "listed_as": f"CARD_SUBWAY_MONTH_{month}.csv", "seq": listed[month]})
            try:
                read_month(path.read_bytes(), month)
            except ValueError:
                self.discard(file_name(month))
                raise

    def process(self):
        months = {m: read_month((self.raw_dir / file_name(m)).read_bytes(), m) for m in MONTHS}
        days = sorted({r[0] for rows in months.values() for r in rows})
        counts = totals(months)
        lines = sorted({c["line"] for c in counts})
        print(f"    {len(days)} days ({days[0]} to {days[-1]}), {len(lines)} lines, {len(counts)} line-stations, "
              f"{sum(c['on'] + c['off'] for c in counts) / len(days) / 1e6:.2f} million boardings and alightings a day")
        iso = lambda d: f"{d[:4]}-{d[4:6]}-{d[6:]}"  # noqa: E731
        return {"vintage": bi(f"{YEAR}, twelve months", f"{YEAR}년 1~12월"), "_files": [file_name(m) for m in MONTHS],
                "period": {"from": iso(days[0]), "to": iso(days[-1]), "days": len(days)}, "lines": lines, "counts": counts}
