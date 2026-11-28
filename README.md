# koreaciv: South Korea as a strategy game, built from real data

**Live: [koreaciv.grepinsight.com](https://koreaciv.grepinsight.com/)**

South Korea drawn as a Civilization-style hex map. Every tile, city, yield, lens and wonder comes from a public dataset, and the in-app Almanac names the file behind each number. It is a visualizer, not a game: nothing can be built or conquered.

![The whole country: terrain, the largest cities, the national yields in the top bar and the starting points](docs/images/home.png)

![The capital region with the subway on: lines along their real track, stations, roads and railways over the terrain](docs/images/capital-subway.png)

| | |
|---|---|
| ![The 학원 lens with its legend](docs/images/lens-academies.png) | ![City View of 울산](docs/images/city-view-ulsan.png) |
| The 학원 lens: cram schools per hex from the September 2026 shop register, with its legend | City View of 울산: its hexes, citizens and districts |

The four images were taken at version 0.1.0, before the Korean interface, the subway and migration layers and the per-hex lenses.

koreaciv is a fork of usaciv by Andrej Karpathy (MIT), which he [announced here](https://x.com/karpathy/status/2125779541952246039). The renderer, the interface and the idea are his. The Korean data pipeline, the Korean and English text, the Hangul search and the Korean art are new.

## What is in it

<!-- built:counts -->
| What | Count |
|---|---|
| Land hexes of South Korea (3 km radius) | 4,331 |
| 시도 | 17 |
| 시군구 units | 229 |
| 일반구 listed for search | 35 |
| Cities | 161 |
| Named rivers of 30 km or more | 90 |
| Lenses | 36 |
| Columns per 시군구 in the Explorer | 66 |
| Subway, light-rail and commuter lines | 37 |
| Stations | 946 |
| Stations with a ridership figure | 871 |
| City pairs drawn as migration arcs | 278 |
| People who moved in 2025 | 6,117,784 |
| Trade ports | 28 |
| Airports | 14 |
| Power plant sites | 71 |
| Wonders | 44 |
| Data sources | 41 |
<!-- /built:counts -->

- **The map.** Hexes of 3 km radius (about 23 km²) on an Albers equal-area projection centred on Korea. 제주, 울릉도 and 독도 are included. North Korea, China and Japan are drawn as fogged terrain with no data.
- **Terrain.** Relief and hill-shading from NOAA ETOPO 2022, land cover from NASA MODIS (500 m), rivers from OpenStreetMap. The coast is the outline of the 행정동, so reclaimed and island districts such as 송도 and 영도 are land.
- **Administrative units.** The 17 시도 and 229 시군구 of the 2025-12-31 map. A 시 with 일반구, such as 수원시, is one unit.
- **Cities.** Each 특별시, 광역시 and 세종 is one city made of its 구 and 군. Every other 시 and 군 is a city of its own.
- **Korean and English.** A language switch changes the whole interface and every text that comes from the data. Place names stay Korean, with a romanised name beside them in English.
- **Five yields** per city, 시도 and the nation, all in won of value added in the 2023 GRDP accounts (지역내총생산, current prices), counted where production happens. Food, Production, Science and Culture are parts of Gold, not additions to it:

<!-- built:yields -->
| Yield | Value added by |
|---|---|
| Food | Agriculture, forestry & fishing (KSIC A) |
| Production | Mining & quarrying (B); Manufacturing (C); Construction (F); Electricity, gas & steam (D) |
| Gold | every industry, plus net taxes on products: total GRDP |
| Science | Information & communications (J); Business services: professional, scientific, technical & support (M, N); Education (P) |
| Culture | Culture & other services: arts, sports, personal services, water & waste (E, R, S); Accommodation & food services (I) |
| under no yield | Wholesale & retail trade (G); Transportation & storage (H); Finance & insurance (K); Real estate (L); Public administration, defence & social security (O); Health & social work (Q) |
<!-- /built:yields -->

- **Lenses** recolour the map by one measure. Population, ageing, extinction risk and the five shop counts are computed for each hex from 읍면동 residents and shop coordinates. The others colour a hex by its 시군구.

<!-- built:lenses -->
36 lenses in 10 groups:

| Group | Lenses |
|---|---|
| People | Population, Aged 65+, Extinction risk, Population change, Net migration, Fertility, Foreign residents |
| Prosperity | Wage income, GRDP per resident, Fiscal independence |
| Knowledge | Degrees, Professionals |
| Daily life | Long commute, Public transport, Subway distance |
| Housing | Apartments, One-person households, Vacant homes, Old homes, Living in their own home |
| Health | Smoking, Obesity, Depressive mood, Doctors |
| Shops | Cram schools, Cafés, Fried-chicken shops, Convenience stores, Hospitals and clinics |
| Faith | Religious, Largest religion |
| Politics | Presidential vote, Turnout |
| Land | Forest, Farmland, Built-up |
<!-- /built:lenses -->

- **Subway.** Subway, light-rail and commuter lines in six systems, drawn along their real track in their own colours, with stations sized by daily boardings and alightings and passengers per line since 2016.
- **Migration.** Arcs between cities for the registered moves of 2025, where each city's leavers went and its arrivals came from, and net migration per year since 2012.
- **City View.** Click a city to open its hexes with the residents of each, its citizens as rows of figures (occupation, age, commute, education, religion), its industry districts by location quotient, its economy, its subway stations and its moves.
- **Eight advisors.** Dashboards linked both ways with the map: Energy, Economy, People, Prosperity, Knowledge, Land, Culture, and an Explorer that charts any 시군구 column at any level.
- **Listings.** Every category label and rank figure opens a sortable list of the places behind it.
- **Map layers.** Expressways and national highways, railways and high-speed lines, subway lines, migration arcs, trade ports by cargo, airports by passengers, power plant sites and wonders: the 12 most-visited national parks, 17 UNESCO World Heritage sites and the 15 largest universities.
- **Starting points.** The first screen offers seven questions to begin from, each computed from the data.
- **Search.** `/` or Ctrl/Cmd K. Type a name of a city, 시도, 구 or 군 (the 일반구 of the larger 시 included: 분당구 opens 성남), or only the first consonant of each syllable: `ㅅㅇ` finds 서울 and 수원. The lens chooser searches the lenses the same way.
- **Almanac.** What each number means, its source, publisher, licence, download address and retrieval date, plus the changelog and the build's version, commit and build time.

## Quick start

Requirements: Python 3.11 or newer with `uv`, `just`, and Node for the JS tests and lint. There is nothing to install: the pipeline uses the Python standard library only and the browser code has no build step and no npm packages.

```bash
just serve          # http://127.0.0.1:8796, using the web/data files in the repo
just build          # refetch what is not cached, rebuild web/data, validate it (several minutes on a cold cache)
just build-offline  # the same from the download cache, no network
just check          # validate web/data and print the data-quality report
just test           # Python unit tests and the node tests under web/dev
just lint           # ruff (pyflakes rules), JS syntax, JS import resolution, interface text outside the dictionaries
just readme         # rewrite the counts, yields, lenses and sources tables of this file from web/data
```

`web/data/` is committed, so `just serve` works on a fresh clone. `web/data/build.json` (version, commit, build time, changelog) is written by `just build` and is not committed: until the first build, the help panel says there is no build stamp.

The dev server binds 127.0.0.1 and sends `Cache-Control: no-store`, so a rebuild shows on the next reload.

### Hosting

`just deploy` runs the tests and publishes `web/` to koreaciv.grepinsight.com as a Cloudflare Worker with static assets and no script (`wrangler.jsonc`). Every request is a static-asset request, which Cloudflare serves without a request cap or a charge. `web/.assetsignore` keeps `web/dev/` (tests and the art gallery) off the public site.

## How it works

```
publishers ──fetch──▶ data/raw/<source>/      cached downloads + manifest.json (url, sha256, retrieved)
           ──process─▶ data/interim/<source>.json   one tidy table per source
           ──build───▶ web/data/*.json         what the browser reads (contracts in docs/DATA_CONTRACTS.md)
           ──check───▶ PASS / WARN / FAIL lines over web/data
```

- `pipeline/sources/`: one module per dataset. Each has a `SourceInfo` (title, publisher, licence) and `fetch()` and `process()`. A new module in the folder is picked up without registration.
- `pipeline/build/`: one module per output file, run in dependency order from their `REQUIRES` and `PRODUCES` lists.
- `pipeline/core/text.py`: every text the data carries is written once in English and once in Korean with `bi(en, ko)`; `pipeline check` fails a string that is neither such a text nor on the list of language-neutral fields.
- `pipeline/check.py`: the contract checks and the data-quality report. `pipeline all` exits non-zero on any FAIL.
- `pipeline/stamp.py`: writes `web/data/build.json` from `pyproject.toml`, git and `CHANGELOG.md`.
- What the page loads: it starts from seven files (the map, cities, 시도, the nation, resources, sources and the lens index), 1.65 MB, or 0.30 MB with gzip. The lens index `web/data/lenses2.json` describes all 36 lenses in 121 kB without their values; the values of a lens are its own file, `web/data/lenses/<id>.json` (9 to 39 kB), fetched when the lens is first opened. Subway, migration, citizens, districts and the 시군구 table load when something asks for them; the starting points on the first screen ask for some.
- `web/`: a static site. `web/js/main.js` owns input and state, `web/js/render/` draws the map, `web/js/ext/` holds the City View, the advisors and the map layers, `web/js/i18n/` the interface text in both languages.
- `web/dev/art.html`: a gallery of every piece of map art at four zoom levels.

Commands the Justfile wraps:

```bash
uv run python -m pipeline list                  # sources and builders
uv run python -m pipeline fetch [source ...]    # --force re-downloads
uv run python -m pipeline process [source ...]
uv run python -m pipeline build [builder ...]   # --force, --deps
uv run python -m pipeline all [--offline]
uv run python -m pipeline check
uv run python -m pipeline serve [--port N]
```

Names kept from usaciv: in the JSON files `states` are the 시도, `counties` the 시군구, `fips` a 시도 code, `geoid` a 시군구 code and `cbsa` a city id. Renaming them would touch 40 JS files for no visible gain.

## Data sources

No API key is needed for any of them. Retrieval dates and exact addresses are in the Almanac and in each `data/raw/<source>/manifest.json`.

<!-- built:sources -->
| Used for | Dataset | Publisher | Licence |
|---|---|---|---|
| Wonders: universities | 대학알리미 재적 학생 현황 (students by university department) | 교육부 (Ministry of Education), 대학알리미; data.go.kr 15164558 | KOGL type 1 (공공누리 제1유형: attribution) |
| Relief (hills, mountains); Hill-shading; Ocean depth | ETOPO 2022 global relief model (15 arc-second) | NOAA National Centers for Environmental Information (via the PIFSC OceanWatch ERDDAP server) | Public domain (U.S. Government work) |
| Doctors per 1,000 residents lens and Explorer columns | 시군구별 의료인력현황 (medical staff by 시군구): doctors, 2026 Q2 | 건강보험심사평가원 (Health Insurance Review and Assessment Service); KOSIS 354/DT_HIRA4T | KOSIS terms of use (통계정보 이용지침, https://kosis.kr/serviceInfo/useGuide.do) |
| Health lenses: current smoking, obesity, depressive mood; Explorer columns: high-risk drinking and walking | 지역사회건강조사 (Korea Community Health Survey), 2025: smoking, obesity, depression, drinking and walking by 시군구 | 질병관리청 (Korea Disease Control and Prevention Agency); KOSIS 177/DT_H_SM, 177/DT_H_OBE_OBE, 177/DT_H_MENTAL_DEPRESS, 177/DT_117075_H_DR_HIGH_WH, 177/DT_H_EX_WALK | KOSIS terms of use (통계정보 이용지침, https://kosis.kr/serviceInfo/useGuide.do) |
| Wonders: national parks | 국립공원 연간 탐방객 수 (national park visitors), 2025 | 국립공원공단 (Korea National Park Service); KOSIS 355/TX_35501_A042 | KOSIS terms of use (통계정보 이용지침, https://kosis.kr/serviceInfo/useGuide.do) |
| Station ridership on 동해선 and 대경선 | 광역철도 수송 (commuter rail ridership by station), 2025 and 2026 | 한국철도공사 (Korail), 철도통계 게시판; data.go.kr 15154382 | No use restriction stated on the data.go.kr dataset page (이용허락범위 제한 없음) |
| Airports | 공항별 통계 (airport statistics), 2025 | 한국공항공사 (Korea Airports Corporation); KOSIS 381/DT_920005_B001 | KOSIS terms of use (통계정보 이용지침, https://kosis.kr/serviceInfo/useGuide.do) |
| Fertility lens and Explorer column; People advisor | 인구동향조사 (vital statistics), 2025: total fertility rate by 시군구 | 통계청 (Statistics Korea); KOSIS 101/DT_1B81A17 | KOSIS terms of use (통계정보 이용지침, https://kosis.kr/serviceInfo/useGuide.do) |
| Degrees, long commute, public transport and religion lenses; Citizens: education and commute rows; Knowledge and People advisors | 인구주택총조사 (population and housing census), 2025: education, commuting and religion by 시군구 | 통계청 (Statistics Korea); KOSIS 101/DT_1PC2504, 101/DT_1PA2504, 101/DT_1PM2508 | KOSIS terms of use (통계정보 이용지침, https://kosis.kr/serviceInfo/useGuide.do) |
| Workers by industry in city and 시도 panels; City View districts and city types; Industry specialisation in the Economy advisor | 경제총조사 (economic census), 2020: workers by industry and 시군구 | 통계청 (Statistics Korea); KOSIS 101/DT_2KI2010 | KOSIS terms of use (통계정보 이용지침, https://kosis.kr/serviceInfo/useGuide.do) |
| The Granary district of City View, which counts the people who farm; Farm workers per 1,000 residents in city and 시도 panels | 농림어업총조사 (census of agriculture, forestry and fisheries), 2025: farm-household members by main work | 통계청 (Statistics Korea); KOSIS 101/DT_1AG25204 | KOSIS terms of use (통계정보 이용지침, https://kosis.kr/serviceInfo/useGuide.do) |
| Fiscal independence lens and Explorer column | 재정자립도 (fiscal independence of local governments), 2026 | 행정안전부 (Ministry of the Interior and Safety), republished by 통계청 e-지방지표; KOSIS 101/DT_1YL20921 | KOSIS terms of use (통계정보 이용지침, https://kosis.kr/serviceInfo/useGuide.do) |
| Foreign residents lens and Explorer column | 지방자치단체 외국인주민 현황 (foreign residents by 시군구), 2024 | 행정안전부 (Ministry of the Interior and Safety); KOSIS 110/TX_11025_A001_A | KOSIS terms of use (통계정보 이용지침, https://kosis.kr/serviceInfo/useGuide.do) |
| The five yields of cities, 시도 and the nation: Gold is total GRDP; Food, Production, Science and Culture are the value added by groups of industries; GDP by industry | 지역내총생산 (GRDP) by 시군구 and industry, 2023 | 통계청 (Statistics Korea) 지역소득 (KOSIS 101/DT_1C91) and the 16 provincial 시군구 GRDP tables on KOSIS | KOSIS terms of use (통계정보 이용지침, https://kosis.kr/serviceInfo/useGuide.do) |
| Housing lenses: apartments, one-person households, vacant homes, old homes, home ownership; Explorer columns: 전세 and 월세 shares | 인구주택총조사 (population and housing census), 2025: homes and households by 시군구 | 통계청 (Statistics Korea); KOSIS 101/DT_1JU1501, 101/DT_1JU1521, 101/DT_1JU1512, 101/DT_1JC1505, 101/DT_1PE2502 | KOSIS terms of use (통계정보 이용지침, https://kosis.kr/serviceInfo/useGuide.do) |
| Migration arcs between cities; Net migration lens and Explorer columns; Net migration by year | 국내인구이동통계 (internal migration), 2012 to 2025: movers between every pair of 시군구 | 통계청 (Statistics Korea); KOSIS 101/DT_1B26003_A02 | KOSIS terms of use (통계정보 이용지침, https://kosis.kr/serviceInfo/useGuide.do) |
| Citizens: occupation row; Occupation columns in the Explorer | 지역별고용조사 (regional employment survey), 2026 H1: employed people by occupation and 시군구 | 통계청 (Statistics Korea); KOSIS 101/DT_1ES3A31S, and 101/DT_1DA7E34S_NEW (경제활동인구조사) for 세종 and the nation | KOSIS terms of use (통계정보 이용지침, https://kosis.kr/serviceInfo/useGuide.do) |
| Ports | 외내항 품목별 화물 입출항현황 (port cargo by port), 2025 | 해양수산부 (Ministry of Oceans and Fisheries); KOSIS 146/DT_MLTM_1310 | KOSIS terms of use (통계정보 이용지침, https://kosis.kr/serviceInfo/useGuide.do) |
| Passengers per subway line and year | 한국철도통계: 노선별 승차인원과 철도거리 (boardings and length by line), 2016 to 2025 | 국토교통부, 한국철도공사 (한국철도통계); KOSIS 357/DT_357001_CC00101, 357/DT_357001_MC00101, 357/DT_357001_CD008 | KOSIS terms of use (통계정보 이용지침, https://kosis.kr/serviceInfo/useGuide.do) |
| Resources: national capacity the mapped plants are compared with | 연료원별 발전설비 구성 (generating capacity by source) | 전력거래소 (Korea Power Exchange), 발전설비현황; KOSIS 388/TX_38803_A006 | KOSIS terms of use (통계정보 이용지침, https://kosis.kr/serviceInfo/useGuide.do) |
| Map: land vs. water; 시도 borders; 시군구 lookup for lenses; Code crosswalk (행안부 to KOSTAT) | 행정동 경계 (administrative boundaries), 2025-12-31 | vuski/admdongkor, from Statistics Korea SGIS boundaries | CC BY 4.0 (vuski/admdongkor); source data SGIS, KOGL type 1 (attribution) |
| Joining station ridership to the map | 도시광역철도 역사정보 (urban and commuter railway stations) | 국가철도공단 철도 데이터 포털 (KRIC); data.go.kr 15093755 | No use restriction stated on the data.go.kr dataset page (이용허락범위 제한 없음) |
| Station ridership outside the Seoul card system | Station ridership files of six metro operators on data.go.kr | 부산교통공사, 대구교통공사, 광주교통공사, 대전교통공사, 인천교통공사, 용인경전철 (via data.go.kr: 3033569, 15002503, 15060048, 15060761, 15004329, 15114113) | No use restriction stated on the data.go.kr dataset page (이용허락범위 제한 없음) |
| Hex land cover (biomes); Forest / cropland / developed shares | MODIS Land Cover Type (MCD12Q1) IGBP classes, 2024 | NASA LP DAAC, served by NASA GIBS (Global Imagery Browse Services) | NASA open data, no restriction |
| City, 시도 and national population; Population change; Where a city's banner stands; Residents, ageing and extinction risk per hex | 주민등록 인구통계 (registered residents by age and sex), 2025-12 | 행정안전부 (Ministry of the Interior and Safety) | No licence stated on jumin.mois.go.kr |
| Foreign land (North Korea, Japan) | Natural Earth 1:10m countries | Natural Earth | Public domain |
| Politics lenses: vote shares, margin and turnout; Explorer columns | 제21대 대통령선거 개표결과 (21st presidential election, 2025-06-03), by 투표구 | 중앙선거관리위원회 (National Election Commission); data.go.kr file dataset 15025528 | No use restriction stated on the data.go.kr dataset page (이용허락범위 제한 없음) |
| Resources: nuclear plants | 국내 원자력발전소 현황 (nuclear power plant units) | 원자력안전위원회 (Nuclear Safety and Security Commission); data.go.kr 15046076 | No use restriction stated on the data.go.kr dataset page (이용허락범위 제한 없음) |
| Wage income lens and Explorer column; Prosperity advisor | 근로소득 연말정산 신고현황, 주소지 (wage income by residence), 2023 | 국세청 (National Tax Service), 국세통계 4.2.15; KOSIS 133/DT_133001N_4215 | KOSIS terms of use (통계정보 이용지침, https://kosis.kr/serviceInfo/useGuide.do) |
| Resources: Korean plant names | OpenStreetMap power plants of South Korea (power=plant) | OpenStreetMap contributors (via the Overpass API) | ODbL 1.0 |
| Railways on the map | OpenStreetMap main-line railways of South Korea | OpenStreetMap contributors (via the Overpass API) | ODbL 1.0 |
| Rivers | OpenStreetMap rivers of South Korea (waterway=river) | OpenStreetMap contributors (via the Overpass API) | ODbL 1.0 |
| Roads on the map | OpenStreetMap expressways and national highways of South Korea | OpenStreetMap contributors (via the Overpass API) | ODbL 1.0 |
| Subway lines and stations | OpenStreetMap subway, light-rail and commuter-rail lines of South Korea | OpenStreetMap contributors (via the Overpass API) | ODbL 1.0 |
| Shops per hex; Shops per 1,000 residents by 시군구 | 소상공인시장진흥공단 상가(상권)정보 (shops with coordinates) | 소상공인시장진흥공단 (Small Enterprise and Market Service) | No use restriction stated on the data.go.kr dataset page (이용허락범위 제한 없음) |
| Station ridership in the capital region | 서울시 지하철호선별 역별 승하차 인원 정보 (subway boardings by line and station), 2025 | 서울특별시, 서울 열린데이터광장 OA-12914 | 서울 열린데이터광장 states no use restriction (이용허락범위 제한 없음); the data.go.kr record 15071921 marks it KOGL type 1 (attribution) |
| Port positions | UN/LOCODE: code list of trade and transport locations (South Korean ports) | UNECE (United Nations Economic Commission for Europe), via the datasets/un-locode mirror | Public Domain Dedication and License (mirror); UN/LOCODE is published by UNECE for free use |
| Airport, park, university and port positions; Wonders: World Heritage sites | Wikidata: coordinates of Korean airports, national parks, universities and ports; World Heritage sites | Wikidata (Wikimedia Foundation), through the Wikidata Query Service | CC0 1.0 (Wikidata) |
| Opening year of a subway line | Wikidata: opening dates of the subway lines | Wikidata (Wikimedia Foundation) | CC0 1.0 (Wikidata) |
| Where residents live inside a 읍면동 | WorldPop population grid, 1 km, South Korea, 2020 | WorldPop, University of Southampton | CC BY 4.0 |
| Resources: power plants | Global Power Plant Database v1.3.0: South Korea | World Resources Institute (WRI) | CC BY 4.0 |
<!-- /built:sources -->

KOGL is 공공누리, the Korean government's open licence; type 1 asks for attribution only. Tables read from KOSIS carry the KOSIS terms of use (통계정보 이용지침): free to use, adapt and redistribute with the source credited. A share, a ratio or a per-resident value that koreaciv computes from a table says so in its description, because those terms ask that derived figures are not presented as the agency's own.

## What is not in it, and why

usaciv had four things that this fork leaves out. Their code is deleted. Commit `a48ae4d` holds the unmodified usaciv import.

| Left out | Reason |
|---|---|
| Military sites | usaciv's version rests on US Defense Department tables of installations, troops and spending. No Korean builder was written for this fork |
| Trade routes | They need a region-to-region freight matrix. None was found that can be read without a key. The migration arcs show people, not goods |
| Disasters | usaciv's version rests on FEMA and NOAA tables. A Korean equivalent was not built: it is outside the core use case |
| Landmark wonders | usaciv hand-picked landmarks. Here every wonder follows a published rule: visitors, UNESCO listing or enrolment |

Also left out:

- **Apartment prices.** 국토교통부's 실거래가 site can be read without a key, but its terms forbid scraping and other automated collection and point to the data.go.kr API, which needs a key. 한국부동산원's key-free tables give an index or 시도 averages, not a price per 시군구.
- **Mines, steel mills, semiconductor fabs and shipyards as sites.** No key-free source gives them as points with a size.
- **A year slider.** Net migration by year since 2012 is in the data; the interface shows one year.

## Known limits

- **The years differ by measure.** Residents are December 2025. GRDP, and so every yield, is 2023. Workers by industry and the City View districts are the 2020 economic census, the newest table with every 시군구 including the 구 of the metropolitan cities. Per-resident figures divide by the December 2025 count whatever the year of the numerator.
- **Residents inside a 읍면동 follow a 2020 grid.** The count per 읍면동 is official and exact. Its split among the hexes the 읍면동 covers follows the WorldPop 2020 1 km model, which is a shape and not a count.
- **Shops are a register at one quarter.** 소상공인시장진흥공단's file of September 2026 lists business locations. It is not a census of shops that are open.
- **Health figures are survey estimates.** 지역사회건강조사 asks about 900 adults per 시군구, so a rate carries a 95% margin of about 2 to 4 points either way, and height, weight and habits are what people reported.
- **Doctors are counted where they work.** Hospital districts lead because patients travel there; the figure is not a measure of residents' access to care.
- **Wage income is 국세청's 1인당 평균 총급여** for 2023, by where employees live: taxable pay per employee who settled, without non-taxable pay, the self-employed or household income.
- **Power plants are the fleet of about 2019.** The WRI database was last released in 2021. The mapped sites total 99,263 MW, 63% of the 157,063 MW installed at the end of 2025. Most solar and wind farms built since are missing.
- **Plant names are partly romanised.** Non-nuclear plants take a Korean name from the nearest OpenStreetMap plant of the same fuel and a similar size where there is one. The rest keep WRI's English name. The match is automatic and was not checked plant by plant.
- **KOSIS is read without a key.** The pipeline uses the download requests of the public table page with a session cookie. They are unofficial and can change without notice. Cached downloads keep working with `just build-offline`.
- **Some stations have no ridership figure.** 신분당선, 김포골드라인, 의정부경전철, GTX-A, 부산김해경전철 and a few stations of 8호선 and 4호선 publish no station file that can be read without a key. Systems report different twelve-month periods.
- **Migration is registered moves.** A person who moves twice in the year is counted twice; a move with no 전입신고, or across the national border, is not counted.
- **Land cover is 500 m.** MODIS IGBP does not separate rice paddy from other cropland, its forest classes are coarse, and its water mask is from about 2000. Four coastal hexes are known approximations, named in the water note of the data (`world.json` `tables.notes.water`).
- **Two trade ports are not drawn.** 하동항 and 장승포항 have no usable point in Wikidata, UN/LOCODE or OpenStreetMap. The port table names 30 ports; 서울항 has no row.
- **A hex is 3 km.** Nine 구 are smaller than a hex and own no cell. Their numbers still count in their city. Islands under about half a hex have no land hex; 독도 is given one by name.
- **The map is the 2025-12-31 administrative map: 17 시도 and 229 시군구.** The statistics for 2023 to 2025 are published on those units. Since 2026-07 Gwangju and Jeollanam-do are one 통합특별시 (전남광주통합특별시) and Incheon has four new 구; the map does not show either yet, and tables already published on the new map are folded back to the 2025 units. The Almanac's About page says the same.

## Credits and terms

- usaciv by Andrej Karpathy, MIT. This fork is MIT as well: see `LICENSE`, which keeps his copyright line.
- **The MIT licence covers the code, not the data.** Each file in `web/data/` keeps the terms of the sources it was built from (the table above).
- Map data © OpenStreetMap contributors. The files built from OpenStreetMap (`infrastructure.json`, `transit.json`, the rivers in `world.json`, the plant names in `resources.json`) are a derivative database and are available under the [Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/). The map credits OpenStreetMap in its corner.
- Boundaries from vuski/admdongkor, CC BY 4.0.
- Population grid from WorldPop, University of Southampton, CC BY 4.0.
- Statistics from KOSIS, 행정안전부 and the other publishers in the table above, under the terms stated there.
- Elevation from NOAA, land cover from NASA, power plants from WRI (CC BY 4.0), country outlines from Natural Earth, positions from Wikidata.
