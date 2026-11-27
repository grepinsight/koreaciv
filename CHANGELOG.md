# Changelog

All notable changes to koreaciv are documented here.

Format follows [Keep a Changelog](https://keepachangelog.com); this project adheres
to [Semantic Versioning](https://semver.org).

## [0.2.0]: 2026-11-27

### Added

- Korean and English: a language switch changes every label, description and note, and the choice is remembered.
- Subway, light-rail and commuter lines as a map layer: 37 lines in six systems along their real track, 947 stations sized by daily riders, and lists of the busiest stations and lines.
- Migration between cities: arcs for the registered moves of 2025, where each city's leavers went and where its arrivals came from, and a net migration lens.
- Residents, ageing and extinction risk for each hex, from 읍면동 counts, and five shop lenses per hex: cram schools, cafés, fried-chicken shops, convenience stores, hospitals and clinics.
- Housing and health lenses: apartments, one-person households, vacant and old homes, home ownership, smoking, obesity, depressive mood, doctors and the fiscal independence of local governments. 36 lenses in 10 groups, with a chooser that shows every group.
- Listing pages: every category label and rank figure opens a sortable list of the places behind it.
- Seven starting points on the first screen, each a question answered from the data.
- Search finds the 구 and 군 of the metropolitan cities by name or 초성, and the 35 일반구 of the larger 시 (분당구 opens 성남) by name, 초성 or English name.
- The lens chooser has a search box: a lens is found by its name in either language, its group or 초성.
- City and 시도 panels have a subway section and a migration section. A station, a line or an arc opens a card with a link of its own, and a line's stations are listed in the order trains call, branches after the trunk.
- Every station has an English name: the official one for 940 of 947.

### 추가 (한국어)

- 한국어와 영어: 언어 전환 버튼으로 모든 이름표, 설명, 주석이 바뀌고 선택한 언어를 기억합니다.
- 지하철, 경전철, 광역전철 지도 레이어: 6개 권역 37개 노선을 실제 선로를 따라 그리고, 역 947곳을 하루 이용객 수에 따른 크기로 표시하며, 이용객이 많은 역과 노선 목록을 보여 줍니다.
- 도시 간 인구이동: 2025년 전입신고 기준 이동을 곡선으로 그리고, 도시마다 떠난 사람이 간 곳과 들어온 사람이 온 곳을 보여 주며, 순이동 렌즈를 더했습니다.
- 육각형별 인구, 고령화, 소멸위험(읍면동 인구 기준)과 육각형별 가게 렌즈 다섯 개: 학원, 카페, 치킨집, 편의점, 병의원.
- 주거와 건강 렌즈: 아파트, 1인 가구, 빈집과 노후주택, 자가 점유, 흡연, 비만, 우울감, 의사 수, 지방자치단체 재정자립도. 렌즈는 10개 묶음 36개이며 모든 묶음을 보여 주는 선택 창이 있습니다.
- 목록 페이지: 분류 이름과 순위 숫자를 누르면 해당하는 곳을 정렬해서 볼 수 있는 목록이 열립니다.
- 첫 화면의 출발점 일곱 개: 각각 자료로 답하는 질문입니다.
- 특별시와 광역시의 구와 군을 이름이나 초성으로 검색할 수 있고, 큰 시의 일반구 35곳(분당구를 고르면 성남이 열립니다)도 이름, 초성, 영어 이름으로 찾을 수 있습니다.
- 렌즈 선택 창에 검색 상자가 있습니다. 한국어나 영어 이름, 묶음 이름, 초성으로 렌즈를 찾습니다.
- 도시와 시도 패널에 지하철 항목과 인구이동 항목이 있습니다. 역, 노선, 곡선을 누르면 고유 주소가 있는 카드가 열리고, 노선의 역 목록은 열차가 서는 순서대로 본선 다음에 지선을 보여 줍니다.
- 모든 역에 영어 이름이 있습니다. 947곳 가운데 940곳은 공식 이름입니다.

### Changed

- All five yields are won of value added in the 2023 GRDP accounts. Food, Production, Science and Culture are the industries behind them and are parts of Gold; they no longer count workers from a survey that covered three quarters of them.
- Wage income follows 국세청's 1인당 평균 총급여: taxable pay per employee who settled, without non-taxable pay. Figures read about 2% lower than before.
- The doctors lens no longer reads as good or bad: doctors are counted where they work, so hospital districts lead because patients travel there.
- The first screen reads on a phone: controls wrap, the top bar names each national number, and 20 city plates show at the home view.
- Money reads in 조 and 억 in Korean and in trillions and billions in English.
- A lens's values load when the lens is first opened. The first screen fetches a 121 kB index of the 36 lenses in place of 785 kB, and the seven files the page starts from come to 1.65 MB in place of 2.30 MB.
- The legend says whether a hex shows its own figure or the figure of its 시군구, as the data now states for each lens, and a unit printed after a number is a unit: subway distance reads 6.1 km.
- The starting point about 신안 names what the place does, quarrying and salt, without loading the district file.

### 변경 (한국어)

- 다섯 가지 산출량이 모두 2023년 지역내총생산의 부가가치(원)입니다. 식량, 생산력, 과학, 문화는 각각을 이루는 산업의 부가가치이자 금의 일부이며, 종사자의 4분의 3만 포함하던 조사의 종사자 수는 더 이상 쓰지 않습니다.
- 근로소득은 국세청의 1인당 평균 총급여를 따릅니다. 연말정산 신고자 1인당 과세대상 급여이며 비과세소득은 들어가지 않습니다. 수치가 전보다 약 2% 낮습니다.
- 의사 수 렌즈는 더 이상 좋고 나쁨을 나타내지 않습니다. 의사는 일하는 곳 기준으로 세므로 환자가 찾아오는 병원 밀집 지역이 높게 나옵니다.
- 첫 화면을 휴대전화에서도 읽을 수 있습니다. 조작 버튼이 줄바꿈되고, 상단 표시줄의 전국 수치마다 이름이 붙으며, 기본 화면에 도시 이름표 20개가 보입니다.
- 금액은 한국어에서 조와 억으로, 영어에서 trillion과 billion으로 표시합니다.
- 렌즈 값은 그 렌즈를 처음 열 때 불러옵니다. 첫 화면은 785 kB 대신 렌즈 36개의 121 kB 색인만 받고, 페이지가 처음 받는 파일 일곱 개는 2.30 MB에서 1.65 MB로 줄었습니다.
- 범례는 육각형이 자기 값을 보여 주는지 속한 시군구의 값을 보여 주는지 알려 주며, 이제 자료가 렌즈마다 이를 밝힙니다. 숫자 뒤에 붙는 단위는 단위만 적습니다. 지하철역까지 거리는 6.1 km로 읽힙니다.
- 신안 출발점은 특수지구 파일을 받지 않고도 그곳이 하는 일(채석, 소금)을 이름으로 보여 줍니다.

### Fixed

- 송도, 영도, 인천공항 and other reclaimed or island districts are land: the outline of the 행정동 decides the coast.
- A city's hexes show the residents counted on them, not density times the area of a hex.
- Housing and health descriptions state what the tables' own footnotes state.

### 수정 (한국어)

- 송도, 영도, 인천공항 같은 매립지와 섬 지역이 육지로 나옵니다. 해안선을 행정동 경계로 정합니다.
- 도시의 육각형에 밀도와 육각형 면적을 곱한 값이 아니라 그 육각형에 집계된 주민 수를 표시합니다.
- 주거와 건강 설명은 표의 주석에 적힌 내용을 그대로 따릅니다.

## [0.1.0]: 2026-11-27

### Added

- South Korea as a Civilization-style hex map built from public data: about 4,300 land hexes of 3 km, with terrain from NOAA elevation and NASA land cover, 91 rivers, the 17 시도 and 229 시군구.
- 161 cities with banners and five yields each (food, production, gold, science, culture) from resident counts, GRDP and jobs by industry; the top bar adds them up for the nation.
- 19 lenses that recolour the map: density, ageing, extinction risk, fertility, foreign residents, wage income, GRDP per resident, degrees, commuting, religion, the 2025 presidential vote and land cover.
- City View for every city: its hexes, citizens by occupation, age, commute, education and religion, industry districts, economy and workforce.
- Eight advisors with linked charts and maps: Energy, Economy, People, Prosperity, Knowledge, Land, Culture and an Explorer for any column.
- Map layers: expressways and national highways, railways and high-speed lines, 28 trade ports, 14 airports, 71 power plant sites and 44 wonders (national parks, World Heritage sites, the largest universities).
- Search by name or by 초성 (ㅅㅇ finds 서울 and 수원), opened with `/` or Ctrl/Cmd K.
- An Almanac that names the source, publisher, licence and file behind every number, with this changelog and the build's version and commit.

### 추가 (한국어)

- 공개 자료로 만든 문명 스타일 육각형 지도 속 대한민국: 3 km 육각형으로 된 육지 약 4,300칸, NOAA 고도와 NASA 토지피복으로 그린 지형, 하천 91개, 17개 시도와 229개 시군구.
- 도시 161곳과 도시마다 다섯 가지 산출량(식량, 생산력, 금, 과학, 문화): 주민등록인구, 지역내총생산, 산업별 종사자 수로 계산하며 상단 표시줄에 전국 합계를 보여 줍니다.
- 지도를 다시 칠하는 렌즈 19개: 인구밀도, 고령화, 소멸위험, 합계출산율, 외국인주민, 근로소득, 1인당 지역내총생산, 대졸 이상, 통근, 종교, 2025년 대통령선거 득표, 토지피복.
- 모든 도시의 도시 화면: 도시의 육각형, 직업, 연령, 통근, 교육, 종교별 시민, 산업 특수지구, 경제와 일자리.
- 서로 연결된 도표와 지도를 갖춘 조언자 여덟 명: 에너지, 경제, 인구, 번영, 지식, 국토, 문화, 그리고 어떤 열이든 살펴보는 탐색기.
- 지도 레이어: 고속국도와 일반국도, 일반철도와 고속철도, 무역항 28곳, 공항 14곳, 발전소 71곳, 불가사의 44곳(국립공원, 세계유산, 규모가 가장 큰 대학교).
- 이름이나 초성으로 검색(ㅅㅇ으로 서울과 수원을 찾습니다): `/` 또는 Ctrl/Cmd K로 엽니다.
- 모든 수치의 출처, 작성기관, 이용 조건, 파일을 밝히는 연감: 이 변경 기록과 빌드의 버전, 커밋도 함께 보여 줍니다.
