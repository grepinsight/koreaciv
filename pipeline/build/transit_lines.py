"""The subway lines koreaciv draws, as one table: what each line is called, which system it belongs to, and
where its numbers come from.

Helper module (no build()). Three sources name the same line three ways: OpenStreetMap by service
(수도권 전철 1호선), the ridership files and the KRIC station list by track (경부선, 경인선, 경원선), KOSIS by
operator and line. `LINES` says which OpenStreetMap line is which line on the map and which KOSIS rows are
its yearly passengers and official length; `TRACKS` says which map line a (ridership file, line name) pair
counts for. A line OpenStreetMap returns that is not in `LINES` stops the build, so a newly opened line is
noticed and not dropped.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..core.text import Bi, bi

URBAN, REGIONAL = "urban", "regional"  # the two KOSIS ridership tables (kosis_rail_lines)


@dataclass(frozen=True)
class System:
    id: str
    name: str          # as riders call it; also the system name the osm_subway source assigns
    name_en: str
    counts: str        # the ridership source whose period is the system's period


SYSTEMS = (
    System("capital", "수도권", "Capital region", "seoul"),
    System("incheon", "인천", "Incheon", "incheon"),
    System("busan", "부산", "Busan", "busan"),
    System("daegu", "대구", "Daegu", "daegu"),
    System("gwangju", "광주", "Gwangju", "gwangju"),
    System("daejeon", "대전", "Daejeon", "daejeon"),
)
SYSTEM_BY_NAME = {s.name: s for s in SYSTEMS}


@dataclass(frozen=True)
class Line:
    id: str
    system: str                 # System.id
    osm: str                    # the line name osm_subway.line_name() gives its relations
    name: str                   # what riders call it
    name_en: str
    kosis: tuple = ()           # ((table, row path), ...): the KOSIS rows that add up to its yearly boardings
    length: tuple = ()          # ((operator, label prefix), ...): KOSIS length rows, only when they cover the whole line
    kric: tuple = ()            # KRIC line names, for a line no ridership file covers (its operator is read there)


def _seoul(n: int) -> tuple:
    return (URBAN, ("서울", "서울교통공사", str(n)))


def _korail(*tracks: str) -> tuple:
    return tuple((REGIONAL, ("한국철도공사", t)) for t in tracks)


def _city(city: str, operator: str, n: int) -> tuple:
    return ((URBAN, (city, operator, str(n))),)


LINES = (
    Line("capital-1", "capital", "수도권 전철 1호선", "1호선", "Line 1",
         (_seoul(1), *_korail("경부선", "경인선", "경원선", "장항선"))),
    Line("capital-2", "capital", "서울 지하철 2호선", "2호선", "Line 2", (_seoul(2),), (("서울교통공사", "2호선("),)),
    Line("capital-3", "capital", "수도권 전철 3호선", "3호선", "Line 3", (_seoul(3), *_korail("일산선"))),
    Line("capital-4", "capital", "수도권 전철 4호선", "4호선", "Line 4",
         (_seoul(4), *_korail("과천선", "안산선"), (REGIONAL, ("남양주도시공사", "진접선")))),
    Line("capital-5", "capital", "서울 지하철 5호선", "5호선", "Line 5", (_seoul(5),), (("서울교통공사", "5호선("),)),
    Line("capital-6", "capital", "서울 지하철 6호선", "6호선", "Line 6", (_seoul(6),), (("서울교통공사", "6호선("),)),
    Line("capital-7", "capital", "서울 지하철 7호선", "7호선", "Line 7",
         (_seoul(7), (URBAN, ("인천", "인천교통공사", "7"))), (("서울교통공사", "7호선("), ("인천교통공사", "7호선("))),
    Line("capital-8", "capital", "서울 지하철 8호선", "8호선", "Line 8",
         (_seoul(8), (URBAN, ("남양주", "남양주도시공사", "1")), (URBAN, ("구리", "구리도시공사", "1"))),
         (("서울교통공사", "8호선("),)),
    Line("capital-9", "capital", "서울 지하철 9호선", "9호선", "Line 9",
         ((URBAN, ("서울", "서울시메트로9호선㈜", "9")), (URBAN, ("서울", "서울교통공사9호선운영부문", "9"))),
         (("서울시메트로9호선㈜", "9호선("), ("서울교통공사9호선운영부문", "9호선("))),
    Line("capital-gyeongui-jungang", "capital", "경의중앙선", "경의중앙선", "Gyeongui-Jungang Line", _korail("경의선", "중앙선")),
    Line("capital-suin-bundang", "capital", "수인분당선", "수인분당선", "Suin-Bundang Line", _korail("분당선", "수인선")),
    Line("capital-gyeongchun", "capital", "수도권 전철 경춘선", "경춘선", "Gyeongchun Line", _korail("경춘선")),
    Line("capital-gyeonggang", "capital", "수도권 전철 경강선", "경강선", "Gyeonggang Line", _korail("경강선")),
    Line("capital-seohae", "capital", "수도권 전철 서해선", "서해선", "Seohae Line", _korail("서해선")),
    Line("capital-arex", "capital", "인천국제공항철도", "공항철도", "Airport Railroad (AREX)",
         ((REGIONAL, ("공항철도㈜", "인천국제공항철도")),)),
    Line("capital-sinbundang", "capital", "신분당선", "신분당선", "Shinbundang Line",
         ((REGIONAL, ("신분당선㈜", "신분당선(1단계)")), (REGIONAL, ("경기철도㈜", "신분당선(2단계)")),
          (REGIONAL, ("새서울철도㈜", "신분당선(3단계)"))), kric=("신분당선",)),
    Line("capital-gtx-a", "capital", "수도권 광역급행철도 A선", "GTX-A", "GTX-A", ((REGIONAL, ("에스지레일㈜", "GTX-A")),)),
    Line("capital-ui", "capital", "우이신설선", "우이신설선", "Ui-Sinseol Line", _city("서울", "우이신설경전철㈜", 1),
         (("우이신설경전철㈜", "우이신설선("),)),
    Line("capital-sillim", "capital", "서울 경전철 신림선", "신림선", "Sillim Line", _city("서울", "남서울경전철㈜", 1),
         (("남서울경전철㈜", "신림선("),)),
    Line("capital-gimpo", "capital", "김포 골드라인", "김포골드라인", "Gimpo Goldline",
         _city("김포", "김포골드라인에스알에스㈜", 1), (("김포골드라인에스알에스㈜", "김포골드라인("),), ("김포도시철도",)),
    Line("capital-uijeongbu", "capital", "의정부경전철", "의정부경전철", "Uijeongbu Light Rail",
         _city("의정부", "의정부경량전철㈜", 1), (("의정부경량전철㈜", "의정부("),), ("의정부",)),
    Line("capital-everline", "capital", "용인 경전철", "용인에버라인", "Yongin EverLine",
         _city("용인", "용인경량전철㈜", 1), (("용인경량전철㈜", "에버라인("),)),
    Line("capital-maglev", "capital", "인천공항 자기부상철도", "인천공항 자기부상철도", "Incheon Airport Maglev",
         kric=("자기부상철도",)),
    Line("incheon-1", "incheon", "인천 도시철도 1호선", "인천 1호선", "Incheon Line 1", _city("인천", "인천교통공사", 1),
         (("인천교통공사", "1호선("),)),
    Line("incheon-2", "incheon", "인천 도시철도 2호선", "인천 2호선", "Incheon Line 2", _city("인천", "인천교통공사", 2),
         (("인천교통공사", "2호선("),)),
    Line("busan-1", "busan", "부산 도시철도 1호선", "부산 1호선", "Busan Line 1", _city("부산", "부산교통공사", 1),
         (("부산교통공사", "1호선("),)),
    Line("busan-2", "busan", "부산 도시철도 2호선", "부산 2호선", "Busan Line 2", _city("부산", "부산교통공사", 2),
         (("부산교통공사", "2호선("),)),
    Line("busan-3", "busan", "부산 도시철도 3호선", "부산 3호선", "Busan Line 3", _city("부산", "부산교통공사", 3),
         (("부산교통공사", "3호선("),)),
    Line("busan-4", "busan", "부산 도시철도 4호선", "부산 4호선", "Busan Line 4", _city("부산", "부산교통공사", 4),
         (("부산교통공사", "4호선("),)),
    Line("busan-gimhae", "busan", "부산김해경전철", "부산김해경전철", "Busan-Gimhae Light Rail",
         _city("부산-김해", "부산-김해경전철㈜", 1), (("부산-김해경전철㈜", "부산-김해("),), ("부산김해경전철",)),
    Line("busan-donghae", "busan", "동해선", "동해선", "Donghae Line", _korail("동해선(부산)")),
    Line("daegu-1", "daegu", "대구 도시철도 1호선", "대구 1호선", "Daegu Line 1", _city("대구", "대구교통공사", 1),
         (("대구교통공사", "1호선("),)),
    Line("daegu-2", "daegu", "대구 도시철도 2호선", "대구 2호선", "Daegu Line 2", _city("대구", "대구교통공사", 2),
         (("대구교통공사", "2호선("),)),
    Line("daegu-3", "daegu", "대구 도시철도 3호선", "대구 3호선", "Daegu Line 3", _city("대구", "대구교통공사", 3),
         (("대구교통공사", "3호선("),)),
    Line("daegu-daegyeong", "daegu", "대경선", "대경선", "Daegyeong Line", _korail("대경선")),
    Line("gwangju-1", "gwangju", "광주 도시철도 1호선", "광주 1호선", "Gwangju Line 1", _city("광주", "광주교통공사", 1),
         (("광주교통공사", "1호선("),)),
    Line("daejeon-1", "daejeon", "대전 도시철도 1호선", "대전 1호선", "Daejeon Line 1", _city("대전", "대전교통공사", 1),
         (("대전교통공사", "1호선("),)),
)
LINE_BY_ID = {ln.id: ln for ln in LINES}
EXPECTED_LINES = {"capital": 23, "incheon": 2, "busan": 6, "daegu": 4, "gwangju": 1, "daejeon": 1}


@dataclass(frozen=True)
class Track:
    """A line name of one ridership file: which KRIC line names hold its stations, and which map lines its
    riders belong to (the first one that stops at the station; several where services share a track)."""

    source: str
    line: str
    kric: tuple[str, ...]
    lines: tuple[str, ...]


def _numbered(n: int, *extra_kric: str) -> Track:
    return Track("seoul", f"{n}호선", (f"{n}호선", *extra_kric), (f"capital-{n}",))


TRACKS = (
    _numbered(1), _numbered(2), _numbered(3), _numbered(4, "진접선"), _numbered(5), _numbered(6),
    _numbered(7, "도시철도 7호선"), _numbered(8, "수도권 광역철도 8호선"),
    Track("seoul", "9호선", ("서울 도시철도 9호선", "수도권 도시철도 9호선"), ("capital-9",)),
    Track("seoul", "9호선2~3단계", ("서울 도시철도 9호선", "수도권 도시철도 9호선"), ("capital-9",)),
    Track("seoul", "경부선", ("경부선",), ("capital-1",)),
    Track("seoul", "경인선", ("경인선",), ("capital-1",)),
    Track("seoul", "장항선", ("장항선", "경부선"), ("capital-1",)),
    # 용산 to 회기 on the 경원선 track is where 경의중앙선 runs; 왕십리 and 청량리 are also 수인분당선 stops.
    Track("seoul", "경원선", ("경원선",), ("capital-1", "capital-gyeongui-jungang", "capital-suin-bundang")),
    Track("seoul", "일산선", ("일산선",), ("capital-3",)),
    Track("seoul", "과천선", ("안산과천선",), ("capital-4",)),
    Track("seoul", "안산선", ("안산과천선",), ("capital-4", "capital-suin-bundang")),
    Track("seoul", "분당선", ("분당선",), ("capital-suin-bundang",)),
    Track("seoul", "수인선", ("수인선",), ("capital-suin-bundang",)),
    # The card files book a few days of 공항철도 gates (검암, 계양, 김포공항) under 경의선.
    Track("seoul", "경의선", ("경의중앙선",), ("capital-gyeongui-jungang", "capital-arex", "capital-seohae")),
    Track("seoul", "중앙선", ("경의중앙선",), ("capital-gyeongui-jungang", "capital-gyeongchun")),
    Track("seoul", "경춘선", ("경춘선",), ("capital-gyeongchun",)),
    Track("seoul", "경강선", ("경강선",), ("capital-gyeonggang",)),
    Track("seoul", "서해선", ("서해선",), ("capital-seohae",)),
    Track("seoul", "공항철도 1호선", ("인천국제공항선",), ("capital-arex",)),
    Track("seoul", "우이신설선", ("우이신설선",), ("capital-ui",)),
    Track("seoul", "신림선", ("수도권 경량도시철도 신림선",), ("capital-sillim",)),
    Track("yongin", "1", ("에버라인",), ("capital-everline",)),
    Track("incheon", "1", ("인천지하철 1호선",), ("incheon-1",)),
    Track("incheon", "2", ("인천지하철 2호선",), ("incheon-2",)),
    Track("incheon", "7", ("도시철도 7호선",), ("capital-7",)),
    Track("busan", "1", ("부산 도시철도 1호선",), ("busan-1",)),
    Track("busan", "2", ("부산 도시철도 2호선",), ("busan-2",)),
    Track("busan", "3", ("부산 도시철도 3호선",), ("busan-3",)),
    Track("busan", "4", ("부산 경량도시철도 4호선",), ("busan-4",)),
    Track("korail", "동해선", ("동해선",), ("busan-donghae",)),
    Track("daegu", "1", ("대구 도시철도 1호선",), ("daegu-1",)),
    Track("daegu", "2", ("대구 도시철도 2호선",), ("daegu-2",)),
    Track("daegu", "3", ("대구 도시철도 3호선",), ("daegu-3",)),
    Track("korail", "대경선", ("대경선",), ("daegu-daegyeong",)),
    Track("gwangju", "1", ("광주도시철도 1호선",), ("gwangju-1",)),
    Track("daejeon", "1", ("대전 도시철도 1호선",), ("daejeon-1",)),
)
TRACK_BY_KEY = {(t.source, t.line): t for t in TRACKS}
# Lines of Korail's workbook that the Seoul card files already cover, or that are not a commuter service.
KORAIL_UNUSED = ("ITX-청춘",)
COUNT_SOURCES: dict[str, Bi] = {
    "seoul": bi("Seoul transit-card files", "서울 교통카드 파일"),
    "korail": bi("Korail commuter workbook", "한국철도공사 광역철도 수송"),
    "yongin": bi("용인경전철 file", "용인경전철 파일"),
    "incheon": bi("인천교통공사 file", "인천교통공사 파일"),
    "busan": bi("부산교통공사 file", "부산교통공사 파일"),
    "daegu": bi("대구교통공사 file", "대구교통공사 파일"),
    "gwangju": bi("광주교통공사 file", "광주교통공사 파일"),
    "daejeon": bi("대전교통공사 file", "대전교통공사 파일"),
}
# (ridership source, station name in its file) → the name the station list uses: stations renamed since the
# file's layout was made, and names the operator shortens. Keyed by source: 대공원 is also a 서울 4호선 station.
RENAMED = {
    ("seoul", "당고개"): "불암산",
    ("busan", "경성부경대"): "경성대부경대",
    ("busan", "동부산대학"): "윗반송",
    ("daegu", "대공원"): "수성알파시티",
    ("daegu", "어린이회관"): "어린이세상",
    ("gwangju", "컨벤션센터"): "김대중컨벤션센터",
    ("gwangju", "학동증심사"): "학동증심사입구",
}
_LINE_PREFIX = re.compile(r"^\d호선\s+")


def file_station(source: str, line: str, station: str) -> str:
    """A station name as a ridership file writes it, without what the file adds to it: 인천's "7호선 부평구청"
    (the line in front) and 대구's 반월당1, 반월당2 (the line number behind the name of a transfer station)."""
    name = _LINE_PREFIX.sub("", station.strip())
    if source == "daegu" and name.endswith(line) and len(name) > len(line):
        name = name[: -len(line)]
    return name


# Ridership source → its id in sources.json, where it is not the operators' collection (metro_operators).
CATALOGUE_ID = {"seoul": "seoul_subway_card", "korail": "korail_metro"}


def unlisted_lines() -> list[str]:
    """Ids of the lines the KRIC station list has no rows for: no ridership track names them and the table
    gives them no list name."""
    listed = {lid for t in TRACKS for lid in t.lines} | {ln.id for ln in LINES if ln.kric}
    return [ln.id for ln in LINES if ln.id not in listed]


def counted_lines() -> set[str]:
    """Ids of the lines that some ridership file counts stations for."""
    return {t.lines[0] for t in TRACKS}


def kric_line_ids() -> dict[str, str]:
    """KRIC line name → the one map line it is, for the names that mean one service. A track several
    services share (경원선, 안산과천선, 경의중앙선) is left out: its station list does not say which service stops."""
    out: dict[str, set[str]] = {}
    for t in TRACKS:
        for name in t.kric:
            out.setdefault(name, set()).update(t.lines)
    for ln in LINES:
        for name in ln.kric:
            out.setdefault(name, set()).add(ln.id)
    return {name: next(iter(ids)) for name, ids in out.items() if len(ids) == 1}
