"""UN/LOCODE, the United Nations code list of trade and transport locations: the South Korean rows that
have a port function and a coordinate. Used only to place ports that a statistics table names without one.

The coordinate is the location's, to the minute of arc (about 1.5 km), and for a port town it can be the
town rather than the quay.
"""

from __future__ import annotations

import csv
import re

from ..core.source import Source, SourceInfo
from ..core.text import bi

FILE = "code-list.csv"
# The UNECE site refuses scripted downloads (HTTP 403), so the list comes from the Frictionless Data
# mirror of the same release.
URL = "https://raw.githubusercontent.com/datasets/un-locode/main/data/code-list.csv"
COUNTRY = "KR"
PORT_FUNCTION = "1"
_COORD = re.compile(r"^(\d{2})(\d{2})([NS]) (\d{3})(\d{2})([EW])$")


def degrees(text: str) -> tuple[float, float] | None:
    """(lon, lat) of a UN/LOCODE coordinate such as '3508N 12903E'."""
    m = _COORD.match(text.strip())
    if not m:
        return None
    lat = (int(m.group(1)) + int(m.group(2)) / 60) * (1 if m.group(3) == "N" else -1)
    lon = (int(m.group(4)) + int(m.group(5)) / 60) * (1 if m.group(6) == "E" else -1)
    return round(lon, 4), round(lat, 4)


class UnLocode(Source):
    info = SourceInfo(
        id="unlocode",
        title=bi("UN/LOCODE: code list of trade and transport locations (South Korean ports)",
                 "UN/LOCODE: 무역 및 운송 지점 코드 목록 (국내 항만)"),
        publisher="UNECE (United Nations Economic Commission for Europe), via the datasets/un-locode mirror",
        homepage="https://unece.org/trade/uncefact/unlocode",
        license=bi("Public Domain Dedication and License (mirror); UN/LOCODE is published by UNECE for free use",
                   "Public Domain Dedication and License (미러). UN/LOCODE는 UNECE가 자유 이용 조건으로 공개합니다"),
        description=bi(
            "Names, codes and coordinates of South Korean locations with a port function. Coordinates "
            "are to the minute of arc and mark the location, which for some ports is the town, not the quay.",
            "항만 기능이 있는 국내 지점의 이름, 코드, 좌표입니다. 좌표는 분 단위이며 지점의 위치를 가리키는데, 일부 항만은 "
            "부두가 아니라 시가지 위치입니다."),
        used_for=[bi("Port positions", "항만 위치")],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force)

    def process(self):
        ports = []
        with open(self.raw_dir / FILE, encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                if row["Country"] != COUNTRY or PORT_FUNCTION not in row["Function"]:
                    continue
                at = degrees(row["Coordinates"])
                if at:
                    ports.append({"code": COUNTRY + row["Location"], "name": row["NameWoDiacritics"], "lon": at[0], "lat": at[1]})
        print(f"    {len(ports)} South Korean port locations with a coordinate")
        return {"vintage": bi("UN/LOCODE (datasets/un-locode mirror, as downloaded)", "UN/LOCODE (datasets/un-locode 미러, 내려받은 시점 기준)"), "_files": [FILE], "ports": ports}
