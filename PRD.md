# koreaciv: product requirements

South Korea drawn as a Civilization-style hex map, where every yield, city, district, wonder and lens comes from a public dataset. A fork of Andrej Karpathy's `usaciv` (MIT, imported unmodified in commit `a48ae4d`). after [the usaciv post](https://x.com/karpathy/status/2125779541952246039).

## Core use case

Browse Korea the way you would browse a strategy-game map, and trust that every number has a named public source behind it.

- Audience: anyone curious about Korea's regions. Not deployed publicly.
- Not a game. A visualizer, like the original.

## Definition of done

1. `uv run python -m pipeline all` rebuilds `web/data/` from the publishers and exits 0.
2. `uv run python -m pipeline check` reports no FAIL.
3. `uv run python -m unittest discover -s tests` passes.
4. The map renders Korea in a browser: terrain, 시도 labels, city banners, yields in the top bar, lenses, City View.

## Design decisions

| Decision | Choice | Reason |
|---|---|---|
| Base | Fork usaciv, keep its renderer and pipeline plumbing | 42K lines of working, tested code under MIT |
| Hex size | 3 km radius (about 23 km² per hex, about 4,300 land hexes) | 25 km hexes would give Korea under 200 tiles |
| Map units | 1 unit = 0.12 km, so a hex is still 25 units (`pipeline/core/geo.py`) | The renderer's zoom caps, art levels, label sizes and ring distances are tuned for 25-unit hexes in about 30 places; magnifying the map leaves them untouched |
| Projection | Albers equal-area, parallels 34 and 38 N, centre 36 N 127.5 E | Same family as the original, centred on Korea |
| Extent | South Korea including 제주, 울릉도 and 독도; the North, China and Japan inside the margin are foreign terrain with no data | The data is South Korean; the peninsula's shape still reads |
| Admin map | The 2025-12-31 boundaries: 17 시도, 229 시군구 once 일반구 are merged into their 시 | Statistics for 2023 to 2025 are published on this map. The 2026-10-01 map merged 광주 and 전남 and has no statistics yet |
| `states` | 17 시도 | |
| `counties` | 229 시군구 (구 of the 8 metropolitan cities are separate; 일반구 are not) | The level at which GRDP is published |
| `cities` | Each 특별시, 광역시 and 세종 is one city whose member counties are its 구 and 군. Each 시 and each 군 is a city with itself as the only member | Korea has no metro-area definition; this gives about 167 cities and every county a banner |
| Field names | Keep `fips`, `abbr`, `geoid`, `cbsa` as JSON keys, holding Korean codes | Renaming them would touch 40 JS files for no user-visible gain |
| Codes | 행안부 5-digit 시군구 code as `geoid`; 2-digit 시도 code as `fips`; crosswalk to KOSTAT codes in `docs/research/boundaries_sgg_codes_20251231.csv` | Boundaries and population use 행안부 codes; census and GRDP use KOSTAT codes |
| Money | KRW, shown as 조 and 억 (yield unit `krw`) | GRDP is published in won |
| Language | English interface, Korean place names | Rewriting copy in 40 files buys little; the names are what must be Korean |
| Dependencies | Python standard library only, no API keys | Inherited property; anyone can rebuild the data |

## Data sources

Every source was fetched and inspected on 2026-11-27. Details, exact URLs, encodings and traps are in `docs/research/SOURCES.md`; the scripts that proved them are in `docs/research/probe/`.

| Theme | Source |
|---|---|
| Boundaries | vuski/admdongkor GeoJSON, 2025-12-31 (CC BY 4.0) |
| Elevation | NOAA ETOPO 2022 through the PIFSC ERDDAP subset endpoint |
| Land cover | NASA GIBS WMS, MODIS IGBP 500 m, as a flat-colour PNG |
| Rivers, coast, neighbours | Natural Earth 10m, plus OpenStreetMap rivers through Overpass |
| Population by age | 행정안전부 주민등록 인구통계 (jumin.mois.go.kr) |
| GRDP by 시군구 | 16 provincial tables on KOSIS, 2023 |
| Jobs by industry | KOSIS 전국사업체조사: 시군 table plus the 시도 table for the metropolitan cities |
| Occupation, education, commute, religion | KOSIS: 지역별고용조사 2026 H1, 인구주택총조사 2025 |
| Income | 국세청 근로소득 by residence, 2023 |
| Roads, rail, military sites | OpenStreetMap through Overpass (ODbL) |
| Power plants | WRI Global Power Plant Database; data.go.kr nuclear units |
| Ports, airports | KOSIS port tonnage; data.go.kr airport statistics |
| Wonders | 국립공원 visitors (KOSIS), UNESCO World Heritage (Wikidata), 국보 (국가유산청) |

## Phases

Each phase ends with `pipeline all` and `pipeline check` green and the result looked at in a browser.

1. **Base map.** Boundaries, elevation, land cover, rivers → `world.json`. The front end loses its US assumptions (branding, Hangul search and labels, won formatting, US regional art).
2. **Cities and yields.** Population, GRDP, jobs → `cities.json`, `nation.json`, `states.json`: banners, the top bar, yield reports.
3. **Lenses and City View.** `counties.json`, `lenses.json`, `citizens.json`, `districts.json`.
4. **Sites.** Roads and rail, ports and airports, power plants, wonders, military sites.
5. **Ship.** README, CHANGELOG.

## Trade-offs made

- **KOSIS without a key.** The pipeline uses the public table page's own download endpoints (session cookie only). They are unofficial and can change without notice. A KOSIS OpenAPI key would be sturdier and would close the gaps below, but it breaks the "no keys" property. Revisit if the endpoints break.
- **Gaps accepted.** No jobs-by-industry for the 구 inside metropolitan cities (so City View districts exist for cities, not for those 구). No region-to-region freight matrix (so no trade-route arcs). No university R&D spending (universities rank by enrolment). No point data for mines, steel mills or fabs.
- **500 m land cover.** MODIS IGBP does not separate rice paddy from other cropland, and its forest classes are coarse. 환경부 토지피복지도 would be better and was not tested.
- **Not carried over from usaciv.** Trade routes, disasters, the faith and wellbeing lenses, the trailer maker. Each depends on a US dataset with no key-free Korean equivalent, or is not part of the core use case.
- **The North is terrain only.** No data is shown for it.

## Open questions

- Should 독도 and 울릉도 stay on the map? They add about 150 km of sea to the east edge.
- English interface with Korean names, or a Korean interface?
- Is a KOSIS OpenAPI key worth getting? It would close most of the accepted gaps.
