# koreaciv: more key-free data sources, probed 2026-11-27 (KST)

Continuation of `docs/research/SOURCES.md`. Same status words: VERIFIED (exact URL fetched, HTTP 200, bytes read), PARTIAL, FAILED, BLOCKED (works technically, terms forbid it), NEEDS-KEY, NOT TESTED. Requests used the User-Agent `Mozilla/5.0 (compatible; research-probe/1.0)`, one at a time, 1 to 2 s apart per host. Downloads are in `dl/`, helper scripts in `bin/`, scratch in `raw/`, all under this folder.

"What a reader sees" lines quote numbers from the downloaded files where they can; a line marked "expected" is a guess about a map nobody has drawn yet.

"Coverage n/229" is measured with `bin/cov.py`, which counts how many of the 229 시군구 units (2025-12-31 map, 일반구 folded into their city, 세종 as one unit) appear in a file.

## 0. Two findings that change the plan

### 0.1 KOSIS lower-level member ids are reachable without a key: `treeInfo.do` works

`SOURCES.md` section 0.1 says `/statHtml/treeInfo.do` answered HTTP 500 to every form. It answers HTTP 200 when the form looks like the one the page sends after its first grid query. `bin/ktree.py ORG TBL out.tsv` does it:

- GET `statHtmlContent.do?orgId=..&tblId=..&conn_path=I2` (cookie + `ParamInfo` form + `g_jsonStatInfo`).
- POST `https://kosis.kr/statHtml/treeInfo.do` with the `ParamInfo` fields plus: `fieldList` (the default period, every item, every default member, same JSON as for `downGrid.do`), `colAxis=TIME`, `rowAxis=<class ids>`, **`isFirst=N`**, `viewKind=1`, `view=table`, `periodStr` and `funcPrdSe` = the period letter, `selectAllFlag=N`, `classAllArr=[{"objVarId":..,"ovlSn":"1"},..]`, `classSet=[{"objVarId":..,"ovlSn":"1","visible":"true"},..]`, `orderStr=OV_L1_ID,..,TIME`, `startNum=1`, `endNum=5000`, and the three `default*Arr` fields. Headers `X-Requested-With: XMLHttpRequest`, `Referer` = the page URL.
- Response: HTML with one `var source = [...]` JSON array per classification: `title`, `lvl`, `itmId`, `objVarId`, nested `children`. Every member id at every level.
- Found by loading the page in a browser and reading the form of its own `treeInfo.do` call. Unofficial, like the rest of the key-free route.
- Consequence: the gaps listed in `SOURCES.md` (재정자립도 152 of 243, 외국인주민 159 of 282, 구-level jobs in the 8 metropolitan cities, PM2.5 by city) and every non-Statistics-Korea table below can be fetched complete: read the ids with `ktree.py`, pass them to `kosis_fetch.py --add CLASS=ids`.
- Two more form options seen in the page and tested: `dataOpt=cdko` puts the member code in front of each name in the CSV (`"a7 서울"`, `"a7020202 강남"`), which removes the name-matching problem; `POST makeLarge.do` then `downLarge.do?file=` (`viewSubKind=2_7_2`) is the page's "large download" and returned a long-format CSV (`분류..,항목,단위,2026.10 월`), still limited to the members named in `fieldList`. `bin/kf.py` is `kosis_fetch.py` with `--codes`, `--large`, `--meta`.

### 0.2 Many agency tables on KOSIS already sit on the 2026 map

한국부동산원 tables list `전남광주` as one 시도, 인천 `제물포`, `영종`, `검단`, `서해`, 화성 `만세`, `효행`, `병점`, `동탄`. The 소상공인 shop file (2026-09) and the 국토교통부 실거래가 file do the same. Statistics Korea census tables for 2025 are still on the 2025 map. A 2026 to 2025 crosswalk is needed for anything published after 2026-07-01.

## A. Housing

### A1. 주택총조사 and 인구총조사 2025 housing tables: VERIFIED, 229/229 each

All five through `kosis_fetch.py 101 <TBL> out.csv --periods 2025 --lvl A=1 --sgg A=` (the region class is `SGG` in `DT_1JU1521`; `DT_1PE2502` needs `--ptype F`). CSV, CP949, names only, KOSTAT order. Statistics Korea, register census (전수) except the tenure table (20% sample, released 2026-11-24).

| Table | What | Columns needed | File, size | Coverage |
|---|---|---|---|---|
| `101 / DT_1JU1501` 주택의 종류별 주택 | 아파트 비율 | 주택_계, 단독주택_계, 아파트, 연립주택, 다세대주택, 비주거용 | `dl/kosis_housing_type_2025.csv`, 16,368 B | 229/229 |
| `101 / DT_1JU1512` 건축연도 및 주택의 종류별 빈집 | 빈집 비율 (over 주택_계 above) | 계 by 주택 종류; 22 construction-year columns exist | `dl/kosis_vacant_2025.csv`, 62,084 B | 229/229 |
| `101 / DT_1JC1505` 거처의 종류 및 가구원수별 가구 | 1인 가구 비율 | 일반가구 by 가구원수 (계, 1인 .. 7인 이상) | `dl/kosis_hhsize_2025.csv`, 58,614 B | 229/229 |
| `101 / DT_1PE2502` 거처의 종류별/점유형태별 가구 | 자가 비율, 전세, 월세 | 일반가구-계, 자기집, 전세(월세없음), 보증금 있는 월세, 보증금 없는 월세, 사글세, 무상 | `dl/kosis_tenure_2025.csv`, 14,787 B | 229/229 |
| `101 / DT_1JU1521` 주택의 종류 및 건축 경과연수별 주택 | 노후주택 (20 to 30 years, 30 years and over) | 주택_계, 아파트 by 경과연수 | `dl/kosis_oldhousing_2025.csv`, 35,722 B | 229/229 |

Sample rows:

- housing type: `"영등포구",114728,13402,1904,9250,2248,80998,1670,17564,1094` (주택 계, 단독 계, 일반, 다가구, 영업겸용, 아파트 80,998 = 71%, 연립, 다세대, 비주거용); `"관악구",132634,20459,...,59322,6312,44618,1923`; `"서초구",137444,4739,...,98789,5227,27575,1114`.
- vacant: `"서울특별시","종로구",주택_계,2416`; `"서울특별시","종로구",단독주택,338`; `"서울특별시","종로구",아파트,784`.
- tenure: `"영등포구","계",178380,67623,44365,57159,4465,151,4618`; `"관악구","계",268074,75939,48471,131791,5348,253,6271` (관악구: 28% own, 49% monthly rent); `"서초구","계",161177,70284,41189,44235,2462,217,2790`.
- old housing: `"서울특별시","성북구",30년 이상,30333,16984,3549,3274,5738,788`.
- The same tables run yearly 2015 to 2025 (register census), so each is also a time series.
- Licence: KOSIS 통계정보 이용지침 (section L).
- Kind: lens. What a reader sees: 아파트 share (영등포구 71%, 서초구 72%, 관악구 45% in the file; expected to fall far lower in rural 군); 빈집 share by 시군구; 관악구 with 49% of households on monthly rent.

### A2. 한국부동산원 매매가격 대비 전세가격 비율 (전세가율): VERIFIED, about 155/229 by design

- `408 / DT_30404_N0006_R1` 유형별 매매가격 대비 전세가격 비율, monthly 2012-01 to 2026-10, unit %, 4 housing types x 248 regions in 4 levels (`a7` 서울 > `a702` 강남권역 > `a70202` 동남권 > `a7020202` 강남).
- Method: `bin/ktree.py 408 DT_30404_N0006_R1 tree.tsv`, then `bin/kf.py 408 DT_30404_N0006_R1 out.csv --periods 202610 --pick type=01 --add region=<all level 2-4 ids> --codes`. HTTP 200, 13,016 B, CSV CP949, 236 data rows. File `dl/reb_jeonse_ratio_202610.csv`, member list `raw/tree_N0006.tsv`.
- Rows: `"01 아파트","a0 전국",소계,소계,소계,69.2`; `"01 아파트","a7 서울",a702 강남권역,a70202 동남권,a7020202 강남,44.5`; `...,a7020203 송파,43.4`; `"01 아파트","b7 전남광주",c5 전남권역,c501 목포,소계,81.1`.
- Coverage: every 구 of the metropolitan cities, nearly every 시, and a handful of 군 (기장, 달성, 울주, 음성, 홍성, 예산, 칠곡, 무안); rural 군 are not surveyed. Counted from the member list: about 159 units on the 2026 map, about 155 on the 2025 map. On the 2026 map (전남광주, new 인천 구).
- Licence: KOSIS 통계정보 이용지침 (section L), which covers statistics of every agency served on KOSIS. 한국부동산원's own R-ONE terms were not read.
- Kind: lens and time series (178 months). What a reader sees: 강남 44.5%, 목포 81.1%: where a jeonse deposit is close to the sale price.

### A3. 한국부동산원 아파트 실거래가격지수 and 평균가격: metadata read

- `408 / DT_KAB_11672_S5` 아파트 매매 실거래가격지수_시군구_분기별: 2006 Q1 to 2026 Q3, 118 시군구 members, index (2017 Q4 = 100). An index gives change, not level. Metadata only.
- `408 / DT_KAB_11672_S15` 아파트 매매 실거래 평균가격 (만원/㎡), `S16` 중위가격, `S25` 전세 평균가격: monthly to 2026-09, **시도 only** (29 regions).
- **Not on KOSIS:** 한국부동산원 "평균매매가격", "중위매매가격", "㎡당 가격" by 시군구 from 전국주택가격동향조사. Six search wordings returned nothing; the survey's KOSIS folder holds indices, 전세가율, 전월세전환율 and 수급동향 only. They live on R-ONE (reb.or.kr/r-one), whose API needs a key (NEEDS-KEY, R-ONE OpenAPI). NOT TESTED: R-ONE's own key-free table pages.
- `408 / DT_PLCAHTUSE` 시군구별 지가변동률: monthly 2005-01 to 2026-09 (quarterly from 1987), 437 region members in 3 levels. Metadata only; the ids come from `ktree.py`.

### A4. 국토교통부 실거래가 공개시스템 조건별 자료제공: works scripted, BLOCKED by the site's terms

- `POST https://rt.molit.go.kr/pt/xls/ptXlsCSVDown.do` after one GET of `/pt/xls/xls.do` for the cookie, body `srhThingNo=A&srhDelngSecd=1&srhAddrGbn=1&srhLfstsSecd=1&srhFromDt=2026-10-01&srhToDt=2026-10-31` with the 시도/시군구 fields empty: HTTP 200 in 3.4 s, 7,993,094 B, CSV CP949, no CAPTCHA, no login. 42,097 apartment sales for the whole country for October 2026. File `dl/molit_apt_sale_national_202610.csv`.
- Columns: `NO, 시군구, 번지, 본번, 부번, 단지명, 전용면적(㎡), 계약년월, 계약일, 거래금액(만원), 동, 층, 매수자, 매도자, 건축년도, 도로명, 해제사유발생일, 거래유형, 중개사소재지, 등기일자`. 15 preamble lines before the header.
- Rows: `"1","서울특별시 강동구 천호동","217-132","0217","0132","동아하이빌아파트","84.9700","202610","31","110,000","-","17","개인","개인","2000","구천면로 278","-","중개거래","서울 강동구","-"`.
- Coverage in one month: 222 시군구 names plus 세종 (246 keys, 24 of them 세종 읍면동); 남해, 산청, 영양, 울릉, 진안, 옹진 had no sale that month. Median price per ㎡: 강남구 3,936 만원 (168 sales), 도봉구 776 만원 (257), 의성군 155 만원 (3). On the 2026 map (`전남광주통합특별시`).
- **Blocker, quoted from https://rt.molit.go.kr/pt/info/info.do:** "실거래가 공개시스템 서비스를 이용시 다음 각 호의 어느 하나에 해당하는 행위를 하여서는 안되며, 위반 시 서비스 이용이 차단될 수 있습니다. 1. 기술적 수단(스크래핑, 캡처, 크롤러, 미러링 등 데이터 추출 프로그램 및 기타 자동화 수단)을 이용하여 본 사이트의 콘텐츠에 엑세스하는 행위 또는 자료 수집·처리·변경·재배포·제공하는 행위" and "대량·반복적인 이용이 필요할 경우, 공공데이터포털(www.data.go.kr)에서 제공하는 국토교통부_실거래가 정보를 이용하여 주시기 바랍니다." Footer: "Copyright (c) Ministry of Land, Infrastructure and Transport. All Rights reserved." The file's own preamble adds: "외부 공개시에는 반드시 신고일 기준으로 집계되는 공식통계를 이용하여 주시기 바랍니다."
- I made this one scripted request before reading that page. Do not put it in the pipeline. The same data through the data.go.kr API (`국토교통부_아파트 매매 실거래가 자료`, dataset 3050988 family) NEEDS-KEY and is the sanctioned route.
- KB부동산: `GET https://data-api.kbland.kr/bfmstat/weekMnthlyHuseTrnd/priceIndex?...` answered HTTP 200 JSON (9,253 B) with no key. Licence: KB국민은행 proprietary, no open licence found: treat as a blocker, not probed further.

## C. Daily life at hex level

### C1. 소상공인시장진흥공단 상가(상권)정보: VERIFIED, every shop in the country with coordinates

- data.go.kr `15083033`, file "소상공인시장진흥공단_상가(상권)정보_20260930". `bin/dg.py 15083033 out.zip` (the `datagokr.py` route: page, `selectFileDataDownload.do`, `fileDownload.do`), no login: HTTP 200, **349,070,686 B zip in 64 s**, 16 CSV files (one per 시도, `전남광주` merged) totalling 1,518,128,998 B, **UTF-8 with BOM**. Vintage 2026-09-30, quarterly, next release 2027-01-31. File `dl/sbiz/sbiz_20260930.zip`.
- **2,753,778 shops, every row has 경도 and 위도 (0 empty)**, 256 distinct (시도, 시군구) on the 2026 map. Read by streaming the zip with `zipfile` + `csv` in 16 s (`bin/sbiz_scan.py`), no extraction needed.
- 39 columns: `상가업소번호, 상호명, 지점명, 상권업종대분류코드, 상권업종대분류명, 상권업종중분류코드, 상권업종중분류명, 상권업종소분류코드, 상권업종소분류명, 표준산업분류코드, 표준산업분류명, 시도코드, 시도명, 시군구코드, 시군구명, 행정동코드, 행정동명, 법정동코드, 법정동명, 지번코드, ..., 도로명주소, 구우편번호, 신우편번호, 동정보, 층정보, 호정보, 경도, 위도`. 시군구코드 is the 행정안전부 5-digit code (`51780` 철원군).
- Needed: `상권업종소분류명` (247 classes), `상호명` (for brands), `시군구코드`, `경도`, `위도`.
- National counts (sanity check): 음식 815,570; 소매 649,467; 수리·개인 329,283; 과학·기술 295,988; 교육 185,318; 시설관리·임대 121,535; 예술·스포츠 115,472; 부동산 100,598; 숙박 82,773; 보건의료 57,774. By 소분류: 카페 119,065; 미용실 120,460; 백반/한정식 180,122; 부동산 중개 100,598; 입시·교과학원 65,768; 편의점 57,516; 치킨 38,389; 노래방 25,110; 약국 25,017; 요가/필라테스 학원 22,019; 세탁소 19,815; 헬스장 17,087; 음악학원 15,886; 치과의원 13,455; 태권도/무술학원 11,960; 당구장 11,674; 독서실/스터디 카페 10,768; 한의원 9,946; PC방 6,835; 셀프 빨래방 5,001.
- Brand counts by 상호명 substring: 씨유 16,535 (+ CU 780); 세븐일레븐 9,833; GS25 5,146 (low: many are registered as 지에스25, not counted); 메가엠지씨 4,049; 파리바게뜨 2,573; 스타벅스 2,266; 이디야 2,208; 올리브영 1,626; 맘스터치 1,493; 교촌 1,404; 롯데리아 1,249. The totals look plausible against figures I remember and did not check today (about 55,000 convenience stores, about 2,000 스타벅스), so the file looks complete enough for density lenses.
- Rows: `MA010120220810389732, 카페595, , I2, 음식, I212, 비알코올, I21201, 카페, I56221, 커피 전문점, 51, 강원특별자치도, 51780, 철원군, ..., 127.413010531364, 38.1657631789129`; `MA010120220804508046, 정현도토리임자탕, , I2, 음식, I201, 한식, I20101, 백반/한정식, ..., 51110, 춘천시, ..., 127.754513223403, 37.85333309146`; `MA010120220804506443, 대진오피스, , G2, 소매, G216, 안경·정밀기기 소매, G21601, 사무기기 소매업, ..., 127.742424454594, 37.876077366988`.
- Licence, from the dataset page: "이용허락범위 제한 없음", "비용부과유무 무료".
- Kind: points, aggregated to a per-hex count (a lens that varies inside a 시군구). What a reader sees (expected, not mapped today): 학원 per hex concentrating in a few school districts, and 카페 density departing from population along tourist coasts.
- Siblings: `15069540` 상가(상권)정보_의료기관, `15067631` 업종코드, `15090606` 시장 점포수 종사자, `15118623` 상점가 현황 (not downloaded).

## F. Time and flows

### F1. 국내인구이동통계 전출지/전입지(시군구) matrix: VERIFIED, 229/229, a full origin-destination matrix

- KOSIS `101 / DT_1B26003_A02` 전출지/전입지(시군구)/성별 이동자수, Statistics Korea, monthly, quarterly and yearly 2012-01 to 2026-10. Classes: 전출지 306 members (20 시도-level, 286 시군구 including abolished units), 전입지 306, 성 3. Items 이동자수, 순이동자수.
- Method: `bin/ktree.py 101 DT_1B26003_A02 tree.tsv` (member ids are the 행정안전부 5-digit codes: `11110` 종로구, `41110` 수원시), then one call: `bin/kf.py 101 DT_1B26003_A02 out.csv --ptype Y --periods 2025 --items T70 --pick SBB=0 --lvl B=9 --lvl C=9 --add B=<286 ids> --add C=<286 ids> --codes`. HTTP 200 in 13 s, **2,583,394 B**, CSV CP949. File `dl/kosis_migration_od_sgg_2025.csv`.
- **Matrix size: 255 x 255 = 65,025 rows for 2025** (the 286 members minus units that no longer exist; cities with 일반구 are one row at city level), every cell numeric, sum 6,117,784 moves (the 2025 national total of movers). All 229 units present as origin and as destination. The diagonal is moves inside the unit.
- Rows: `"11110 종로구","11110 종로구","0 계",2199`; `"11110 종로구","11140 중구","0 계",481`; `"11680 강남구","41130 성남시","0 계",3159`.
- Largest flows of 2025: 수원시 to 화성시 15,522; 고양시 to 파주시 13,782; 송파구 to 강동구 11,554; 유성구 to 대전 서구 10,216; 수원시 to 용인시 9,950; 화성시 to 수원시 9,804; 성남시 to 용인시 9,528; 천안시 to 아산시 8,798.
- Also: `101 / DT_1B26003_A01` 전출지/전입지(시도)별 이동자수, monthly **1970-01 to 2026-10** (19 x 19, on the 2026 map with `12 전남광주통합특별시`), and `101 / DT_1B26001_A01` 시군구별 이동자수 (총전입, 총전출, 순이동, 시도간전입, 시도간전출; 304 members; 1970 to 2026-10). Metadata read, same route.
- Licence: KOSIS 통계정보 이용지침 (section L).
- Kind: flow (arcs), and net migration is a lens. What a reader sees: the eight largest flows are all between neighbours (수원 to 화성, 고양 to 파주, 송파 to 강동, 성남 to 용인). This can stand in for trade-route arcs.

### F2. 주민등록 인구 back in time: VERIFIED

- jumin.mois.go.kr, the same POST as `SOURCES.md` B6 (`downloadCsvAge.do?searchYearMonth=month&xlsStats=2`): 2015-12 gives 100,216 B (280 rows), **2008-12 gives 97,080 B (275 rows)**: `"서울특별시 종로구 (1111000000)","170,705","170,705","12,796","21,210",...`. The form's year list starts at 2008. A request for 2007-12 also returned a file (96,239 B, 종로구 165,846); the form does not offer that year, so treat 2008 as the first supported one.
- Each file is on the map of its own month (2008 has 마산시, 진해시, 청원군, 연기군; no 세종). The 10-digit code in the name is the join key; a code crosswalk across years is still needed.
- KOSIS `101 / DT_1B040A3` 행정구역(시군구)별, 성별 인구수 (행정안전부 주민등록인구현황): **yearly 1992 to 2025, monthly 2011-01 to 2026-10**, 418 region members (19 시도, 399 시군구 including every abolished unit). `ktree.py` + `kf.py --ptype Y --periods 1992,2000,2010,2020,2025 --items T20 --add A=<399 ids> --codes`: HTTP 200, 16,381 B. File `dl/kosis_pop_sgg_1992_2025.csv`.
- Rows: `"11560 영등포구",371362,379480,406833,406510,452091` (2025, 2020, 2010, 2000, 1992); `"11545 금천구",223290,231733,245195,266431,-` (created 1995); `"41750 화성군",-,-,-,191444,181385` then `"41590 화성시",989969,855248,505838,-,-`; `"47720 군위군",-,23256,24736,32637,36363` then `"27720 군위군",22452,-,-,-,-` (moved to 대구 in 2023).
- Units with a value: 275 in 1992, 274 in 2000, 263 in 2010, 251 in 2020, 266 in 2025 (counts include 일반구 and 출장소 rows). **Boundary changes are explicit**: an abolished unit keeps its own code and shows `-` afterwards, so a merge table (화성군 to 화성시, 마산+창원+진해 to 창원시, 청원군 into 청주시, 연기군 to 세종, 군위 47720 to 27720) has to be written by hand, about 40 lines.
- Kind: time series (year slider 1992 to 2025). What a reader sees: 화성 181,385 to 989,969; 영등포 452,091 to 371,362; rural 군 halving (군위 36,363 to 22,452).

### F3. Past elections as files: VERIFIED for 2012 to 2026

- data.go.kr, 중앙선거관리위원회. The dataset page shows the newest file; older files are listed by `GET https://www.data.go.kr/tcs/dss/selectHistAndCsvData.do?publicDataPk=<pk>&publicDataDetailPk=<current uddi>` (HTML; each row has `data-public-pk="uddi:..."`). Download: POST `selectFileDataDownload.do` with that uddi and **`fileDetailSn=1`**, then `fileDownload.do?atchFileId=<id>&fileDetailSn=1&insertDataPrcus=N`. `bin/dg_uddi.py PK UDDI 1 out`. (With the `data-public-detail-sn` value the server returns an empty body.)

| Election | Dataset, file id | Size, encoding, rows | 구시군 |
|---|---|---|---|
| 제21대 대통령선거 2025-06-03 | `15025528` current (already in) | 13,159,711 B | 253 |
| 제20대 대통령선거 2022-03-09 | `15025528`, `uddi:d2ebb24d-df98-4346-9fb8-a5d34dfcee05` | 23,754,252 B, UTF-8 BOM, 303,600 rows | 250 |
| 제19대 대통령선거 2017-05-09 | `15025528`, `uddi:4984f3cf-3055-4265-911f-9c97c6777e20` | 24,555,985 B, UTF-8 BOM, 313,735 rows | 250 |
| 제18대 대통령선거 2012-12-19 | `15025528`, `uddi:97fee00b-2a20-4e2d-a4ad-9d1e2f1053fa` | 10,571,799 B, UTF-8 BOM, 141,230 rows | 251 |
| 비례대표국회의원선거 2024-04-10 | `15144273` current | 41,971,629 B, CP949, 790,524 rows | 253 |
| 시·도지사선거 2026-06-03 (제9회 지방선거) | `15162288` current | 4,660,052 B, UTF-8 BOM, 59,903 rows | 256, on the 2026 map (`전남광주통합특별시`) |

- Listed, not downloaded: 비례대표 2020-04-15 (`uddi:39b446a1-85ba-4e57-8df6-8a748fb02a45`), 2016-04-13 (`uddi:88556a38-ecd1-41e2-ae65-b5c4e2b2c158`), 2012-04-11 (`uddi:d28bac2a-52f9-4ffc-88ae-9eaa2035bd51`); 국회의원선거 지역구 `15025527` 2020, 2016, 2012; 제16대 (`15133805`) and 제17대 (`15104365`) 대통령선거; 제5 to 8회 지방선거 (`15048206`, `15048207`, `15048208`, `15101509`); 2026 교육감 (`15162714`), 광역의원비례 (`15162710`), 기초의원비례 (`15162712`).
- Columns everywhere: `시도명, 구시군명, 읍면동명, 투표구명 (구분명 in 2026), 후보자 (정당 in the proportional file), 득표수`; long format; `선거인수`, `투표수`, `무효 투표수`, `기권자수` are rows of the 후보자 column.
- Rows: 2022 `서울특별시,종로구,거소·선상투표,,더불어민주당 이재명,82`; 2017 `서울특별시,종로구,거소·선상투표,,더불어민주당 문재인,64`; 2012 `서울특별시,종로구,국내부재자투표,,새누리당 박근혜,1167`; 2026 `서울특별시,종로구,거소투표,,더불어민주당 정원오,54`; proportional 2024 `서울특별시,종로구,거소·선상투표,,더불어민주연합,35`.
- Licence, from each dataset page: `15025528` and `15162288` "이용허락범위 제한 없음"; `15144273` and `15025527` "공공저작물 : 출처표시 (제 1유형)".
- Kind: time series of a lens (2012, 2017, 2022, 2025 presidential; 2012 to 2024 party list; 2026 governors). What a reader sees: which 시군구 changed sides between 2012, 2017, 2022 and 2025.

## R. 145 ready-made 시군구 indicator tables: the e-지방지표 list, read key-free

- `POST https://kosis.kr/statisticsList/selectTreeData.do` with `vwcd=MT_GTITLE01&rootId=&lev=1` (headers `X-Requested-With`, `Referer: https://kosis.kr/statisticsList/statisticsListIndex.do`) returns the whole e-지방지표 (regional indicators) tree as JSON: **257 tables, 145 of them at 시/군/구**. `bin/kwalk.py MT_GTITLE01 "" 1 > raw/elocal.tsv` (the search endpoint does not index these tables, which is why `SOURCES.md` could not find them). The same call with `vwcd=MT_ZTITLE` walks the main topic tree.
- All are `orgId=101`. Region member ids are their own scheme (군 differ from KOSTAT: 기장군 is `21310`, not `21510`; 광주 and 전남 sit at level 3 under `12 전남광주통합특별시` as `1224020` 광주 서구, `1236390` 강진군). The ids of `DT_1YL20921` read once with `ktree.py` (`raw/tree_fiscal.tsv`, 259 members) plus the KOSTAT candidates served every table tried, because unknown ids are ignored.
- Each table carries its own source agency in the page; KOSIS 통계정보 이용지침 applies (section L).

Downloaded and measured (CSV, CP949, 8 to 40 KB each, files `dl/elocal_<TBL>.csv`, with `--codes`):

| Table | What, period | Coverage | Sample (종로구 / 강남구 / 의성군) |
|---|---|---|---|
| `DT_1YL20921` 재정자립도 | 2001 to 2026, two definitions | **227/229**: every 시군구 with a budget plus 세종; 제주시 and 서귀포시 are 행정시 with no budget of their own (use the 제주 value) | 2026: 41.50 / 53.64 / 7.56 |
| `DT_1YL15001` 학급당 학생수 | 2011 to 2026; 전체, 유치원, 초, 중, 고 | 229/229 | 19.50 / 24.43 / 11.05 (전체); 고등학교 22.22 / 25.70 / 15.30 |
| `DT_1YL21241` 초등학교 학생수 | 2000 to 2026 | 229/229 | 2026, 2020, 2010, 2000: 3,712, 5,192, 8,266, 11,671 / 23,722, 25,905, 26,751, 35,151 / 775, 1,092, 1,824, 4,071 |
| `DT_1YL21191` 인구 천명당 사설학원수 | 2003 to 2025; rate, 학원수, 인구 | 247 region rows (229 units + 시도) | 1.6 (218 학원) / 5.3 (2,921) / 0.4 (17); 양천구 2.7, 수성구 3.1 |
| `DT_1YL8601` 화재발생건수 | 2000 to 2025 | 229/229 | 195 / 507 / 96 |
| `DT_1YL202111` 일반가구의 주택소유율 | 2015 to 2024; 총가구, 소유가구, 비율, 무주택 | 229/229 | 48.40% / 50.30% / 69.40% |
| `DT_1C65_03E` GRDP(시/군/구) | **2015 to 2023 in one table**, 당해년가격 and 2020년 기준년가격, 백만원 | 229/229 (창원 and 청주 appear as `통합창원시`, `통합청주시`; 세종 at 시도 level; 군위 under 경북 for 2023) | 34,903,415 / 95,447,327 / 1,491,071 (the 종로구 value equals the one in `SOURCES.md` B7) |
| `DT_1YL20341` 지역안전등급 | 2015 to 2024; grade 1 to 5 for 교통사고, 화재, 범죄, 생활안전, 자살, 감염병 | 244 region rows x 6 fields | `"11050 서울 광진구","10 교통사고",5`; `...,"30 범죄",4` |
| `DT_1YL20931` 인구 십만명당 문화기반시설수 | 2003 to 2024 | 249 region rows | 종로구 51.3 (71 facilities); 중구 25.7; 용산구 9.3 |
| `DT_1YL12001E` 인구감소지역 생활인구 | monthly 2024-01 to 2026-06; 계, 남, 여 | 107 areas by design (89 인구감소 + 18 관심) | `"32570 강원특별자치도 화천군","B2 감소",122368,77354,45015`; 양구군 96,574 |
| `DT_1YL202004E` 미분양주택 | monthly 2020-01 to 2026-09 | 212 시군구 members, 246 rows returned | 서울 강남구 0; 중구 12; 전남광주 순천시 637 |

Metadata read, not measured (each needs its own `ktree.py` call because the class ids differ): `DT_1YL20163E` 아파트매매가격지수 (monthly 2021-06 to 2026-10, 110 regions, 한국부동산원 members `a7...`), `DT_1YL202105E` 녹지율 (2008 to 2025, 255 시군구 members), `DT_1YL20642` 청년순이동률 (2001 to 2025).

Listed in `raw/elocal.tsv` and not fetched, same route: 독거노인가구비율, 1인가구비율 (2000 to 2025), 노후주택비율, 빈집비율, 합계출산율 (2000 to 2025), 출생아수 (monthly 1997 to 2025), 혼인건수, 이혼건수, 평균 초혼연령, 평균연령, 순이동인구 (1970 to 2026), 등록외국인, 유치원 수 and 원아수 (2000 to 2026), 초등학교 수, 교원 1인당 학생수, 유아 천명당 보육시설수, 대학교 수, 고용률, 실업률, 청년고용률 (half-yearly 2013 to 2026), 타지역 통근 취업자, 자동차 천대당 교통사고발생건수, 음주운전교통사고비율, 뺑소니교통사고율, 어린이 and 노인 교통사고건수, 인구 천명당 의사수, 병상수, 인구십만명당 자살률 (1998 to 2025), 흡연율, 고위험음주율, 스트레스인지율, 미충족의료율, 지가변동률 (1987 to 2026), 주택매매가격변동률, 토지거래면적, 1인당 자동차 등록대수, 도로포장률, 상하수도보급률, 생활폐기물 배출량 and 재활용률, 사업체수 and 종사자수 (2006 to 2024), 제조업 종사자수, 친환경농산물인증, 재정자주도, 사회복지결산비중, 노인여가복지시설수, 등록장애인수.

- Kind: lens, and every one is a time series. What a reader sees: 초등학교 학생수 2000 to 2026 is the low-birth map in one slider (종로구 11,671 to 3,712; 의성군 4,071 to 775); 사설학원수 per 1,000 shows 강남구 at 5.3 against a rural 0.4; 재정자립도 shows that most 군 raise under 10% of their own budget.

## B. Schools and children

### B1. 초중등학교 위치 (every school with coordinates): VERIFIED

- data.go.kr `15099519` 재단법인한국지방교육행정연구재단_초중등학교위치_20250922, `bin/dg.py`: HTTP 200, 3,619,239 B, CSV, UTF-8 with BOM, **12,014 schools** (초 6,312, 중 3,308, 고 2,394), all `운영`, **0 without coordinates**. Half-yearly.
- Columns: `학교ID, 학교명, 학교급구분, 설립일자, 설립형태, 본교분교구분, 운영상태, 소재지지번주소, 소재지도로명주소, 시도교육청명, 교육지원청명, 위도, 경도, 데이터기준일자`.
- Rows: `B000010296, 정일중학교, 중학교, 1983-03-23, 공립, 본교, 운영, 전북특별자치도 정읍시 공평동 348, ..., 35.58114306, 126.8307516`; `B000025751, 인천경연초등학교, 초등학교, 2020-06-07, 공립, ..., 37.5384535, 126.6262122`; `B000010376, 계북중학교, 중학교, 1975-05-20, ..., 35.78964391, 127.6148355`.
- 설립일자 by decade: 1890s 39, 1900s 194, 1910s 251, 1920s 743, 1930s 736, 1940s 1,169, 1950s 1,198, 1960s 1,165, 1970s 1,125, 1980s 1,303, 1990s 1,353, 2000s 1,589, 2010s 819, 2020s 322.
- Licence: "이용허락범위 제한 없음". File `dl/dg_15099519.csv`.
- Kind: points and a time series (schools existing by year, from 설립일자). What a reader sees: 1,141 schools founded since 2010 against 3,846 founded in the 1920s to 1950s; where the new ones are is the new-town map (expected, not mapped today).

### B2. 폐교 (closed schools): PARTIAL

- data.go.kr `15154585` 한국교육학술정보원_학교알리미 폐교정보_20250930: HTTP 200, 81,698 B, CSV CP949, **1,346 closed schools** with `지역, 교육청, 학교명, 학교급명, 폐교일자 (year), 주소`. Years 1976 to 2024. 초 1,145, 중 151, 고 50. By 시도: 경북 241, 경남 220, 강원 200, 전남 177, 충북 127, 경기 125, 전북 61, 충남 54, 제주 31, 대구 29, 부산 28, 인천 19, 울산 17, 광주 7, 서울 6, 대전 3, 세종 1.
- Rows: `강원, 강릉, 사천초 사기막분교장, 초, 1996, 강릉시 사천면 사기막리 534-2`; `강원, 강릉, 삼덕초 삼교분교장, 초, 1994, 강릉시 주문진읍 삼교리 126`.
- No coordinates; the address begins with the 시군 name, so a count per 시군구 needs only a name match. **Partial:** from memory, not checked today, the 교육부 total of closed schools since 1982 is near 3,900 and 전남 alone has several hundred; this file has 1,346 and 전남 177, so it looks like an undercount. Check the total before using it. The fuller file `15090148` 지방교육재정알리미_폐교정보 is link type (no file). Licence "이용허락범위 제한 없음". File `dl/dg_15154585.csv`.
- Kind: lens (count per 시군구) or approximate points. Rating medium because of the undercount.

### B3. 학원: three sources

- Per-hex counts: the shop registry in C1 (입시·교과학원 65,768; 음악학원 15,886; 태권도/무술학원 11,960; 미술학원 9,307; 독서실/스터디 카페 10,768).
- Per-시군구 time series 2003 to 2025: `DT_1YL21191` in section R.
- data.go.kr `15037294` 한국교육학술정보원_학원교습소정보 and the 표준데이터 `15096277` 전국학원및교습소: no file download (link or API only). NEEDS-KEY.
- Also link-only (FAILED as files): `15106331` 학교알리미 학년별학급별 학생수, `15083298` 어린이집 기본정보, `15123572` 초중등학교 학교정보 downloads (1,424,959 B, 20,442 rows) but has no address or coordinates, only 시도.

## D. Health, safety, environment

### D1. 지역사회건강조사 (community health survey): VERIFIED, 229/229, 2008 to 2025

- KOSIS org `177` 질병관리청, one table per indicator, class `CHS_CT` 시군구별 with 295 members in 3 levels (17 시도, 232 시군구, 46 일반구 or 보건소 units), ids from `ktree.py 177 DT_H_OBE_OBE`. Items: 응답자수, 조율, 조율표준오차, 표준화율, 표준화율표준오차. Yearly 2008 to 2025 (renewed 2026-01-14).
- `bin/kf.py 177 <TBL> out.csv --periods 2025 --items CR,SR --add CHS_CT=<278 ids>`: each HTTP 200, about 10 KB, CSV CP949.

| Table | Indicator | Coverage | 강남구 / 정선군 / 신안군 (조율 %, 2025) |
|---|---|---|---|
| `DT_H_SM` | 현재흡연율 | 229/229 | 9.0 / 21.1 / 19.4 |
| `DT_117075_H_DR_HIGH_WH` | 고위험음주율 | 229/229 | 5.7 / 11.0 / 9.7 |
| `DT_H_OBE_OBE` | 비만율(자가보고) | 229/229 | 20.4 / 36.4 / 37.6; 강북구 32.8, 부산 영도구 33.8 |
| `DT_H_EX_WALK` | 걷기 실천율 | 229/229 | 63.2 / 39.7 / 40.6 |
| `DT_H_MENTAL_DEPRESS` | 연간 우울감 경험률 | 229/229 | 7.0 / 3.9 / 4.1 |

- Same class and route, found by search and not downloaded: `DT_H_SM_MALE` 남자 현재흡연율, `DT_H_DR_MONTH` 월간음주율, `DT_H_MENTAL_STRESS` 스트레스 인지율, `DT_117075_H_HEALTHY` 건강생활실천율, `DT_117075_DIE_BF02` 아침식사 실천율 (2019 to 2025), `DT_HYPER_DOCTOR` 고혈압 진단 경험률, `DT_H_BELT` 운전자석 안전벨트 착용률, `DT_117075_H_BELT_BACK` 뒷좌석 안전벨트 착용률; the KOSIS search lists 60 tables of this survey.
- Files `dl/chs_*.csv`. Licence: KOSIS 통계정보 이용지침 (section L).
- Kind: lens and time series. What a reader sees: 강남구 smokes least (9.0%), walks most (63.2%) and is thinnest (20.4%), and reports the most depression (7.0%); the inland 강원 mining counties are the mirror image. 

### D2. 사망원인통계: 자살 and total mortality, VERIFIED, 229/229, 1998 to 2025

- KOSIS `101 / DT_1B34E13` 시군구/사망원인(50항목)/성/사망자수, 사망률, 연령표준화 사망률. Classes: 사망원인 52 members (`0` 계, `J6` 고의적 자해(자살)), 시군구 385 (KOSTAT codes), 성 3. `ktree.py` + `kf.py --periods 2025 --pick SBB=0 --lvl A=9 --add A=0,J6 --add B=<367 ids>`: HTTP 200, 34,249 B. File `dl/kosis_death_suicide_2025.csv`.
- Rows (계): `"계","관악구","계",2647,558.0,267.8` (deaths, crude rate per 100,000, age-standardised rate); `"계","서초구","계",1592,390.9,190.6`; `"계","강남구","계",2159,392.8,195.7`; `"계","강동구","계",2388,492.2,237.2`.
- Suicide in small 군 is a handful of deaths a year: pool three to five years, or show the age-standardised rate with a small-number flag. A map of suicide by place is sensitive: label it as a public-health statistic.
- Kind: lens and time series. What a reader sees: age-standardised mortality in 서초구 (190.6) is 29% below the neighbouring 관악구 (267.8).

### D3. 의사 수: VERIFIED

- KOSIS `354 / DT_HIRA4T` 시군구별 의료인력현황(의사,약사 등), 건강보험심사평가원, quarterly 2009 Q1 to 2026 Q2 (monthly 2007 to 2008), 283 region members, 22 staff types. Ids are long (`1535413102140072HC3.11`), from `ktree.py`. `kf.py --ptype Q --last 1`: HTTP 200, 14,267 B. File `dl/hira_doctors_2026Q2.csv`.
- Rows: `"전체","소계",전체,285035`; `"서울","강남구",의사,6280`; `"서울","강동구",의사,1693`; `"경기","수원시 권선구",의사,492`.
- Coverage: 215 units by name, plus 14 cities given by 일반구 (`수원시 권선구`) that sum to the city: 229/229 after summing.
- Kind: lens. What a reader sees: 강남구 has 6,280 doctors against 1,378 in 강서구; doctors per 1,000 residents is the 의료 격차 map.

### D4. 교통사고 by 시군구: VERIFIED, 229/229

- data.go.kr `15070297` 한국도로교통공단_시도 시군구별 교통사고 통계_20251231: HTTP 200, 7,982 B, CSV CP949, **229 rows**. Columns `시도, 시군구, 사고건수, 사망자수, 중상자수, 경상자수, 부상신고자수`. Year 2025, yearly.
- Rows: `서울,종로구,901,10,196,991,45`; `서울,중구,1072,2,242,1068,130`; `서울,용산구,1033,6,288,1038,47`.
- Licence: "이용허락범위 제한 없음". File `dl/dg_15070297.csv`. Siblings: `15070295` 시군구별 월별, `15070337` 일자별, `15094169` 어린이, `15094162` 노인 (not downloaded). Time series 2005 to 2025: `DT_1YL21051` in section R.
- Kind: lens. What a reader sees (expected, not computed): deaths per resident are higher in rural 군 than in the cities with the most crashes.

### D5. 범죄 by 시군구: VERIFIED, 229 regions

- data.go.kr `3074462` 경찰청_범죄 발생 지역별 통계_20251231: HTTP 200, 29,018 B, CSV CP949. **Wide format: 38 rows (범죄대분류, 범죄중분류) x 246 region columns** (229 Korean 시군구 named `서울 종로구`, `경기도 고양시`, `충북 제천시`, plus 17 foreign-country columns). Year 2025, yearly.
- Crime rows: 살인기수, 살인미수등, 강도, 강간, 유사강간, 강제추행, 방화, 절도범죄, 상해, 폭행, 협박, 손괴, 사기, 횡령, 배임, 성풍속범죄, 도박범죄, 마약범죄, 교통범죄 and more.
- Rows: `강력범죄, 살인기수, 1, 2, 0, 0, 0, 1, ...` (종로구 1, 중구 2, 용산구 0); `강력범죄, 강도, 6, 3, 8, ...`.
- Licence: "이용허락범위 제한 없음". File `dl/dg_3074462.csv`. Counts are by place of occurrence, so 중구, 종로구 and 영등포구 look bad per resident: divide by daytime population or say so.
- Kind: lens. What a reader sees (expected, not computed): per-resident crime peaks in nightlife and transit districts because counts are by place of occurrence.

### D6. PM2.5 by city: VERIFIED, about 154/229 individually

- KOSIS `106 / DT_106N_03_0200145` 미세먼지(PM2.5) 월별 도시별 대기오염도, 환경부, monthly 2015-01 to 2025-10, μg/m³, 189 members (18 시도, 171 cities). Ids from `ktree.py` (the "dotted ids" that blocked `SOURCES.md`). `kf.py --periods 202501..202510`: HTTP 200, 7,994 B. File `dl/kosis_pm25_city_2025.csv`.
- Rows (2025.10 back to 2025.01): `"서울특별시",서울특별시,9,9,12,13,18,20,22,30,21,28`; `"경기도",연천,7,5,8,8,13,14,17,25,19,25`; `"경기도",양평,7,6,11,11,17,16,20,27,24,33`. Some cells carry `*` flags (`19*`, `23**`: fewer valid hours).
- Coverage: every 시 and 군 of the nine provinces by short name (`연천`, `가평`); the eight metropolitan cities are one value each, so their 74 구 share it. Station-level values with coordinates need AirKorea (NEEDS-KEY, data.go.kr).
- Kind: lens and time series (2015 to 2025). What a reader sees (expected, not computed): winter PM2.5 is higher on the west side; in the file, March 2025 is 30 in 서울 and 20 in 부산.

## E. Rasters (values inside a 시군구)

### E1. WorldPop population, 1 km: VERIFIED, decoded with the standard library

- `GET https://data.worldpop.org/GIS/Population/Global_2000_2020_1km_UNadj/2020/KOR/kor_ppp_2020_1km_Aggregated_UNadj.tif`: HTTP 200, **735,034 B**. BigTIFF, 704 x 661, one float32 band, 30 arc-second pixels (0.008333 degrees, about 0.93 km), origin 125.0737 E, 38.6163 N, two LZW strips with horizontal predictor 2, nodata -99999.
- `bin/tiffread.py` (50 lines, `struct` only: BigTIFF directory, LZW, predictor) decodes it in 0.25 s: **152,654 populated cells, sum 51,269,183, largest cell 24,882 people**. The sum matches the UN 2020 figure for South Korea, so the decode is right.
- Yearly files 2000 to 2020 sit beside it under `.../Global_2000_2020_1km_UNadj/<year>/KOR/`. The 100 m file is 72,043,510 B (HEAD only).
- Licence: WorldPop datasets are CC BY 4.0 (stated on worldpop.org; not re-read today). File `dl/worldpop/`.
- Kind: per-hex lens and time series 2000 to 2020. What a reader sees: population inside a 시군구 (towns against empty fields and mountains), which no 시군구 table can show.

### E2. NASA GIBS WMS as PNG with a published colour scale: VERIFIED for five layers

Same endpoint as the land cover already in use: `https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi?SERVICE=WMS&VERSION=1.1.1&REQUEST=GetMap&STYLES=&SRS=EPSG:4326&BBOX=124,33,132,43&WIDTH=960&HEIGHT=1200&FORMAT=image/png&LAYERS=<layer>[&TIME=..]`. GetCapabilities lists 2,973 layers (2,288,796 B). Colour maps at `https://gibs.earthdata.nasa.gov/colormaps/v1.3/<name>.xml`. Files `dl/gibs/`.

| Layer | PNG | Distinct colours | Colour map | Use |
|---|---|---|---|---|
| `GPW_Population_Density_2020` (also 2000, 2005, 2010, 2015) | 88,774 B | 37 | `GPW_Population_Density_2020.xml`: 38 entries, persons/km², bins `[0,1)`, `[1,1.5)` ... `[925,1000)`, `[1000,1000000)` | population density classes; **tops out at 1,000/km²**, so every city is one colour. WorldPop is better. |
| `VIIRS_SNPP_DayNightBand_At_Sensor_Radiance` (daily, 2020-11-18 to 2026-11-02) | 809,989 B for 2026-10-10 | 180 | `VIIRS_DayNightBand_At_Sensor_Radiance.xml`: 181 entries, nW/(cm² sr), 0.1 steps from 0 to 38.2 | **night lights as values**. Daily, so clouds and moonlight: 2026-11-02 came back empty (one colour). Take the median of several moonless clear nights. |
| `VIIRS_Black_Marble` (static composite) | 1,166,950 B | 30,661 | none (RGB picture) | a picture only; brightness is relative, not a value |
| `Landsat_Global_Man-made_Impervious_Surface` | 46,920 B | 12 | 11 entries, %, bins `[1,10)` ... `[91,100)` | built-up share per pixel (GMIS, 2010 vintage) |
| `Landsat_Human_Built-up_And_Settlement_Extent` | 39,717 B | 4 | classes | built-up mask |
| `MODIS_Terra_L3_NDVI_16Day` (TIME=2026-07-12) | 636,621 B | 141 | `MODIS_L3_NDVI.xml`: 143 entries, NDVI x 10,000 in steps of 100 | greenness, 16-day, so a seasonal slider is possible |

- Also listed in GetCapabilities, not fetched: `GEDI_ISS_L3_Canopy_Height_Mean_RH100_201904-202303` (canopy height), `MODIS_Terra_L3_Snow_Cover_Monthly_Average_Pct`, `MERRA2_2m_Air_Temperature_Monthly`, `IMERG_Precipitation_Rate`, `MERRA2_Dust_Surface_Mass_Concentration_PM25_Monthly`, `GRUMP_Urban_Extents_Grid_1995`, `UHI_Urban-Rural_Summer_Day_Max_Land_Surface_Temp_Difference_2013`. No GHSL layer and no tree-cover layer by those names.
- Licence: NASA open data, no restriction; cite the product and GIBS.
- Kind: per-hex lens. What a reader sees (expected, not inspected pixel by pixel): bright corridors between the big cities and a dark north.

### E3. Kontur and GHSL: format only

- Kontur population `https://geodata-eu-central-1-kontur-public.s3.amazonaws.com/kontur_datasets/kontur_population_KR_20231101.gpkg.gz`: HEAD 200, 5,362,668 B, gzip of a GeoPackage (SQLite). Python's `sqlite3` is in the standard library, so the H3 ids and population column are readable; the hex geometry is a GeoPackage blob and H3 ids need an H3 decoder, which the standard library lacks. Not downloaded. CC BY 4.0.
- GHSL (GHS-POP, GHS-BUILT-H building height): GeoTIFF tiles from the JRC site; not on GIBS. NOT TESTED.

## G. Identity

### G1. 국가유산 (designated heritage) by 시군구: VERIFIED

- `GET https://www.khs.go.kr/cha/SearchKindOpenapiList.do?ccbaKdcd=<kind>&pageUnit=3000&pageIndex=1`, no key: six requests, each HTTP 200, XML UTF-8, 0.9 to 2.7 s: 국보 (11) 372 items, 254,562 B; 보물 (12) 2,570, 1,749,687 B; 사적 (13) 611; 명승 (15) 146; 천연기념물 (16) 614; 국가민속문화유산 (17) 172. **4,485 items**, `totalCnt` equals the items returned in every case. Files `dl/khs/`.
- Fields: `ccmaName` (kind), `ccbaMnm1` (name), `ccbaCtcdNm` (시도), `ccsiName` (시군구), `ccbaAdmin`, `ccbaKdcd`, `ccbaCtcd`, `ccbaAsno`, `longitude`, `latitude`, `regDt`.
- Row: `사적, 경주 포석정지, 慶州 鮑石亭址, 경북, 경주시, 13, 37, 129.212833300472, 35.8072408285395`.
- **1,458 of 4,485 have no coordinates** (movable treasures kept in museums), but every item has a 시군구 name, so the count per 시군구 is complete: 235 distinct (시도, 시군구). Top: 용산구 409 (the National Museum), 경주시 228, 종로구 221, 관악구 118 (규장각), 성북구 86 (간송미술관), 순천시 76 (송광사), 안동시 75, 부여군 53, 합천군 49 (해인사). 114 rows have 시도 `기타` (location not public or abroad). On the 2026 map (`전남광주`).
- A count by where an object is stored rewards museums. For a "heritage in the ground" lens use 사적 + 명승 + 천연기념물 + 국가민속문화유산 (1,543 items, nearly all with coordinates) and show 국보 and 보물 separately.
- Licence: data.go.kr `15015633` 국가유산청_전국 지정유산 현황(목록,검색,위치정보,행사목록): "이용허락범위 제한 없음".
- Kind: lens (count) and points (the 3,027 with coordinates). What a reader sees: outside Seoul the count is led by 경주시 (228), 순천시 (76), 안동시 (75), 부여군 (53), 합천군 (49).

### G2. OpenStreetMap points, counted: VERIFIED (one Overpass call, 87 s after one 502)

`POST https://overpass-api.de/api/interpreter` with `out count` per tag inside `area["ISO3166-1"="KR"]`, OSM base 2026-11-27T08:46Z, descriptive User-Agent. The first try answered HTTP 502 "server at capacity"; the retry 25 s later worked.

| Tag | OSM count | Official count (C1) | OSM share |
|---|---|---|---|
| `shop=convenience` | 16,553 | 57,516 | 29% |
| `amenity=cafe` | 13,773 | 119,065 | 12% |
| `amenity=pharmacy` | 3,093 | 25,017 | 12% |

- **OSM is too thin for shop density in Korea**; use the 소상공인 file.
- OSM is the usable source for things the shop file lacks: `amenity=place_of_worship` + `religion=buddhist` 4,814; `religion=christian` 6,919 (thin: Korea has tens of thousands of churches); `leisure=golf_course` 1,127 (holes and courses mixed); `natural=beach` 911; `tourism=camp_site` 930; `man_made=lighthouse` 341; `amenity=public_bath` 322; `landuse=winter_sports` 23; `natural=hot_spring` 17 (too few to use). ODbL.
- Kind: points. Temples, beaches, lighthouses and ski areas are worth a layer; the rest are not.

## X. Failed, blocked or needing a key

| Source | What happened |
|---|---|
| 국토교통부 실거래가 공개시스템 CSV | works scripted; **terms forbid automated access and redistribution** (section A4). Use the data.go.kr API with a key. |
| 전국○○표준데이터 on data.go.kr (도서관 `15013109`, 전통시장 `15012894`, 어린이집 `15013108`, 학원및교습소 `15096277`, 전기차충전소 `15013115`, 도시공원 `15012890`, 박물관미술관 `15017323`, 문화축제 `15013104`, 향토유산 `15021147`, 약수터 `15017324`, 무료와이파이 `15013116`, CCTV `15013094`, 어린이보호구역 `15012891`, 휴양림 `15013111`, 보호수 `15013194`, 주유소 `15129441`, 도시철도역사정보 `15013205`; 100 listed) | the dataset page (`/data/<pk>/standard.do`) lists per-institution files (303 for 도서관) and has no national download button in its HTML; `POST` and `GET /tcs/dss/stdFileDown.do` with `publicDataPk`, `publicDataSj`, `file=csv` both answered **HTTP 404**. The page says grid downloads are capped at 50,000 rows and "전체 데이터가 필요한 경우 API를 활용". The page's markdown view gives licence only as a link to the portal policy. NEEDS-KEY (data.go.kr). |
| data.go.kr link-type datasets: `15106331` 학년별학급별 학생수, `15037294` 학원교습소정보, `15083298` 어린이집 기본정보, `15090148` 폐교정보 | "no uddi": no file on the portal, only a link to the provider |
| 한국부동산원 평균매매가격, 중위가격 by 시군구 | not on KOSIS (indices and ratios only). R-ONE API needs a key; R-ONE's own pages NOT TESTED |
| KB부동산 data API | answers without a key; no open licence: blocker |
| localdata.go.kr (인허가 데이터 bulk files) | `https://www.localdata.go.kr/datafile/each/07_24_04_P_CSV.zip`: connection refused on port 443 (the service moved into data.go.kr in 2025; new location not looked for) |
| KOSIS 경찰청범죄통계 `132 / DT_132004_A0xx` | by 지방경찰청 only, not 시군구; the data.go.kr file (D5) replaces it |
| KOSIS (파일) 주요관광지점입장객통계 `113 / DT_113005_FILE2025` | the table is a file attachment, not a grid; not fetched |
| GIBS night radiance for 2026-11-02 | HTTP 200 but an empty image (no data for that day); 2026-10-10 worked |
| Overpass | first call HTTP 502 at capacity; retry worked |

## L. Licences, quoted

- **KOSIS 통계정보 이용지침**, https://kosis.kr/serviceInfo/useGuide.do (HTTP 200, read 2026-11-27): "KOSIS에서 제공하는 각종 콘텐츠(웹문서, DB자료, 첨부 파일, 동영상 등)는 저작권법에 의하여 보호받는 저작물로서 ... 원칙적으로 국가데이터처에 저작권이 있습니다. 그러나 아래의 통계정보 이용방법을 준수한다면 KOSIS 통계정보에 대해서는 누구라도 자유롭게 이용할 수 있습니다."; "... 자유롭게 사용, 재사용 및 재배포할 수 있으며 통계정보의 비상업적 또는 상업적 활용이 모두 가능합니다."; "통계정보를 이용할 때는 반드시 출처를 명시해야 합니다."; "통계정보를 임의로 변경하거나 왜곡하지 않아야 합니다." Exceptions named there: "국제통계 및 북한통계는 비상업적 목적으로만 사용하여야 하며 이 경우에도 재배포는 금지됩니다." Source line format it asks for: 작성기관명, 조사명, 작성시점, 참조일자, 통계표명, URL. The guide does not mention the unofficial table-page endpoints either way.
- **data.go.kr file datasets**, from each dataset page: "이용허락범위 제한 없음" for `15083033` (shops), `15099519` (school locations), `15154585` (closed schools), `15070297` (traffic accidents), `3074462` (crime), `15025528` (presidential), `15162288` (governors), `15015633` (heritage API); "공공저작물 : 출처표시 (제 1유형)" for `15144273` and `15025527` (general elections).
- **jumin.mois.go.kr**: no licence mark found in the page HTML fetched today. UNKNOWN, as in `SOURCES.md`.
- **rt.molit.go.kr**: "All Rights reserved" plus the anti-automation clause quoted in A4. Blocker.
- **WorldPop**: CC BY 4.0 by its own statement, not re-read today. **NASA GIBS**: open data. **OSM**: ODbL.

## N. Not reached

- Climate: 기상청 ASOS normals as files, WorldClim or CHELSA rasters (GeoTIFF: the `tiffread.py` approach would extend to them), 폭염일수. GIBS has `MERRA2_2m_Air_Temperature_Monthly` and `IMERG_Precipitation_Rate` as PNG layers, not fetched.
- AirKorea station files, 산불 (산림청), 침수 흔적도, 지진 beyond USGS.
- 관세청 수출입 by 시군구, 카드 소비, 한국관광 데이터랩, 축제, 지리적표시 농산물, 전통시장 (the shop file's sibling `15090606` 시장 점포수 was not downloaded), 귀농귀촌, 다문화 가구 (`101 / DT_1JD1501` exists at 시군구, not fetched), 외국인 국적별.
- 공시지가 (data.go.kr `15004246` 표준지공시지가, `15052266` 개별공시지가 were found by search, not opened).
- 응급실 접근, 기대수명 by 시군구 (no KOSIS table found by search), 병상수 (`DT_1YL20971` listed, not fetched).
- 국회의원선거 and 지방선거 older files (listed with their file ids in F3, not downloaded), and the 선거구 to 시군구 mapping.
- GHSL building height, Kontur decode, LandScan, tree cover.
- KOSIS table-level licences of each agency beyond the general 이용지침.

## Files in this folder

- `bin/ktree.py ORG TBL out.tsv`: every member id of a KOSIS table (treeInfo.do). `bin/kf.py`: `kosis_fetch.py` plus `--codes`, `--large`, `--meta`. `bin/kwalk.py VWCD`: the KOSIS list tree. `bin/ks.sh`, `bin/dgs.sh`: KOSIS and data.go.kr search.
- `bin/dg.py PK out`: data.go.kr current file, printing licence and update date. `bin/dg_uddi.py PK UDDI 1 out`: an older file of the same dataset.
- `bin/cov.py`, `bin/covc.py`: coverage of the 229 units (by name; by name in `--codes` files). `bin/sbiz_scan.py`: streams the shop zip. `bin/tiffread.py`: BigTIFF/LZW float32 reader. `bin/peek.py`: CSV header and three rows.
- `dl/`: every download named above (457 MB, of which the shop zip is 349 MB). `raw/`: page captures, member lists (`tree_*.tsv`), `elocal.tsv` (the 257 e-지방지표 tables).
- One browser tab was opened on kosis.kr in an isolated context to read the page's own `treeInfo.do` request, then closed.
