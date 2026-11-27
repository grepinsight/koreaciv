# koreaciv subway data: key-free sources, probed 2026-11-27 (KST)

Every row marked VERIFIED was fetched today with curl or python urllib, returned HTTP 200, and the bytes were read. No key, no login, no CAPTCHA. Downloads are in the folders beside this file (`osm/`, `dg/<pk>/`, `seoul/`, `korail/`, `kric/`, `kosis/`, `wd/`), small extracts in `samples/`, scripts in `bin/`.

Status words: VERIFIED, PARTIAL (fetched, coverage incomplete), FAILED (what was seen), NEEDS-KEY, NOT FOUND.

## 0. Findings that change the plan

1. **A national by-line table exists on KOSIS**: 한국철도통계, 도시철도 승차인원 (`357 / DT_357001_CC00101`) and its 광역철도 twin (`357 / DT_357001_MC00101`), 2016 to 2025, every operator and line in the country, unit 천명/년. Key-free through `kosis_fetch.py`.
2. **Station-level ridership is key-free for all six systems**, from seven files (section 3). The gaps are private 수도권 lines: 신분당선, 김포골드라인, 의정부경전철, GTX-A, and the 구리/남양주 stations of 8호선 and 진접선 have line totals only.
3. **Half of the 수도권 network is already in the pipeline's rail cache.** OSM tags the Korail commuter lines, 신분당선, 공항철도 and GTX-A as `railway=rail` + `usage=main`, so `data/raw/osm_rail/rail_main.json` already holds 2,972 of their ways. Only `railway=subway|light_rail|monorail` ways are new track. Draw the subway layer from relations and suppress, or restyle, the main-rail ways that belong to a subway relation.
4. **OSM has no line tag on stations.** Lines per station come from the route relations' `stop` members (stop_position nodes, 2,294 named), not from the `railway=station` nodes.
5. **An official station list with coordinates downloads key-free** from the KRIC 철도 데이터 포털 (1,099 line-stations, 2026-06-18). It is a better join spine than OSM names for the ridership files.

## 1. Lines as geometry: VERIFIED (OpenStreetMap via Overpass)

Endpoint `https://overpass-api.de/api/interpreter`, POST `data=`, User-Agent `koreaciv-pipeline/0.1 (subway data probe)`. OSM base 2026-11-27T08:06Z. Licence ODbL, "© OpenStreetMap contributors".

| Query (file in `bin/`) | Result | Bytes | Time |
|---|---|---|---|
| `q_rel.txt`: route relations, tags only | 201 Korean relations (the unfiltered route_master half is global: drop it) | 1.8 MB | 43 s |
| `q_train.txt`: `route=train` and `route=railway` relations, tags only | 147 relations | 117 kB | 39 s |
| `q_ways.txt`: `way[railway~subway|light_rail|monorail|tram]` with geometry | 2,781 ways, 32,946 points | 3.27 MB | 83 s (two HTTP 502 "at capacity" answers first) |
| `q_stations.txt`: `railway=station|halt` + `public_transport=station` | 2,481 elements, 1,367 of them railway stations | 1.44 MB | 52 s |
| `q_members.txt`: the service relations with members, member-way tags, stop nodes | 6,448 elements | 6.4 MB | 50 s |
| **`q_relgeom.txt`: the service relations with members + member ways with geometry (the one query the pipeline needs)** | 267 relations, 3,786 ways | **7.9 MB** | **57 s** |

### What a "subway line" is in OSM

- `route=subway` 177 relations, `route=light_rail` 24, `route=monorail` 7 (대구 3호선, 인천공항 자기부상, 월미바다열차), `route=tram` 1 (대전 2호선, under construction).
- The commuter lines are **`route=train` + `network=수도권 전철` + `service=commuter`** (55 relations), not `route=subway`: 경의중앙선, 수인분당선, 경춘선, 경강선, 서해선, 신분당선, 공항철도, GTX-A. 동해선 광역전철 is `route=train` + `network=부산 도시철도`; 대경선 is `route=train` with no network tag. OSM writes 경의중앙 and 수인분당 with U+00B7 between the halves, so match with a regex, not a literal.
- 수도권 전철 1, 3, 4호선 are `route=subway` although most of their track is national rail.
- Relations are per service pattern and direction: 수도권 전철 1호선 alone has 95 relations. Group by `ref` + name prefix (`bin/osm_lines.py`), which yields 42 lines.
- Tag coverage on the 216 relations returned (15 are foreign noise from the global half): `name` 216, `name:ko` 190, `name:en` 203, `ref` 205, **`colour` 207**, `operator` 198, `network` 203, `wikidata` 107, `start_date` 20. Every operating Korean line has a colour except 월미바다열차 and the airport shuttle; 광주 2호선 (construction) has none.
- **Way-level names are unusable**: 1,955 of 2,781 subway ways have no `name`, and 1,732 are `service=yard`. Take line identity from the relation, geometry from its member ways, and drop any way with a `service` tag.

### Lines per system (`osm/lines_summary.json`; km = longest single relation, close to route length)

| System | Lines (relations) | Notes |
|---|---|---|
| 수도권 | 서울 2 (6 rel, 49.0 km), 5 (8, 53.0), 6 (4, 36.5), 7 (8, 61.7), 8 (6, 30.8), 9 (4, 40.6); 수도권 전철 1 (95), 3 (2, 57.3), 4 (27, 71.2); 경의중앙 (10), 수인분당 (24), 경춘 (6), 경강 (4, 56.0), 서해 (4, 47.0), 신분당 (2, 33.2), 공항철도 (4, 63.1), GTX-A (4, 32.4); 우이신설 (2, 11.2), 신림 (2, 7.6), 의정부 (4, 11.4), 용인 (2, 18.0), 김포골드 (2, 23.5); 인천공항 자기부상 (2), 셔틀트레인 (4), 월미바다열차 (1) | 172 relations carry `network=수도권 전철` |
| 인천 | 1호선 (2 rel, 37.2 km), 2호선 (2, 29.3) | tagged `network=수도권 전철` too |
| 부산 | 1 (2, 40.3), 2 (2, 45.8), 3 (2, 18.2), 4 (2, 12.3, light_rail), 부산김해경전철 (2, 23.3), 동해선 (2, 63.1) | |
| 대구 | 1 (2, 37.6), 2 (2, 31.5), 3 (2, 24.0, monorail), 대경선 (2, 58.5) | |
| 광주 | 1호선 (2, 20.6); 2호선 2 relations, all `railway=construction` | |
| 대전 | 1호선 (2, 20.7); 2호선 tram, construction, `start_date=2028` | |

OSM lengths agree with the official KOSIS track lengths (section 4): 대구 3호선 24.0 vs 24.0, 광주 1호선 20.6 vs 20.5, 부산 1호선 40.3 vs 40.5, 신림선 7.6 vs 7.8. Lines whose relations include ways outside both my downloads (경의중앙, 수인분당, 경춘, 1호선) are under-measured in the summary; `q_relgeom.txt` fetches all of them.

### The double-drawing problem (measured against `data/raw/osm_rail/rail_main.json`)

| Line | Member ways | `railway=rail` + `usage=main` (already cached and drawn) | `railway=subway` / `light_rail` / `monorail` (new) |
|---|---|---|---|
| 수도권 전철 1호선 | 936 | 763 | 28 (서울역 to 청량리 tunnel) |
| 수도권 전철 3호선 | 62 | 32 (일산선) | 30 |
| 수도권 전철 4호선 | 165 | 112 (과천선, 안산선) | 44 |
| 경의중앙선 | 638 | 567 | 0 |
| 수인분당선 | 312 | 141 (145 more are `usage=branch`, not cached) | 0 |
| 경춘선 | 365 | 323 | 0 |
| 경강선 | 143 | 141 | 0 |
| 서해선 | 58 | 56 | 0 |
| 신분당선 | 19 | **19** | 0 |
| 공항철도 | 178 | 155 | 0 |
| GTX-A | 20 | 17 | 0 |
| 동해선 (부산) | 299 | 267 | 0 |
| 대경선 (대구) | 252 | 213 | 0 |
| 서울 2, 5, 6, 7, 8, 9호선, 인천 1, 2, 부산 1 to 4, 부산김해, 대구 1 to 3, 광주 1, 대전 1, all 경전철 | all | 0 | all |

Rule for the builder: a way that is in `rail_main.json` and is a member of one of these relations is the same track. Either draw it once with the subway line's colour, or keep the grey rail and add no second stroke. 신분당선 and 공항철도 are dedicated metro-style lines yet tagged as main rail, so they are on the map today as ordinary railways.

One empty relation: a `route=train` relation named `서해선` with `ref=202` came back with no way or stop members in `osm/members.json`; the working ones are the four named `수도권 전철 서해선`.

## 2. Stations as points: VERIFIED (two sources)

### 2a. OSM

- `railway=station`: 1,341 nodes, 25 ways, 1 relation. Tags: `name` 1,352, `name:en` 1,340, `name:ko` 1,309, `operator` 1,336, `station` 1,314 (`subway` 613+, `light_rail` 136, `train` 438, `monorail` 37), `subway=yes` 672, `network` 599, `ref` 553 (station numbers such as `426`, `A01`, `119;219`), `wikidata` 1,161.
- **`line` tag: 0 of 1,367.** `network` is filled on only 599. Lines serving a station come from relation membership: route relations list stop_position nodes with role `stop` (6,468 memberships, 2,294 distinct named nodes). `bin/osm_stops.py` writes `osm/stops_by_line.csv` (system, line, name, name_en, lat, lon): 1,136 line-stops, 945 distinct names.
- Transfer stations are one node per operator: among 922 metro-type station elements there are 804 distinct names, **90 names repeat, giving 118 surplus elements** (김포공항 5, 경찰병원 5, 서울역 4, 시청 4, 교대 4). 시청 and 교대 also repeat across cities, so merge by name plus distance (a few hundred metres), never by name alone.

### 2b. KRIC 도시광역철도 역사정보 (official list with coordinates)

- URL: `GET https://data.kric.go.kr/rips/dataset/download.file?type=filedata&id=32&operation=1` (dataset page `https://data.kric.go.kr/rips/M_01_01/detail.do?id=32`; data.go.kr record 15093755 is a link to it). HTTP 200, 313,132 bytes, `전체_도시철도역사정보_20260630.xlsx`, one sheet `표준데이터 역사`, 1,099 rows, 데이터기준일자 2026-06-18. `bin/xlsx.py` reads it with the standard library.
- Columns: 역번호, 역사명, 노선번호, 노선명, 영문역사명, 한자역사명, 환승역구분, 환승노선번호, 환승노선명, 역위도, 역경도, 운영기관명, 역사도로명주소, 역사전화번호, 데이터기준일자. No row lacks coordinates.
- Sample: `D004, 신사, I11D1, 신분당선, Sinsa, 新沙, 도시철도 환승역, ..., 37.5161, 127.0198, 경기도 신분당선`; `D005, 논현, ...`; `D007, 강남, ..., 37.4974, 127.0279`.
- Licence on the data.go.kr record: 이용허락범위 제한 없음. The KRIC page itself shows no licence text.
- Gaps: no GTX-A rows; Korail rows carry the suffix 역 (`가산디지털단지역`), others do not.

### Station counts, OSM against official

| System | Official line-stations (KRIC, 2026-06-18) | Official distinct names | OSM line-stops | OSM distinct stop names |
|---|---|---|---|---|
| 수도권 without 인천교통공사 | 726 | 610 | 768 (with GTX-A 8, maglev 6, shuttle 3, 월미 4) | 633 |
| 인천교통공사 (1, 2, 7호선) | 71 | 68 | 60 (인천 1, 2 only; its 7호선 stations sit under 서울 7호선) | 59 |
| 부산 (incl. 부산김해, 동해선) | 158 | 144 | 157 | 143 |
| 대구 (incl. 대경선) | 102 | 101 | 102 | 99 |
| 광주 | 20 | 20 | 20 (+7 under construction on 2호선) | 20 |
| 대전 | 22 | 22 | 22 | 22 |

Second official count: 한국교통안전공단 전국 대중교통 도시철도역사현황 (data.go.kr 15066707, CSV CP949, 759 bytes, 2024-12-31, 이용허락범위 제한 없음): 서울교통공사 1 to 8호선 276 (10, 43+4+3, 34, 26, 56, 39, 42, 19), 9호선 38, 부산 114, 대구 94, 인천 71, 대전 22, 광주 20, 부산김해 21, 용인 15, 우이신설 13, 신림 11, 의정부 15, 김포 10, 서해선 12. It excludes Korail. I could not cite a single official "about 640" figure; the KRIC file gives 678 distinct names for 수도권 including 인천 (610 + 68).

## 3. Ridership per station

### 3a. 수도권: 서울시 교통카드 통계 (OA-12914), VERIFIED, the best single file

- Page: `https://data.seoul.go.kr/dataList/OA-12914/S/1/datasetView.do` (data.go.kr 15071921 only links here). The page lists monthly files with a sequence number: `CARD_SUBWAY_MONTH_202610.csv` = 159, one lower per month back (202512 = 149, 202405 = 130; the list shows 30 months).
- Download, **no key**: `POST https://datafile.seoul.go.kr/bigfile/iot/inf/nio_download.do?&useCache=false` with form `infId=OA-12914&seqNo=&seq=159&infSeq=3` and a Referer of the page. HTTP 200, `application/x-msdownload`, 1,233,562 bytes (2026-10), 1,235,015 bytes (2025-12). The OpenAPI on the same page needs a key; the file route does not.
- Format: CSV, UTF-8 with BOM, quoted, 19,088 rows for October 2026 (one row per day, line, station), trailing empty column.
- Columns: 사용일자, 노선명, 역명, 승차총승객수, 하차총승객수, 등록일자.
- Sample: `"20261001","중앙선","아신","626","623","20261004"`; `"20261001","중앙선","오빈","362","342","20261004"`; `"20261001","중앙선","양평","3099","3233","20261004"`.
- Coverage: 27 lines, 622 line-stations, 529 distinct names: 서울 1 to 9호선 (9호선 2~3단계 separate), all Korail lines (경부선, 경인선, 경원선, 분당선, 수인선, 일산선, 과천선, 안산선, 경의선, 중앙선, 경춘선, 경강선, 장항선, 서해선), 공항철도, 우이신설선, 신림선.
- Not in it: 신분당선, 인천 1 and 2호선, 7호선 부천/인천 구간, 김포골드라인, 의정부, 용인, GTX-A, 8호선 별내선 and 진접선 stations run by 구리/남양주.
- Licence as the Seoul page states: 이용허락범위 제한 없음. The data.go.kr record says "제3자 권리 포함 : 저작권 표시, 공공저작물 : 출처표시 (제 1유형)". Attribute 서울특별시 to be safe.
- Sanity check, October 2026, boardings + alightings per day summed over lines: 서울역 259,495; 잠실 203,465; 홍대입구 196,082; 고속터미널 179,846; 강남 148,966; 사당 138,654; 선릉 124,533. By line: 2호선 2.85 M, 5호선 1.34 M, 7호선 1.18 M, 4호선 1.11 M, 3호선 1.10 M.
- No station code and no line number: the keys are 노선명 + 역명 text. 노선명 is the track name (경부선, 경원선), not the service name (1호선).

### 3b. The other operators (data.go.kr 파일데이터, all downloaded with `koreaciv/docs/research/probe/datagokr.py PK out`)

All are CSV; licence on every page: **이용허락범위 제한 없음**.

| PK | Dataset | Encoding, size | Period | Grain | Columns | Sample row |
|---|---|---|---|---|---|---|
| 15138598 | 서울교통공사 역별 월별 승하차인원 | zip of 24 CSVs (2000 to 2023), CP949, 712 kB; zip names are CP949 | to 2023 | station x month, 1 to 8호선 | 역번호, 역명, 구분, 계, 1월..12월 | `150,서울역(1),승차,18757436,1403377,...` |
| 15099899 | 서울교통공사 역별 일평균 | CP949, 8 kB | 2007 only | stale, skip | 연번, 호선, 역번호, 역명, 승차, 하차 | `1,1,150,서울역(1),57360,48510` |
| 15100373 | 한국철도공사 광역철도 역별 승하차실적 | CP949, 6.5 kB | 2021 | station x year, no line column | 역명, 승차, 하차 | `서울,5557772,3948265` |
| 3033569 | 부산교통공사 역별 수송 수입현황 | CP949, 7.4 kB | **2025** | station x year, 1 to 4호선 | 호선, 역명, 승차(명), 승차 일평균, 하차(명), 하차 일평균, 수입 | `1,다대포해수욕장역,1973644,5407,1669372,4574,...` |
| 15128561 | 부산교통공사 월별 역별 권종별 | UTF-8 BOM, 818 kB | 2014-01 to 2024-12 | station x month | 역명, 연월, 승차, 하차, 무임, 어린이, 청소년 | `안평역,2024년 12월,59222,56500,26946,442,1062` |
| 15002503 | 대구교통공사 역별일별시간별 | CP949, 5.6 MB | 2026-01-01 to 10-31 | station x day x hour | 월, 일, 역번호, 역명, 승하차, 05시-06시..23시-24시, 일계 | `01,01,1150,설화명곡,승차,46,...,2194` |
| 15060761 | 대전교통공사 역별 수송실적 | CP949, 3 kB | 2026-01 to 09 | station x month | 역번호, 역명, 1월 승차, 1월 하차, ... | `1101,판암,116786,104534,...` |
| 15060048 | 광주교통공사 역일시간대별 승하차량 | CP949, 1.3 MB | 2026-01-01 to 10-31 | station x day x hour | 일자, 역번호, 역명, 구분, 05_06..23_24 | `2026-01-01,101,소태,승차,8,26,52,...` (역명 is space-padded) |
| 15119949 | 광주교통공사 역별 승차권별 수송인원 | CP949, 3 kB | file date 2026-06-30; the period it sums is not stated | station totals by ticket type | 역명, 선불 일반, ..., 총계 | `소태,49378,...,378818` |
| 15069325 | 광주교통공사 일별승하차인원 | CP949, 9 kB | 2016 | whole system per day, stale | 일자, 승차, 하차 | `2016-01-01,27681,27489` |
| 15004329 | 인천교통공사 역별일별 이용인원 | CP949, 992 kB | 2025-07-01 to 2026-06-30 | station x day, 1, 2, 7호선 | 호선, 통행일자, 역명, 이용인원, 승차인원, 하차인원 | `1,2025-07-01,검단호수공원,1874,915,959` |
| 15114113 | 용인경전철 역사별 승하차인원 | CP949, 2 kB | 2018 to 2025 | station x year | 역사명, 2018년 승차, 2018년 하차, ... | `강남대,506387,579295,...` |
| 3050644 | 한국철도공사 수도권전철 여객 수송실적 | CP949, 2.7 kB | 2024 | line x ticket type | 노선별, 승차권종별, 인원, 비율 | `경부선,교통카드,146818,83` |

Link-only records (no file on data.go.kr): 15071921 (to Seoul, works, 3a), 15154382 (to Korail, works, 3c), 15093755 (to KRIC, works, 2b).

### 3c. 한국철도공사 광역철도 수송실적, VERIFIED

- Board: `https://info.korail.com/info/selectBbsNttList.do?bbsNo=425&key=867`, one post per year (2017 to 2026). Post for 2025: `selectBbsNttView.do?key=867&bbsNo=425&nttNo=24237`. Attachments: `GET https://info.korail.com/info/downloadBbsFile.do?atchmnflNo=26643` (501,079 bytes, `(2025년12월) 광역철도 수송(홈페이지).xlsx`) and `atchmnflNo=26685` (1.63 MB, hourly). The attachment number changes with each monthly update, so read it from the post page.
- Workbook 26643: sheet `승하차인원` has `1) 노선별` then `2) 역별` from row 44: 노선명, 역명, 구분 (승차/하차), months 1 to 12, 합계, 일평균. 323 line-stations on 17 lines including 동해선 (부산) and 대경선 (대구). Sheet `수송` has the line totals.
- Sample: `경부선, 서울, 승차, 744655, 750621, ..., 10088850 (합계), 27640.7 (일평균)`; `경부선, 남영, 승차, ..., 3257990`; `경부선, 용산, 승차, ..., 16270368`.
- Full year 2025. Licence on the data.go.kr record 15154382: 이용허락범위 제한 없음.

### 3d. KOSIS: the national by-line table, VERIFIED

Fetched with `kosis_fetch.py 357 <TBL> out.csv --last 2 --add A=<all member ids>`. The page's `defaultItmList` holds every member id of the three-level class, so `--add` with that list returns the whole tree (without it only the top level comes back). CSV, CP949, two header rows.

| Table | Content | Period | Rows |
|---|---|---|---|
| `357 / DT_357001_CC00101` 한국철도통계 > 도시철도 > 수송실적 > 승차인원 | boardings, 천명/년, by city > operator > line | 2016 to 2025, renewed 2026-11-17 | 59 members |
| `357 / DT_357001_MC00101` same, 광역철도 | Korail lines one by one, 신분당선 1/2/3단계, 공항철도, 진접선, GTX-A | 2016 to 2025 | 31 members |
| `357 / DT_357001_CD008` 연도별 영업선로별 철도거리 | km per line (합계, 단선, 복선) | 2016 to 2025 | 63 members |

2025 boardings (천명): 총계 도시철도 2,546,369. 서울교통공사 1호선 94,807, 2호선 502,878, 3호선 192,337, 4호선 188,048, 5호선 237,076, 6호선 123,154, 7호선 208,640, 8호선 73,569; 9호선 102,205 + 41,249; 우이신설 16,947; 신림 17,131; 부산 1호선 154,226, 2호선 119,632, 3호선 34,854, 4호선 10,061; 대구 1호선 63,895, 2호선 57,045, 3호선 25,769; 인천 1호선 71,697, 2호선 46,034, 7호선 37,146; 광주 17,872; 대전 36,525; 부산김해 16,884; 의정부 13,434; 용인 10,249; 김포 18,189; 남양주 6,248; 구리 8,568. 광역철도 총계 926,763: 경부선 176,840, 분당선 136,937, 경인선 93,591, 경원선 89,138, 공항철도 50,099, 신분당선 28,714 + 27,614 + 8,241, GTX-A 23,272, 동해선(부산) 17,241, 대경선 5,132. Full tables in `samples/kosis_*.csv`.

Other KOSIS hits, not fetched: `110 / DT_110020_F004` 도시철도공사 지하철 운영현황 (행정안전부, 2021 to 2024, six public corporations), `201 / DT_201004_O100011` 서울 지하철수송 (1997 to 2024). City yearbook tables for 부산, 대구, 광주 and 대전 stop between 2007 and 2021.

Licence: KOSIS 통계정보 이용지침 (KOGL type 1 for the portal); the table's author is 국토교통부/한국철도공사 under 한국철도통계. Not checked per table.

### Coverage by system

| System | Station level, key-free | Latest period | Line level |
|---|---|---|---|
| 수도권: 서울교통공사 1 to 8, 9호선, Korail, 공항철도, 우이신설, 신림 | yes (Seoul OA-12914, daily; Korail xlsx, monthly) | 2026-10 | KOSIS 2025 |
| 수도권: 용인경전철 | yes (15114113, yearly) | 2025 | KOSIS 2025 |
| 수도권: 신분당선, 김포골드라인, 의정부, GTX-A, 8호선 별내선 and 진접선 (구리, 남양주) | **no file found** | | KOSIS 2025 only |
| 인천 1, 2호선 and 7호선 인천구간 | yes (15004329, daily) | 2026-06 | KOSIS 2025 |
| 부산 1 to 4호선 | yes (3033569 yearly, 15128561 monthly) | 2025 | KOSIS 2025 |
| 부산: 동해선 | yes (Korail xlsx) | 2025 | KOSIS 2025 |
| 부산: 부산김해경전철 | no file found | | KOSIS 2025 only |
| 대구 1 to 3호선 | yes (15002503, hourly) | 2026-10 | KOSIS 2025 |
| 대구: 대경선 | yes (Korail xlsx) | 2025 | KOSIS 2025 |
| 광주 1호선 | yes (15060048, hourly) | 2026-10 | KOSIS 2025 |
| 대전 1호선 | yes (15060761, monthly) | 2026-09 | KOSIS 2025 |

The files cover different periods and units (some give 승차 and 하차, the Korail hourly sheet counts gate tags). For one comparable number across systems use a full calendar year where the file has one (2025: Seoul card files 202501 to 202512, Korail, 부산, 용인) and say so where it does not (대구, 광주, 대전 files hold 2026 year-to-date; 인천 holds a rolling 12 months).

## 3e. The join between ridership names and OSM names (measured, `bin/seoul_join.py`, `bin/join_all.py`)

Normalisation used: strip a parenthesised suffix, strip a trailing 역, turn `.` into the OSM separator.

| Ridership file | Distinct names | Exact match to OSM stop names | After normalisation | Left over |
|---|---|---|---|---|
| Seoul OA-12914 (2026-10) | 529 | 481 (90.9%) | **529 (100%)**, 100% of riders | none |
| 서울교통공사 15138598 (2023) | 285 | 195 (68.4%) | 283 (99.3%) | 당고개 (renamed 불암산), 뚝섬유원지 (renamed 자양) |
| 한국철도공사 2025 | 308 | 289 (93.8%) | 303 (98.4%) | 디엠시, 부산원동, 서울, 서울(경의선), 신이매(경강선) |
| 부산교통공사 3033569 | 108 | **0 (0%)**: every name ends in 역 | 103 (95.4%) | 경성부경대역, 동부산대학역, 영산대역, 부산역, 부산진역 (OSM has longer or renamed forms) |
| 대구교통공사 15002503 | 94 | 86 (91.5%) | 86 (91.5%) | transfer stations split per line (명덕1, 명덕3, 반월당1, 반월당2, 청라언덕2, 청라언덕3), 대공원, 어린이회관 |
| 대전교통공사 15060761 | 22 | 21 | 21 (95.5%) | 대전 (OSM: 대전역) |
| 광주교통공사 15119949 | 20 | 18 | 18 (90.0%) | 컨벤션센터, 학동증심사 (OSM has the full names with a sub-name) |
| 인천교통공사 15004329 | 69 | 68 | 68 (98.6%) | `7호선 부평구청` (line prefix inside the name) |
| 용인경전철 15114113 | 15 | 14 | 15 (100%) | none |

Traps that a name match hides:

- **Same name, different station.** The Seoul file has 622 line-stations but 529 names: 양평 is both a 5호선 station in Seoul and a 중앙선 station 50 km away. Join on (line, name), or on name plus the nearest OSM stop of that line.
- **Line names differ.** Ridership files use track names (경부선, 경인선, 경원선, 과천선, 안산선, 일산선, 분당선, 수인선, 경의선, 중앙선); OSM and the map use service names (1호선, 3호선, 4호선, 수인분당선, 경의중앙선). A 16-row crosswalk is needed. The KRIC list uses the same track names as the ridership files and has coordinates, so join ridership to KRIC by (노선명, 역사명), then KRIC to the map by coordinate.
- **Transfer stations are counted once per line or per operator.** 서울역(1) and 서울역(4) are separate rows at 서울교통공사; Korail counts 서울 again; 대구 writes 반월당1 and 반월당2. Sum them for a station total, keep them apart for a line total.
- **Renames.** A 2023 file still says 당고개; OSM says 불암산. Use same-year station lists or an alias table.
- Only 서울교통공사, 대구, 대전 and 광주 files carry a station number (역번호); the Seoul card file, Korail, 부산 and 인천 do not. OSM `ref` holds station numbers on 553 stations, enough to help but not to rely on.

## 4. Cheap extras for lenses and city statistics

| Item | Source | Status |
|---|---|---|
| Line length in km | KOSIS `DT_357001_CD008` (official, by operator and line, 2025); or summed OSM member ways | VERIFIED, the two agree within 0.5 km on the lines checked |
| Boardings per line per year | KOSIS `DT_357001_CC00101` + `DT_357001_MC00101` | VERIFIED |
| Opening date per line | Wikidata: 41 line items are linked from OSM relations (`wikidata` tag); one SPARQL call (`https://query.wikidata.org/sparql`, 0.5 s, 3.9 kB) returned P1619 (opening) for 33, P2043 (length) for 24. OSM `start_date` is on only 20 relations. CC0 | VERIFIED, 33 of 41 |
| Stations per 시군구 | point-in-polygon of KRIC coordinates (1,099 rows, all with lat/lon and a road address) | derivable, not computed |
| Busiest stations | Seoul OA-12914 (section 3a list) | VERIFIED |
| Hourly profile (commuter vs destination stations) | 대구 15002503, 광주 15060048, Korail hourly xlsx; Seoul has OA-12252 (hourly by station), not fetched | PARTIAL |
| Official line colours | OSM relation `colour`, 207 of 216 | VERIFIED |

## 5. Not determined

- Station-level ridership for 신분당선, 김포골드라인, 의정부경전철, GTX-A, 부산김해경전철, and the 구리/남양주 stations of 8호선 and 진접선: no file dataset found on data.go.kr by keyword search. The 경기도 portal (data.gg.go.kr) and each operator's site were not searched.
- The period that 광주 15119949 sums.
- Whether the Seoul `seq` numbers stay stable; today they decrease by one per month, and the page must be read to get the newest.
- Whether the Seoul file list goes back before 2024-05 (the page shows 30 files; paging not tested).
- The data.go.kr APIs (서울교통공사 실시간, 국토교통부 TAGO) need a key and were not tested.
- overpass.kumi.systems was not used; all Overpass numbers are from overpass-api.de, which answered HTTP 502 twice out of eight calls.
- KOSIS licence per table.
