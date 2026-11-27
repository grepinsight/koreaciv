"""UN/LOCODE, the United Nations code list of trade and transport locations: the South Korean rows that
have a port function and a coordinate. Used only to place ports that a statistics table names without one.

The coordinate is the location's, to the minute of arc (about 1.5 km), and for a port town it can be the
town rather than the quay.
"""

from __future__ import annotations

import csv
import re

from ..core.source import Source, SourceInfo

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
        title="UN/LOCODE: code list of trade and transport locations (South Korean ports)",
        publisher="UNECE (United Nations Economic Commission for Europe), via the datasets/un-locode mirror",
        homepage="https://unece.org/trade/uncefact/unlocode",
        license="Public Domain Dedication and License (mirror); UN/LOCODE is published by UNECE for free use",
        description="Names, codes and coordinates of South Korean locations with a port function. Coordinates "
        "are to the minute of arc and mark the location, which for some ports is the town, not the quay.",
        used_for=["Port positions"],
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
        return {"vintage": "UN/LOCODE (datasets/un-locode mirror, as downloaded)", "_files": [FILE], "ports": ports}
