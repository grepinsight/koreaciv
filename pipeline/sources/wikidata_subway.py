"""Opening dates of the subway lines, from Wikidata: the one thing neither OpenStreetMap (a `start_date` on a
few relations, usually the latest extension) nor the KOSIS tables carry.

One query, cached: every item in South Korea with a date of official opening (P1619). The transit builder
joins a line to its item by the `wikidata` tag of the line's OpenStreetMap relations, so a line without that
tag, or an item without the date, has no opening year. Asking for all dated items of the country keeps the
fetch independent of the OpenStreetMap download; the answer also holds stations, bridges and buildings,
which the builder never looks up.
"""

from __future__ import annotations

from ..core import wikidata
from ..core.source import Source, SourceInfo
from ..core.text import bi, same

FILE = "opened.json"
QUERY = f"SELECT ?item ?opening WHERE {{ ?item wdt:P17 {wikidata.SOUTH_KOREA} ; wdt:P1619 ?opening }}"


def opening_years(rows: list[dict]) -> dict[str, int]:
    """Wikidata id → the year of its earliest opening date."""
    out: dict[str, int] = {}
    for r in rows:
        value = r.get("opening") or ""
        if value[:4].isdigit():
            qid = wikidata.qid(r["item"])
            out[qid] = min(out.get(qid, 9999), int(value[:4]))
    return out


class WikidataSubway(Source):
    info = SourceInfo(
        id="wikidata_subway",
        title=bi("Wikidata: opening dates of the subway lines", "Wikidata: 지하철 노선 개통일"),
        publisher="Wikidata (Wikimedia Foundation)",
        homepage=wikidata.HOMEPAGE,
        license=same(wikidata.LICENSE),
        description=bi(
            "Every Wikidata item in South Korea that states a date of official opening (P1619). koreaciv reads "
            "only the subway lines among them; the earliest date counts, so later extensions do not move it.",
            "국내 Wikidata 항목 가운데 공식 개통일(P1619)이 적힌 모든 항목입니다. koreaciv는 그 가운데 지하철 노선만 "
            "읽습니다. 가장 이른 날짜를 쓰므로 이후 연장 개통은 반영하지 않습니다."),
        used_for=[bi("Opening year of a subway line", "지하철 노선의 개통 연도")],
    )

    def fetch(self, force=False):
        wikidata.download(self.id, QUERY, FILE, force=force)

    def process(self):
        years = opening_years(wikidata.rows(self.raw_dir / FILE))
        print(f"    {len(years)} items with an opening year")
        return {"vintage": bi("as fetched", "내려받은 시점 기준"), "_files": [FILE], "opened": years}
