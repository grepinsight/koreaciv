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
| `cities` | Each 특별시, 광역시 and 세종 is one city whose member counties are its 구 and 군. Each 시 and each 군 is a city with itself as the only member | Korea has no metro-area definition; this gives 161 cities and every county a banner |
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
| Jobs by industry (yields) | KOSIS `118/DT_118N_SAUPM78`, 2024: 시군 rows plus the metropolitan cities as wholes. It covers about 75% of establishment workers |
| Farm workers (Food yield, Granary) | KOSIS 농림어업총조사 2025 |
| Industries by 시군구 (districts) | KOSIS 경제총조사 2020, KSIC sections, divisions and groups |
| Occupation, education, commute, religion | KOSIS: 지역별고용조사 2026 H1, 인구주택총조사 2025 |
| Fertility, foreign residents | KOSIS 합계출산율 2025; 외국인주민 2024 (227 of 229 units) |
| Election | 중앙선거관리위원회, 21st presidential election 2025-06-03 by 투표구 (data.go.kr 15025528) |
| Income | 국세청 근로소득 by residence, 2023 |
| Roads, rail | OpenStreetMap through Overpass (ODbL) |
| Power plants | WRI Global Power Plant Database (about 2019); data.go.kr nuclear units |
| Ports, airports | KOSIS port tonnage and airport statistics; coordinates from Wikidata and UN/LOCODE |
| Wonders | 국립공원 visitors (KOSIS), UNESCO World Heritage (Wikidata), universities by enrolment (대학알리미, Wikidata) |

## Phases

Each phase ends with `pipeline all` and `pipeline check` green and the result looked at in a browser.

1. **Base map.** Boundaries, elevation, land cover, rivers → `world.json`. The front end loses its US assumptions (branding, Hangul search and labels, won formatting, US regional art).
2. **Cities and yields.** Population, GRDP, jobs → `cities.json`, `nation.json`, `states.json`: banners, the top bar, yield reports.
3. **Lenses and City View.** `counties.json`, `lenses.json`, `citizens.json`, `districts.json`.
4. **Sites.** Roads and rail, ports and airports, power plants, wonders.
5. **Ship.** README, CHANGELOG.

## Trade-offs made

- **KOSIS without a key.** The pipeline uses the public table page's own download endpoints (session cookie only). They are unofficial and can change without notice. A KOSIS OpenAPI key would be sturdier and would close the gaps below, but it breaks the "no keys" property. Revisit if the endpoints break.
- **Gaps accepted.** The yields' jobs table covers about 75% of establishment workers and has no rows for the 구 inside metropolitan cities, so Production, Science and Culture are undercounts applied evenly to every city. Districts use the 2020 economic census, which does cover every 시군구. No region-to-region freight matrix (so no trade-route arcs). No university R&D spending (universities rank by enrolment). No point data for mines, steel mills or fabs. The plant list is about 2019 and shows 63% of 2025 capacity.
- **Military sites left out.** They are the least central layer, the tables behind the original's Military advisor (personnel, spending) have no Korean equivalent, and mapping Korean military facilities is legally sensitive even from public OpenStreetMap data.
- **No landmark wonders.** 국보 open data offers only the designation number to rank by, which the agency retired in 2021 because it reads as a ranking. No honest rule, so no hand-picked list.
- **Farming town needs a 20% farm share.** Farm workers are counted as people and other districts as jobs, so without the floor 제주 and 강릉 were named farming towns.
- **500 m land cover.** MODIS IGBP does not separate rice paddy from other cropland, and its forest classes are coarse. 환경부 토지피복지도 would be better and was not tested.
- **Not carried over from usaciv.** Trade routes, disasters, military sites, the wellbeing, veterans and broadband lenses, the trailer maker. Each depends on a US dataset with no key-free Korean equivalent, or is not part of the core use case.
- **The North is terrain only.** No data is shown for it.

## Open questions

- Should 독도 and 울릉도 stay on the map? They add about 150 km of sea to the east edge.
- English interface with Korean names, or a Korean interface?
- Is a KOSIS OpenAPI key worth getting? It would close most of the accepted gaps.
