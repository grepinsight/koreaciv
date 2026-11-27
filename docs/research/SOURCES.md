# koreaciv: key-free data sources, probed 2026-11-27 (KST)

Every row marked VERIFIED was fetched with curl or python urllib on 2026-11-27, returned HTTP 200, and the bytes were inspected. Sample files sit beside this file (`sample_*`), helper scripts in `bin/`, leftovers in `raw/`. Requests used a generic browser User-Agent, no personal data, one to two seconds apart per host.

Status words: VERIFIED (fetched and read), PARTIAL (fetched, but incomplete coverage, reason given), FAILED (what was seen), NEEDS-KEY, NOT TESTED.

## 0. Four findings that change the plan

1. **KOSIS works without a key.** KOSIS (Korean Statistical Information Service, kosis.kr, the national statistics portal) serves any table through the same endpoints its own web page uses. A session cookie from one GET is enough. `bin/kosis_fetch.py ORG TBL out.csv` does it and was used for 20+ tables below. This is unofficial: it can break when the page changes, and the official route is the free KOSIS OpenAPI key.
2. **data.go.kr file datasets download without login** (two POST/GET calls, `bin/datagokr.py PK out`). "Link" type datasets (PORT-MIS, 재해연보, 지진연보, 태풍경로, 한국도로공사 교통량) do not: they only redirect to the provider site.
3. **The administrative map changed in 2026.** The newest boundary file (2026-10-01) has 16 시도: 광주광역시 (29) and 전라남도 (46) merged into 전남광주통합특별시 (code 12), Incheon has new 구 (제물포구 28125, 영종구 28155, 검단구 28290), 화성시 has four 일반구. Almost all statistics below are 2023 to 2025 vintage on the 17-시도 map. Use the 2025-12-31 boundary file for joins, or crosswalk.
4. **The 2025 census is out.** 인구총조사 2025 sample tables (education, commute mode, religion, birthplace, occupation) were released on KOSIS on 2026-11-24, at 시군구 level. No need for the 2015 religion table.

## 0.1 How the KOSIS key-free route works (used by many themes)

- Step 1: `GET https://kosis.kr/statHtml/statHtmlContent.do?orgId=<ORG>&tblId=<TBL>&conn_path=I2`. Sets `JSESSIONID`. The HTML embeds `var g_jsonStatInfo = '{...}'` with table name, unit, periods, items and classification members.
- Step 2: `POST https://kosis.kr/statHtml/downGrid.do` with the page's `ParamInfo` form fields plus: `fieldList` (JSON array of `{"targetId":"PRD","targetValue":"","prdValue":"Y,2023,@"}`, one `{"targetId":"ITM_ID","targetValue":"T1","prdValue":""}` per item, one `{"targetId":"OV_L1_ID","targetValue":"<member id>","prdValue":""}` per member of class 1, `OV_L2_ID` for class 2, and so on), `colAxis=TIME,ITEM`, `rowAxis=<class ids>`, `view=csv`, `viewKind=2`, `viewSubKind=2_3`, `downGridCsvType=ANSI`, and **`isFirst=Y`** (with `isFirst=N` the server answers HTTP 500). Headers: `X-Requested-With: XMLHttpRequest`, `Referer` = the step 1 URL. Response: JSON `{"file":"<name>.csv"}`.
- Step 3: `POST https://kosis.kr/statHtml/downNormal.do` with the same form plus `file=<name>`. Response: the CSV.
- Output: CSV, **CP949**, two header rows (period, then item), names only, no region codes. `POST /statHtml/html.do` with the same form returns the grid as JSON-wrapped HTML instead.
- Table discovery: `POST https://kosis.kr/search/searchStatDBAjax.do` with `query=<words>&startCount=0&resultCount=30&sort=RANK&collection=STAT_DB` returns JSON (`ORG_ID`, `TBL_ID`, `TBL_NM`, period range). `bin/ksearch.sh "<words>"`. It does not index the e-지방지표 tables (`DT_1YL...`).
- **The limit:** the page metadata lists only the default (top-level) members of a hierarchical classification. Lower-level member ids (시군구 under 시도) come from `/statHtml/treeInfo.do`, which answered HTTP 500 to every form I tried. Workaround used: send candidate ids; the server silently ignores unknown ones.
  - Statistics Korea tables use the KOSTAT 5-digit 시군구 code as the member id (`11010` = 종로구). Sending all codes from `boundaries_sgg_codes_20251231.csv` returned full 시군구 coverage (`--sgg A=`).
  - Other ministries use their own ids (`A0101` at the tax service, `2017zone_3101` at the labour ministry). Sequential brute force worked for some, not all. Each case is noted below.
  - With a KOSIS OpenAPI key this problem disappears (`objL1=ALL`).
- Licence: KOSIS site policy is KOGL type 1 (공공누리 제1유형, attribution) for Statistics Korea content; tables from other agencies carry that agency's terms. Not checked per table.

## A. Base map

### A1. 시도 and 시군구 boundaries: VERIFIED

- **Best: vuski/admdongkor** (GitHub).
  - `GET https://raw.githubusercontent.com/vuski/admdongkor/master/ver20251231/HangJeongDong_ver20251231.geojson` : HTTP 200, 34,635,834 bytes, GeoJSON, UTF-8, CRS84 (WGS84 lon/lat). 3,557 행정동 polygons, 17 시도, 252 시군구. Dissolve by `sgg` for 시군구 and by `sido` for 시도.
  - `.../ver20261001/HangJeongDong_ver20261001.geojson` : 34,652,038 bytes, 3,559 features, **16 시도**, 256 시군구 (see finding 3).
  - Ready-made dissolved files: `https://raw.githubusercontent.com/vuski/admdongkor/master/parquet/simplified/sgg_20261001_light.parquet` (1,024,236 bytes, GeoParquet, EPSG:4326, 256 rows, columns `sggcd, sggnm, sidocd, sidonm, area, geometry` as WKB) and `sido_20261001_light.parquet` (502,502 bytes, 16 rows). Every quarter since 2024-01-01 exists under the same names. Reading needs pyarrow (`uv run --with pyarrow`); the GeoJSON needs nothing.
  - Properties: `adm_nm, adm_cd2, sgg, sido, sidonm, sggnm, adm_cd`.
  - Code systems in one file: `adm_cd2` (10 digits) and `sgg` (5 digits) are 행정안전부 행정구역코드; `adm_cd` (8 digits) is the Statistics Korea (KOSTAT) code, so `adm_cd[:5]` is the KOSTAT 시군구 code. One KOSTAT code per 행안부 시군구 in both vintages. Extracted crosswalks: `boundaries_sgg_codes_20251231.csv`, `boundaries_sgg_codes_20261001.csv` (`sgg_mois5,kostat5,sido_nm,sgg_nm`).
  - Samples: `{'adm_nm': '서울특별시 종로구 사직동', 'adm_cd2': '1111053000', 'sgg': '11110', 'sido': '11', 'sidonm': '서울특별시', 'sggnm': '종로구', 'adm_cd': '11010530'}`; `27720,22520,대구광역시,군위군`; `51110,32010,강원특별자치도,춘천시`; `52111,35011,전북특별자치도,전주시완산구`.
  - Vintage check: 강원특별자치도 (51), 전북특별자치도 (52) and 군위군 in 대구 (27720) are all present in ver20251231.
  - Licence: CC BY 4.0 for the repository's data (`LICENSE-DATA`); source data is SGIS, KOGL type 1. Attribution to SGIS and to vuski/admdongkor must be kept.
- **Fallback: southkorea/southkorea-maps** (GitHub). Listed through the GitHub tree API, not downloaded. Newest set is `kostat/2018/json/skorea-municipalities-2018-topo-simple.json` (553,388 bytes) and `skorea-provinces-2018-topo-simple.json` (218,804 bytes). 2018 vintage: no 강원특별자치도, 전북특별자치도 or 군위 move. Use only as a last resort.

### A2. Elevation: VERIFIED

- **Best: NOAA ETOPO 2022 15 arc-second through the PIFSC ERDDAP server** (ERDDAP is NOAA's data server that cuts subsets by URL).
  - `GET https://oceanwatch.pifsc.noaa.gov/erddap/griddap/ETOPO_2022_v1_15s.nc?z%5B(33):4:(43)%5D%5B(124):4:(132)%5D` : HTTP 200, 1,169,992 bytes, NetCDF classic, 4.0 s. Stride 4 gives 1 arc-minute (about 1.85 km), a 601 x 481 grid. Saved as `sample_etopo2022_15s_stride4_124-132E_33-43N.nc`.
  - Same query with `.csv` and stride 16: HTTP 200, 720,250 bytes, 18,271 rows, columns `latitude,longitude,z` (second header line holds units). Rows: `33.00208333333333,124.00208333333333,-49.0`; `33.00208333333333,124.06875,-49.0`; `33.00208333333333,124.13541666666667,-52.0`. CSV needs no NetCDF reader; at stride 4 expect about 11 MB.
  - Longitude runs 0 to 360 on this server, which is fine for 124 to 132 E. Licence text in the metadata: free to use and redistribute (US government, public domain in practice).
- **Fallback: AWS Terrain Tiles (Mapzen terrarium PNG).** `GET https://s3.amazonaws.com/elevation-tiles-prod/terrarium/7/109/49.png` : HTTP 200, 94,889 bytes, 256 x 256 8-bit RGB. Decoded with a 40-line pure-Python PNG reader: `height = R*256 + G + B/256 - 32768`, range in that tile -2072 m to 2199 m. Web Mercator tiles; zoom 7 covers the peninsula in about 12 tiles. Sources are SRTM, GMTED, ETOPO1; attribution required per the Mapzen terrain notice.
- **Fallback: Copernicus DEM GLO-90.** `GET https://copernicus-dem-90m.s3.amazonaws.com/Copernicus_DSM_COG_30_N37_00_E127_00_DEM/Copernicus_DSM_COG_30_N37_00_E127_00_DEM.tif` with `Range: bytes=0-1023` : HTTP 206, a 1200 x 1200 float32 deflate GeoTIFF header. One file per degree cell, needs a TIFF decoder. Header only was verified.
- FAILED: NOAA NCEI THREDDS subset (`www.ngdc.noaa.gov/thredds/ncss/...ETOPO_2022_v1_60s...`) returned HTTP 500, first an assertion error, then `IOException: No space left on device`.

### A3. Land cover: VERIFIED (500 m), 10 m and 100 m products not usable without a TIFF decoder

- **Best: NASA GIBS WMS, MODIS IGBP land cover** (MCD12Q1, 500 m, 17 classes).
  - `GET https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi?SERVICE=WMS&VERSION=1.1.1&REQUEST=GetMap&LAYERS=MODIS_Combined_L3_IGBP_Land_Cover_Type_Annual&STYLES=&SRS=EPSG:4326&BBOX=124,33,132,43&WIDTH=1920&HEIGHT=2400&FORMAT=image/png&TIME=2024-01-01` : HTTP 200, 565,493 bytes, RGBA PNG, 1.8 s. At 1920 x 2400 one pixel is 15 arc-seconds (about 460 m).
  - **Exactly 15 distinct colours, no anti-aliasing**, so each pixel decodes to a class with a pure-Python PNG reader (`bin/pngcolors.py`). Time range from GetCapabilities: 2001-01-01 to 2024-01-01, yearly.
  - Palette from `https://gibs.earthdata.nasa.gov/colormaps/v1.3/MODIS_IGBP_Land_Cover_Type.xml` (HTTP 200, saved as `gibs_igbp_colormap.xml`): `#218a21` Evergreen Needleleaf, `#31cc31` Evergreen Broadleaf, `#98cc31` Deciduous Needleleaf, `#96fa96` Deciduous Broadleaf, `#8dba8d` Mixed Forests, `#ba8d8d` Closed Shrublands, `#f5deb3` Open Shrublands, `#daeb9d` Woody Savannas, `#ffd500` Savannas, `#f0b967` Grasslands, `#4783b5` Permanent Wetlands, `#faef73` Croplands, `#ff0000` Urban and Built-up, `#999356` Cropland/Natural Vegetation Mosaics, `#ffffff` Snow and Ice, `#bfbfbd` Barren, `#86cae3` Water, `#646464` Unclassified.
  - Pixel counts in the 2024 image: water 2,572,502; deciduous broadleaf 802,237; croplands 423,840; woody savannas 271,976; mixed forests 196,454; urban 74,315.
  - Licence: NASA open data, no restriction; cite MCD12Q1 and GIBS.
- FAILED: ESA WorldCover WMS (`https://services.terrascope.be/wms/v2`, layer `WORLDCOVER_2021_MAP`): connection reset three times (HTTP/2 INTERNAL_ERROR, then reset on HTTP/1.1).
- Exists but heavy: WorldCover 10 m tiles on S3. Listing `https://esa-worldcover.s3.eu-central-1.amazonaws.com/?list-type=2&prefix=v200/2021/map/ESA_WorldCover_10m_2021_v200_N36E126` returned one key of 87,371,384 bytes per 3-degree tile (COG GeoTIFF, CC BY 4.0). About 12 tiles for the peninsula.
- FAILED: Copernicus Global Land Cover 100 m at the S3 path I guessed (`s3-eu-west-1.amazonaws.com/vito.landcover.global/v3.0.1/2019/E120N40/...`): HTTP 404.
- NOT TESTED: 환경부 토지피복지도 (EGIS). It is distributed through a login portal.

### A4. Rivers, lakes, coastline: VERIFIED, but Natural Earth is thin for Korea

- Natural Earth 10m: `GET https://naciscdn.org/naturalearth/10m/physical/ne_10m_rivers_lake_centerlines.zip` : HTTP 200, 2,079,507 bytes, shapefile. GeoJSON copies (no shapefile reader needed): `https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_rivers_lake_centerlines.geojson` (7,307,743 bytes), `ne_10m_lakes.geojson` (5,043,554), `ne_10m_coastline.geojson` (10,110,735). Public domain.
- Inside 124 to 132 E, 33 to 43 N: rivers 8 features (Han, Namhan, Nakdong, Yalu, Tumen, Di'er Songhua, Erdao), lakes 1 (Supung Reservoir), coastline 71 segments. **금강, 영산강, 섬진강, 임진강 are missing.**
- Better for Korea: OpenStreetMap `waterway=river`. Overpass count for South Korea: 2,686 ways (query in `bin/q_rail.txt`). The vuski boundary polygons give a far better coastline than Natural Earth.

### A5. Roads and railways: VERIFIED (with caveats about Overpass servers)

- Overpass query (`bin/q_motorway.txt`): `[out:json][timeout:120]; area["ISO3166-1"="KR"][admin_level=2]->.kr; way["highway"="motorway"](area.kr); out geom qt;` sent as POST `data=`.
  - `https://overpass.kumi.systems/api/interpreter` : HTTP 200, **31,265,906 bytes, 78 s**, 20,347 ways, 121,384 nodes, OSM base 2026-07-28 (this mirror is four months stale).
  - `https://overpass-api.de/api/interpreter` : **HTTP 406 with a browser User-Agent**; with a descriptive User-Agent it answered 502 "server at capacity" once and worked on later calls (60 to 85 s). Use a descriptive User-Agent and retry with backoff.
  - `https://overpass.private.coffee/api/interpreter` : timed out at 180 s.
  - Tags: `ref` (route number: 1 = 경부, 10 = 남해, 15 = 서해안, 55 = 중앙), `name`, `name:en`, `lanes`, `maxspeed`, `operator`. Sample in `sample_overpass_motorway_3ways.json`.
- Counts from overpass-api.de (OSM base 2026-11-27): `highway=trunk` 25,637 ways; `railway=rail` 21,893 ways, of which `usage=main` 11,696; KTX appears as `route=train` + `service=high_speed` relations (경부선 KTX 서울 → 부산 and others).
- Geofabrik extract (HEAD only): `https://download.geofabrik.de/asia/south-korea-latest.osm.pbf` 292,804,358 bytes; `south-korea-latest-free.shp.zip` 593,612,012 bytes; both dated 2026-11-26.
- Licence: ODbL, attribution "© OpenStreetMap contributors".

## B. People and economy

### B6. Population by age, 시군구: VERIFIED

- 행정안전부 주민등록 인구통계. The scripted POST works with no cookie.
  - `POST https://jumin.mois.go.kr/downloadCsvAge.do?searchYearMonth=month&xlsStats=2` (`xlsStats=2` = all 시군구, `3` = all 읍면동), header `Referer: https://jumin.mois.go.kr/ageStatMonth.do`, body `sltOrgType=1&sltOrgLvl1=A&sltOrgLvl2=&gender=gender&sum=sum&sltUndefType=&searchYearStart=2025&searchMonthStart=12&searchYearEnd=2025&searchMonthEnd=12&sltOrderType=1&sltOrderValue=ASC&sltArgTypes=10&sltArgTypeA=0&sltArgTypeB=100&category=month`. `sltArgTypes` is the band width (10 years here; 5 and 1 are offered by the form). The month must be two digits.
  - HTTP 200, 103,040 bytes, CSV, **CP949**, 294 data rows (시도 totals and 시군구, including 일반구). Vintage: December 2025; the form offers up to October 2026.
  - Columns: `행정구역`, then for 계, 남, 여: `2025년12월_계_총인구수`, `..._연령구간인구수`, `..._0~9세` to `..._100세 이상`. Numbers are quoted with thousands commas.
  - Code system: the 10-digit 행정구역코드 is inside the name, `"서울특별시 종로구 (1111000000)"`; the first 5 digits equal `sgg` in the boundary file.
  - Rows: `"서울특별시  (1100000000)","9,299,548",...`; `"서울특별시 종로구 (1111000000)","137,048","137,048","5,090","9,193","20,206",...`; `"서울특별시 중구 (1114000000)","117,805",...`.
  - Licence: not stated in the download; 행안부 statistics are normally KOGL type 1. Confirm on the site footer.
- Fallback: KOSIS `DT_1YL20631` 고령인구비율 (monthly to 2026-10, items 65세이상인구 and 전체인구), reachable through the key-free route.

### B7. GRDP (지역내총생산): VERIFIED at 시군구 for 15 시도, 2023

- **Best: the 16 provincial "시군구 GRDP" tables on KOSIS** (2020 base year, 2023 newest, unit 백만원, nominal and real, 19 industry rows each: total, net product taxes, gross value added, then 16 industries). Fetched with `bin/kosis_fetch.py <org> <tbl> out.csv --periods 2023`.

| 시도 | orgId | tblId | regions returned |
|---|---|---|---|
| 서울 | 201 | DT_201012_D040027 | 25 구 + total |
| 부산 | 202 | DT_F10107 | 16 + total |
| 대구 | 203 | DT_2020Y22GRDP1 | 9 (with 군위군) + total |
| 인천 | 204 | DT_2020Y23GRDP1 | 10 + total |
| 광주 | 205 | DT_2020Y24GRDP1 | 5 + total |
| 대전 | 206 | DT_2020Y25GRDP1 | 5 + total |
| 울산 | 207 | DT_GRDP_2020_01 | 5 + total |
| 경기 | 210 | DT_GRDP004_2020 | 31 시군 + total |
| 강원 | 211 | DT_2020Y32GRDP1 | 18 + total |
| 충북 | 212 | DT_2020Y33GRDP1 | 11 + total |
| 충남 | 213 | DT_2020Y34GRDP1 | 15 + total |
| 전북 | 214 | DT_2020Y35GRDP1 | 14 + total |
| 전남 | 215 | DT_2020Y36GRDP1 | 22 + total |
| 경북 | 216 | DT_GRDP202037_01 | 23 + total |
| 경남 | 217 | DT_2020Y38GRDP1 | 18 + total |
| 제주 | 218 | DT_2020GRDP39_01 | 2 + total |

  - Total: 229 시군구 units plus 16 시도 rows. 세종 has no sub-units; take it from `DT_1C91`. Cities with 일반구 (수원, 성남, 청주, 창원 and others) are reported at city level, so GRDP joins to about 229 units, not 252.
  - Each file is CSV, CP949, 3 to 26 KB. Header rows `"시군구별(1)","경제활동별(1)",2023,2023` and `...,명목,실질`. Rows: `"강원특별자치도","지역내총생산(시장가격)",62160748,56387533`; `"서울시","제조업",20144396,19548126`; combined sample `201,종로구,34903415` in `sample_kosis_sgg_grdp_2023_nominal.csv` (244 rows).
  - Traps: item ids differ by province (`T1`, `T001`, `C01`), 대구 has its two columns swapped, labels differ (서울시 versus 서울특별시), region member ids are KOSTAT codes in most provinces but local serial numbers in 서울, 경기, 울산. Join by name within 시도.
  - Cross-check passed: Seoul total 553,011,544 백만원 equals the OECD value below.
- **시도 fallback 1: KOSIS `101 / DT_1C91`** 시도별 경제활동별 지역내총생산, 1985 to 2024, 2020 base, 33 industry rows. Metadata read; the sibling table `101 / DT_1C86` (per-capita GRDP, 지역총소득, 개인소득, to 2022, 2015 base) was downloaded: `"서울특별시",51612,57236,26112,24455` (천원, 2022p).
- **시도 fallback 2: OECD SDMX.** `GET https://sdmx.oecd.org/public/rest/data/OECD.CFE.EDS,DSD_REG_ECO@DF_GDP,2.4/A.TL3......?startPeriod=2021&format=csvfilewithlabels` : HTTP 200, 30,924,700 bytes for all OECD regions; 1,122 Korean rows. OECD TL3 for Korea is the 17 시도 (`KR011` Seoul to `KR071` Jeju), 2021 to 2024, total GDP only (no industry split), plus EMP and POP. Key order: `FREQ.TERRITORIAL_LEVEL.REF_AREA.TERRITORIAL_TYPE.MEASURE.ACTIVITY.PRICES.UNIT_MEASURE`; put the 17 codes joined by `+` in position 3 to avoid the 30 MB download. Row: `KR011, Seoul, 2023, 553011544, unit multiplier 6, KRW`. Licence: OECD terms (CC BY 4.0 since 2024).

### B8. Jobs by industry (KSIC sections): VERIFIED at 시도, PARTIAL at 시군구

- 시도: KOSIS `101 / DT_1K52F01` 전국사업체조사 `시도·산업·사업체구분별 사업체수, 종사자수` 2020 to 2024, KSIC 11th revision down to 5 digits (20 sections, 74 divisions, 230, 497, 1,200), and `DT_1K52F08` with 매출액. Metadata read, same route as the tables that were downloaded.
- 시군구 for the 9 provinces: KOSIS `118 / DT_118N_SAUPM78` 고용노동부 사업체노동실태현황 2024 (built on 전국사업체조사). Downloaded complete: 153 시군 + 9 도, 19 KSIC sections, 사업체수 and 총종사자수 (193,773 bytes with all sections). Member ids are `2017zone_3101`... found by brute force over `2017zone_{31..39}{00..69}`. Rows: `"경기도","소계","전체","전규모",4791226`; `"경기도","성남시","전체","전규모",457785`; `"경기도","수원시","D.전기, 가스, 증기 및 공기 조절 공급업(35)","전규모",591`.
- 시군구 for the 8 metropolitan cities: `118 / DT_118N_SAUPM75`. Only the 8 city totals came back; the 76 구 and 군 member ids did not match any pattern I tried. **This is the gap**: 구-level industry employment in 서울, 부산, 대구, 인천, 광주, 대전, 울산, 세종 is not reachable key-free yet.
- The Statistics Korea 시군구 tables of 전국사업체조사 were not found through the search endpoint. With a KOSIS key they are a single call.

### B9. Occupation, education, commute mode, birthplace: VERIFIED at 시군구 (birthplace at 시도)

- Occupation: KOSIS `101 / DT_1ES3A31S` 지역별고용조사 "시군구/직업별 취업자(8차)", half-yearly to 2026 H1, 228 시군구 x 7 occupation groups, unit 천명. Downloaded (53,495 bytes). Region ids are 4 digits and names carry the 시도 (`'1101', '서울 종로구'`). Rows: `"서울 종로구","계",70`; `"서울 종로구","관리자, 전문가 및 관련종사자",25`; `"서울 종로구","사무 종사자",15`.
- Education: `101 / DT_1PC2504` 인구총조사 2025 "성별/교육정도별/경제활동상태별 인구(15세 이상)-시군구", 20% sample. Downloaded with `--sgg A=`: 2,565 rows = 285 regions x 9 education levels (104,693 bytes). Rows: `"전국","계","계",44798297,27345472`; `"금천구","계","계",204866,133270`; `"금천구","계","초등학교",14124,3965`. 대졸 비율 = 대학교(4년제 이상) and above over 계.
- Commute mode: `101 / DT_1PA2504` 2025 `통근·통학별/소요시간별/이용 교통수단별 인구(12세 이상)-시군구`. Downloaded: 285 regions. Columns: 계, 단일 수단-계, 걸어서만 이동, 자전거, 승용차/승합차, 화물차, 광역/시내/마을버스, 통근통학차량, 고속/시외버스, 전철/지하철, 철도, 택시, 개인형 이동장치, 기타, 복합수단. Row: `"종로구","통근","계",64695,56950,14257,994,14061,338,11955,502,146,13594,207,135,698,61,7744`.
- Birthplace: `101 / DT_1PB2505` 2025 "현 거주지별/성별/연령별/출생지별 인구-시도". Metadata read (items are birth 시도, rows are residence 시도), not downloaded.
- Census occupation at 시군구: `DT_1PC2512` (2025, residence x workplace x occupation) and `DT_1PC2516`-style tables exist in search results; not downloaded.
- All census region rows are in KOSTAT order with names only; 중구, 동구, 서구 repeat across cities, so keep the preceding 시도 row as context when parsing.

### B10. Income: VERIFIED at 시군구

- KOSIS `133 / DT_133001N_4215` 국세청 `4.2.15 시·군·구별 근로소득 연말정산 신고현황(주소지)`, 2016 to 2023. Downloaded complete for 2023: 247 regions (18 시도 rows + 229 시군구), items 인원 (명) and 금액 (백만원), rows 급여총계 and 과세대상근로소득(총급여) (23,305 bytes). Member ids are serial (`A0101` = 강남구, 가나다 order), found by brute force over `A{01..17}{01..45}`. Rows: `"서울","소계",급여총계,4083312,210973264`; `"서울","강남구",급여총계,238731,20649805`; `"서울","강동구",급여총계,202588,9872141`. Average pay = 금액 / 인원 (강남구 about 86.5 million won).
- `133 / DT_133001N_4214` is the same by workplace (원천징수지), to 2024.
- 시도 fallback: `101 / DT_1C86` 1인당 개인소득 (to 2022), downloaded.

### B11. Lens candidates

| Lens | Source | Level, vintage | Status |
|---|---|---|---|
| 고령화 (65+ share) | jumin CSV above; KOSIS `101 / DT_1YL20631` | 시군구, 2025-12 or monthly | VERIFIED (jumin) |
| 인구 증감 | two jumin downloads a year apart | 시군구 | VERIFIED by construction |
| 소멸위험지수 inputs | jumin CSV with `sltArgTypes=5` gives women 20 to 39 and 65+ | 시군구 | VERIFIED (10-year bands fetched; 5-year is the same form field) |
| 합계출산율 | KOSIS `101 / DT_1B81A17`, downloaded, 282 rows | 시군구, 2024 and 2025 | VERIFIED. `"종로구",0.465,0.448`; `"전국",0.799,0.748` |
| 재정자립도 | KOSIS `101 / DT_1YL20921`, 2001 to 2026 | 시군구 | PARTIAL: 152 of about 243 units. All 시 and 구 came back; 군 and 광주/전남 did not (their member ids are not the KOSTAT codes I sent). `"서울특별시",종로구,49.13,39.84` |
| 주택 유형 | KOSIS `101 / DT_1JU1503`, `DT_1JU2022` (주택총조사, 2015 to 2025) | 시군구 | NOT TESTED beyond search |
| 아파트 가격 | KOSIS `408 / DT_KAB_11672_S15` 아파트 매매 실거래 평균가격 (만원/㎡, monthly to 2026-08) | 시도 only (29 regions); `DT_KAB_11672_S5` is a 시군구 quarterly index | metadata only |
| 대졸 비율 | census `DT_1PC2504` above | 시군구, 2025 | VERIFIED |
| 종교 | KOSIS `101 / DT_1PM2508` 인구총조사 **2025** 성별/연령별/종교별 인구-시군구 (불교, 개신교, 천주교, 원불교, 유교, 천도교, 대순진리회, 대종교, 기타, 없음); `DT_1PM1502` is the 2015 one | 시군구 | metadata read; same route and same region ids as the two census tables downloaded |
| 외국인 비율 | KOSIS `110 / TX_11025_A001_A` 행안부 시군구별 외국인주민 현황, 2015 to 2024 | 시군구 | PARTIAL: 159 of 282 regions with ids `11101HJG<kostat5>`. `"서울특별시","종로구","합계 (명)",계,13429` against 총인구 144,486 |
| 투표 결과 | data.go.kr `15025528` 대통령선거 개표결과 and `15025527` 국회의원선거 개표결과 | 투표구, 2025-06-03 and 2024-04-10 | VERIFIED, see below |
| 미세먼지 | KOSIS `106 / DT_106N_03_0200145` PM2.5 월별 도시별 (171 cities, to 2025-10) | city | PARTIAL: only the national row downloaded (dotted member ids). OECD `DSD_REG_ENV`-type regional air pollution flows exist at 시도; AirKorea needs a data.go.kr key |

- Elections (중앙선거관리위원회 through data.go.kr, no login):
  - `bin/datagokr.py 15025528` : 13,159,711 bytes, CSV, **UTF-8 with BOM**, 169,748 rows, file "제21대 대통령선거 개표결과" (2025-06-03). Columns `시도명,구시군명,읍면동명,투표구명,후보자,득표수`. 253 구시군. Long format: 후보자 holds `선거인수`, `투표수`, then `더불어민주당 이재명` and the others. Rows: `서울특별시,종로구,거소·선상투표,,선거인수,148`; `...,투표수,140`; `...,더불어민주당 이재명,64`.
  - `bin/datagokr.py 15025527` : 7,588,808 bytes, CSV, **CP949**, 126,901 rows, "제22대 국회의원선거 개표결과" (2024-04-10). Columns `시도명,선거구명,법정읍면동명,투표구명,후보자,득표수`. Keyed by 선거구 (constituency), so a 선거구 to 시군구 mapping is needed; 읍면동 names are 법정동.
  - **The 2022 presidential election (제20대) was not fetched.** The dataset page serves its newest file; older files of the same dataset were not tested. 비례대표 results are dataset `15144273` (not fetched) and are the cleaner party-share lens at 시군구.
  - Licence: not captured by the script; the dataset page states 이용허락범위.

## C. Sites

### C12. Power plants: VERIFIED

- WRI Global Power Plant Database v1.3: `GET https://raw.githubusercontent.com/wri/global-power-plant-database/master/output_database/global_power_plant_database.csv` : HTTP 200, 11,973,385 bytes, CSV UTF-8. 132 rows with `country == 'KOR'`: Hydro 36, Gas 33, Coal 18, Solar 17, Wind 12, Nuclear 6, Waste 4, Oil 3, Biomass 2, Tidal 1. Columns `name, capacity_mw, latitude, longitude, primary_fuel, commissioning_year, owner, source`. Rows: `Hanbit, 5900.0, 35.4105, 126.4175, Nuclear, KHNP`; `Hanul, 5900.0, 37.0931, 129.3830, Nuclear`; `Yeongheung, 5080.0, 37.2369, 126.4361, Coal, KOSEP`. Vintage about 2018 to 2021 (no 신한울, no recent closures). CC BY 4.0. Filtered copy: `sample_wri_powerplants_kor.csv`.
- Nuclear units: data.go.kr `15046076` 원자력안전위원회 국내 원자력발전소 현황 (2025-06-12), 3,391 bytes, CSV, UTF-8. Columns `번호,구분,발전소명,호기,노형,원자로공급사,용량1(MWe),용량2(MWe),건설허가일,...,설계수명만료일`. Rows: `1,정지원전,고리,#1,PWR,W/H,587,...`; `1,운영원전,고리,#2,PWR,W/H,650,...`. No coordinates; join to WRI by plant name.
- OSM: `power=plant` in South Korea, 4,236 objects (count only).
- NOT TESTED: EPSIS (전력통계정보시스템). data.go.kr search shows per-company files (남동, 남부, 동서 발전) and provincial lists, no single national file.

### C13. Mines, industrial complexes, shipyards: PARTIAL

- 국가산업단지: data.go.kr `15085874` 한국산업단지공단 전국산업단지현황통계_국가산업단지 (2026 Q2), 7,608 bytes, CSV, CP949, 95 rows. Columns `유형,시도,시군,단지명,조성상태,지정면적(천제곱미터),관리면적,산업시설구역_...,입주업체(개),가동업체(개)`. Rows: `국가,서울,구로구,서울디지털 ①,완료,1922,1921,...,15610,14242`; `국가,부산,강서구,명지·녹산 (① + ②),완료,8841,8814,...,1628,1304`. **No coordinates and no employment column**: place by 시군 centroid or match OSM `landuse=industrial` names (2,614 named objects). Sibling datasets: `15085886` 일반, `15085880` 도시첨단, `15085881` 시도별현황.
- Mines: data.go.kr `15067760` 한국광해광업공단 전국광산 통계 현황(비금속광산), 841 bytes, CP949, counts by 시도 only: `2022-12-31,가행광,86,7,42,62,...` (강원 86 active). OSM `landuse=quarry`: 171 objects. No national point list of mines was found key-free. USGS MRDS WFS: the request I sent returned an OGC exception (wrong layer name), not retried.
- Shipyards: OSM `industrial=shipyard` only 7 objects. Steel mills and semiconductor fabs: no list found; these need a hand-made table with citations.

### C14. Ports and airports: VERIFIED

- Ports: KOSIS `146 / DT_MLTM_1310` 해양수산부 "외내항 품목별 화물 입출항현황", monthly 2011-01 to 2026-09, unit R/T (revenue tons), 30 named ports plus 기타 x 33 cargo groups x (전체, 수입, 수출). Downloaded for 2025-12: `"총계","총계","전체",136957286,116672532,12462008,104210524,20284754`; `"부산",...,39330160,...`; `"인천",...,13056992,...`; `"평택·당진",...,10952142,...`. Columns: 계, 수출입계, 국적선, 외국선, 연안. Sum 12 months for a year. No coordinates (31 names, geocode once by hand or from OSM).
- FAILED: data.go.kr port datasets (`15050707`, `15050709`, `15050714`) are link type and redirect to PORT-MIS.
- Airports: data.go.kr `15002610` 한국공항공사 공항별 여객실적 (2025), 2,424 bytes, CP949, 47 rows. Columns `연도,공항,노선,정기_부정기여부,여객성인도착,여객성인출발,여객유아도착,여객유아출발`. Rows: `2025,인천_INCHEON,국제선,정기,36225545,36182318,150470,162832`; `2025,김포 _GIMPO,국내선,정기,8901141,8864667,80406,81104`. Includes 인천. OSM `aeroway=aerodrome`: 101 objects for coordinates.
- Also KOSIS `381 / DT_920005_B001` 공항별 통계 (monthly, 2005 to 2026-10), metadata only.

### C15. Military installations: VERIFIED

- Overpass (`bin/q_mil.txt`): `( nwr["landuse"="military"](area.kr); nwr["military"](area.kr); ); out tags center qt;` on overpass-api.de with a descriptive User-Agent: HTTP 200, 878,107 bytes, 70 s, OSM base 2026-11-27.
- **4,678 objects** (4,301 ways, 338 nodes, 39 relations). `military=` values: none (landuse only) 1,965, bunker 1,573, checkpoint 254, office 226, barracks 182, training_area 132, range 115, base 111, airfield 49, trench 42. 1,397 have a name. A name filter finds 19 US-related objects, including USAG Humphreys, Osan Air Base, Camp Carroll, Camp Walker, Camp Henry, Camp George, Camp Mujuk, the THAAD deployment base.
- Korean maps blur military sites by law, so OSM is sparse and uneven. For "sites with a magnitude" keep `military=base|airfield|barracks|naval_base` with a name and rank by polygon area. ODbL.

### C16. National parks, World Heritage, 국보: VERIFIED

- National park visitors: KOSIS `355 / TX_35501_A042` 국립공원공단 연간 탐방객 수, 1990 to 2025, 24 parks + total. Downloaded (458 bytes): `"총계",43310477`; `"지리산",3227019`; `"경주",4209932`; `"계룡산",2095104`. No coordinates (24 names).
- World Heritage: Wikidata SPARQL, `GET https://query.wikidata.org/sparql?query=...` with `Accept: text/csv` and a descriptive User-Agent, query `?item wdt:P1435 wd:Q9259 ; wdt:P17 wd:Q884` with `P625` and `P757` (`bin/q_wd_whs.rq`): HTTP 200, 2,667 bytes, 1.0 s, 21 rows. Rows: `Changdeokgung, 창덕궁, Point(126.991666666 37.579444444), 816`; `Hwaseong Fortress, 수원 화성, Point(127.010202777 37.280733333), 817`; `Jongmyo, 종묘, Point(126.993611111 37.574722222), 738`. CC0.
- 국보 and other designated heritage: 국가유산청 open API, **no key**. `GET https://www.khs.go.kr/cha/SearchKindOpenapiList.do?ccbaKdcd=11&pageUnit=5&pageIndex=1` : HTTP 200, XML UTF-8, `<totalCnt>372</totalCnt>` for 국보 (`ccbaKdcd=11`; 12 = 보물, 13 = 사적). Fields `ccbaMnm1` (name), `ccbaCtcdNm` (시도), `ccsiName` (시군구), `ccbaCtcd`, `ccbaAsno`, `longitude`, `latitude`. Rows: `서울 숭례문, 서울, 중구, 126.975312652739, 37.559975221378`; `서울 원각사지 십층석탑, 서울, 종로구`. Use `pageUnit=400` for all. KOGL type 1 per the agency's open-data page (not re-checked today).
- A published rule for "Wonders" could be: UNESCO sites, plus national parks ranked by visitors, plus 국보 that are buildings.

### C17. Universities: VERIFIED (enrolment and coordinates from two sources), R&D spending not found

- Enrolment: data.go.kr `15164558` 교육부 대학알리미 "재적 학생 현황_대학_학과별" (2026 공시), 17,714,645 bytes, CSV, UTF-8 with BOM, 61,116 rows (one per department), 280 schools after summing. Columns `공시연도,기준연도,학교코드,학교명,본분교명,대학구분,학교종류,설립구분,...,지역,...,학과명,...,학생정원,재학생_계_정원내,재학생_계_정원외,...`. Largest by 재학생_계_정원내: 한국방송통신대학교 325,553; 경북대학교 80,369; 경희대학교 80,020. **지역 is 시도 only; no address or coordinates.**
- Coordinates: Wikidata (`bin/q_wd_univ.rq`, instance of university or subclass, country South Korea, with P625): HTTP 200, 36,006 bytes, 299 distinct items with Korean labels; only 8 carry a student count. Join to 대학알리미 by Korean name.
- R&D spending per university (KISTEP, 대학알리미 연구비 수혜실적): data.go.kr search found other 대학알리미 files (`15164548` 재학생 충원율); the 연구비 file was not searched for by name. NOT TESTED.

### C18. Disasters, earthquakes, typhoons: VERIFIED

- 재해연보 by 시도: KOSIS `110 / DT_156003_013` 행정안전부 "자연재난 시도별 피해", 2020 to 2024, 17 시도 x 115 damage items (총피해액, 이재민, 인명, 건물, 소상공인, 농경지 and more). Downloaded for 2024: `"총피해액 (천원)","총계",910713075`; `"총피해액 (천원)","서울특별시",414010`. 시군구 level exists only in scattered 시군구기본통계 tables (one per municipality).
- FAILED: data.go.kr `15016405` 재해연보, `15050686` 지진연보, `15043568` 태풍경로 are link type.
- Earthquakes, global catalogue: `GET https://earthquake.usgs.gov/fdsnws/event/1/query?format=csv&starttime=1978-01-01&minlatitude=33&maxlatitude=39&minlongitude=124&maxlongitude=132&minmagnitude=3.5&orderby=magnitude` : HTTP 200, 30,041 bytes, 175 events. Columns `time,latitude,longitude,depth,mag,magType,...,place`. Times are UTC. Row: `2005-03-20T01:53:41.830Z,33.807,130.131,10,6.6,mwc,...,"28 km NNW of Maebaru, Japan"`. Public domain. The box includes Kyushu, so clip to the Korean polygon.
- Earthquakes, 기상청: `GET https://www.weather.go.kr/w/eqk-vol/search/korea.do` : HTTP 200, HTML table (번호, 발생시각, 규모, 깊이, 최대 진도, 위도, 경도, 위치), times in KST. Row: `2026/11/17 23:10:17, 3.6, 20, Ⅳ, 36.52 N, 127.96 E, 경북 상주시 북서쪽 22km 지역`. **The date and magnitude query parameters I sent were ignored**: it returned the current year only (61 events). The filter parameter names still need working out.
- Typhoon tracks: IBTrACS v04r01 West Pacific, `https://www.ncei.noaa.gov/data/international-best-track-archive-for-climate-stewardship-ibtracs/v04r01/access/csv/ibtracs.WP.list.v04r01.csv` : HEAD 200, 114,737,486 bytes, updated 2026-11-24; a range request for the first 3 KB returned the header (`SID,SEASON,NUMBER,BASIN,SUBBASIN,NAME,ISO_TIME,NATURE,LAT,LON,WMO_WIND,WMO_PRES,...,KMA_LAT,KMA_LON,KMA_CAT,KMA_WIND,...`). Includes the 기상청 track columns. Public domain. The full file was not downloaded.

### C19. Freight and trade flows: PARTIAL (no region-to-region freight matrix key-free)

- Domestic air routes, airport to airport: KOSIS `381 / DT_920005_B004` 한국공항공사 "국내선 노선별 통계", monthly 2005-01 to 2026-10, 84 routes, items 운항 (편), 여객 (명), 화물 (톤). Downloaded for 2026-10 (22 routes with traffic): `"합계","계","계",15639,2612480,17121.6`; `"김포-울산","계","계",186,20874,62.3`; `"인천-김해","계","계",312,41318,817.4`. Usable as trade-route arcs.
- Rail freight by line: KOSIS `357 / DT_357001_LE006` 한국철도공사 "선별 화물 수송실적(톤수)", 2016 to 2024, 55 lines x commodity (컨테이너, 시멘트, 석탄, 유류, 광석 and more). Downloaded: `"합계","합계",19733931`; `"합계","경부선",1601887`; `"합계","중앙선",3137223`. Arcs follow rail lines rather than origin and destination pairs. `DT_357001_LD007` is passengers by station (to 2024), metadata from search only.
- Port cargo by port (C14) gives node weights for sea routes.
- 국가교통DB (KTDB) origin-destination matrices: the site answered HTTP 200 on a public page, but the OD files are released through a data request form behind login. NOT VERIFIED as downloadable; treat as needs-login.
- 한국도로공사 전국 교통량 (data.go.kr `15062171`): link type, FAILED.

## D. Cross-cutting sources

| Source | Result |
|---|---|
| KOSIS statHtml (no key) | VERIFIED, section 0.1. Complete for flat tables and for Statistics Korea tables keyed by KOSTAT code; partial where member ids are agency-specific |
| KOSIS search endpoint | VERIFIED, JSON, no key |
| data.go.kr 파일데이터 | VERIFIED for file type (7 datasets downloaded), FAILED for link type (7 datasets) |
| Wikidata SPARQL | VERIFIED for points (World Heritage 21, universities 299). **Poor for 시군구 statistics**: the type-discovery query timed out (HTTP 504 after 65 s); a query over city, county and district-of-X types returned 216 distinct units, population for only 118, stale values (곡성군 109,739), and no 행정구역 code property in use |
| Overpass API | VERIFIED. overpass-api.de rejects browser User-Agents (406) and is often at capacity; kumi mirror is stale; allow 60 to 90 s per national query |
| OECD SDMX | VERIFIED, 시도 only (TL3 = 17 시도) |
| GitHub mirrors of Korean statistics | southkorea-maps is 2018; no maintained CSV mirror of KOSIS tables was found or needed |
| MDIS (microdata) | NOT TESTED; it requires login for downloads |

## E. Needs a key (all free; I did not sign up, signup times are from general knowledge, not verified today)

- **KOSIS OpenAPI** (kosis.kr/openapi): instant on registration. Removes the member-id problem (`objL1=ALL`), returns region codes with every row, covers every table above.
- **data.go.kr API key** (공공데이터포털): instant for most APIs, some need approval of a day or two. Opens AirKorea (미세먼지 by station), 국토교통부 실거래가 (apartment prices by 시군구), 한국전력거래소 발전설비, 기상청 지진 and 태풍.
- **SGIS** (통계청 통계지리정보): instant. Census boundaries and 시군구 statistics with KOSTAT codes in one API.
- **VWorld** (국토교통부): key tied to a registered domain. 연속지적, 산업단지 polygons, 토지피복.
- **ECOS** (한국은행): instant. Not needed; 지역소득 is on KOSIS.

## F. Files in this folder

- `bin/kosis_fetch.py`, `bin/kosis_form.py`, `bin/ksearch.sh`: KOSIS download and search. Options: `--periods`, `--last N`, `--ptype Y|M|H|F`, `--items`, `--pick CLASS=ids`, `--lvl CLASS=levels`, `--add CLASS=ids`, `--sgg CLASS=prefix`, `--info`.
- `bin/datagokr.py`, `bin/dgsearch.sh`: data.go.kr download and search.
- `bin/jumin.sh`: population POST. `bin/pngcolors.py`: pure-Python PNG palette reader. `bin/q_*.txt`, `bin/q_*.rq`: Overpass and SPARQL queries.
- `boundaries_sgg_codes_20251231.csv`, `boundaries_sgg_codes_20261001.csv`: 행안부 5-digit to KOSTAT 5-digit crosswalk.
- `sample_*`: one small file per verified source. Names ending `_cp949` are CP949; the rest are UTF-8.
