"""Shops with coordinates: 소상공인시장진흥공단 상가(상권)정보, one national file each quarter.

The download is one zip (349 MB) of one CSV per 시도 (UTF-8 with a byte-order mark, 1.5 GB unpacked, 2.75 million
rows). It is read as a stream, one row at a time, and never unpacked. A row is one registered business location
with its business class (대, 중, 소분류) and a longitude and latitude.

Only the kinds of shop the map shows are kept, as counts on a 0.001-degree lattice (about 100 m): a source knows
nothing about hexes, and at that step a shop moves at most 70 m before build/shops.py puts it in a 3 km hex.
The file is on the administrative map of its own quarter (2026: 전남광주 merged, new 구 in 인천 and 화성), so its
시군구 codes are not used; a shop's 시군구 is the one its coordinates fall in on the pipeline's own map.
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

from ..core import datagokr
from ..core.source import Source, SourceInfo
from ..core.text import Bi, bi
from ._licences import NO_RESTRICTION

PK = "15083033"
FILE = "shops.zip"
ENCODING = "utf-8-sig"
BIN_DEG = 0.001
BINS_PER_DEG = round(1 / BIN_DEG)
CODE, NAME, LON, LAT = "상권업종소분류코드", "상권업종소분류명", "경도", "위도"
_QUARTER = re.compile(r"_(\d{4})(\d{2})\.csv$")


@dataclass(frozen=True)
class Kind:
    """One kind of shop the map shows: the 소분류 codes that start with any of `codes`."""
    key: str
    codes: tuple[str, ...]
    name: Bi
    classes: Bi  # the file's own class names, as the lens text quotes them


# The file writes 입시 and 교과학원 as one class name joined by a middle dot; the texts here use a slash.
KINDS = [
    Kind("academies", ("P10501",), bi("Cram schools", "학원"),
         bi("the class 입시/교과학원 (일반 교육), which holds 입시, 보습 and 교과 academies; foreign-language, music, "
            "art and taekwondo academies are separate classes and are not counted",
            "소분류 입시/교과학원(중분류 일반 교육)이며 입시, 보습, 교과 학원이 여기에 듭니다. 외국어, 음악, 미술, 태권도 "
            "학원은 다른 분류라서 세지 않습니다")),
    Kind("cafes", ("I21201",), bi("Cafés", "카페"),
         bi("the class 카페 (비알코올 음료점)", "소분류 카페(중분류 비알코올)입니다")),
    Kind("chicken", ("I21006",), bi("Fried-chicken shops", "치킨집"),
         bi("the class 치킨 (기타 간이 음식점)", "소분류 치킨(중분류 기타 간이)입니다")),
    Kind("convenience", ("G20405",), bi("Convenience stores", "편의점"),
         bi("the class 편의점 (종합 소매)", "소분류 편의점(중분류 종합 소매)입니다")),
    Kind("clinics", ("Q101", "Q102"), bi("Hospitals and clinics", "병의원"),
         bi("every class under 병원 and 의원, dental and Korean-medicine clinics included; pharmacies and 유사 "
            "의료업 are not",
            "중분류 병원과 의원의 모든 소분류이며 치과의원과 한의원을 포함합니다. 약국과 유사 의료업은 세지 않습니다")),
]
BY_KEY = {k.key: k for k in KINDS}


def classify(code: str) -> str | None:
    """The key of the Kind a 소분류 code belongs to, or None."""
    for kind in KINDS:
        if code.startswith(kind.codes):
            return kind.key
    return None


def read_rows(path: Path) -> Iterator[tuple[str, str, str, str]]:
    """(소분류 code, 소분류 name, 경도, 위도) of every row of every CSV in the zip, read as a stream."""
    with zipfile.ZipFile(path) as z:
        for member in z.infolist():
            if not member.filename.lower().endswith(".csv"):
                continue
            with z.open(member) as raw:
                rows = csv.reader(io.TextIOWrapper(raw, encoding=ENCODING, newline=""))
                header = next(rows)
                try:
                    code, name, lon, lat = (header.index(col) for col in (CODE, NAME, LON, LAT))
                except ValueError:
                    raise ValueError(f"{member.filename}: columns {CODE}, {NAME}, {LON}, {LAT} expected, got {header}")
                for row in rows:
                    yield row[code], row[name], row[lon], row[lat]


def quarter(path: Path) -> str:
    """"2026-09" from the member names (…_202609.csv); every member must carry the same one."""
    with zipfile.ZipFile(path) as z:
        found = {m.group(1) + "-" + m.group(2) for n in z.namelist() if (m := _QUARTER.search(n))}
    if len(found) != 1:
        raise ValueError(f"{path.name}: one quarter expected in the member names, found {sorted(found)}")
    return found.pop()


def tally(rows: Iterator[tuple[str, str, str, str]]) -> dict:
    """Rows → {rows, no_coordinates, classes {code: [name, count]}, kinds {key: {total, bins}}}.

    `bins` is [[lon, lat, count]] in thousandths of a degree. A row whose coordinates are not numbers is
    counted in `no_coordinates` and in its class and kind totals, and is in no bin."""
    total, bad = 0, 0
    classes: dict[str, list] = {}
    bins: dict[str, Counter] = {k.key: Counter() for k in KINDS}
    totals: Counter = Counter()
    for code, name, lon, lat in rows:
        total += 1
        entry = classes.get(code)
        if entry is None:
            classes[code] = entry = [name.strip(), 0]
        entry[1] += 1
        key = classify(code)
        try:
            at = (round(float(lon) * BINS_PER_DEG), round(float(lat) * BINS_PER_DEG))
        except ValueError:
            bad += 1
            at = None
        if key:
            totals[key] += 1
            if at:
                bins[key][at] += 1
    return {
        "rows": total, "no_coordinates": bad, "classes": dict(sorted(classes.items())),
        "kinds": {key: {"total": totals[key], "bins": [[x, y, n] for (x, y), n in sorted(b.items())]}
                  for key, b in bins.items()},
    }


class SbizShops(Source):
    info = SourceInfo(
        id="sbiz_shops",
        title=bi("소상공인시장진흥공단 상가(상권)정보 (shops with coordinates)", "소상공인시장진흥공단 상가(상권)정보"),
        publisher="소상공인시장진흥공단 (Small Enterprise and Market Service)",
        homepage=datagokr.page_url(PK),
        license=NO_RESTRICTION,
        description=bi(
            "Every business location the agency's register holds at the end of a quarter, about 2.75 million rows, "
            "each with a business class and a longitude and latitude. A register of locations, not a census of "
            "open shops: a closed shop can stay listed, a new one can be missing, and a business with several "
            "classes is listed under one. koreaciv counts five kinds of shop per hex and per 시군구 from the "
            "coordinates; the counts are koreaciv's, not the agency's.",
            "분기 말 기준 공단 등록부에 있는 모든 상가업소 약 275만 건이며, 업소마다 업종 분류와 경도, 위도가 있습니다. "
            "영업 중인 가게의 전수조사가 아니라 업소 위치 등록부입니다. 폐업한 가게가 남아 있거나 새 가게가 빠져 있을 수 "
            "있고, 여러 업종을 하는 업소도 한 분류로만 올라 있습니다. koreaciv가 좌표를 써서 다섯 가지 업종을 육각형과 "
            "시군구별로 셌으며, 그 수는 공단의 공식 수치가 아닙니다."),
        used_for=[bi("Shops per hex", "육각형별 가게 수"), bi("Shops per 1,000 residents by 시군구", "시군구별 주민 1,000명당 가게 수")],
    )

    def fetch(self, force=False):
        datagokr.download(self.id, PK, FILE, force=force)

    def process(self):
        path = self.raw_dir / FILE
        when = quarter(path)
        out = tally(read_rows(path))
        print(f"    {when}: {out['rows']:,} rows in {len(out['classes'])} classes, {out['no_coordinates']} without coordinates")
        print("    " + ", ".join(f"{k.name.ko} {out['kinds'][k.key]['total']:,}" for k in KINDS))
        year, month = when.split("-")
        return {
            "vintage": bi(f"소상공인시장진흥공단 상가(상권)정보, end of {when}", f"소상공인시장진흥공단 상가(상권)정보, {year}년 {int(month)}월 말"),
            "_files": [FILE], "quarter": when, "bin_deg": BIN_DEG, **out,
        }
