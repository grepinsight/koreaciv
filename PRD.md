# koreaciv: product requirements

South Korea drawn as a Civilization-style hex map, where every yield, city, district, wonder and lens comes from a public dataset. A fork of Andrej Karpathy's `usaciv` (MIT, imported unmodified in commit `a48ae4d`). after [the usaciv post](https://x.com/karpathy/status/2125779541952246039).

## Core use case

Browse Korea the way you would browse a strategy-game map, in Korean or English, and trust that every number has a named public source behind it.

- Audience: anyone curious about where Korea's people, money and daily life sit on the map.
- Not a game. A visualizer, like the original.

## Definition of done

1. `uv run python -m pipeline all` rebuilds `web/data/` from the publishers and exits 0.
2. `uv run python -m pipeline check` reports no FAIL.
3. `just test` and `just lint` exit 0.
4. The map renders Korea in a browser in both languages: terrain, 시도 labels, city banners, yields in the top bar, lenses, City View, the subway and migration layers.

## Design decisions

| Decision | Choice | Reason |
|---|---|---|
| Base | Fork usaciv, keep its renderer and pipeline plumbing | 42K lines of working, tested code under MIT |
| Hex size | 3 km radius (about 23 km² per hex, 4,331 land hexes) | 25 km hexes would give Korea under 200 tiles |
| Map units | 1 unit = 0.12 km, so a hex is still 25 units (`pipeline/core/geo.py`) | The renderer's zoom caps, art levels, label sizes and ring distances are tuned for 25-unit hexes in about 30 places; magnifying the map leaves them untouched |
| Projection | Albers equal-area, parallels 34 and 38 N, centre 36 N 127.5 E | Same family as the original, centred on Korea |
| Extent | South Korea including 제주, 울릉도 and 독도; the North, China and Japan inside the margin are foreign terrain with no data | The data is South Korean; the peninsula's shape still reads. 독도 stays, as one named hex |
| Admin map | The 2025-12-31 boundaries: 17 시도, 229 시군구 once 일반구 are merged into their 시 | Statistics for 2023 to 2025 are published on this map. Tables already on the 2026-07 map are folded back by one crosswalk (`pipeline/sources/_crosswalk.py`) |
| `states` | 17 시도 | |
| `counties` | 229 시군구 (구 of the 8 metropolitan cities are separate; 일반구 are not) | The level at which GRDP is published. The 35 일반구 are listed beside them for search only |
| `cities` | Each 특별시, 광역시 and 세종 is one city whose member counties are its 구 and 군. Each 시 and each 군 is a city with itself as the only member | Korea has no metro-area definition; this gives 161 cities and every county a banner |
| Field names | Keep `fips`, `abbr`, `geoid`, `cbsa` as JSON keys, holding Korean codes | Renaming them would touch 40 JS files for no user-visible gain |
| Codes | 행안부 5-digit 시군구 code as `geoid`; 2-digit 시도 code as `fips`; crosswalk to KOSTAT codes in `docs/research/boundaries_sgg_codes_20251231.csv` | Boundaries and population use 행안부 codes; census and GRDP use KOSTAT codes |
| Money | KRW, shown as 조 and 억 in Korean and as trillions and billions in English (yield unit `krw`) | GRDP is published in won |
| Language | Korean and English, switched in the interface. Interface text lives in `web/js/i18n/`; every text in the data is `{en, ko}`, written with `bi(en, ko)` and enforced by `pipeline check`. Place names stay Korean, with a romanised `name_en` | A Korean map should read in Korean; the sources and method should be readable abroad |
| Yields | All five are won of value added in the 2023 GRDP accounts. Gold is total GRDP; Food, Production, Science and Culture are groups of industries and parts of Gold (`pipeline/build/yields.py`) | One source, one year and one unit for all five, published for every 시군구. The earlier design counted workers from a jobs survey that covered 75% of them and had no rows for the 구 of metropolitan cities; that source is deleted |
| Workers by industry | The 2020 economic census only: panels and the City View districts | The newest table with every 시군구, the 구 of metropolitan cities included |
| Coast | The 행정동 outline decides land and water (4 of a hex's 7 sample points, or half of its 92 land-cover points). Open water inside the outline takes a hex back out; open water in a 읍면동 with 1,000 or more residents per km² counts as ground | The outlines follow the shore and include reclaimed land, which the elevation grid and the land cover's water mask of about 2000 do not (송도, 영도) |
| Residents per hex | 읍면동 counts (December 2025) divided among the hexes each 읍면동 covers, in proportion to the WorldPop 2020 1 km grid; people are whole and every official total is kept | A 시군구 average painted over its hexes hides where people live. The grid supplies the shape inside a 읍면동, never a count |
| Lenses | 36 lenses in 10 groups (people, prosperity, knowledge, daily life, housing, health, shops, faith, politics, land). Population, ageing, extinction risk, the shop counts, subway distance and land cover are figures of the hex itself; the rest colour a hex by its 시군구, and each lens says which (`basis`). The index of all lenses loads with the map and a lens's values when it is opened | The list in the README is generated from the built data. One file per lens keeps 650 kB out of the first load |
| Descriptions | A figure koreaciv computes says so; a definition is quoted from the table's own footnote, cached beside the download, and processing stops when the footnote changes | The KOSIS terms ask that derived figures are not presented as the agency's; a definition written from memory drifts from the publisher's |
| Dependencies | Python standard library only, no API keys | Inherited property; anyone can rebuild the data |

## Data sources

Every source was fetched and inspected. Details, exact URLs, encodings and traps are in `docs/research/SOURCES.md`, `MORE_SOURCES.md` and `SUBWAY_SOURCES.md`; the scripts that proved them are in the probe folders beside those files. The README carries the full table with publishers and licences, generated from `web/data/sources.json`.

| Theme | Source |
|---|---|
| Boundaries | vuski/admdongkor GeoJSON, 2025-12-31 (CC BY 4.0) |
| Elevation | NOAA ETOPO 2022 through the PIFSC ERDDAP subset endpoint |
| Land cover | NASA GIBS WMS, MODIS IGBP 500 m, as a flat-colour PNG |
| Rivers, neighbours | OpenStreetMap rivers through Overpass; Natural Earth 10m countries |
| Population by age, per 읍면동 | 행정안전부 주민등록 인구통계 (jumin.mois.go.kr), December 2025, yearly back to 2020 |
| Shape of residents inside a 읍면동 | WorldPop 2020, 1 km |
| GRDP by 시군구 and industry (all five yields) | Statistics Korea 지역소득 and 16 provincial tables on KOSIS, 2023 |
| Workers by industry (panels, districts) | KOSIS 경제총조사 2020, KSIC sections, divisions and groups |
| Farm workers (Granary district) | KOSIS 농림어업총조사 2025 |
| Occupation, education, commute, religion | KOSIS: 지역별고용조사 2026 H1, 인구주택총조사 2025 |
| Homes and households | KOSIS 인구주택총조사 2025: five tables with their footnotes |
| Health | 질병관리청 지역사회건강조사 2025; 건강보험심사평가원 doctors, 2026 Q2 |
| Local finance | 재정자립도 2026 (e-지방지표 on KOSIS) |
| Fertility, foreign residents | KOSIS 합계출산율 2025; 외국인주민 2024 (227 of 229 units) |
| Migration | KOSIS 국내인구이동통계, the 시군구 origin-destination matrix, 2012 to 2025 |
| Election | 중앙선거관리위원회, 21st presidential election 2025-06-03 by 투표구 (data.go.kr 15025528) |
| Wage income | 국세청 근로소득 연말정산 by residence, 2023: 1인당 평균 총급여 |
| Shops | 소상공인시장진흥공단 상가(상권)정보, 2026-09, with coordinates |
| Roads, rail, subway track | OpenStreetMap through Overpass (ODbL) |
| Subway stations and ridership | 국가철도공단 station list; Seoul card files, Korail and six operators' files; 한국철도통계 per line |
| Power plants | WRI Global Power Plant Database (about 2019); data.go.kr nuclear units; 전력거래소 capacity |
| Ports, airports | KOSIS port tonnage and airport statistics; coordinates from Wikidata and UN/LOCODE |
| Wonders | 국립공원 visitors (KOSIS), UNESCO World Heritage (Wikidata), universities by enrolment (대학알리미, Wikidata) |

## Phases

Each phase ended with `pipeline all` and `pipeline check` green and the result looked at in a browser. All are done.

1. **Base map.** Done. Boundaries, elevation, land cover, rivers → `world.json`. The front end lost its US assumptions (branding, Hangul search and labels, won formatting, US regional art).
2. **Cities and yields.** Done. Population, GRDP, jobs → `cities.json`, `nation.json`, `states.json`: banners, the top bar, yield reports.
3. **Lenses and City View.** Done. `counties.json`, the lens files (`lenses2.json` and `lenses/<id>.json`), `citizens.json`, `districts.json`.
4. **Sites.** Done. Roads and rail, ports and airports, power plants, wonders.
5. **Ship 0.1.0.** Done. README, CHANGELOG.
6. **0.2.0.** Done. Korean and English; yields from value added; subway (`transit.json`) and migration (`flows.json`); residents and shops per hex; housing, health and local-finance lenses, each lens in a file of its own; listing pages, starting points and the phone layout; the coast by 행정동 outline.

## Trade-offs made

- **KOSIS without a key.** The pipeline uses the public table page's own download requests (session cookie only). They are unofficial and can change without notice. A KOSIS OpenAPI key would be sturdier, but it breaks the "no keys" property. Revisit if the requests break.
- **Three years on one screen.** Residents are December 2025, GRDP (so every yield) is 2023 and workers by industry are 2020, because those are the newest tables that cover every 시군구. Per-resident figures divide by the 2025 count. Each panel names its year.
- **Yields are value added, not jobs.** Value added is published for every 시군구 and adds up to GRDP, so the four parts and Gold are one account. The cost: six industries (trade, transport, finance, real estate, government, health) sit under no yield and show only inside Gold.
- **A model shapes residents inside a 읍면동.** WorldPop 2020 decides how an official 읍면동 count is split among hexes. It is five years older than the count and is a model; it never changes a total.
- **Shops are a register.** The 소상공인시장진흥공단 file lists business locations at one quarter and is not a census of open shops. Shop lenses show counts per hex; the rate per resident is given per 시군구 only, because per hex it read as noise.
- **Health is a survey.** About 900 adults per 시군구, so each rate has a margin of 2 to 4 points, which the legend states.
- **Doctors and GRDP are counted at the workplace.** Hospital and office districts lead on per-resident figures; those lenses are marked neutral and say why.
- **Gaps accepted.** No apartment prices: the key-free 실거래가 site forbids automated collection in its terms, and the sanctioned API needs a key. No region-to-region freight matrix (so no trade-route arcs). No university R&D spending (universities rank by enrolment). No point data for mines, steel mills or fabs. The plant list is about 2019 and shows 63% of 2025 capacity. Six rail operators publish no key-free station ridership.
- **Four coastal hexes are approximations.** Three estuary hexes are land with 34 to 43% ground and one hex in 당진 송산면 is water although every sample point is on land. No single threshold fixes the fourth without undoing a pinned case, so they are named in the water note and left.
- **Military sites left out.** They are the least central layer, the tables behind the original's Military advisor (personnel, spending) have no Korean equivalent, and mapping Korean military facilities is legally sensitive even from public OpenStreetMap data.
- **No landmark wonders.** 국보 open data offers only the designation number to rank by, which the agency retired in 2021 because it reads as a ranking. No honest rule, so no hand-picked list.
- **Farming town needs a 20% farm share.** Farm workers are counted as people and other districts as jobs, so without the floor 제주 and 강릉 were named farming towns.
- **500 m land cover.** MODIS IGBP does not separate rice paddy from other cropland, its forest classes are coarse and its water mask is from about 2000. 환경부 토지피복지도 would be better and was not tested.
- **Not carried over from usaciv.** Trade routes, disasters, military sites, the wellbeing, veterans and broadband lenses, the trailer maker. Each depends on a US dataset with no key-free Korean equivalent, or is not part of the core use case.
- **The North is terrain only.** No data is shown for it.

## Open questions

- **An apartment-price key.** The data.go.kr 실거래가 API is the sanctioned route and needs a key. Is one key worth giving up "anyone can rebuild this without keys"?
- **The 2026 administrative map.** 전남 and 광주 merged into one 통합특별시 and 인천 has four new 구 since 2026-07. The map stays on the 2025-12-31 boundaries (17 시도, 229 시군구) because the 2023 to 2025 statistics are published on them; the Almanac and `world.json` (`tables.notes.boundaries`) say so. When should it move, and should the old units stay selectable?
- **Time.** Net migration by year since 2012 and residents by year since 2020 are in the data. Should the interface get a year slider, and for which measures?
- **A public address.** Which domain name, and what should the public site carry (a link to the source, a contact)?
