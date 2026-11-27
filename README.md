# koreaciv: South Korea as a strategy game, built from real data

South Korea drawn as a Civilization-style hex map. Every tile, city, yield, lens and wonder comes from a public dataset, and the in-app Almanac names the file behind each number. It is a visualizer, not a game: nothing can be built or conquered.

![The whole country: terrain, the largest cities, the national yields in the top bar](docs/images/home.jpeg)

![The capital region: expressways, national highways, railways and high-speed lines over the terrain](docs/images/capital.jpeg)

| | |
|---|---|
| ![The extinction-risk lens](docs/images/lens-extinction-risk.jpeg) | ![City View of 부산](docs/images/city-view-busan.jpeg) |
| The 소멸위험지수 lens: women aged 20 to 39 per resident aged 65 and over | City View of 부산: its hexes, citizens and districts |

koreaciv is a fork of usaciv by Andrej Karpathy (MIT), which he [announced here](https://x.com/karpathy/status/2125779541952246039). The renderer, the interface and the idea are his. The Korean data pipeline, the Hangul search and the Korean art are new.

## What is in it

- **The map.** About 4,300 land hexes, each 3 km in radius (about 23 km²), on an Albers equal-area projection centred on Korea. 제주, 울릉도 and 독도 are included. North Korea, China and Japan are drawn as fogged terrain with no data.
- **Terrain.** Relief and hill-shading from NOAA ETOPO 2022, land cover from NASA MODIS (500 m), 91 rivers of 30 km or more from OpenStreetMap.
- **Administrative units.** The 17 시도 and 229 시군구 of the 2025-12-31 map (a 시 with 일반구, such as 수원시, is one unit).
- **161 cities.** Each 특별시, 광역시 and 세종 is one city made of its 구 and 군. Every other 시 and 군 is a city of its own.
- **Five yields** per city, 시도 and the nation:

  | Yield | Measure | Source |
  |---|---|---|
  | Food | People aged 15 and over in farm households whose main work is farming, forestry or fishing | 농림어업총조사 2025 |
  | Production | Workers in manufacturing, construction and mining | 사업체노동실태현황 2024 |
  | Gold | GRDP (지역내총생산) in won | KOSIS 지역소득 2023 |
  | Science | Workers in professional, scientific and technical services and in information and communications | 사업체노동실태현황 2024 |
  | Culture | Workers in arts, sports and recreation | 사업체노동실태현황 2024 |

- **19 lenses** that recolour the map by one 시군구 measure: density, share aged 65 and over, extinction risk, population change, fertility, foreign residents, wage income, GRDP per resident, university degrees, professional occupations, long commutes, public transport, religion (two lenses), the 2025 presidential vote margin and turnout, and forest, farmland and built-up shares.
- **City View.** Click a city to open its hexes, its citizens as rows of figures (occupation, age, commute, education, religion), its industry districts by location quotient, its economy and its workforce.
- **Eight advisors.** Dashboards linked both ways with the map: Energy, Economy, People, Prosperity, Knowledge, Land, Culture, and an Explorer that charts any column at any level.
- **Map layers.** Expressways and national highways, railways and high-speed lines, 28 trade ports by cargo, 14 airports by passengers, 71 power plant sites, and 44 wonders: the 12 most-visited national parks, 17 UNESCO World Heritage sites and the 15 largest universities.
- **Search.** `/` or Ctrl/Cmd K. Type a name, or only the first consonant of each syllable: `ㅅㅇ` finds 서울 and 수원.
- **Almanac.** What each number means, its source, publisher, licence, download address and retrieval date, plus the changelog and the build's version, commit and build time.

## Quick start

Requirements: Python 3.11 or newer with `uv`, `just`, and Node for the JS tests and lint. There is nothing to install: the pipeline uses the Python standard library only and the browser code has no build step and no npm packages.

```bash
just serve          # http://127.0.0.1:8796, using the web/data files in the repo
just build          # refetch what is not cached, rebuild web/data, validate it (several minutes on a cold cache)
just build-offline  # the same from the download cache, no network
just check          # validate web/data and print the data-quality report
just test           # Python unit tests and the node tests under web/dev
just lint           # ruff (pyflakes rules), JS syntax, JS import resolution
```

`web/data/` is committed, so `just serve` works on a fresh clone. `web/data/build.json` (version, commit, build time, changelog) is written by `just build` and is not committed: until the first build, the help panel says there is no build stamp.

The dev server binds 127.0.0.1 and sends `Cache-Control: no-store`, so a rebuild shows on the next reload.

## How it works

```
publishers ──fetch──▶ data/raw/<source>/      cached downloads + manifest.json (url, sha256, retrieved)
           ──process─▶ data/interim/<source>.json   one tidy table per source
           ──build───▶ web/data/*.json         what the browser reads (contracts in docs/DATA_CONTRACTS.md)
           ──check───▶ PASS / WARN / FAIL lines over web/data
```

- `pipeline/sources/`: one module per dataset. Each has a `SourceInfo` (title, publisher, licence) and `fetch()` and `process()`. A new module in the folder is picked up without registration.
- `pipeline/build/`: one module per output file, run in dependency order from their `REQUIRES` and `PRODUCES` lists.
- `pipeline/check.py`: the contract checks and the data-quality report. `pipeline all` exits non-zero on any FAIL.
- `pipeline/stamp.py`: writes `web/data/build.json` from `pyproject.toml`, git and `CHANGELOG.md`.
- `web/`: a static site. `web/js/main.js` owns input and state, `web/js/render/` draws the map, `web/js/ext/` holds the City View, the advisors and the map layers.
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

| Used for | Dataset | Publisher | Licence |
|---|---|---|---|
| Borders of 시도 and 시군구 | 행정동 경계, 2025-12-31 | vuski/admdongkor, from Statistics Korea SGIS | CC BY 4.0; SGIS data under KOGL type 1 |
| Relief, hill-shading, ocean depth | ETOPO 2022 | NOAA National Centers for Environmental Information | Public domain |
| Land cover | MODIS MCD12Q1, IGBP classes, 2024 | NASA LP DAAC, through NASA GIBS | NASA open data |
| Foreign land | Natural Earth 1:10m | Natural Earth | Public domain |
| Rivers, roads, railways, Korean plant names | OpenStreetMap, through the Overpass API | © OpenStreetMap contributors | ODbL 1.0 |
| Population by age | 주민등록 인구통계, 2025-12 | 행정안전부 | KOGL type 1 |
| Foreign residents | 지방자치단체 외국인주민 현황, 2024 | 행정안전부, on KOSIS | KOGL type 1 |
| GRDP | 지역소득 2023 and 16 provincial 시군구 tables | Statistics Korea and the provinces, on KOSIS | KOGL type 1 for the Statistics Korea tables |
| Jobs by industry | 사업체노동실태현황, 2024 | 고용노동부, on KOSIS | KOGL type 1 |
| Districts in City View | 경제총조사, 2020 | Statistics Korea, on KOSIS | KOGL type 1 |
| Farm workers | 농림어업총조사, 2025 | Statistics Korea, on KOSIS | KOGL type 1 |
| Education, commuting, religion | 인구주택총조사, 2025 | Statistics Korea, on KOSIS | KOGL type 1 |
| Occupations | 지역별고용조사, 2026 first half | Statistics Korea, on KOSIS | KOGL type 1 |
| Fertility | 인구동향조사, 2025 | Statistics Korea, on KOSIS | KOGL type 1 |
| Wage income | 근로소득 연말정산 신고현황, 2023 | 국세청, on KOSIS | KOGL type 1 |
| Vote shares and turnout | 제21대 대통령선거 개표결과 | 중앙선거관리위원회, on data.go.kr | No use restriction stated |
| Port cargo | 외내항 품목별 화물 입출항현황, 2025 | 해양수산부, on KOSIS | KOGL |
| Airport traffic | 공항별 통계, 2025 | 한국공항공사, on KOSIS | KOGL |
| Power plants | Global Power Plant Database v1.3.0 | World Resources Institute | CC BY 4.0 |
| Nuclear units | 국내 원자력발전소 현황 | 원자력안전위원회, on data.go.kr | KOGL |
| National generating capacity | 연료원별 발전설비 구성 | 전력거래소, on KOSIS | KOGL |
| National park visitors | 국립공원 연간 탐방객 수, 2025 | 국립공원공단, on KOSIS | KOGL |
| University enrolment | 대학알리미 재적 학생 현황 | 교육부, on data.go.kr | KOGL |
| Positions of airports, parks, universities and ports; World Heritage sites | Wikidata Query Service | Wikidata | CC0 1.0 |
| Port positions | UN/LOCODE | UNECE | Public Domain Dedication and License (mirror) |

KOGL is 공공누리, the Korean government's open licence. Type 1 asks for attribution only. Where the table above says only "KOGL", the type is the one shown on the dataset's own page.

## What is not in it, and why

usaciv had four things that this fork leaves out. Their code is deleted. Commit `a48ae4d` holds the unmodified usaciv import.

| Left out | Reason |
|---|---|
| Military sites | usaciv's version rests on US Defense Department tables of installations, troops and spending. No Korean builder was written for this fork |
| Trade routes | They need a region-to-region freight matrix. None was found that can be read without a key |
| Disasters | usaciv's version rests on FEMA and NOAA tables. A Korean equivalent was not built: it is outside the core use case |
| Landmark wonders | usaciv hand-picked landmarks. Here every wonder follows a published rule: visitors, UNESCO listing or enrolment |

Mines, steel mills, semiconductor fabs and shipyards are not on the map either: no key-free source gives them as points with a size.

## Known limits

- **Jobs cover about 75% of workers.** 사업체노동실태현황 counts 19.2 of the 25.6 million workers in the full 전국사업체조사 (2024). Public administration is outside it.
- **Districts use the 2020 economic census.** It is the newest table with jobs by industry for every 시군구, including the 구 of the metropolitan cities.
- **Power plants are the fleet of about 2019.** The WRI database was last released in 2021. The mapped sites total 99,263 MW, 63% of the 157,063 MW installed at the end of 2025. Most solar and wind farms built since are missing.
- **Plant names are partly romanised.** 78 of the 126 non-nuclear plants take a Korean name from the nearest OpenStreetMap plant of the same fuel and a similar size. The rest keep WRI's English name. The match is automatic and was not checked plant by plant.
- **KOSIS is read without a key.** The pipeline uses the download endpoints of the public table page with a session cookie. They are unofficial and can change without notice. Cached downloads keep working with `just build-offline`.
- **Land cover is 500 m.** MODIS IGBP does not separate rice paddy from other cropland, and its forest classes are coarse.
- **Two trade ports are not drawn.** 하동항 and 장승포항 have no usable point in Wikidata, UN/LOCODE or OpenStreetMap. The port table names 30 ports; 서울항 has no row.
- **A hex is 3 km.** Nine 구 are smaller than a hex and own no cell. Their numbers still count in their city.
- **The interface is English.** Place names and administrative terms are Korean.
- **Not deployed publicly** yet.

## Credits and terms

- usaciv by Andrej Karpathy, MIT. This fork is MIT as well: see `LICENSE`, which keeps his copyright line.
- Map data © OpenStreetMap contributors, ODbL 1.0.
- Boundaries from vuski/admdongkor, CC BY 4.0.
- Statistics from KOSIS, 행정안전부 and the other publishers in the table above, under KOGL where stated.
- Elevation from NOAA, land cover from NASA, power plants from WRI (CC BY 4.0), country outlines from Natural Earth, positions from Wikidata.
