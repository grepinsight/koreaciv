"""Boardings and alightings per month at every station of 한국철도공사's commuter lines, from the yearly
workbook 광역철도 수송 that Korail posts on its statistics board (one post per year, updated every month).

The attachment's number changes with each monthly update, so fetch() reads the year's post and takes the
number beside the file named 광역철도 수송 (the other attachment is the hourly table). A cached workbook is
kept until --force, so a year in progress holds the months it had when it was fetched.

The capital region's Korail stations are also in the Seoul card files, which the builder uses there; this
workbook is the only station-level source for 동해선 (부산) and 대경선 (대구).
"""

from __future__ import annotations

import re
import urllib.request

from ..core import fetch, xlsx
from ..core.source import Source, SourceInfo
from ..core.text import bi
from ._licences import NO_RESTRICTION

BOARD = "https://info.korail.com/info/selectBbsNttList.do?bbsNo=425&key=867"
POSTS = {2025: 24237, 2026: 26267}  # year → the board's post number for that year's workbook
SHEET = "승하차인원"
BY_STATION = "역별"  # the heading of the sheet's second block; the first block is per line
ON, OFF = "승차", "하차"
_ATTACHMENT = re.compile(r'class="file_name">([^<]*)</span>\s*<a href="\./downloadBbsFile\.do\?atchmnflNo=(\d+)"')


def post_url(year: int) -> str:
    return f"https://info.korail.com/info/selectBbsNttView.do?key=867&bbsNo=425&nttNo={POSTS[year]}"


def file_name(year: int) -> str:
    return f"korail_{year}.xlsx"


def attachment(html: str) -> tuple[str, str]:
    """(file name, attachment number) of the 광역철도 수송 workbook on a post page."""
    for name, number in _ATTACHMENT.findall(html):
        if "광역철도 수송" in name:
            return name.strip(), number
    raise fetch.UnexpectedContentError("the Korail post lists no 광역철도 수송 attachment (the page changed)")


def _number(cell: str) -> float | None:
    try:
        return float(cell)
    except ValueError:
        return None


def station_rows(rows: list[list[str]]) -> list[dict]:
    """[{line, station, on: [12 months], off: [12 months]}] from the 역별 block; a month without a figure is None."""
    start = next((k for k, r in enumerate(rows) if r and BY_STATION in r[0]), None)
    if start is None:
        raise ValueError(f"Korail workbook: no {BY_STATION} block in sheet {SHEET}")
    header = [c.strip() for c in rows[start + 1]]
    months = [header.index(str(m)) for m in range(1, 13)]
    out: dict[tuple[str, str], dict] = {}
    for r in rows[start + 2:]:
        if len(r) <= months[-1] or r[2].strip() not in (ON, OFF) or not r[1].strip():
            continue
        rec = out.setdefault((r[0].strip(), r[1].strip()), {"line": r[0].strip(), "station": r[1].strip()})
        rec["on" if r[2].strip() == ON else "off"] = [_number(r[i]) for i in months]
    return [rec for rec in out.values() if "on" in rec and "off" in rec]


def months_reported(stations: list[dict]) -> int:
    """How many leading months of the year hold figures (a year in progress has zeros or blanks after them)."""
    totals = [sum((s["on"][m] or 0) for s in stations) for m in range(12)]
    return max((m + 1 for m in range(12) if totals[m] > 0), default=0)


class KorailMetro(Source):
    info = SourceInfo(
        id="korail_metro",
        title=bi("광역철도 수송 (commuter rail ridership by station), 2025 and 2026", "광역철도 수송, 2025년과 2026년"),
        publisher="한국철도공사 (Korail), 철도통계 게시판; data.go.kr 15154382",
        homepage=BOARD,
        license=NO_RESTRICTION,
        description=bi(
            "Monthly boardings and alightings at each station of Korail's commuter lines, named by track (경부선, "
            "경원선, 동해선, 대경선). A transfer station is counted once per line.",
            "한국철도공사 광역철도 노선의 역별 월별 승차, 하차 인원입니다. 노선은 선로 이름(경부선, 경원선, 동해선, "
            "대경선)으로 적혀 있고 환승역은 노선마다 따로 셉니다."),
        used_for=[bi("Station ridership on 동해선 and 대경선", "동해선과 대경선 역별 승하차 인원")],
    )

    def fetch(self, force=False):
        for year in POSTS:
            if (self.raw_dir / file_name(year)).exists() and not force:
                continue
            if self.offline:
                raise fetch.OfflineError(f"--offline: {self.id}/{file_name(year)} is not cached ({post_url(year)})")
            request = urllib.request.Request(post_url(year), headers={"User-Agent": fetch.USER_AGENT})
            with urllib.request.urlopen(request, timeout=120) as r:
                name, number = attachment(r.read().decode("utf-8", "ignore"))
            self.download(f"https://info.korail.com/info/downloadBbsFile.do?atchmnflNo={number}", file_name(year),
                          force=force, expect_binary=True, extra={"post": post_url(year), "file_name": name})

    def process(self):
        years, months = {}, {}
        for year in POSTS:
            stations = station_rows(xlsx.rows(self.raw_dir / file_name(year), SHEET))
            years[str(year)], months[str(year)] = stations, months_reported(stations)
            lines = sorted({s["line"] for s in stations})
            print(f"    {year}: {len(stations)} line-stations on {len(lines)} lines, months 1 to {months[str(year)]}")
        latest = max(POSTS)
        return {"vintage": bi(f"{min(POSTS)}, and {latest} to month {months[str(latest)]}",
                              f"{min(POSTS)}년, {latest}년 1~{months[str(latest)]}월"),
                "_files": [file_name(y) for y in POSTS], "months": months, "years": years}
