"""Points from Wikidata for named things that statistics tables list without a coordinate (airports,
national parks, universities, ports), and the World Heritage sites of South Korea.

One query per kind, each cached. Every row keeps its Wikidata id, Korean and English labels and point;
builders join the statistics to these rows by name and report what they could not match.
"""

from __future__ import annotations

from ..core import wikidata
from ..core.source import Source, SourceInfo
from ..core.text import bi, same

_LABELS = ('OPTIONAL { ?item rdfs:label ?ko FILTER(LANG(?ko)="ko") } '
           'OPTIONAL { ?item rdfs:label ?en FILTER(LANG(?en)="en") }')
_IN_KOREA = f"wdt:P17 {wikidata.SOUTH_KOREA}"
# kind → (file, query). P31/P279* = instance of a class or any of its subclasses.
QUERIES = {
    "ports": ("ports.json", f"SELECT DISTINCT ?item ?ko ?en ?coord ?locode WHERE {{ ?item wdt:P31/wdt:P279* wd:Q44782 ; "
              f"{_IN_KOREA} ; wdt:P625 ?coord . OPTIONAL {{ ?item wdt:P1937 ?locode }} {_LABELS} }}"),
    "airports": ("airports.json", f"SELECT DISTINCT ?item ?ko ?en ?coord ?iata WHERE {{ ?item wdt:P238 ?iata ; "
                 f"{_IN_KOREA} ; wdt:P625 ?coord . {_LABELS} }}"),
    "national_parks": ("national_parks.json", f"SELECT DISTINCT ?item ?ko ?en ?coord WHERE {{ ?item wdt:P31/wdt:P279* wd:Q46169 ; "
                       f"{_IN_KOREA} ; wdt:P625 ?coord . {_LABELS} }}"),
    "universities": ("universities.json", f"SELECT DISTINCT ?item ?ko ?en ?coord WHERE {{ ?item wdt:P31/wdt:P279* wd:Q3918 ; "
                     f"{_IN_KOREA} ; wdt:P625 ?coord . {_LABELS} }}"),
    # P1435 = heritage designation, Q9259 = UNESCO World Heritage Site, P757 = World Heritage Site id,
    # P361 = part of (a component names the serial site it belongs to).
    "world_heritage": ("world_heritage.json", f"SELECT DISTINCT ?item ?ko ?en ?coord ?whs ?partof WHERE {{ ?item wdt:P1435 wd:Q9259 ; "
                       f"{_IN_KOREA} . OPTIONAL {{ ?item wdt:P625 ?coord }} OPTIONAL {{ ?item wdt:P757 ?whs }} "
                       f"OPTIONAL {{ ?item wdt:P361 ?partof }} {_LABELS} }}"),
}
# Items named one by one, for a table row that the class query cannot reach: kind → {Wikidata id: why}.
NAMED_ITEMS = {
    "national_parks": {
        "Q624313": "팔공산 became a national park in 2023 and has no park item yet; this is the mountain's own item "
                   "(\"mountain in Daegu and North Gyeongsang Province\"), picked by hand among three items named 팔공산",
    },
}
EXTRA = {"ports": ("locode",), "airports": ("iata",), "world_heritage": ("whs", "partof")}


def tidy(rows: list[dict], extra: tuple[str, ...] = ()) -> list[dict]:
    """One entry per Wikidata item (the first row of each), sorted by id: {qid, ko, en, lon, lat, ...extra}."""
    seen: dict[str, dict] = {}
    for r in rows:
        qid = wikidata.qid(r["item"])
        if qid in seen:
            continue
        at = wikidata.point(r.get("coord"))
        entry = {"qid": qid, "ko": r.get("ko"), "en": r.get("en"), "lon": at[0] if at else None, "lat": at[1] if at else None}
        for key in extra:
            value = r.get(key)
            entry[key] = wikidata.qid(value) if value and value.startswith("http") else value
        seen[qid] = entry
    return sorted(seen.values(), key=lambda e: int(e["qid"][1:]))


class WikidataPoints(Source):
    info = SourceInfo(
        id="wikidata_points",
        title=bi("Wikidata: coordinates of Korean airports, national parks, universities and ports; World Heritage sites",
                 "Wikidata: 국내 공항, 국립공원, 대학교, 항만의 좌표와 세계유산"),
        publisher="Wikidata (Wikimedia Foundation), through the Wikidata Query Service",
        homepage=wikidata.HOMEPAGE,
        license=same(wikidata.LICENSE),
        description=bi(
            "Points and Korean names of South Korean airports (with IATA codes), national parks, "
            "universities and ports, used to place rows of statistics tables that carry a name but no coordinate; "
            "and the items designated a UNESCO World Heritage Site, with their World Heritage id. Wikidata is "
            "edited by volunteers: a point marks the item as its editors placed it.",
            "국내 공항(IATA 코드 포함), 국립공원, 대학교, 항만의 좌표와 한국어 이름입니다. 이름만 있고 좌표가 없는 통계표의 "
            "행을 지도에 놓는 데 씁니다. 유네스코 세계유산으로 지정된 항목과 세계유산 번호도 함께 가져옵니다. Wikidata는 "
            "자원봉사자가 편집하므로 좌표는 편집자가 찍은 위치입니다."),
        used_for=[bi("Airport, park, university and port positions", "공항, 국립공원, 대학교, 항만 위치"),
                  bi("Wonders: World Heritage sites", "불가사의: 세계유산")],
    )

    def fetch(self, force=False):
        for items in NAMED_ITEMS.values():
            for item in items:
                wikidata.download_entity(self.id, item, f"{item}.json", force=force)
        for file, query in QUERIES.values():
            wikidata.download(self.id, query, file, force=force)

    def process(self):
        out = {kind: tidy(wikidata.rows(self.raw_dir / file), EXTRA.get(kind, ())) for kind, (file, _) in QUERIES.items()}
        named = []
        for kind, items in NAMED_ITEMS.items():
            have = {row["qid"] for row in out[kind]}
            for item, why in items.items():
                named.append(f"{item}.json")
                if item not in have:
                    out[kind].append({**wikidata.entity_row(self.raw_dir / f"{item}.json", item), "named_by_hand": why})
        print("    " + ", ".join(f"{kind} {len(rows)}" for kind, rows in out.items()))
        return {"vintage": bi("Wikidata, as queried (see each file's retrieval time)", "Wikidata, 조회 시점 기준 (파일별 수집 시각 참조)"),
                "_files": [file for file, _ in QUERIES.values()] + named, **out}
