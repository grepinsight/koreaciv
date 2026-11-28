# Data contracts (v2)

The pipeline (Python) and the browser (web/js) agree on these files in `web/data/`. Change a contract here first, then on
both sides. All coordinates are **map units**: Albers equal-area centred on Korea, magnified so that one unit is 0.12 km
and a hex radius is 25 units (3 km), origin top-left, y **down** (see `pipeline/core/geo.py`: `km()` and `units()` convert).
Per-cell arrays have length `grid.cols * grid.rows`, with index `row * cols + col` (pointy-top, odd-r layout, see
`pipeline/core/hexgrid.py` ⇄ `web/js/hex.js`). `null` always means "no data". Never write `0` as a stand-in for "unknown".

**Names kept from usaciv.** `states` are the 17 시도 and `counties` the 229 시군구 units (a 시 with 일반구, such as 수원시,
is one unit). `fips` holds the 2-digit 행정안전부 시도 code, `geoid` the 5-digit 행정안전부 시군구 code (for a merged 시, its
시-level code, e.g. `41110`), `abbr` the short 시도 name (`서울`, `경기`). `cbsa`, where a file uses it, holds a city id
(see cities.json). `nlcd` in the cover table is the internal land-cover group code. Money is in won; a yield in won
has `unit: "krw"`.

## Text in two languages

The interface is offered in English and Korean, and much of what it shows is written by the pipeline. One rule
covers every string in every data file:

* A **text** field holds copy the interface shows (a name of a lens or district, a description, a rule, a caveat, a
  licence line). Its value is `{"en": "...", "ko": "..."}`, both sides non-empty, or `null` where the field is optional.
* A **neutral** field holds a code, id, colour, URL, date or symbol, or a name in its own language: Korean place,
  route, port and school names, a publisher's name. Its value is a plain string.
* Every string sits at a path on exactly one of the two lists below (`pipeline/text_fields.py`, which `pipeline check`
  enforces and a test keeps in step with this table). A string at a path on neither list fails the check, so a new
  field cannot be added without deciding which it is. Paths join keys with `.`, write `[]` for each list level and
  `*` for any key of an id-keyed object; a file whose top level is a list starts with `[]`.

| file | text: `{en, ko}` | neutral: plain string |
|---|---|---|
| `build.json` | `changelog[].sections[].title`, `changelog[].sections[].items[]` | `name`, `version`, `commit`, `tag`, `built`, `built_at`, `label`, `changelog[].version`, `changelog[].date` |
| `cities.json` | `[].speciality.label` | `[].id`, `[].name`, `[].name_en`, `[].full`, `[].states[]`, `[].counties[]`, `[].peers[]` |
| `citizens.json` | `groups.*[].label`, `groups.*[].lines`, `rows.*`, `rule.text`, `vintage.*` | `sources[]`, `row_sources.*`, `groups.*[].key`, `groups.*[].icon`, `cities.*.specialists[].row`, `cities.*.specialists[].key` |
| `counties.json` | `fields[].label`, `fields[].unit`, `fields[].description`, `vintage` | `columns[]`, `fields[].key`, `fields[].format`, `fields[].higher_is`, `fields[].source`, `rows[][]` |
| `districts.json` | `catalog[].name`, `catalog[].description`, `catalog[].caveat`, `catalog[].sub.*`, `catalog[].badge.label`, `catalog[].badge.labels.*`, `cities.*.badge.label`, `cities.*.badge.text`, `industries.*.title`, `rule.text`, `rule.county_note`, `vintage` | `sources[]`, `catalog[].id`, `catalog[].icon`, `catalog[].color`, `catalog[].ksic[]`, `catalog[].basis`, `catalog[].badge.id`, `cities.*.badge.id`, `cities.*.badge.district`, `cities.*.badge.basis`, `cities.*.districts[].id`, `cities.*.districts[].sub`, `cities.*.districts[].via`, `cities.*.top[].ksic`, `counties.*.districts[][]` |
| `flows.json` | `vintage.*`, `rules.*` | `sources[]`, `flows[].from`, `flows[].to`, `cities.*.to[][]`, `cities.*.from[][]`, `states.order[]` |
| `hex_counties.json` | `rule` | none |
| `infrastructure.json` | `road_classes[].name`, `rail_classes[].name`, `port_tiers[].name`, `airport_tiers[].name`, `rules.*`, `vintage.*` | `sources[]`, `names[]`, `road_classes[].id`, `rail_classes[].id`, `port_tiers[].id`, `airport_tiers[].id`, `ports[].id`, `ports[].name`, `ports[].located_by`, `ports[].ref`, `ports[].county`, `ports[].cbsa`, `ports[].state`, `ports[].place`, `airports[].id`, `airports[].name`, `airports[].short`, `airports[].ref`, `airports[].county`, `airports[].cbsa`, `airports[].state`, `airports[].place`, `unplaced.ports[].name`, `unplaced.airports[].name` |
| `lenses2.json` | `groups[].name`, `lenses[].name`, `lenses[].unit`, `lenses[].description`, `lenses[].note`, `lenses[].categories[].name`, `lenses[].categories[].description`, `vintage` | `groups[].id`, `lenses[].id`, `lenses[].group`, `lenses[].icon`, `lenses[].emoji`, `lenses[].format`, `lenses[].scale`, `lenses[].higher_is`, `lenses[].source`, `lenses[].basis`, `lenses[].file`, `lenses[].ramp[]`, `lenses[].categories[].id`, `lenses[].categories[].color` |
| `nation.json` | `vintage`, `gdp_vintage`, `jobs_vintage`, `farm_vintage`, `yields[].label`, `yields[].description`, `yield_parts.note`, `industries.*`, `gdp_industries.*`, `rules.*` | `yields[].key`, `yields[].icon`, `yields[].emoji`, `yields[].color`, `yields[].unit`, `yields[].gdp_industries[]`, `yield_parts.unassigned[]` |
| `resources.json` | `notes`, `summary.note`, `types[].name`, `types[].description`, `items[].name`, `items[].detail`, `items[].source_note`, `vintage.*` | `sources[]`, `types[].id`, `types[].category`, `types[].emoji`, `types[].icon`, `types[].color`, `types[].unit`, `types[].source`, `items[].type`, `items[].county`, `items[].cbsa`, `items[].state`, `items[].place`, `summary.national.*.unit`, `summary.states.*.*.unit` |
| `sources.json` | `[].title`, `[].license`, `[].description`, `[].used_for[]`, `[].vintage` | `[].id`, `[].publisher`, `[].homepage`, `[].files[].file`, `[].files[].url`, `[].files[].retrieved`, `[].files[].sha256`, `[].files[].partial` |
| `sources_index.json` | `[].title`, `[].vintage` | `[].id`, `[].publisher` |
| `states.json` | `[].energy.note` | `[].fips`, `[].abbr`, `[].name`, `[].name_en`, `[].energy.unit` |
| `transit.json` | `vintage.*`, `rules.*`, `notes[]`, `kinds[].name`, `periods[].label`, `ridership[].name` | `sources[]`, `kinds[].id`, `periods[].from`, `periods[].to`, `systems[].id`, `systems[].name`, `systems[].name_en`, `lines[].id`, `lines[].name`, `lines[].name_en`, `lines[].full`, `lines[].color`, `lines[].kind`, `lines[].operator`, `lines[].operator_en`, `lines[].yearly_rows[]`, `stations[].id`, `stations[].name`, `stations[].name_en`, `stations[].county`, `stations[].cbsa`, `stations[].state`, `stations[].place`, `ridership[].source`, `ridership[].cite`, `ridership[].unmatched[].line`, `ridership[].unmatched[].station`, `missing_stations[].line`, `missing_stations[].name` |
| `wonders.json` | `notes`, `rules[].name`, `rules[].text`, `vintage.*` | `sources[]`, `rules[].id`, `rules[].kind`, `wonders[].id`, `wonders[].name`, `wonders[].short`, `wonders[].name_en`, `wonders[].kind`, `wonders[].rule`, `wonders[].ref`, `wonders[].county`, `wonders[].cbsa`, `wonders[].state`, `wonders[].place`, `wonders[].metrics.school_kind`, `unplaced.*[].name`, `capped.*[]` |
| `world.json` | `tables.water[].name`, `tables.water[].rule`, `tables.relief[].name`, `tables.relief[].rule`, `tables.cover[].name`, `tables.cover[].rule`, `tables.notes.*` | `states[].fips`, `states[].abbr`, `states[].name`, `states[].name_en`, `counties[].geoid`, `counties[].name`, `counties[].name_en`, `counties[].state_fips`, `general_gu[].code`, `general_gu[].name`, `general_gu[].name_en`, `general_gu[].geoid`, `general_gu[].cbsa`, `rivers[].name`, `tables.water[].color`, `tables.cover[].key`, `tables.cover[].color` |

Rules for the copy itself:

* Builders and sources make every text with `bi(en, ko)` (`pipeline/core/text.py`), which refuses an empty side, the
  middle dot (U+00B7) and the spaced em dash. A sentence with a number in it is one f-string per language, never an
  English sentence with a translated fragment inside. `join([...])` adds sentences language by language; `same(text)`
  is for a text that reads the same in both (a publisher's own table title, `km²`).
* Every number and every table id (`DT_...`, `TX_...`) the English states is in the Korean too
  (`tests/test_text.py`). The Korean may add one where it writes a number the English spells out (4분의 3).
* A figure koreaciv computes (a share, a ratio, a per-resident value, a location quotient, 소멸위험지수) says so in its
  description, in both languages: the KOSIS terms of use ask that derived figures are not presented as the agency's.
* The JSON examples in this document show the English side of a text field as a bare string, to keep them readable.
* **`name_en`** (neutral, never null): the English name of a 시도, 시군구 or city, beside the Korean `name`, on
  world.json `states[]` and `counties[]`, states.json rows and cities.json rows. The 17 시도 use their official English
  names from a table (`Seoul`, `Gyeonggi-do`, `Gangwon State`, `Jeonbuk State`, `Jeju`). 시군구 are romanised by the
  Revised Romanization rules with the unit suffix after a hyphen (`Jongno-gu`, `Pyeongchang-gun`, `Yeosu-si`;
  `pipeline/core/romanize.py`), and a city's `name_en` is its name without the suffix (`Suwon`, `Pyeongchang`).
* **build.json `changelog`**: `CHANGELOG.md` stays one file in English. A section headed `### <제목> (한국어)` is the
  Korean rendering of the section before it, bullet for bullet, and the stamp pairs the two into
  `sections[].title` and `sections[].items[]` as `{en, ko}`. A section without one keeps English on both sides and
  is counted in the release's `untranslated`.

## Pipeline conventions

* **Sources** (`pipeline/sources/*.py`) are discovered automatically: any `Source` subclass with `info = SourceInfo(...)`.
  `process()` returns a dict. It may include `"vintage"` (str) and `"_files"` (list of raw-file paths relative to
  `data/raw/<id>/` that this processing actually used; the Almanac cites only those).
* **Builders** (`pipeline/build/*.py`) are discovered automatically: a module with `REQUIRES`, `PRODUCES` and `build()`.
  They run in dependency order. Interims made by builders start with `_`. Helpers without `build()` (e.g. `yields.py`) are fine.
* **Processing order.** A source whose `process()` reads another source's interim names it in `needs` (the four
  statistics sources need `kr_boundaries`, to join names and codes); `process` runs those first. `fetch()` must not read
  any interim: it runs before every `process`.
* **KOSIS tables** are fetched without a key by `core/kosis.py` (`TableRequest`, `download`, `parse_csv`): the table
  page's own three-request download on one session cookie, paced, cached through `core.fetch` with the table's page URL
  and id in the manifest and its metadata beside the CSV (`<file>.meta.json`). The CSVs are CP949 and carry names only:
  join with `kosis.match_names()` inside one 시도 at a time (and `kosis.split_by_parent()` for a table that lists 시도 and
  시군구 in one column), and print `Match.report()`. A `-` cell is a real zero; `X`, `...` and blanks are null.
  Two options, open to every table, remove the name join. `TableRequest(codes=True)` sends the page's `dataOpt=cdko`:
  every label cell, and both header rows, then read `<id> <name>` (`11110 종로구`, `Y2025 2025`, `T70 이동자수`), and
  `kosis.split_code()` takes one apart. `kosis.download_tree()` caches every member of every classification at every
  level (the page's own `treeInfo.do` request; a table page embeds the top level only), and `kosis.load_tree()` reads
  it back as `Member(class_id, level, id, parent, name)`, so a source names lower members by id instead of offering
  every possible code. `TableRequest(ptype="Y")` picks the period letter of a table published at several.
  `kosis_migration` uses all three; the sources written before them still join by name and can move over one by one.
  `kosis.download_note()` caches the table's footnote (`cmmtInfo.do`), where an agency writes its definitions.
* **One crosswalk for tables joined by code** (`pipeline/sources/_crosswalk.py`; used by `kosis_housing`,
  `kdca_health`, `kosis_fiscal`, `hira_doctors`). Agencies number regions differently (Statistics Korea's census
  codes, an older variant of them in the e-지방지표 tables, 질병관리청's serials, 건강보험심사평가원's opaque ids), so
  `Crosswalk(members, bounds, scheme)` places every member of a table's region tree once and rows are then joined by
  member id. Order: 전국, a 시도 and 전남광주통합특별시 by name; under a 시도, by Statistics Korea code when the table
  declares `scheme=KOSTAT`, otherwise by name inside that 시도 (`ALIASES` holds spellings that differ: 부산 `진구`);
  `수원시 권선구`, or a member below a unit, is a part of that unit; a 시군구 directly under the unified 시도 is the 광주
  구 or 전남 시군 of the same name. Anything else has no unit: `fold` leaves it out and names it in `unplaced` when it
  carries a value (the four 인천 구 of 2026-07 cut across 2025 구, so nothing is guessed). `fold(rows,
  combine_parts=True)` sums the counts of parts into a unit that has no row of its own and reports a unit whose own
  row differs from its parts; with `combine_parts=False` a published rate is never combined, and a unit with part
  rows only gets no value. `edition` says which map the member list is on: `2025-12-31`, or the month of the latest
  later name it shows (`LATER_MAP`). Each of these interims carries `map` = `{edition, later_names}` and `report` =
  `{units_with_value, from_parts, parts_only, part_mismatch, unplaced, without_value}`.
* **Parked modules.** A module named in `PARKED` (in `pipeline/sources/__init__.py` or `pipeline/build/__init__.py`) is
  not imported, run or checked. Take a name off the list when its module is ported.
* The **`_world` interim** (made by `world`) holds: `grid`, `projection` (`MapProjection` kwargs: `min_x`, `max_y` in
  Albers km, `margin` in map units, `scale` in map units per km), `owner`, `county`, `county_samples` (7 county indices per
  South Korean cell, `[]` for other cells; sample 0 = centre; -1 = the point is outside every 행정동), `states` (fips list,
  same order as world.json states), `counties` (geoid list), `water`, `cover`, `pct` (same as world.json). Builders that
  need to know whether a cell is land must use `owner[cell] >= 0`.
* The **`kr_boundaries` interim** is the admin table: `states` (`fips`, `abbr`, `name`), `counties` (`geoid`, `name`,
  `state_fips`, `kostat` = the 5-digit Statistics Korea code census and GRDP tables use, `sgg` = member 행안부 시군구 codes
  each with its own `kostat` and `name` (more than one only for a 시 with 일반구, where `name` is the 구's: `분당구`), `dongs` = member 10-digit 행정동 codes) and `dongs`
  (`code`, `kostat` 8-digit, `name`, `county` geoid, `rings` in lon/lat). 시군구 and 시도 outlines are **not** dissolved:
  there are no `rings` on states or counties. To find the unit at a point use `core.admin.AdminIndex(bounds, proj)`
  (`dong_at(x, y)`, `county_at(x, y)`, `state_at(x, y)`, `county_state[county]`).
* **`core.geo.DATA_WINDOW`** is the lon/lat box the raster and neighbour sources fetch (`etopo`, `modis_landcover`,
  `natural_earth`). `world` refuses to build if the map rectangle reaches outside it.
* Python is **standard library only**. Downloads go through `Source.download()` (or `Source.download_prefix()` for the
  leading block of a big sorted file), which cache them and record provenance in `data/raw/<id>/manifest.json`;
  `Source.discard(rel_path)` forgets a cached file that turned out to be bad. All three wrap `core.fetch`.
* Under `--offline` (`core.fetch.OFFLINE`, `Source.offline`) sources skip discovery requests and use the newest complete
  cached data; a download of a file that is not cached raises `OfflineError`.
* **Builder checks.** Any module in `pipeline/build/` may define `check(web_dir: Path) -> list[(level, message)]`, level one
  of `PASS`, `NOTE`, `WARN`, `FAIL`. `pipeline check` discovers and runs them after its own checks (section "builder
  checks", each line prefixed with the module name), so a new builder never edits `pipeline/check.py`. Rules: read only
  `web_dir` (tests point it at a tiny synthetic dataset); report a **missing output as a NOTE** (never WARN/FAIL: the unit
  tests run every discovered check against a dataset without your files); a check that raises is reported as a FAIL.
  Validate your file's shape against this document (keys, types, null rules, cell ranges against world.json) and add a
  short data-quality summary (counts, coverage) as PASS/NOTE lines.
* **Statistics interims** (all keyed by `geoid` for 시군구 units and by `fips` for 시도):
  * `mois_population`: `month`, `year`, `age_bands` (11 ten-year bands), `counties[geoid]` and `states[fips]` =
    `{total, male, female, age, age_male, age_female}` (registered residents, December 2025; 일반구 rows are summed into
    their 시), `nation` (total), `series` = `{years, month, counties[geoid]: [residents per year]}` (Decembers 2020 to
    2025 on today's codes), `dongs[10-digit 행정동 code]` = residents (an 읍면 출장소 counts in its 읍면) and
    `dong_age[code]` = `{age, age_female}` in the five-year bands of `five_year.bands` (출장소 rows folded in the same way).
  * `worldpop`: the WorldPop 2020 1 km grid, `width`, `height`, `west`, `north`, `dx`, `dy` (degrees) and `values`
    (people per pixel, row by row from the north-west corner, 0 where there is no data). A model, used only as a shape.
  * `sbiz_shops`: `quarter` ("2026-09"), `rows`, `no_coordinates`, `classes[소분류 code]` = `[name, count]` for all 247
    classes, and `kinds[key]` = `{total, bins}` for the five kinds the map shows (`sources/sbiz_shops.py` `KINDS`):
    `bins` is `[[lon, lat, count]]` in thousandths of a degree (`bin_deg`), about 100 m.
  * `kosis_grdp`: `year` (2023), `industries` (key → label, 16), `counties[geoid]`, `states[fips]`, `provinces[fips]`
    (each province's own 시도 row) and `nation`, each `{total, taxes, by_industry}` in won; `from_sido` (units that took
    their 시도 figure: 세종), `moved` (units counted under another 시도 than in the 2023 accounts: 군위군), `tables`.
    `states` are on the 2025-12-31 map: a moved unit is taken out of its old 시도 and added to the new one.
  * `kosis_economic_census`: `year` (2020), `industries` (code → title), `sections` (the 19 KSIC letters A to S),
    `detail` (division and group numbers), `counties[geoid]` for all 229 units, `states[fips]` and `nation`, each
    `{code or "total": workers}`; a cell the census withholds is null. `states` are on the 2025-12-31 map. It is
    the only source of workers by industry: the panels' `jobs` and `employed`, and districts.json.
  * `kosis_housing` (2025 census, map 2025-12-31): one object per table key (`homes` 101/DT_1JU1501, `old_homes`
    101/DT_1JU1521, `vacant` 101/DT_1JU1512, `households` 101/DT_1JC1505, `tenure` 101/DT_1PE2502), each
    `{counties[geoid], states[fips], nation, map, report}` with counts: `homes` `{total, detached, apartment, rowhouse,
    multiplex, in_nonresidential}`; `old_homes` `{years_20_29, years_30_plus}`; `vacant` `{vacant, vacant_apartment}`;
    `households` `{total, one_person}`; `tenure` `{total, owned, jeonse, monthly_deposit, monthly_no_deposit, sagulse,
    free}` (20% sample). The tables list a 시 with 일반구 whole and by 구; the units add up to the national row exactly.
    Each table's footnote is cached beside it (`<key>_note.txt`), and `process` stops when a footnote no longer
    contains the sentence the descriptions rest on (`HousingTable.says`).
  * `kdca_health` (지역사회건강조사 2025, map 2025-12-31): per indicator key (`smoking` 177/DT_H_SM, `obesity`
    177/DT_H_OBE_OBE, `depression` 177/DT_H_MENTAL_DEPRESS, `drinking` 177/DT_117075_H_DR_HIGH_WH, `walking`
    177/DT_H_EX_WALK) `{counties[geoid]: {respondents, rate, se, std_rate, std_se}, states, definition, summary, map,
    report}`. Rates are percentages as published; `rate` is the crude rate (조율), `se` its standard error. `process`
    stops when the table's footnote no longer contains the quoted `definition`, or the median standard error no
    longer equals the one the descriptions cite (`Indicator.typical_se`).
  * `kosis_fiscal` (재정자립도 2026, 101/DT_1YL20921; member list on the 2026-07 map, figures of the 2025 units):
    `counties[geoid]` = `{rate, rate_old_headings}` in percent (`rate` is the series after the 2014 change of revenue
    headings), `states`, `nation`, `no_budget` (`{"50110": "제주시", "50130": "서귀포시"}`: no value by design), `map`,
    `report`.
  * `hira_doctors` (354/DT_HIRA4T, 2026 Q2; member list on the 2026-02 map: 화성시's four 일반구):
    `counties[geoid]` = `{doctors}` (의사 only, where they work; 13 cities are the sum of their 일반구), `states`,
    `nation`, `as_of`, `map`, `report`.
  * `nts_income`: `counties[geoid]`, `states[fips]` and `nation`, each `{earners, gross_pay, taxable_earners, pay}`:
    `earners` everyone who settled (the 인원 of the 급여총계 row), `gross_pay` 급여총계 in won, `taxable_earners` and
    `pay` the 인원 and 금액 (won) of the 과세대상근로소득(총급여) row. Wage income (1인당 평균 총급여) is `pay ÷ earners`.
  * `kosis_migration`: `year` (2025, the latest full year), `units` (the 229 geoids, kr_boundaries order), `matrix`
    (`matrix[i][j]` = people who moved from `units[i]` to `units[j]` in the year; the diagonal is moves inside the
    unit), `arrivals[geoid]` and `departures[geoid]` (the table's own totals for the unit, moves inside it included),
    `states[from 시도 code][to 시도 code]` and `nation` (published), `report` (the crosswalk: `members_listed`,
    `regions_in_matrix`, `folded`, `unplaced`, `empty`, `not_in_year`, `published`, `kept`, `difference`) and `series` =
    `{years, nation, arrivals[geoid]: [per year], departures[geoid]: [per year], folded, unplaced}` for 2012 to 2025
    on today's units. The table's member ids are the map's geoids (229 of 229), so nothing is joined by name.
  * `kosis_farm`: `year` (2025), `counties[geoid]`, `states[fips]`, `nation`, each
    `{members_15_plus, farming, forestry, fishing}` (farm-household members aged 15+ by main field of work). It
    feeds no yield: panels show it as `farm`, and districts.json reads it for the Granary.

## world.json

```jsonc
{
  "version": 2,
  "grid": {"radius": 25.0, "cols": 144, "rows": 160},   // radius in map units = 3 km
  "width": 6168.5, "height": 5934.3, "margin": 416.7,   // map units (740 x 712 km, margin 50 km)
  "projection": {"min_x": -262.4, "max_y": 293.7, "margin": 416.7, "scale": 8.333},
                     // MapProjection kwargs: min_x/max_y are the Albers km of the data's west and north edge, margin is
                     // in map units, scale is map units per km. lon/lat → map: ((x_km - min_x) * scale + margin,
                     // (max_y - y_km) * scale + margin), with Albers parallels 34 and 38 N, centre 36 N 127.5 E, sphere
                     // radius 6371.0088 km
  "owner":  [int],   // -1 water, -2 foreign land (North Korea, Japan), >=0 index into states
  "county": [int],   // index into counties, -1 if none
  "elev":   [int],   // metres. Land: mean of land samples only. Water: mean of the hex's ETOPO samples below sea
                     // level (its depth, <= 0); lakes: min(mean, 0); -4000 where ETOPO has no samples
  "elev_max": [int], // metres, the highest land sample in the hex (0 for water); decides peaks, and the art uses it for snow
  "water":  [int],   // 0 land, 1 ocean, 2 coast (next to land or shallower than 200 m), 3 lake
  "relief": [int],   // 0 flat, 1 hills, 2 mountains, 3 peaks. 0 for water. Rules and thresholds: tables.relief. A hex
                     // whose lower 60% of land samples is flat lowland (spread < 60 m, under 400 m) is eased one class
  "cover":  [int],   // land-cover id (see tables.cover). 0 = none (water). Foreign land hexes have a cover too
  "pct": {           // share of the cell's land samples, 0..100 ints (South Korean cells; 0 elsewhere)
    "forest": [int], "crop": [int], "pasture": [int], "grass": [int], "shrub": [int],
    "wetland": [int], "developed": [int]
  },
  "tables": {
    "water":  [{"id": 0, "name": "Land"}, {"id": 1, "name": "Ocean", "color": "#1b4266", "rule": "..."}, ...],
    "relief": [{"id": 0, "name": "Flat", "rule": "..."}, ...],
    "cover":  [{"id": 1, "key": "forest_deciduous", "name": "Deciduous forest", "color": "#4f7a35",
                "nlcd": [41], "igbp": [3, 4], "rule": "..."}, ...],
    "notes":  {"water": "...", "relief": "...", "cover": "..."}
  },
  "states":   [{"fips": "11", "abbr": "서울", "name": "서울특별시", "name_en": "Seoul"}],          // 17, sorted by fips
  "counties": [{"geoid": "11110", "name": "종로구", "name_en": "Jongno-gu", "state_fips": "11"}], // 229, sorted by geoid
  "general_gu": [{"code": "41135", "name": "분당구", "name_en": "Bundang-gu", "geoid": "41130", "cbsa": "41130",
                  "cell": 6100}],                                                      // 35 일반구, sorted by code
  "rivers":   [{"name": "낙동강", "rank": 2, "pts": [x0, y0, x1, y1, ...]}]          // clipped to the map
}
```

Sizes on the 2025-12-31 map: 144 x 160 = 23,040 hexes; 4,331 South Korean land hexes, 2,750 foreign, 15,959 water
(4,780 ocean, 11,172 coast, 7 lake).

**States and counties.** Names repeat across 시도 (`중구` exists six times), so a county is identified by `geoid`, and
`state_fips` says which 시도 it is in. Nine 구 are smaller than a hex and are the `county` of no cell (`pipeline check`
lists them); their data needs the 7-point `county_samples` in `_world`, or an anchor at their own centre. One of them,
부산 중구 (`26110`), is hit by no sample point at all.

**일반구 (`general_gu`), for search only.** The 12 시 with 일반구 (수원, 성남, 안양, 부천, 안산, 고양, 용인, 청주, 천안,
전주, 포항, 창원) are one unit each in `counties`, so their 35 구 are listed beside the units and never among them:
`counties` stays the 229 units that `county`, the lenses, counties.json and the Explorer index. An entry has the 구's
5-digit 행정안전부 `code`, its `name` (분당구, without the 시) and `name_en` (romanised like a 시군구), the `geoid` of the
unit it belongs to, the `cbsa` of that unit's city (the same id for these 12, since each is a city of its own) and a
`cell`: the hex under the centre of the 구's residents (the geometric median of its 행정동 weighted by registered
residents, as a city banner is placed), or the unit's hex nearest to that point when the hex under it is water or
another unit's. `cell` is always a hex whose `county` is the unit (`pipeline check` verifies it); two 구 of one 시 can
share a hex (수원 장안구 and 팔달구). No statistics are attached: every figure is published here for the 시.

Front end: index `name`, `name_en` and the 초성 of `name` as search does for `counties`, and label a result with its 시
(`분당구, 성남시`; the 시 is `counties[]` by `geoid`), because 남구 and 북구 of 포항 repeat names used elsewhere.
Choosing one should fly to `cell` at the zoom a 구 of a metropolitan city gets, and select the unit `geoid` (or open
the City View of `cbsa`) so the panel shows the 시 that holds it. Matching the 구 name without its suffix (분당, 영통,
일산동, 덕양) is worth adding, since that is what people type.

**Water.** South Korea's land is the union of its 행정동 outlines; foreign land is Natural Earth 1:10m. The outlines stop
at the shore (tidal flats, bays, 새만금호 and 시화호 are outside them; rivers and reservoirs are inside), so they decide the
coast and elevation is not asked. `hex_owner()` in `pipeline/build/world.py` is the rule:

1. **Outline.** A hex is land when at least 4 of its 7 sample points are on land (a 행정동 or a Natural Earth country), or
   when at least half of its 92 land-cover points are inside 행정동 outlines (seven points can miss a coast that runs
   between them: 제주항, 서귀포).
2. **Open water.** A South Korean hex that passes is water after all when the land cover (MODIS) finds open water on at
   least half of its points inside the outlines, or leaves ground on under a quarter of the whole hex. It is a lake (3)
   when no sea hex is beside it (영암호, 금호호, 아산호), otherwise sea. Sea outside the outlines does not count here, so
   a coastal hex is not judged twice.
3. **Reclaimed ground.** MODIS takes open water from a mask of about 2000, so 송도 is sea in it. Open water at a point
   whose 읍면동 has 1,000 or more registered residents per km² of its outline (`mois_population`, which is why `world`
   requires it) counts as ground, and in a hex that is land only for this reason as built-up land (`cover` urban,
   `pct.developed`). Three hexes today: two in 송도 and the 인천항 hex beside it.

Known approximations, published in `tables.notes.water` and pinned by a test (`KNOWN_APPROXIMATIONS`): cells 11709
(동진강 mouth inside 새만금, 김제, 34% ground), 12427 (곰소만, 부안, 43%) and 4652 (한강 estuary, 김포 하성면, 41%) are land
with under half of the hex as ground, and each has registered residents on it (295, 1,375 and 884). Cell 7532 (당진
송산면) is water although all 7 samples are in the 면: MODIS calls 46 of its 92 points open water, which is exactly
the half that step 2 needs. Elevation cannot break that tie, since it also reads 영암호 and the water behind the
새만금 dike as low ground, so the rule is left alone.

Islands under about half a hex (12 km²) have no land hex. **Named islands** are the exception:
`NAMED_ISLANDS` in `pipeline/build/world.py` (today 독도 only) lists islands that get the one hex they stand in as land of
their own 시군구 and 시도, drawn as barren rock, with a single `county_samples` entry (the island's 시군구; the other six
are -1), elevation from the ETOPO samples above sea level, and all `pct` shares 0. The rule text is published in
`tables.notes.water`. It is a short named list on purpose, not a rule for every islet.

**Relief** (ETOPO 2022, about 34 samples per hex): flat = standard deviation under 35 m; hills ≥ 35 m; mountains ≥ 110 m or
mean ≥ 800 m; peaks = highest sample ≥ 1,400 m. The numbers live in `pipeline/build/world.py` and are repeated in
`tables.relief`.

**Cover.** Cover ids (fixed): 0 none, 1 forest_deciduous, 2 forest_evergreen, 3 forest_mixed, 4 scrub,
5 grassland, 6 pasture, 7 cropland, 8 wetland, 9 urban, 10 barren, 11 ice.
The land cover is MODIS MCD12Q1 in IGBP classes. The source maps each IGBP class onto the NLCD code the builder groups by
(`pipeline/sources/modis_landcover.py`, `CROSSWALK`); `tables.cover[].igbp` lists the IGBP classes behind each cover and
`nlcd` the internal codes. Dominant cover per cell = the largest group among its land samples. A cell is **urban** if
IGBP 13 (urban and built-up) ≥ 30% of land samples. Pasture (6) is never assigned: IGBP has no pasture class.

**Rivers** come from OpenStreetMap (`osm_rivers`): ways merged by name, rivers of 30 km or more. `rank` follows Natural
Earth's scalerank, which the renderer expects (lower is bigger; mouth width is `(10 - rank) * 0.24` px): 2 for 300 km and
more, 3 for 150, 4 for 100, 5 for 70, 6 for 50, 7 for 40, else 8, and a river is never ranked below one that flows into
it (so 한강 takes 남한강's rank). One river can have several polylines (braids, gaps at dams), each its own entry with the
same name.

## cities.json

A list sorted by population, descending (banner drawing stops at the first city under its floor). Korea publishes no
metro-area definition, so cities follow administrative borders, by one table (`pipeline/build/city_model.py`):

* each 특별시, 광역시 and 특별자치시 is **one** city whose members are all its 구 and 군 (세종: itself); id = 시도 code +
  `000` (서울 `11000`);
* every other 시 and every 군 is a city with itself as the only member; id = its 5-digit `geoid`.

161 cities on the 2025-12-31 map: 8 whole 시도, 77 시, 76 군. Every 시군구 is a member of exactly one city, so city
populations, GRDP, the value added behind each yield and workers at establishments add up to the national figures
(`pipeline check` verifies it).

```jsonc
{
  "id": "11000",                  // 시도 code + "000", or the unit's geoid ("41110" 수원시)
  "name": "서울",                 // without the suffix (서울, 수원, 평창). NOT unique: two 고성, two 광주
  "name_en": "Seoul",             // the same in English (Seoul, Suwon, Pyeongchang); see "Text in two languages"
  "full": "서울특별시",           // "경기도 수원시", "강원특별자치도 고성군": tells same-named cities apart
  "states": ["서울"],             // the 시도 abbr, always one
  "metro": true,                  // true for a 시 or a metropolitan city, false for a 군
  "capital": true,                // 서울 only
  "x": 2158.0, "y": 1408.2,       // where the city stands (map units), see below
  "cell": 5522,                   // land cell (owner >= 0), unique per city; banners anchor here
  "population": 9299548,          // registered residents, sum of the member 시군구 (mois_population)
  "employed": 5868926,            // workers at establishments here (2020 economic census), not employed residents
  "yields": {"food": 4.68e+11, "production": 3.62e+13, "gold": 5.53e+14, "science": 1.74e+14,
             "culture": 3.29e+13},    // won of value added in 2023 GRDP; any may be null
  "jobs": {"agriculture": 835, "manufacturing": 284356, "government": 150905, "...": null},
                                  // by KSIC section (nation.json industries); null = withheld by the census
  "farm": {"farming": 18662, "forestry": 80, "fishing": 11},        // farm-household members by main work; no yield
  "gdp": 5.53e14, "gdp_year": 2023,                       // GRDP in won, current prices
  "gdp_by_industry": {"manufacturing": 2.0e13, "...": null},  // by nation.json gdp_industries (16); null = the
                                                               // provincial table leaves that cell blank
  "gdp_taxes": 4.14e+13,             // net taxes on products (순생산물세): gdp = taxes + the industries
  "gdp_undisclosed": null,          // gdp - taxes - the industries with a figure, when some are null; else null
  "growth": -0.0221, "growth_years": [2021, 2025],        // population change, see below
  "counties": ["11110", "11140", "..."],                  // member 시군구 geoids, sorted
  "footprint": [5090, 5091, 5233, "..."],                 // land cells of the city, sorted (see below)
  "footprint_residents": [18250, 402, 96311, "..."],      // registered residents of each footprint cell, same order
  "pop_series": {"2020": 9668465, "...": 9299548},        // registered residents each December
  "ranks": {"population": 1, "gdp": 1, "gdp_per_capita": 30, "growth": 64,
            "food": 11, "production": 4, "gold": 1, "science": 1, "culture": 1},     // 1 = top; null if value null
  "peers": ["26000", "28000", "..."],                     // ids of the 5 cities closest in population
  "speciality": {"label": "Airlines", "lq": 3.64},        // absent when the city has no named speciality, see below
  "subway": {"stations": 308, "lines": 19, "riders": 10749001}   // absent when the city has no station, see below
}
```

* **Where the numbers come from.** `population`, `gdp*` (so the `yields`) and `farm` are sums over the member 시군구; a member
  without a figure makes the sum null, never smaller. `jobs` and `employed` are the one row of the 2020 economic census
  that describes the city whole: its own row for a 시 or 군, the 시도 row for a metropolitan city (a sum of its 구 would
  lose every section the census withholds in one of them). 세종's GRDP, industry by industry, is its 시도 figure. 군위군
  is a member of 대구 in every industry, although the 2023 accounts list it under 경북.
* **`x`, `y`, `cell`** (nation.json `rules.position` carries this text for the UI): the city stands at the geometric
  median of its 행정동, each at the centre of its outline and weighted by registered residents (the point with the
  smallest total distance to everyone in the city). The banner `cell` is the hex under that point; when that hex is sea
  or belongs to another city, the city's own hex nearest to it (own = in the `footprint` and with a member as its
  world.json `county`); when a bigger city already holds it, the nearest free hex of the city.
* **`footprint`**: a land cell (`owner >= 0`) belongs to a city when at least 4 of its 7 county samples
  (`_world.county_samples`) fall in the member 시군구. The city's own `cell` is always included, so `footprint` is never
  empty. The nine 구 that are the `county` of no hex still count through the samples. A named island's hex (독도) has
  one sample of seven, so it is in no footprint.
* **`footprint_residents`**: the registered residents of each footprint hex, in the order of `footprint`, from the
  읍면동 allocation behind the density lens (`_residents`): whole people, not density × hex area. It counts everyone
  registered on the hex, including people of a neighbouring city whose 읍면동 reaches into it, and residents of the
  city on a hex outside its footprint are not in it, so the sum is close to `population` but is not it.
* **`pop_series`**: `{year (string): residents}` for each December of the series (2020 … 2025), summed over the member
  units on today's codes. A year is `null` when any member has no count for it.
* **`ranks`**: rank among all cities, 1 = highest, for `population`, `gdp`, `gdp_per_capita` (`gdp / population`),
  `growth` (1 = fastest growing) and each yield key. `null` where the value is null; non-null ranks are a permutation of
  1..N, ties broken by population.
* **`peers`**: the 5 other cities whose population is closest to this one's, by ratio (|log(p / q)|), nearest first.
* **`speciality`**: the city's strongest named speciality: among the districts of its districts.json entry, the
  `sub` with the highest location quotient, as `{label, lq}` with `label` the `{en, ko}` name the district
  catalogue gives that speciality (`catalog[].sub`) and `lq` its `sub_lq`. 신안 reads Quarrying & salt (225×), 울산
  Motor vehicles, 포항 Steel & primary metals. 134 of the 161 cities have one; the key is absent on the rest. It is
  here so that a caller who only names a city's speciality need not load districts.json; `districts.py` `check`
  fails when the two files disagree.

* **`subway`**: what a panel needs to decide whether to show a subway section without fetching transit.json:
  `stations` in the city, `lines` (how many lines stop at them) and `riders` a day (boardings plus alightings, null
  when no station of the city has a figure). It is transit.json `summary.cities[id]` with `lines` counted
  (`stations`, `len(lines)`, `riders`), on the 44 cities with a station, and the key is absent on the other 117.
  `transit.py` `check` fails when the two files disagree.

**Yields.** Defined once in `pipeline/build/yields.py` and exported in nation.json `yields`:

All five are won of value added in 2023 GRDP at current prices (`unit: "krw"`), from one source (`kosis_grdp`),
counted where production happens. `YIELD_INDUSTRIES` is the one table the builders, the text and the tests read:

| key | value added by (keys of nation.json `gdp_industries`) |
|---|---|
| `gold` | total GRDP (`gdp`) |
| `food` | `agriculture` |
| `production` | `mining`, `manufacturing`, `construction`, `utilities` |
| `science` | `information`, `business`, `education` |
| `culture` | `culture_other`, `accommodation` |
| none (nation.json `yield_parts.unassigned`) | `trade`, `transportation`, `finance`, `real_estate`, `government`, `health` |

* Food, Production, Science and Culture are **parts of Gold**, not additions to it, and no industry is under two yields.
* In every area: `gold = food + production + science + culture + Σ gdp_by_industry[unassigned] + gdp_taxes`. Net taxes
  on products (순생산물세) are their own line of the accounts, under no industry. The accounts publish each line
  rounded to 백만원, so the two sides can differ by half a 백만원 per line (18 lines) per table row an area is made of;
  the largest gap in the built data is 4백만원. `pipeline check` ("yield parts") verifies it for the nation, the 17 시도
  and the 161 cities, and fails a yield that is negative, above Gold or not the sum of its industries.
* A cell a 시군구 table leaves blank (광업 in 음성군 and 증평군) is taken as `gdp_undisclosed`, what GRDP leaves after
  net taxes and the other industries, when every blank industry of the area is under the same yield. Blank industries
  under different yields would leave those yields null (none today).
* Every per-resident figure divides by `population` (December 2025 residents), two years after the GRDP year.

**Growth** (cities, states and `nation.nation`): `growth = residents(December end) / residents(December 2021) - 1`, a
fraction (-0.0221 = -2.21%), over `growth_years = [2021, end]`, where `end` equals nation.json `year`. Both counts are
행정안전부 registered residents summed over the same 시군구 units on the 2025-12-31 map; a unit that was renumbered or moved
between 시도 inside the window (강원, 전북, 군위군) is followed through the change, so every area is compared like for
like. `growth` is **null** (never a guess) when a member unit has no count in either year or when |growth| > 60% (a cap
that only a broken series reaches; new towns do grow a quarter in four years). Every city, every 시도 and the nation
have a rate today. `check` fails if a 시도 or the nation has none while `growth_years` is set, if rows disagree on
`growth_years`, or if it does not end at nation.json `year`.

## states.json

A list in the same order as world.json `states` (the 17 시도), each with the same economic fields as a city
(`population`, `employed`, `yields`, `jobs`, `farm`, `gdp`, `gdp_year`, `gdp_by_industry`, `gdp_taxes`,
`gdp_undisclosed`) plus `fips`, `abbr`, `name`, `name_en`, `growth`/`growth_years` (as above), `ranks: {yieldKey: 1..17}`
(1 = largest), and `label: {x, y, angle, size}` (null for a 시도 without hexes; none today). `label` is an optional
suggested anchor for the big 시도 name: `angle` in degrees clockwise, `size` a suggested font height in map units,
clamped to 14..110 and sized for one em per Hangul syllable. The minimum can exceed a small 시도, so the frontend should
still clamp or hide those labels. The frontend may compute its own.

`population` is the sum of the 시도's 시군구. `gdp*` is Statistics Korea's 시도 figure on the 2025-12-31 map (대구 includes
군위군, 경북 does not), and the yields are sums of its industries. `jobs` and `employed` are the 시도 row of the 2020
economic census, on the same map; `farm` is the 시도 row of the farm census.

Also, per 시도:

```jsonc
"land": {"forest": 0.312, "crop": 0.204, "pasture": 0.0, "grass": 0.12, "shrub": 0.08, "wetland": 0.06,
         "developed": 0.044},   // or null (no hexes)
"energy": null,                 // until resources.json is built; then {unit, total, by_type, sites, note} as below
"subway": {"stations": 123, "lines": 6, "riders": 1794062}   // absent on a 시도 without a station (5 of 17)
```

* **`land`**: land-cover shares as **0..1 fractions**: the mean of world.json `pct` over the 시도's cells
  (`owner == index`) that have land-cover samples (`cover > 0`). Keys are world.json `pct` keys.
* **`subway`**: as on a cities.json row: `stations`, `lines` and `riders` a day of the 시도, equal to transit.json
  `summary.states[abbr]` (`check` compares them), absent where there is no station.
* **`energy`**: `null` while the resources builder is parked. Once built: MW summed from resources.json items in the
  시도, for every resource type with unit `MW`: `{"unit": "MW", "total", "by_type": {type: MW}, "sites": {type: count},
  "note"}`. It counts only the mapped sites above each type's threshold, so it is not the 시도's total capacity; `note`
  says so for the UI.

## nation.json

```jsonc
{
  "vintage": "행정안전부 주민등록 인구통계, 2025-12", "year": 2025,     // the population the panels show
  "gdp_vintage": "KOSIS 지역소득 2023, current prices (101/DT_1C91 and 16 provincial 시군구 tables)",
  "jobs_vintage": "경제총조사 2020 (KOSIS 101/DT_2KI2010)",          // the panels' workers by industry
  "farm_vintage": "농림어업총조사 2025 (KOSIS 101/DT_1AG25204)",     // the panels' farm workers (no yield)
  "nation": { /* same economic shape as a city, plus growth and growth_years */ },
  "yields": [{"key": "food", "icon": "y-food", "emoji": "🌾", "label": "Food", "color": "#7fbf3f",
              "unit": "krw", "gdp_industries": ["agriculture"], "description": "..."}],
                                           // gdp_industries: the industries summed into the yield; [] for gold
  "yield_parts": {"note": "...",           // why the four parts do not sum to Gold, for the UI
                  "unassigned": ["trade", "transportation", "finance", "real_estate", "government", "health"]},
  "industries": {"manufacturing": "Manufacturing (C)"},         // job keys: KSIC sections A to S of the census (19)
  "gdp_industries": {"business": "Business services: ... (M, N)"},  // GRDP keys: the 16 industries of the accounts
  "rules": {"cities": "...", "position": "..."}                 // the city model and where a city stands, for the UI
}
```

`nation.nation`: `population` is the sum of the 17 시도 rows of the resident count; `gdp*` is the 전국 row of
`101/DT_1C91`; `jobs` and `employed` are the 전국 row of the economic census; `farm` is the 전국 row of the farm census. A yield's `description` is shown
verbatim in the top-bar reports and the Almanac and names its table, year and industries; every yield has
`unit: "krw"`, the only unit `pipeline check` accepts. `industries` and `gdp_industries` are different key sets: jobs
split business services into `professional` (M) and `admin` (N) and have `water_waste` (E), `arts` (R) and `other` (S);
GRDP has `business` (M, N) and `culture_other` (E, R, S). Both have `government` (O).

## lenses2.json and lenses/<id>.json

Produced by `pipeline/build/lenses.py` from the 시군구 columns of `counties.py` (one definition per measure: a lens
takes its value, unit, format, source and description from its column), from the residents and shops of each hex
(`_residents`, `_shops`) and from world.json's land-cover shares.

A lens is two things on disk. Its row in the index `lenses2.json` says everything about it but its values; its
part `lenses/<id>.json` holds the values. The page loads the index with the map and fetches a part when its lens
is first opened (`web/js/lensData.js`).

```jsonc
// lenses2.json
{
  "vintage": "행정안전부 주민등록 인구통계, 2025-12",
  "groups": [{"id": "people", "name": "People"}, {"id": "prosperity", "name": "Prosperity"}, {"id": "knowledge", "name": "Knowledge"},
             {"id": "life", "name": "Daily life"}, {"id": "housing", "name": "Housing"}, {"id": "health", "name": "Health"},
             {"id": "shops", "name": "Shops"}, {"id": "faith", "name": "Faith"}, {"id": "politics", "name": "Politics"},
             {"id": "land", "name": "Land"}],
  "cells": [1457, 1458, 1601, "..."],  // the 4,331 land cells (world.json owner >= 0), ascending
  "lenses": [{
    "id": "density", "group": "people", "name": "Population", "icon": "l-density", "emoji": "👥",
    "unit": "people / km²", "format": "int|krw|pct|float|category",   // pct values are fractions
    "scale": "log|linear", "domain": [lo, hi], "ramp": ["#..", "..."], "higher_is": "good|bad|neutral",
    "source": "mois_population", "description": "...",
    "basis": "hex|county",         // whose figure a hex shows, see below
    "coverage": {"units": 227, "of": 229},   // required when basis is "county": 시군구 with a value, out of all
    "note": "...",                 // optional: a short caveat the legend always shows
    "factor": 100,                 // a power of ten, 1 to 10000 (the part repeats it)
    "file": "lenses/density.json"  // the part, relative to data/; matches ^[a-z0-9_-]+(/[a-z0-9_-]+)*\.json$
  }]
}
// lenses/density.json
{"id": "density", "factor": 100, "values": [1203450, null, 87, "..."]}   // one whole number or null per entry of `cells`
```

* **Reading a part.** `value at cell cells[j] = values[j] === null ? null : values[j] / factor`, and every cell not
  in `cells` is null (18,709 of the 23,040 map cells are not South Korean land). `factor` is the smallest power of
  ten that makes every value of the lens whole, so nothing is rounded away (a `pct` lens with four decimals has
  10000, a count has 1). The part's `factor` wins over the index's. `lenses.load(web_dir)` is the same decode in
  Python, and everything in the pipeline that reads lenses goes through it.
* **`basis`**: `"hex"` when each hex carries a figure counted or measured on the hex itself (`density`, `elderly`,
  `extinction_risk`, the shop counts, `subway_distance`, the three land-cover lenses), `"county"` when the hex shows
  the figure of the 시군구 it holds (every other lens, `religion` included: the hex adds up 시군구 followers). A
  `"county"` lens carries `coverage`.
* **`icon`** names the lens's own drawing, `l-<lens id>`, wherever `web/js/icons.js` has one, and the nearest
  borrowed drawing otherwise (`elderly`, `extinction_risk`, `foreign`, `gdp_per_capita`, `long_commute`,
  `religious`, `religion`, `vote_margin`, `home_owners`); a test holds the data to that.
* **`unit`** of an `int` or `float` lens is printed straight after the number ("6.1 km", "12 shops"), so it is a
  unit and never an explanation; what the figure means belongs in `name`, `note` or `description`. The unit of a
  `pct` or `krw` lens names the denominator ("of residents") and is shown on a line of its own. One Korean unit is
  still a phrase, `주민 1,000명당`, because the starting-points sentence reads it before a place name.
* **What `check` holds the files to**: every part exists, carries the id of the lens that names it and one whole
  number or null per entry of `cells`; `cells` are world.json's land cells; no file sits in `lenses/` that the index
  does not name. The build removes the part of a lens that is no longer built. In `PRODUCES` the directory is
  written `lenses/`: a name ending in `/` is a directory of parts, as old as its oldest part and missing while empty.
* Sizes on 2026-11-27 with 36 lenses: the index 121 kB (27 kB with gzip -9); a part 9 to 39 kB (0.3 to 12 kB),
  667 kB for all 36 (199 kB).

| id | group | column | format | domain |
|---|---|---|---|---|
| `density` | people | the hex's own residents (`_residents`) ÷ the hex's land km² | int, log | 2nd to 98th percentile |
| `elderly` | people | residents 65+ ÷ residents, both of the hex itself; the 시군구 column `elderly` keeps the unit's value | pct | percentile; null under 100 residents |
| `extinction_risk` | people | women 20 to 39 ÷ residents 65+, both of the hex itself; column `extinction_risk` | float | fixed `[0, 1]`: 0.5, the at-risk line, is the middle of the ramp; null under 100 residents |
| `growth` | people | `growth` | pct, signed | symmetric around 0 |
| `net_migration` | people | `net_migration` (arrivals minus departures per 1,000 residents, 2025) | float, signed | symmetric around 0; the `growth` ramp (red loses, green gains); its note says registered moves, a year's flow |
| `fertility` | people | `fertility` | float | percentile |
| `foreign` | people | `foreign` | pct | percentile |
| `income` | prosperity | `income` (1인당 평균 총급여: 총급여 per employee who settled, non-taxable pay left out) | krw | percentile; the note names the figure and what it leaves out |
| `gdp_per_capita` | prosperity | `gdp_per_capita` | krw, log | percentile |
| `bachelors` | knowledge | `bachelors` | pct | percentile |
| `professionals` | knowledge | `professionals` | pct | percentile |
| `long_commute` | life | `long_commute` | pct | percentile |
| `transit` | life | `transit` | pct | percentile |
| `religious` | faith | `religious` | pct | percentile |
| `religion` | faith | followers summed over the hex | category: `buddhist`, `protestant`, `catholic` | `[0, 2]` |
| `vote_margin` | politics | `vote_margin` (Lee Jae-myung minus Kim Moon-soo) | pct, signed | symmetric around 0 |
| `turnout` | politics | `turnout` | pct | percentile |
| `forest`, `farmland`, `developed` | land | world.json `pct` | pct | percentile |
| `apartments`, `one_person`, `vacant_homes`, `old_homes`, `home_owners` | housing | the column of the same name (2025 census shares) | pct | percentile |
| `smoking`, `obesity`, `depression` | health | the column of the same name (지역사회건강조사 2025, crude rates) | pct | percentile; the note gives the 95% margin |
| `doctors_per_1000` | health | `doctors_per_1000` (의사 where they work ÷ registered residents) | float, log | percentile; `higher_is: neutral`, because hospital districts lead where patients travel in (종로구 18.2 against 2.30 nationally), and the note says so |
| `fiscal_independence` | prosperity | `fiscal_independence` (재정자립도 2026) | pct | percentile; no value on 제주's hexes (제주시 and 서귀포시 have no budget), which the note says |
| `subway_distance` | life | not a column: km from the hex centre to the nearest transit.json station (`_transit` interim) | float, log | fixed `[0.5, 50]`; near is the bright end, and beyond 50 km (39% of hexes) is the darkest colour |
| `academies`, `cafes`, `chicken`, `convenience`, `clinics` | shops | shops of that kind whose coordinates fall in the hex (`_shops` interim); the 시군구 columns of the same names hold the unit's count, `<kind>_per_1000` its rate | int, log | fixed `[1, the fullest hex]`; 0 where there is none. The page draws a zero as dimmed terrain (CIE L* about 20 to 35), so each ramp starts at L* 43 or more and rises 6 or more per stop to near white: one shop is lit, and the ramp reads by lightness alone (`lenses.count_ramp_problem`, held by `check` and a test) |

* **Residents per hex** (`pipeline/build/residents.py`, the `_residents` interim; lenses, counties and cities all
  read it). The count is 행정안전부's per 읍면동 (December 2025, 3,557 units). Each 읍면동 is cut into the pieces that
  lie in each land hex, and its residents are divided among the pieces in proportion to the WorldPop 2020 1 km
  population inside each piece (by area when the grid shows nobody in the whole 읍면동: 백령면, 대청면). People are
  whole (largest remainder inside each 읍면동), so the totals of every 읍면동, 시군구 and 시도 and of the nation equal
  the official ones exactly; `check` tests all four levels. WorldPop is a model of 2020: it supplies the shape inside
  a 읍면동 and never a count.
  * Pieces are measured on a lattice of 4 × 4 points per WorldPop pixel (about 230 m by 185 m, some 550 points per
    hex). Doubling it to 8 × 8 moves 0.68% of residents to another hex and changes the median hex by 0.88%
    (`uv run python -m pipeline.dev.residents_report --lattice`), well inside what a 1 km model grid can tell.
  * A 읍면동 with no lattice point on a land hex (10 of them, all island 면 whose islands fill under half of any
    hex: 서도, 북도, 연평, 자월, 삼산, 낙월, 욕지, 추자, 옥도, 위도) goes whole to the land hex nearest its centre, in its own 시도 where there is one; 연평면, with no
    land hex within 8 hexes, goes to the nearest hex of 옹진군.
  * `_residents`: `residents` (whole people per cell), `elders` and `young_women` (65 and over, women 20 to 39: the
    same shares of each 읍면동's count, not rounded), `dong_parts` and `county_parts` (`[[index, residents]]` per
    cell), `dongs` (`code`, `name` by index), `subdivide`, `anchored`, `by_area`, `grid_year`.
* **Three lenses use the hex's own people**: `density`, and the two ratios `elderly` and `extinction_risk`, each
  numerator and denominator summed over the hex's pieces before dividing. A small 읍면동 makes a noisy ratio, so a
  hex with fewer than 100 residents (44 land hexes) shows no value, and the legend note says so. Every other 시군구
  lens is still the mean of the 시군구 in the hex, weighted by the residents each has there (a land hex nobody lives
  in is weighted by its 7 county samples, so it is still coloured).
* **Shop lenses** (`pipeline/build/shops.py`, the `_shops` interim). Counts of business locations from the
  소상공인시장진흥공단 register of one quarter (2026-09), not a census of open shops; the legend note says so.
  `academies` is the one class 입시/교과학원 (the file joins the two words with a middle dot), `clinics` every class
  under 병원 and 의원. A shop on a hex world.json draws as water but inside a 시군구 outline is counted on the nearest
  land hex within 2 hexes (a strip of coast in a hex that is mostly sea: 131 to 2,050 per kind), as its residents
  are; the rest (2 to 106 per kind) are on no hex and `check` reports them.
  The mapped value is the count: per 1,000 residents of a hex was drawn and read as noise, so the rate is given per
  시군구 only. `_shops`: `quarter`, `kinds[key]` = `{total, hex {cell: n}, counties {geoid: n}, moved, outside,
  no_county, no_coordinates}`.
* **Signed pct lenses** (`growth`, `vote_margin`) hold fractions between -1 and 1, and their domain is `[-m, m]`
  with m the 98th percentile of the absolute values. `check` fails a pct lens with negative values whose domain does
  not reach below zero.
* **Money** lenses use `"format": "krw"` (won, not thousands).
* **Categorical lenses** (`"format": "category"`): each value is an integer index into `categories` (or null);
  `"categories": [{"id", "name", "color", "description"?}]` (≥ 2), `ramp` = the categories' colours in the same order,
  `"scale": "linear"`, `"domain": [0, n - 1]`. `religion` is the largest of the three, not a majority.
* Lens ids are a contract with the frontend (`ui/lenses.js` recents, the advisors' lens buttons, URLs).
  `lenses.py` defines `check(web_dir)`: every 시군구 lens present, required notes, symmetric domains, coverage and
  where the densest hexes are.

* Not carried over from usaciv: faith traditions, wellbeing, disasters, veterans, broadband, home value, poverty.

### hex_counties.json (lazy)

Which 시군구 a hex mixes, for the tooltip of a lens whose `basis` is `"county"`. Written by `lenses.py` from the same
weights its 시군구 lenses average by. World.json cannot hold it: residents are divided among hexes after the world
is built. It is 37 kB (12 kB with gzip -9) and only a tooltip reads it, so it is a file of its own, fetched when a
`"county"` lens is first opened.

```jsonc
{
  "share": 5,                       // percent: a 시군구 under it is left out of a hex's list
  "rule": "...",                    // text: the rule below, for the tooltip or the Almanac
  "cells": [1601, 1745, "..."],     // 1,379 of the 4,331 land cells, ascending
  "parts": [[[152, 76], [140, 24]], "..."]   // per entry of `cells`: [index into world.json counties, percent], largest first
}
```

* A hex is listed when two or more 시군구 each hold 5% or more of its weight. The weight is the registered
  residents each 시군구 has in the hex, or its share of the hex's seven sample points where nobody lives. A hex not
  listed shows one 시군구: the one in world.json `county` in nearly every case, though `county` is the 시군구 under
  the hex centre and the residents can sit elsewhere (cell 6963: centre in 평택시, 93% of residents in 오산시).
* Percents are whole and rounded, so a list adds up to between about 90 and 101; a 시군구 under 5% is in the
  lens's mean and not in the list. A lens with no value for one of the 시군구 (재정자립도 on 제주) averages the rest.
* Front end: look a cell up by binary search in `cells`. Found: "the mean of 화성시 76% and 오산시 24%". Not found:
  the hex shows one 시군구 and needs no such line. `check` holds the file to this shape.

## resources.json

Built by `pipeline/build/resources.py` from `wri_power` (WRI Global Power Plant Database, the fleet of about 2019),
`nssc_nuclear` (the regulator's reactor units, current), `kpx_capacity` (published national capacity) and `osm_power`
(Korean plant names: the nearest OpenStreetMap plant of the same fuel and a similar size; a plant without one keeps WRI's
romanised name). Power plants
only: mines, steel mills, fabs and shipyards have no key-free point data with a size and are left out (`notes`).

```jsonc
{
  "version": 1, "vintage": {"plants": "…", "nuclear": "…", "names": "…"},
  "sources": ["wri_power", "nssc_nuclear", "kpx_capacity", "osm_power"],
  "notes": "Mines, steel mills … are not shown …",
  "types": [{"id": "nuclear", "name": "Nuclear plant", "category": "energy", "emoji": "☢️", "icon": "r-nuclear",
             "color": "#e8d44d", "unit": "MW", "description": "… the rule and the floor …", "source": "nssc_nuclear"}],
  "items": [{"type": "nuclear", "name": {"en": "Hanul", "ko": "한울"}, "value": 8700,
             "detail": "8 reactors in operation (1988 to 2024), …",   // null when the source says nothing about the plant
             "plants": 1, "source_note": "…", "x": 3012.5, "y": 1790.4, "cell": 8123,
             "county": "47930", "cbsa": "47930", "state": "경북", "place": "경북 울진군"}]
}
```

* Type ids, in rank order: `nuclear`, `coal_plant`, `gas_plant`, `oil_plant`, `pumped_storage`, `hydro`, `tidal`, `wind`,
  `solar`, `biomass`, `waste` (only types with an item are listed). Every unit is MW.
* **One item per hex and type**: plants of one type in one hex are summed (`plants` = how many; `name` is `A`, `A + B`
  or `A (+n)`, largest first). A plant's `name` is a text: `en` is WRI's romanised name (KHNP's English name for a
  nuclear site), `ko` the OpenStreetMap Korean name (the regulator's for a nuclear site); a plant with no Korean
  name shows WRI's on both sides. `NO_KOREAN_NAME` in the builder lists plants whose nearest OpenStreetMap plant is
  known to be a different one (Saemangeum Ocise). A hex is shown when its total reaches the type's floor (`MIN_MW`: coal 300, gas 500,
  oil 250, hydro 100, wind 20, solar 10, biomass 100, waste 50; nuclear, pumped storage and tidal have none). The floors
  are stated in each type's `description`.
* Nuclear sites are the regulator's units grouped by site (신고리 on 고리, 신월성 on 월성, 신한울 on 한울; 새울 its own),
  `value` = MWe of the operating units, placed at the WRI row of the same plant. WRI's own nuclear rows are not used.
  Pumped storage is told from hydro by plant name (WRI files both as Hydro).
* `x`/`y` are inside `cell` (a point snapped to land is moved to the hex centre). `county` (5-digit 시군구 geoid),
  `cbsa` (cities.json id), `state` (시도 short name, states.json `abbr`) and `place` are never null.

```jsonc
"summary": {
  "note": "Totals of the mapped sites only …",
  "mapped_mw": 99263,
  "published": {"2019": 125338, "2025": 157063},          // national installed capacity, MW, year end
  "published_by_source": {"원자력": 26050, "화력": 87099, "양수": 4700, "신재생": 38747, "기타": 467}, "published_year": 2025,
  "national": {"nuclear": {"count": 4, "value": 26050, "unit": "MW"}},
  "states":   {"경북": {"nuclear": {"count": 2, "value": 12800, "unit": "MW"}}}   // only types present
}
```

`summary.national` has every type in `types`; `summary.states` has, per 시도 with an item, the types present there.
`value` is the sum of the items' `value`. states.json `energy` is computed from these items.

## counties.json

One row per 시군구 (229, world.json `counties` order), **column-oriented**, built by `pipeline/build/counties.py`:

```jsonc
{
  "vintage": "행정안전부 주민등록 인구통계, 2025-12",
  "fields": [{"key": "population", "label": "Population", "format": "int", "unit": "people", "higher_is": "neutral",
              "source": "mois_population", "description": "...",
              "coverage": {"units": 229, "of": 229}}],                // one entry per column, in column order
  "columns": ["geoid", "name", "state", "population", "land_km2", "density", "growth", "elderly", "children",
              "extinction_risk", "fertility", "foreign", "net_migration", "in_migration", "out_migration", "gdp", "gdp_per_capita", "income", "bachelors", "professionals",
              "farmers", "transit", "car", "long_commute", "religious", "buddhist", "protestant", "catholic", "religion",
              "vote_lee_jm", "vote_kim_ms", "vote_lee_js", "vote_margin", "turnout", "subway_stations", "subway_boardings",
              "academies", "academies_per_1000", "cafes", "cafes_per_1000", "chicken", "chicken_per_1000",
              "convenience", "convenience_per_1000", "clinics", "clinics_per_1000",
              "apartments", "one_person", "vacant_homes", "old_homes", "home_owners", "jeonse", "monthly_rent",
              "smoking", "obesity", "depression", "high_risk_drinking", "walking", "doctors", "doctors_per_1000",
              "fiscal_independence", "forest",
              "farmland", "developed", "cbsa", "cell"],
  "rows": [["11110", "종로구", "서울", 137048, 23.9, 5730.1, ...]]
}
```

`rows[i][j]` is column `columns[j]` of unit i; `fields[j].key == columns[j]`. `format` is a lens format plus `text`
and `km2`; `pct` values are fractions (signed for `growth` and `vote_margin`); money is `krw` in won. `null` always
means no data. Field descriptions name the table and year and are shown in the Explorer.

| column | definition | source |
|---|---|---|
| `population` | registered residents, 2025-12 | `mois_population` |
| `land_km2` | area of the 행정동 outlines on the equal-area projection | `kr_boundaries` |
| `density` | population ÷ land_km2 | |
| `growth` | residents December 2025 ÷ December 2021 − 1, today's borders | `mois_population` |
| `elderly`, `children` | share aged 65+, under 15 (five-year bands) | `mois_population` |
| `extinction_risk` | 소멸위험지수: women aged 20 to 39 ÷ residents aged 65+. Under 0.5 at risk, under 0.2 high risk | `mois_population` |
| `fertility` | total fertility rate 2025 (101/DT_1B81A17) | `kosis_births` |
| `foreign` | 외국인주민 ÷ census population, 2024 (110/TX_11025_A001_A); null for 여주시, 당진시 | `kosis_foreign` |
| `net_migration` | (arrivals − departures) ÷ registered residents × 1,000, year 2025 (101/DT_1B26003_A02). Float, signed. Registered moves (전입신고) of one year, a flow and not a stock; a small 군 swings on a few hundred registrations (신안군 +102.8) | `kosis_migration` |
| `in_migration`, `out_migration` | people who moved in from, or out to, another 시군구 in 2025 ÷ registered residents × 1,000. Moves inside the 시군구 are left out, so in − out = net | `kosis_migration` |
| `gdp`, `gdp_per_capita` | GRDP 2023; ÷ registered residents | `kosis_grdp` |
| `income` | 1인당 평균 총급여: 총급여 (과세대상근로소득) ÷ everyone who settled (the 인원 of the 급여총계 row), employees by residence, 2023 (133/DT_133001N_4215). 국세청's own average; 급여총계 ÷ 인원 would count non-taxable pay and read about 2% higher | `nts_income` |
| `bachelors` | four-year university or graduate school ÷ people 15+ (101/DT_1PC2504) | `kosis_census` |
| `professionals`, `farmers` | occupation group ÷ employed residents, 2026 H1 (101/DT_1ES3A31S) | `kosis_occupation` |
| `transit`, `car` | bus, coach, subway, rail and 복합수단; car and truck ÷ commuters (101/DT_1PA2504) | `kosis_census` |
| `long_commute` | trips of 60 minutes or more ÷ commuters | `kosis_census` |
| `religious`, `buddhist`, `protestant`, `catholic` | share of Korean nationals (101/DT_1PM2508) | `kosis_census` |
| `religion` | text: the largest of the three | `kosis_census` |
| `vote_*`, `vote_margin`, `turnout` | 21st presidential election, shares of valid votes; ballots ÷ electors | `nec_election` |
| `subway_stations` | transit.json stations whose point falls in the unit (a transfer station once); 0 where there is none | `osm_subway` |
| `subway_boardings` | boardings a day at those stations ÷ registered residents (float; above 1 in office districts); stations without a file add nothing; null when no station has a figure | `seoul_subway_card` and the other ridership sources of transit.json |
| `academies`, `cafes`, `chicken`, `convenience`, `clinics` | business locations of that kind whose coordinates fall in the unit's outline, 소상공인시장진흥공단 상가(상권)정보 2026-09 (the file's own 시군구 codes follow the 2026 map and are not used). A register, not a census of open shops | `sbiz_shops` |
| `academies_per_1000`, `cafes_per_1000`, `chicken_per_1000`, `convenience_per_1000`, `clinics_per_1000` | that count ÷ registered residents × 1,000 (float). Residents are counted where registered, so resorts, garrison towns and office districts read high | `sbiz_shops` |
| `apartments` | 아파트 ÷ 주택_계, 2025 (101/DT_1JU1501). A 주택 is one of the five kinds the census lists (단독주택, 아파트, 연립주택, 다세대주택, 비주거용 건물 내 주택), so 오피스텔 is not one; 다가구 is a kind of 단독주택 | `kosis_housing` |
| `one_person` | 1인 가구 ÷ 일반가구, 2025 (101/DT_1JC1505). The footnote leaves 집단가구 (six or more unrelated people, institutions) and 외국인가구 out of 일반가구 | `kosis_housing` |
| `vacant_homes` | 미거주 주택(빈집) (101/DT_1JU1512) ÷ 주택_계 (101/DT_1JU1501), 2025. Homes with no resident on 1 November; the footnote names new homes and homes empty for a time through a sale, a letting, a move or going unsold | `kosis_housing` |
| `old_homes` | homes in the table's band 30년 이상 (101/DT_1JU1521) ÷ 주택_계, 2025. Age, not condition | `kosis_housing` |
| `home_owners`, `jeonse`, `monthly_rent` | 자기집; 전세(월세없음); 보증금 있는 월세 + 보증금 없는 월세 + 사글세, each ÷ 일반가구, 2025, 20% sample (101/DT_1PE2502). The three do not add to 1: the rest is 무상 | `kosis_housing` |
| `smoking`, `obesity`, `depression`, `high_risk_drinking`, `walking` | crude rate (조율) of the 2025 지역사회건강조사 ÷ 100 (177/DT_H_SM, DT_H_OBE_OBE, DT_H_MENTAL_DEPRESS, DT_117075_H_DR_HIGH_WH, DT_H_EX_WALK). About 900 adults per 시군구; the description quotes the survey's definition and its standard error (95% margin about ±1.8 to ±3.7 points). A city with 일반구 is the survey's own city row | `kdca_health` |
| `doctors`, `doctors_per_1000` | 의사 working in the unit at the end of 2026-06 (354/DT_HIRA4T; no dentists or 한의사); ÷ registered residents × 1,000. Counted where they work: 종로구 18.2 | `hira_doctors` |
| `fiscal_independence` | 재정자립도 2026 ÷ 100, original budget, after the 2014 change of revenue headings (101/DT_1YL20921). Null for 제주시 and 서귀포시, which have no budget (not the province's 31.07%) | `kosis_fiscal` |
| `forest`, `farmland`, `developed` | mean of the hex shares over the unit's sample points; null when no sample hits | `modis_landcover` |
| `cbsa` | cities.json id of its city (its 특별시 or 광역시, otherwise itself) | |
| `cell` | the hex under the centre of its residents, or the nearest land hex of its 시도 | |

`_county_points` (interim): `{"counties": {geoid: {"x", "y", "km2", "name"}}}`, the centre of each unit's residents in
map units (the city banner rule) and its area. lenses.py places unsampled units by it and `check` tests it.

**Coverage.** `fields[].coverage` is `{units, of}`: how many of the 229 units have a value in the column. A lens of a
column carries the same object. `pipeline/build/county_living.py` (the housing, health, doctors and 재정자립도
columns and lenses, defined once for both files) has `check(web_dir)`: a column of its own fails under 95% coverage
unless the units without a value are exactly the ones declared absent by design (`ABSENT_BY_DESIGN`: 제주시 and
서귀포시 for `fiscal_independence`); a share must lie between 0 and 1; a lens must carry its column's coverage.

A census cell the sample withholds is restored when it is the only one missing from a row that adds up to its total
(`kosis_census.restore_withheld`); two or more stay null.

## Optional map-layer files

Every file below is **optional**: the app and `check` work without it, and each owning builder validates its own file with
a `check(web_dir)` (see Pipeline conventions). Shared rules:

* Top level always has `"version": 1`, `"vintage"` (a human string, or `{part: string}`), and `"sources": [source ids]`
  (sources.json ids, so the Almanac can cite them).
* `cell` = a world.json cell index (pointy-top odd-r, `row * cols + col`); a site's `cell` is a Korean land cell (`owner >= 0`)
  unless stated. `x`, `y` = map units (1 unit = 0.12 km). `county` = 5-digit GEOID from world.json `counties` (or null), `cbsa` = a cities.json
  `id` (or null), `state` = the short 시도 name (states.json `abbr`).
* Money is **won** (not thousands or millions); shares are 0..1 fractions;
  `null` = unknown, never `0`. A value that is a **lower bound** (suppressed parts left out) says so (`lower_bound: true`
  or a `suppressed` count).
* Rules that pick things (districts, wonders, routes) are published inside the file as text (`rule` / `rules`) so the UI
  and the Almanac can quote them.
* **Loading** (browser): `infrastructure` and `wonders` load eagerly right after the first frame (keep each
  **under ~300 kB**); `citizens`, `districts` and `transit` load on demand with `app.loadData(name)`.

### citizens.json (lazy)

Per city, the citizen mix for the City View's person icons, built by `pipeline/build/citizens.py`. A city's row adds
up its member 시군구 (a 특별시 or 광역시 is the sum of its 구 and 군). Figures are computed in the pipeline with
**largest-remainder rounding**. About 290 kB: load on demand.

```jsonc
{
  "version": 1, "vintage": {"workforce": "…", "age": "…", "census": "…"}, "year": 2025,
  "sources": ["kosis_census", "kosis_occupation", "mois_population"],
  "row_sources": {"workforce": "kosis_occupation", "age": "mois_population", "commute": "kosis_census", …},
  "figures": {"workforce": 20, "age": 10, "commute": 10},   // icons per row (education and religion have no figures)
  "rows": {"workforce": "Employed residents by occupation (…)", …},   // what each row counts, with its table
  "groups": {   // the categories of each row, in display order; each has "label", "lines" and an "icon" id
    "workforce": [{"key": "professional"}, {"key": "office"}, {"key": "service_sales"}, {"key": "farming"}, {"key": "craft"}, {"key": "labourer"}],
    "age": [{"key": "child"}, {"key": "young"}, {"key": "midlife"}, {"key": "elder"}],            // 0-14, 15-34, 35-64, 65+
    "commute": [{"key": "car"}, {"key": "transit"}, {"key": "mixed"}, {"key": "walk"}, {"key": "shuttle"}, {"key": "other"}],
    "education": [{"key": "lower"}, {"key": "high"}, {"key": "college"}, {"key": "university"}, {"key": "graduate"}],
    "religion": [{"key": "none"}, {"key": "protestant"}, {"key": "buddhist"}, {"key": "catholic"}, {"key": "other"}]
  },
  "rule": {"specialist_high": 1.5, "specialist_low": 0.67, "min_share": 0.01, "max_high": 4, "max_low": 2,
           "reliable_from": 50000, "text": "…"},
  "national": { /* a row; "specialists": [] and no "reliable" */ },
  "cities": {"11000": { /* a row */ }}   // every cities.json id; a city with no table at all → null
}
// a row:
{
  "workforce": {"total": …, "counts": {…}, "shares": {…}, "figures": {…}} | null,
  "age": {…, "figures": {…}} | null,
  "commute": {…, "figures": {…}} | null,                       // people who travel to work
  "education": {"total": …, "counts": {…}, "shares": {…}, "bachelors_plus": 0.51} | null,   // people 15+
  "religion": {"total": …, "counts": {…}, "shares": {…}, "religious": 0.37} | null,         // Korean nationals
  "specialists": [{"row": "commute", "key": "transit", "share": 0.442, "national": 0.204, "ratio": 2.17}],
  "reliable": true   // false under 50,000 employed residents
}
```

* There is no origin row: the census publishes birthplace by 시도 only. Religion takes its place.
* `counts` are whole people and add up to `total`; `shares` = count ÷ total, 3 decimals. A row is null when a member
  unit has no row in the table. When the tables withhold part of exactly one category, that category is the total
  minus the others; with two or more unknown the row is null.
* `specialists`: categories whose share is ≥ 1.5× (up to 4, strongest first) or ≤ 0.67× (up to 2) the national
  share; categories under 1% both in the city and nationally are skipped.
* `reliable` is false for a city with fewer than 50,000 employed residents: the occupation survey is published in
  rounded thousands and the census rows are a 20% sample.
* Occupation is 지역별고용조사 2026 H1; 세종 and the national row come from 경제활동인구조사 (101/DT_1DA7E34S_NEW),
  averaged over the same six months.

### districts.json (lazy)

Industry specialisation as strategy-game districts, built by `pipeline/build/districts.py` from the 2020 economic
census (`kosis_economic_census`, KOSIS 101/DT_2KI2010): workers at establishments by KSIC section, division and group,
for every 시군구 including the 구 of the metropolitan cities, public administration included. A 시 or 군 uses its own
row; a 특별시 or 광역시 uses its 시도 row. LQ = (jobs in the district's KSIC codes ÷ all jobs in the place) ÷ (the same
national ratio). About 225 kB: load on demand.

```jsonc
{
  "version": 1, "vintage": "경제총조사 2020 (KOSIS 101/DT_2KI2010)", "year": 2020,
  "sources": ["kosis_economic_census", "kosis_farm"],
  "rule": {"min_lq": 1.25, "government_lq": 2.5, "min_jobs": 500, "min_share": 0.01, "specialty_lq": 3.0,
           "specialty_jobs": 2000, "specialty_share": 0.005, "max_per_city": 5, "harbor_needs_sea": true,
           "badge_lq": 6.0, "badge_share": 0.03, "text": "…(quote this in the UI)…", "county_note": "…"},
  "catalog": [{
    "id": "campus", "name": "Campus", "icon": "d-campus", "color": "#4a7bd0",
    "ksic": ["70", "853", "582", "62", "63"],              // codes summed for the district's score
    "sub": {"70": "Research labs", "853": "Universities", …},   // the listed specialities
    "badge": {"id": "scientific", "label": "Knowledge city", "labels": {"70": "Research city", …}},
    "min_lq": 1.25, "basis": "jobs",                       // "farm" for the Granary
    "description": "…", "caveat": null
  }],
  "industries": {"261": {"title": "Semiconductors", "kr_emp": 146092}},   // section letters, division and group numbers
  "national": {"emp": 24813449, "farm": 1719559},
  "cities": {"48310": {
    "emp": 109777, "farm": 10494,
    "top": [{"ksic": "31", "emp": 30000, "lq": 56.6}],     // up to 8 by LQ, at least 500 jobs
    "districts": [{"id": "industrial_zone", "lq": 2.09, "emp": 39616, "share": 0.36,
                   "sub": "31", "sub_lq": 56.59, "sub_emp": 30000,   // strongest speciality (null if none)
                   "via": "broad",            // "broad" (the district passes) | "specialty" (only a speciality does)
                   "strength": 20660,         // jobs above the national norm, emp − emp/LQ: the ranking key
                   "suppressed": 0, "lower_bound": false}],   // suppressed = the district's codes the census withholds here
    "badge": {"id": "industrial", "label": "Shipyard city", "district": "industrial_zone", "basis": "census",
              "text": "Ships & other transport equipment: 56.6× the national share of jobs"} | null
  } | null},
  "counties": {"31170": {"emp": 60000, "districts": [["industrial_zone", 2.9, 35000]]}}  // [id, lq, emp], same rule,
}                                                               // no sea test; the list is empty when none passes
```

| id | name | KSIC codes | specialities (`sub`) | generic badge |
|---|---|---|---|---|
| campus | Campus | 70, 853, 582, 62, 63 | research, universities, software, IT services, information services | Knowledge city |
| commercial_hub | Commercial hub | K | 64 banking, 65 insurance, 66 securities | Finance city |
| industrial_zone | Industrial zone | C, B | 261, 262, 30, 31, 24, 20, 19, 21, 28, 29, 10, 13, 23, 05, 07 | Factory town |
| harbor | Harbor | 50 | shipping | Port city |
| theater_square | Theater square | 90, 59, 60 | arts, film and music, broadcasting | Arts city |
| entertainment_complex | Entertainment complex | 911, 912, 55 | amusement and casinos, sports, lodging | Resort city |
| aerodrome | Aerodrome | 51, 313 | airlines, aircraft | Air hub |
| government_plaza | Government plaza | O | | Government town |
| aqueduct | Aqueduct & dam | D | | Power town |
| granary | Granary | farm workers (`kosis_farm`) | | Farming town |

* **Rule** (also in `rule.text`): a district appears when its LQ ≥ `min_lq` and it has ≥ 500 jobs or ≥ 1% of the
  place's jobs (`via: "broad"`), or when one of its specialities has LQ ≥ 3 with ≥ 2,000 jobs or ≥ 0.5% of the jobs,
  and never under 500 (`via: "specialty"`). Ranked by `strength`; up to 5. A Harbor needs a footprint hex that is sea
  or next to sea.
* **Government plaza** needs LQ ≥ 2.5: every 군 has a county office, police and fire station, and the census does not
  tell central from local government.
* **Granary** is measured in people, not establishment jobs: farm-household members whose main work is farming,
  forestry or fishing (농림어업총조사 2025), with LQ = their share of (jobs + those people) against the same national
  share. The farm census is 2025, the jobs 2020.
* **Badge** = the strongest district's, unless a listed district has LQ ≥ 6 and ≥ 3% of the jobs (then the strongest
  such district). The label is the speciality's nickname when that speciality has LQ ≥ 3, else the district's generic
  one. A Government plaza in the national capital (cities.json `capital`) is "Capital city". No badge comes from a
  hand-made list of places. null when no district passes ("diversified").
* Shipyards are read from division 31 (ships, rolling stock, aircraft): the census withholds group 311 where one or
  two yards dominate (거제).
* A cell the census withholds is left out of a district's sum (`suppressed`, `lower_bound`); a place with no jobs row
  is null. A file may have no `counties` entry for a unit, or an empty list: the front end shows blanks, never zeros.
* Not carried over from usaciv: pay and yearly change per industry, ownership codes, the state-capital table, the
  IPEDS college rule, the Encampment district.

### infrastructure.json (eager)

Tile improvements: roads and rail rasterised onto hex links (no polylines), plus ports and airports as sites. Built by
`pipeline/build/infrastructure.py` from `osm_roads`, `osm_rail` (OpenStreetMap through Overpass), `kosis_ports`,
`kosis_airports`, `wikidata_points` and `unlocode`. About 80 kB.

```jsonc
{
  "version": 1,
  "vintage": {"roads": "OpenStreetMap, data of …", "rail": "…", "ports": "2025, twelve months …", "airports": "…"},
  "sources": ["osm_roads", "osm_rail", "kosis_ports", "kosis_airports", "wikidata_points", "unlocode"],
  "rules": {"roads": "…", "rail": "…", "ports": "…", "airports": "…"},   // selection and tier rules, quotable in the UI
  "road_classes": [{"id": "expressway", "name": "Expressway"}, {"id": "national", "name": "National highway"}],
  "rail_classes": [{"id": "high_speed", "name": "High-speed rail"}, {"id": "main", "name": "Railway"}],
  "port_tiers": [{"id": "major", "name": "Major port", "min_tons": 100000000}, {"id": "large", …, "min_tons": 10000000},
                 {"id": "port", …, "min_tons": 0}],
  "airport_tiers": [{"id": "hub", "name": "Hub airport", "min_passengers": 10000000}, {"id": "major", …, 1000000},
                    {"id": "regional", …, 0}],
  "names": ["경부고속도로", "1번 국도", "경부고속선", "…"],   // route and line names, shared by roads and rail
  "roads": [[3721, 3722, 0, 0]],   // [cell a, cell b, class index, index into names or null]; a < b, neighbours, unique pair
  "rail": [[3721, 3845, 0, 2]],    // same shape, class index into rail_classes
  "ports": [{"id": "부산", "name": "부산항", "rank": 1, "tier": 0, "tons": 467660527, "foreign": …, "coastal": …,
             "imports": …, "exports": …, "year": 2025, "located_by": "wikidata|unlocode", "ref": "Q… | KRPUS",
             "x": …, "y": …, "cell": 9123, "county": "26170", "cbsa": "26000", "state": "부산", "place": "부산 동구"}],
  "airports": [{"id": "ICN", "name": "인천국제공항", "short": "인천", "rank": 1, "tier": 0, "passengers": 74070000,
                "cargo_tons": 4032061, "flights": 426000, "year": 2025, "ref": "Q20932", "x": …, "y": …, "cell": …,
                "county": …, "cbsa": …, "state": "인천", "place": "인천 중구"}],
  "unplaced": {"ports": [{"name": "하동항", "tons": 7201522, "rank": 19}], "airports": []}
}
```

* **Links** join **neighbouring** cells. Neither end is foreign land (`owner == -2`); a link may cross water (bridges,
  tunnels). Ways of one route are chained end to end, walked west to east, sampled every 0.5 km (a sixth of a hex
  radius, as in usaciv), gaps are filled by a hex line walk, and a cell the line only clips at a corner is dropped.
  Triangles and diamonds left by twin carriageways are pruned to one line. A pair appears once per network with its
  best class: an expressway link is never also a national highway link, so an ordinary railway shows gaps where a
  high-speed line shares its hexes.
* **Road classes**: 0 = `highway=motorway`, 1 = `highway=trunk`. Names: the way's name for expressways (경부고속도로),
  `N번 국도` for a trunk road whose number is a 일반국도 number, the road name for motor-vehicle-only roads and for
  other numbers (올림픽대로), `N번 지방도` for an unnamed three-digit route. A link takes the name most of its samples carry.
  **Rail classes**: 0 = lines named 고속선 and `highspeed=yes` link lines (연결선); 1 = every other `usage=main` track.
* **Ports**: the trade ports of KOSIS 146/DT_MLTM_1310, twelve months added, revenue tons; sorted by `tons`, `rank`
  counts unplaced ports too. `imports`/`exports` are the inbound/outbound rows less coastal cargo and add up to
  `foreign`. **Airports**: KOSIS 381/DT_920005_B001, twelve months added; sorted by `passengers`. `tier` indexes
  `port_tiers` / `airport_tiers`.
* Both tables carry names only. A port takes the Wikidata port of the same Korean name when that point falls in a
  land hex, else the UN/LOCODE port location of the same romanised name (`located_by`); an airport takes the Wikidata
  airport named `<name>국제공항` or `<name>공항` (`id` = its IATA code). Names without a coordinate are in `unplaced`.
* A site's `cell` is the Korean land cell at its point, else the nearest within 10 km (two hexes); `x`/`y` stay the
  true position. `county` is the 시군구 whose 행정동 holds the point (the hex's own 시군구 for a point on water); `cbsa`,
  `state` and `place` follow from it and are never null.

### wonders.json (eager)

Built by `pipeline/build/wonders.py` from `knps_visitors`, `academyinfo` and `wikidata_points`. About 25 kB, 44 wonders.
Three families, each picked by a rule published in `rules`; nothing is hand-picked (`notes` says why there is no
landmark family).

```jsonc
{
  "version": 1,
  "vintage": {"parks": "2025 (KOSIS 355/TX_35501_A042)", "universities": "대학알리미 2026 공시 …", "points": "Wikidata …"},
  "sources": ["knps_visitors", "academyinfo", "wikidata_points"],
  "rules": [{"id": "national_park", "kind": "natural", "year": 2025, "name": "National parks", "text": "The 12 national parks …"},
            {"id": "world_heritage", "kind": "landmark", "name": "World Heritage sites", "text": "Every UNESCO World Heritage site …"},
            {"id": "university", "kind": "university", "year": 2026, "name": "Universities", "text": "The 15 universities …"}],
            // `name` is the family's name for headings; `kind` stays a code the front end labels itself
  "notes": "No landmark family: …",
  "national": {"park_visits": 43310477, "park_visits_year": 2025, "world_heritage_sites": 17, "campus_universities": 195},
  "wonders": [{"id": "park-Q707067", "name": "북한산국립공원", "short": "북한산", "name_en": "Bukhansan National Park",
               "kind": "natural|landmark|university",   // equals its rule's kind
               "rule": "national_park", "rank": 1,       // rank within its rule
               "metrics": {…}, "ref": "Q707067",          // the Wikidata item that placed it
               "x": …, "y": …, "cell": …, "cells": null,
               "county": "41280", "cbsa": "41280", "state": "경기", "place": "경기 고양시", "curated": false}],
  "unplaced": {"national_park": [{"name": "오동도", "visits": 1218973}], "world_heritage": [], "university": []},
  "capped": {"university": ["연세대학교", "…"]}   // larger than the last one kept, skipped by the per-city cap
}
```

* `metrics` by rule. Parks: `{visits, year, coastal}` (`coastal` for 해상, 해안 and 반도 parks). World Heritage:
  `{whs_id, korean_name}` (`korean_name` false when Wikidata has no Korean label and `name` is English). Universities:
  `{students, year, school_kind}` (enrolled students at the main campus).
* **Parks**: the 12 most-visited among those with a Wikidata point (`<name>국립공원` or `<name>`; 팔공산 is named by
  item id in `wikidata_points`). **World Heritage**: one wonder per World Heritage number (`whs-<number>`), the item
  whose P757 is the bare number, at that item's own coordinate; components (`1498-001`) are not drawn. `rank` is the
  order of the numbers. **Universities**: 대학교, 산업대학 and 교육대학 main campuses by students, 15 kept, at most 2 per
  city (cities.json city of the campus point), joined to Wikidata by name (also without a leading 국립).
* `cells` is always null (no park boundaries are fetched). `curated` is always false. `county`, `cbsa`, `state` and
  `place` are never null. Wonders are in rule order: national_park, world_heritage, university.

### transit.json (lazy)

Subways, light rail and commuter rail: 37 lines in six systems as **paths over the hexes** (not hex links), 946
stations as points, and how many people ride. Built by `pipeline/build/transit.py`; the line table is
`pipeline/build/transit_lines.py`. About 360 kB, over the eager budget, so it loads on demand
(`app.loadData("transit")`) the first time the subway layer is switched on. Stations are 80% of the file.

Sources: `osm_subway` (route relations: track and stops), `osm_rail` (which track the railway layer draws),
`kric_stations` (the official station list), `seoul_subway_card`, `korail_metro`, `metro_operators` (station ridership),
`kosis_rail_lines` (passengers per line and year, official length), `wikidata_subway` (opening year).

```jsonc
{
  "version": 1,
  "vintage": {"lines": {en, ko}, "stations": {en, ko}, "station_list": {en, ko}, "yearly": {en, ko}},
  "sources": ["osm_subway", "osm_rail", "kric_stations", "seoul_subway_card", "korail_metro", "metro_operators",
              "kosis_rail_lines", "wikidata_subway"],
  "rules": {"lines": {en, ko}, "shared_track": …, "stations": …, "inferred": …, "ridership": …, "period": …, "yearly": …,
            "opened": …},
  "notes": [{en, ko}],                 // the known gaps, quotable in a panel
  "geometry": {"tolerance_m": 30, "coordinate_step_m": 12, "corridor_m": 60, "merge_m": 550},
  "kinds": [{"id": "subway", "name": {en, ko}}, {"id": "light_rail", …}, {"id": "monorail", …}, {"id": "train", …}],
  "periods": [{"from": "2025-01-01", "to": "2025-12-31", "days": 365, "label": {en, ko}}],
  "years": [2016, 2017, …, 2025],      // the years of every line's `yearly`
  "systems": [{
    "id": "capital", "name": "수도권", "name_en": "Capital region",
    "lines": [0, 1, …, 22],            // indices into lines
    "stations": 610,                   // stations with at least one line of the system
    "counted": 553,                    // of those, how many have a figure on a line of the system
    "riders": 14226722,                // boardings + alightings a day on the system's lines
    "period": 0,                       // index into periods: the system's period
    "periods": [0, 3],                 // every period its count rows use, the system's own first
    "km": 1294.0, "shared_km": 790.1,  // length drawn; the part of it on main-line track
    "official_km": 371.4,              // KOSIS route length, summed over the lines that have one (null if none)
    "km_of_lines_with_official": 359.6, // length drawn of those same lines: the fair comparison
    "ridership": [[0, 0, 531], [6, 0, 15], [5, 3, 11]]   // the files behind the system's figures, see "Ridership"
  }],
  "lines": [{
    "id": "capital-1", "system": 0, "name": "1호선", "name_en": "Line 1",
    "full": "수도권 전철 1호선",        // the OpenStreetMap name
    "color": "#004a85",                // always #rrggbb
    "kind": "subway",                  // a kinds id: subway | light_rail | monorail | train (commuter rail)
    "operator": "한국철도공사, 서울교통공사",
    "opened": 1974,                    // year, or null
    "km": 209.8, "shared_km": 194.8,
    "official_km": null,               // only where the KOSIS rows cover the whole line
    "stations": 102,
    "counted": true,                   // false: no ridership file covers this line's stations
    "riders": 2289754,                 // boardings + alightings a day booked to this line; null when not counted
    "top": [189, 221, 214, 201, 239],  // station indices, busiest first by this line's own count (up to 5)
    "order": [[402, 371, 372, "…"], [417, 422, "…"]],   // station indices along the line, one list per run; see below
    "yearly": [511220000, …, 461091000],   // boardings per year, one per `years`; null = not open; [] = no KOSIS row
    "yearly_rows": ["서울교통공사 1", "한국철도공사 경부선", "…"],   // the KOSIS rows added up
    "paths": [{"shared": 1, "pts": [2139.4, 1408.8, 2140.4, 1400.6, …]}]
  }],
  "stations": [{
    "id": "i1104-0426",                // stable across rebuilds, see "Station ids"; the array position is not
    "name": "서울역", "name_en": "Seoul Station",
    "x": 2139.7, "y": 1402.3, "cell": 5377, "county": "11140", "cbsa": "11000", "state": "서울", "place": "서울 중구",
    "lines": [0, 3, 9, 14, 16],        // indices into lines, ascending
    "on": 111317, "off": 110499,       // boardings and alightings a day; null when no line here has a figure
    "riders": 221816,                  // on + off, or null
    "by_line": [[0, 82338, 71421, 0, 0]],  // [line index, on, off, period index, ridership index]; [] when there is no figure
    "uncounted": [16]                  // lines stopping here that no file covers: their riders are not in `riders`
  }],
  "rail_links_covered": [[3507, 3651]],   // infrastructure.json rail links [a, b], a < b, that carry only subway track
  "missing_stations": [],                 // official-list stations with no point on the map: [{"line", "name"}]
  "summary": {
    "cities": {"26000": {"stations": 123, "counted": 116, "lines": [25, …], "riders": 1794062, "top": [25, 30, 19, 67, 22],
                         "ridership": [[1, 0, 103], [7, 0, 17]]}},   // as on a system: the files behind this place's figures
    "states": {"부산": {…}}             // same shape, keyed by the short 시도 name
  },
  "ridership": [{"source": "seoul", "cite": "seoul_subway_card", "name": {en, ko}, "rows": 623, "matched": 623, "riders_matched": 1.0,
                 "unmatched": [{"line": "…", "station": "…", "riders": 1234}]}]
}
```

**Coordinates.** `x`, `y` and every `pts` value are map units, the space of world.json rivers and of the hex grid
(1 unit = 0.12 km, y down). `pts` is a flat `[x0, y0, x1, y1, …]` polyline, like `rivers[].pts`.

**Drawing a line.** Stroke every path of `lines[k].paths` in `lines[k].color`. Paths of one line are separate
polylines: branches, and pieces that meet end to end within about 0.1 km where the drawing changes from one
direction's track to the other's, so use round caps and do not join paths. Draw all lines first, then stations on top.
Vertices were dropped where they lie within 30 m of the simplified line (one pixel when a hex is about 170 px
wide), and coordinates are rounded to 0.1 unit (12 m). Geometry holds 2,957 points in all.

* A line is one line per system: `1호선` exists once in `capital`, and 부산, 대구, 인천, 광주 and 대전 each have their own
  (`name` says "부산 1호선"). Lines per system: capital 23, incheon 2, busan 6, daegu 4, gwangju 1, daejeon 1.
* 인천 1호선 and 2호선 are their own system (their operator, their KOSIS rows and their ridership file are 인천's), yet
  their stations merge with capital stations where they meet: 부평 has `lines` from both systems. A station has no
  system of its own.
* Where several lines share one track (수인분당선 on the 4호선 track between 한대앞 and 오이도), each line has its own
  path there and the strokes coincide: the later one hides the earlier unless the front end offsets them.
* One track per corridor is kept (tracks within about 60 m are one corridor), so a line is one stroke, not two.
* A terminal platform that OpenStreetMap tags as a siding is not part of the path: 20 line-stations sit more than
  250 m from their line's path, the furthest 0.8 km (GTX-A 동탄, 1호선 광명). Draw the station at its own `x`, `y`.
* Every line has a colour: the relation's `colour` tag (36 lines), or the CSS name it gives, turned into hex
  (인천공항 자기부상철도 is `yellow`, so `#ffff00`). A line with no usable colour stops the build.

**Shared track: how the subway and railway layers coexist.** Commuter lines run on main-line track that
infrastructure.json already draws as Railway or High-speed rail links (908 of the 1,752 km of paths).

* `paths[].shared` is 1 where the path is such track (the way is in the `osm_rail` cache), 0 on a metro's own track.
  It lets the front end style those stretches (a thinner stroke, a casing) if it wants; drawing them like any other
  path is correct.
* `rail_links_covered` lists the infrastructure.json `rail` links, as `[a, b]` with `a < b` exactly as `rail` rows
  start, on which **every** main-line track belongs to a subway line and to no long-distance train route. **While the
  subway layer is on, the railway layer skips those links** (108 of them); with the layer off it draws them as today.
  A link that long-distance trains also use (경부선 beside 1호선, 경의선 to 행신, 중앙선, 경춘선 with ITX) is not
  listed and stays: there the grey hex link and the coloured path are different trains on one corridor.
* The railway layer snaps to hex centres and the subway layer follows the real track, so a kept railway link can sit up
  to a hex radius away from the coloured line it accompanies. That is two drawings of one corridor, not an error.

**The order of stations along a line** (`lines[].order`). A list of runs, longest first; a run is a list of
station indices in the order trains call. Every station of the line is in at least one run. The order is the stop
order of the line's OpenStreetMap route relations, not a projection onto the drawn path:

* A relation's stops, in the order it lists them, are one calling pattern. A pattern that is another one reversed,
  or that calls at a subset of another's stations (the other direction, an express, a short working), is left out.
* Two patterns that are one route become one run: they share a station, agree on the order of what they share,
  and only one of them has stations before the first shared station and after the last. So a stop one direction's
  relation misses is filled in from the other (경강선 성남), and a shuttle beyond a terminal continues the run
  (경의중앙선 문산 to 도라산). Between two shared stations both may have stations of their own when a path through
  all of them is at most 1.25 times the longer stretch (서해선 around 대곡).
* What is left is one run per route. A **forked line** has runs that share their trunk: 5호선 is 방화 to 하남검단산 and
  방화 to 마천, the same up to 강동; 1호선 is four runs (인천 to 연천, 신창 to 광운대, 서동탄 to 의정부, 광명 to 영등포);
  경의중앙선 is 지평 to 도라산 and 서울역 to 문산; 경춘선 starts at 청량리 and at 광운대. A **loop** is one run that ends
  on the station it starts from: 2호선 is 시청, 을지로입구, … , 충정로, 시청, with the 성수 to 신설동 and 신도림 to 까치산
  branches as two more runs; 6호선's run passes 응암 twice. GTX-A is two runs that share nothing: the line is open
  in two parts.
* **Direction.** The first run goes the way its station numbers rise in the official list (`kric_stations` `code`,
  by the numbering most of its stations carry; a loop by the numbers after its first station). A later run goes
  the way that keeps the stations it shares with an earlier run in the same order, or by its own numbers when it
  shares fewer than two.
* Three repairs, each printed by the build: a stop a relation lists far from where it lies (more than 2 km and
  three times the way) is moved between its neighbours (대경선 북삼, listed last); a pattern of two stations is not a
  run beside longer ones; and a station no run calls at is put into the run where it lengthens the way least
  (경의중앙선 지평, 공항철도 디지털미디어시티, 우이신설선 보문, 동해선 부산원동).
* To list a line, print run 0 whole and, for each later run, the stations it does not share with the runs before
  it, with the shared station where it leaves them.

**Station ids** (`stations[].id`). A station's place in `stations` changes whenever a rebuild adds or merges one, so
anything kept outside one build (a shared link, a bookmark) names a station by `id`. The id is derived from the
station's own facts (`transit.station_ids`):

1. The official list's line number and station number, `<노선번호>-<역번호>` in lower case (`i41ws-1981` is 서해선
   원종, `s3001-111` 대전 시청): the smallest such pair among the `kric_stations` rows of the station's name within
   0.5 km. A row belongs to the nearest station of its name only. 939 of 946 stations.
2. A station the list does not have: `<system id>-<the Korean name romanised>` (`capital-kintekseu`,
   `capital-unjeongjungang`, `capital-dongtan`), the system of its first line. 7 stations.
3. Two stations left with one id each take their 시군구 code as a suffix (`-41190`), and two in one 시군구 are then
   numbered from the south (`-1`, `-2`). None today.

Same-named stations in different cities differ by rule 1 or 2 (시청: `i4101-0132` in 서울, `s2601-0122` in 부산,
`s3001-111` in 대전). The two 원종 the map used to show on 서해선 were one station (see "Stations") and are one id. An
id always holds a hyphen and matches `^[a-z0-9]+(-[a-z0-9]+)+$`, so it never reads as the index form `s247`. It
changes only when the official list gives the station a row with a smaller line number than it had (a new line
through a transfer station), or renumbers it. `check` fails a missing or repeated id.

Front end: write `card=station.<id>` and listing row ids from `id`, and resolve an address by `id` first; keep
reading the index form (`station.s247`) as a fallback for links already shared, which point at whatever station
now sits at that position.

**Stations.** One per physical station. Where OpenStreetMap maps one stop position per direction and the two lie
more than 0.4 km apart, they read as two stations; when the official list names the station once on that line
and both lie within 0.5 km of its row, they are one (서해선 원종, 412 m: `merge_listed_once`). The official list has
no rows for GTX-A, so a stop its relations leave out cannot be filled from the list; but a station the list marks
as a transfer station (환승역) where the map has one line, and every list row is for that line, gains the unlisted
line whose track passes within 0.5 km (성남 on 경강선 gains GTX-A, 334 m: `complete_transfers`). The build prints both. `name_en` is the English name of the official station list where a row of
that name lies within 0.5 km (939 stations: `Seoul Station`, `Hongik Univ.`, `Express Bus Terminal`; the most
common of several rows, a first letter the list writes small is capitalised), else the OpenStreetMap `name:en`
(6), else the Korean name romanised with each word capitalised (1). `lines` says which lines stop there. Dots can be sized by `riders`
(range 9 to 221,816; the square root keeps areas honest). A station with `riders: null` has no figure: draw it,
smaller and without a number, never as zero. `uncounted` non-empty with `riders` set means the figure leaves out
those lines (강남: 2호선 counted, 신분당선 not).

**Ridership.** `on`, `off`: boardings and alightings a day at the gates, the total over the period divided by its
days. Transfers inside the gates are not counted. `by_line` splits the figure by line, each row with its `period`
and, last, the index of the `ridership` entry it was read from, so a tooltip can name that one file
(`ridership[k].name`) and its period (`periods[p].label`). `ridership[k].cite` is that file's id in sources.json
(`seoul_subway_card`, `korail_metro`, or `metro_operators` for the six operators' files). `systems[].ridership` and
each `summary` row's `ridership` say which files a system's or a place's figures come from, as
`[[ridership index, period index, stations]]`, the file with the most stations first: a 대구 panel cites
`[[2, 1, 91], [7, 1, 8]]`, the 대구교통공사 file and the Korail workbook over 2026-01-01 to 2026-10-31, and not the
Seoul card files. `check` holds each system's list to the rows of its stations;
ridership files name lines by track (경부선, 경원선), and koreaciv books a row to the first service of that track that
stops at the station, so the split at shared gates is the operator's bookkeeping.

| system | period | from |
|---|---|---|
| capital | calendar 2025 | Seoul card files (12 months), 용인경전철 file; the eleven 7호선 stations run by 인천교통공사 use the 인천 period |
| incheon | 2025-07-01 to 2026-06-30 | 인천교통공사 file: its latest twelve whole months |
| busan | calendar 2025 | 부산교통공사 file; 동해선 from Korail's 2025 workbook |
| daegu | 2026-01-01 to 2026-10-31 | 대구교통공사 file; 대경선 from Korail's 2026 workbook, the same months |
| gwangju | 2026-01-01 to 2026-10-31 | 광주교통공사 file |
| daejeon | 2026-01-01 to 2026-09-30 | 대전교통공사 file |

**Gaps** (also in `notes`): no station figures for 신분당선, 김포골드라인, 의정부경전철, GTX-A, 부산김해경전철, 인천공항
자기부상철도 (`counted: false`), nor for the 구리 and 남양주 stations of 8호선 and 진접선 on 4호선. 75 of 946 stations
have `riders: null`. Their lines, except the maglev, still have `yearly`. `opened` is null for 9호선, 경춘선, GTX-A,
신림선, 김포골드라인 and 대경선: the Wikidata item their OpenStreetMap relations link to states no opening date, or they
link to none. OpenStreetMap's own `start_date` is not a substitute: on the six lines that carry both, it is the date
of an extension (1호선 1982, 2019 and 2023 against 1974), so those six stay null and a note in `notes` names them.

**Yearly.** `yearly` is boardings (not boardings plus alightings) from KOSIS 한국철도통계. Korail books by track, so
1호선 includes the 용산 to 회기 stations that 경의중앙선 serves, and 4호선 the 안산선 stations 수인분당선 shares.

**Panels.** `summary.cities[cbsa]` and `summary.states[abbr]` exist only for places with a station: stations, how many
have a figure, the lines, riders a day (stations of different systems use different periods), and the five busiest
stations as indices. `systems[]` and `lines[]` carry the same for a system or a line.

**`_transit`** (interim): `{"hex_station_km": [km or null per cell], "counties": {geoid: {"stations", "counted",
"on"}}, "cities": {city id: {"stations", "lines", "riders"}}, "states": {abbr: the same}}`, which lenses.py turns into
the `subway_distance` lens, counties.py into `subway_stations` and `subway_boardings`, and cities.py and states.py
into the `subway` key of their rows.

### flows.json (about 115 kB: fits the eager budget)

Where people moved in one year, between the 161 cities of cities.json, for arcs on the map and a "where people came
from, where they went" block in a city panel, plus net migration per year since 2012 for a later year slider. Built by
`pipeline/build/flows.py` from `kosis_migration` (KOSIS 101/DT_1B26003_A02, 국내인구이동통계) and `mois_population`
(the residents behind the rate).

What the numbers are: **registered moves (전입신고) during one calendar year**. A flow, not a count of who lives where.
A person who moves twice is counted twice; a move without a registration, or to or from another country, is not
counted. `year` is the latest full year (2025). The table also has months of 2026, which are not used.

Every move falls in exactly one of three places, and the file keeps them apart:

1. inside one 시군구, or between two 시군구 of one city (서울 강남구 to 송파구): the city's `within`. Never an arc.
2. between two cities that are a pair in `flows` (at least `min_movers` one way).
3. between two cities below that threshold: only in the cities' totals, and in their `to` and `from` lists when the
   other city is one of the five largest partners.

```jsonc
{
  "version": 1,
  "vintage": {"flows": {en, ko}, "series": {en, ko}, "population": {en, ko}},
  "sources": ["kosis_migration", "mois_population"],
  "year": 2025,                        // the year of flows, cities, states and totals
  "min_movers": 1000,                  // a pair is in `flows` when this many people moved in one direction
  "home_rank": 40,                     // draw rank <= home_rank at the whole-country view
  "rules": {"flows": {en, ko}, "partners": …, "city": …, "series": …, "caveat": …, "derived": …},
  "totals": {                          // people, year 2025
    "movers": 6117784,                 // the published national total; = within_city + between_cities
    "within_unit": 2095832,            // moved inside one 시군구
    "within_city": 3133533,            // moved inside one city (includes within_unit)
    "between_cities": 2984251,         // = sum of every city's arrivals = sum of every city's departures
    "within_state": 3931871,           // moved inside one 시도 (includes within_city)
    "between_states": 2185913
  },
  "conservation": {                    // the kept matrix against the totals the table publishes; all zero but the first two
    "published": 6117784, "matrix": 6117784, "difference": 0, "unplaced": 0,
    "units_arrivals_off": 0, "units_departures_off": 0, "state_cells_off": 0
  },
  "flows": [{                          // 278 pairs, largest first
    "rank": 1,                         // 1 = the largest; ordered by `count`
    "from": "11000", "to": "28000",    // cities.json ids; more people went from -> to than back
    "count": 46570,                    // people who moved from -> to
    "back": 34098,                     // people who moved to -> from (count >= back)
    "net": 12472,                      // count - back, never negative: what `to` gained from `from`
    "total": 80668,                    // count + back
    "same_state": false                // both cities in one 시도
  }],
  "cities": {                          // all 161, keyed by cities.json id
    "11000": {
      "arrivals": 438327,              // people who moved in from another city
      "departures": 465096,            // people who moved out to another city
      "net": -26769,                   // arrivals - departures
      "net_rate": -2.88,               // net per 1,000 registered residents (2025-12); computed by koreaciv
      "within": 806601,                // people who moved inside the city
      "to":   [["28000", 46570, 34098], …],   // up to 5: [city id, people who left for it, people who came back from it]
      "from": [["28000", 34098, 46570], …]    // up to 5: [city id, people who arrived from it, people who went to it]
    }
  },
  "states": {
    "order": ["11", "26", …, "52"],    // 17 시도 codes (states.json `fips`)
    "matrix": [[806601, …], …]         // matrix[i][j] = people who moved from order[i] to order[j]; diagonal = inside the 시도
  },
  "series": {                          // net migration (arrivals - departures), people per year
    "years": [2012, …, 2025],          // consecutive; the last is `year`
    "movers": [7506691, …, 6117784],   // national total of movers per year
    "cities": {"11000": [-103647, …, -26769]},     // one figure per year, all 161 cities
    "counties": {"11110": [-3397, …, -816]}        // one figure per year, all 229 world.json counties
  }
}
```

**Drawing the arcs** (the front end owns the geometry; the file gives no path):

* One curve per `flows` record between the banner points of its two cities (cities.json `x`, `y`, or `cell`). Bend it
  so that the two directions of nearby pairs do not overlap. Width by `count` (the square root reads well: counts
  span 1,000 to 46,570).
* The record points the way more people went, so an arrowhead or a colour gradient from `from` to `to` shows who
  gains. `net` close to zero (서울 to 용인: 20,083 out, 19,320 back) is an exchange, not a drain: fade the direction
  cue when `net / count` is small.
* Whole country: `rank <= home_rank` (40 pairs, 31% of all moves between cities). They are the 서울 star to its ring,
  the four long arcs into 서울 from 부산, 대구, 대전 and 광주, and a few local pairs (수원 to 화성, 고양 to 파주, 부산 with
  양산 and 김해, 경산 with 대구, 천안 to 아산).
* Zoomed in: every record with both ends in view. All 278 hold 61% of the moves between cities and touch 101 cities.
  The many long arcs into 서울 cross everything when only one end is in view, so prefer both ends in view, or
  `same_state`, for the local picture.
* A selected city: its `to` and `from` lists are enough to draw up to ten arcs for a city no `flows` record touches
  (60 small cities). The second and third numbers of a row are the two directions, so net with that partner is their
  difference.
* 서울, 부산 and the other 광역시 are one city each, so their arcs add up all their 구. The flows between two 구 of one
  of them are deliberately not arcs.

**City panel.** "Moved in" `arrivals`, "moved out" `departures`, net and `net_rate`, "moved within the city" `within`,
then the two lists: where leavers went and where arrivals came from, each row with the count the other way. Always
show `rules.caveat` near these numbers, and `rules.derived` in the source note: the city figures are koreaciv's sums
of the cited table, not the agency's.

**Series.** `series.cities[id][k]` and `series.counties[geoid][k]` are net migration in `series.years[k]`, in people,
on the 2025-12-31 map: a unit that was renamed, merged or moved since 2012 (인천 남구 to 미추홀구, 여주군 to 여주시, 청원군
into 청주시, 군위군 from 경북 to 대구) is counted in the unit it became. Moves inside a unit and between units of one
city cancel out of a net figure, so a city's series is the sum of its 시군구. Every year sums to zero over the
country at both levels. A year slider can colour hexes or banners from it without a rebuild. It holds counts, not
rates: a rate for a past year needs that year's residents, and `mois_population` carries December counts from 2020
only (cities.json `pop_series`), so rates before 2020 are not offered.

**Crosswalk** (229 of 229 units matched by code). The table's member ids are the 행정안전부 5-digit codes this map uses,
and a 시 with 일반구 is one member (41110 수원시), so nothing is joined by name. The table lists 286 시군구 members: 229
units; 26 codes of earlier maps, which appear in the 2025 matrix with no mover (four of them carried movers earlier
in the series and are counted in their successor); and 31 members of the 2026-07 map (27 of 전남광주통합특별시, four new
인천 구), which have no 2025 row. A 전남광주 member maps back to its 광주 or 전남 unit by name; a 2026 인천 구 has no unit
on this map and would be reported in `conservation.unplaced`, never dropped silently.

`flows.py` defines `check(web_dir)`: the conservation block is all zero; no record is a flow from a city to itself;
no pair appears twice; rank, order, `net`, `total`, threshold and `same_state` hold; each city's `net` is arrivals
minus departures and the nets sum to zero; partner rows agree with `flows`; the 시도 matrix adds up to `movers`;
every year of the series sums to zero and a city's series is the sum of its 시군구; counties.json `net_migration`
equals the series' last year over the unit's residents.

## sources.json

A list of `{id, title, publisher, homepage, license, description, used_for, vintage, files: [{file, url, retrieved, sha256, bytes}]}`.
`title`, `license`, `description`, each `used_for` entry and `vintage` are texts; `publisher` is neutral (the agency's
own name, with its English name in brackets where it has one). `license` records what the publisher's page states:
KOSIS tables carry the KOSIS terms of use (통계정보 이용지침), not a KOGL type.
`files` lists only files the latest `process()` used (`_files`), or every manifest entry if the source didn't say. A file
saved by `download_prefix()` has a `partial` note in the manifest, and its `sha256`/`bytes` describe the saved part.

The whole catalogue is 131 kB (32 kB with gzip -9), and only the Almanac's sources page reads `homepage`, `license`,
`description`, `used_for` and `files`. It is the detail file: fetch it when that page opens.

### sources_index.json (first screen)

`[{id, title, publisher, vintage}]`: the same rows in the same order as sources.json, cut down to what a legend's
source line, a panel's source note and the advisors' source titles read. 21 kB (5 kB with gzip -9). Written by
`catalog.py` with the catalogue; `check` fails when a row differs from the catalogue's.

Front end, one step: load `sources_index.json` where the start files load `sources.json` today (every reader of
`app.data.sources` on the first screen uses only `id`, `title`, `publisher` and `vintage`), and have the Almanac's
sources page call `app.loadData("sources")` for the catalogue. sources.json keeps its name and form, so nothing
breaks before the switch.

## Browser module boundaries (web/js)

* `world.js`: `prepareWorld(world, cities, extras) → w` with `w.grid`, `w.raw`, `w.stateColor[]`, `w.cityByCell: Map<cell, city>`;
  `applyLens(w, lens, band = null)` sets `w.colors`/`w.rgb`; exports `WATER = -1`, `FOREIGN = -2`.
* `camera.js`: `Camera` with `fit()`, `toScreen()`, `toWorld()`, `zoomAt()`, `panBy()`, `centerOn()`, `flyTo(x, y, scale, ms)`,
  `step(dt) → bool stillMoving`, `view()`.
* `render/*`: map drawing and banners. `main.js` owns input, state and wiring. `ui/*` owns DOM panels.
* The `state` object (owned by `main.js`, read by `render/*`): `cities`, `lens` (a lens of lenses2.json or null = terrain),
  `band` (`[t0, t1]` in normalised lens units 0..1, or null: cells outside are dimmed, see `applyLens`), `hoverCell`,
  `selectedCity` (a city object or null), `selectedState` (a state index, abbr, fips or `{index|abbr|fips}`, or null;
  resolved with `world.js` `stateIndex(w, ref)`), `showResources`.
* `render/snapshot.js`: `renderToCanvas(target, cam, w, state, nation, opts) → {cam, hits}` draws a full frame off-screen
  (share images, OG cards) without touching the on-screen cache. `target` is a canvas, OffscreenCanvas or 2D context;
  `opts`: `banners = true`, `overlay = true`, `dpr = 1`, `fit = "contain"|"cover"|"same"`, or an explicit `scale`, `x`, `y`.

## Browser extension API (window.__app; main.js "extension API", app/api.js)

Extensions live in `web/js/ext/<name>/index.js` and export `install(app)`; `ext/index.js` loads `cityView`, `advisors` and
`layers` (roads, rail, ports, airports and wonders), and `layers` installs `transit` (the subway layer) and `flows`
(the migration arcs). The API:

**Data.**
* `app.data.<name>`: the core files (`world`, `cities`, `states`, `nation`, `lenses`, `resources`, `sources`) are loaded
  before anything runs. Optional files: `undefined` until loaded, `null` when missing (404) or invalid.
  `app.data.lenses` is the lens catalogue's `{vintage, groups, lenses}`: every lens is there from the start, its
  `values` only once it is ready (below).
* `app.loadData(name) → Promise<data | null>`: loads `data/<name>.json` once (cached promise; later calls return the same
  promise) and sets `app.data[name]`. Emits `"data"` `{name, data}` when it arrives. `infrastructure` and `wonders`
  are requested automatically right after the first frame; `citizens`, `districts` (and `counties`) only when
  something calls `loadData`. `app.loadCounties()` = `app.loadData("counties")`.

**Lens values** (`web/js/lensData.js`; `app.lensById` is the catalogue's `Map<id, lens>`). A lens is *ready* when
`lens.values` holds one value per map cell; until then it has its metadata only.
* `app.lenses.ready(lens) → bool`; `app.lenses.ensure(lens) → Promise<lens>` fetches the lens's part once (callers
  share the request; a failed fetch rejects and the next call tries again). `app.setLens` does this itself; call
  `ensure` before reading `lens.values` anywhere else.
* `app.lenses.search(query) → [lens]`, best first: by Korean name, English name, group name or 초성 (`ㅎㅇ` finds 학원).
* `app.lenses.stats(lens) → {n, nulls, none, beyond, basis} | null` for a ready lens, counted once: land cells with a
  value, without one, at zero on a log scale, above the top of the domain, and `basis` (`"hex"` or `"county"`: the
  file's `basis`, inferred from repeated values only for a file without it).
* **The three file forms the catalogue accepts** (`createLensCatalogue().adopt(raw)`): the **index** the pipeline writes
  (`{cells, lenses: [{…, factor, file}]}`, values in `data/<file>`); the **compact** form (`{cells, lenses: [{…,
  factor, values}]}`, whole numbers for the listed cells, in one file); and the **full** form (`{lenses: [{…,
  values}]}` without `cells`, one value per map cell). `file` must match `^[a-z0-9_-]+(/[a-z0-9_-]+)*\.json$`; a lens
  with neither values nor a usable `file` rejects on `ensure`. A lens made in the browser (the advisors') is born
  ready. `lens.icons` is `["l-<id>", the file's icon]`, tried in order.

**Static map layers** (art that belongs in the cached map, drawn once per cache render):

```js
const off = app.registerStaticLayer({
  id: "roads",                 // unique; registering the same id again replaces the layer
  z: 55,                       // where it draws among the built-in steps (app.layerZ / render/map.js Z)
  draw(ctx, vp, w, o) {},      // required. ctx starts in world km (saved/restored around the call)
  visible() { return on; },    // optional; false = not drawn, not hit-tested (part of the cache key)
  sig() { return "v1"; },      // optional; any string that changes when the art must re-render (cache key)
  minRpx: 6, maxRpx: Infinity, // optional zoom range in hex radius css px (drawn when minRpx <= Rpx < maxRpx)
  hit(xKm, yKm, Rpx) { return item | null; },   // optional hover / click test, pointer in world km
  tooltip(item) { return "<b>html</b>" | {text: "plain"} | null; },  // optional; a string is HTML: escape data yourself
  click(item, ev) { return true; },             // optional; true consumes the click (see below)
  warm(ctx, vp, w, o) {},      // optional; paint sprites for vp's zoom in idle time (stamps may land anywhere)
  snapshot: true,              // default true: drawn into share images too
});
off();   // or app.unregisterStaticLayer("roads" | layer)
```

* `o` = `{Rpx, s, dpr, lod, lens, selectedCity, showResources, snapshot, moving, app, cells, range: {r0, r1, c0, c1},
  world(), screen(), toScreen(x, y) → [css px]}`. `cells` are the visible cell indices; `o.screen()` switches ctx to
  screen css px of the cache canvas (use `o.toScreen`), `o.world()` back. Use sprites (`render/art/sprites.js`
  getSprite/drawSprite) for anything richer than a few paths. `o.moving` is true for a render made while a zoom or
  a flight is in motion: a layer may leave out its fine detail (a glow, small labels), because a settled render
  follows.
* Built-in z steps: `WATER 10`, `LAND 20` (land tiles), `GRID 30`, `GLYPHS 40` (terrain), `RIVERS_BORDERS 50`, `CITIES 60`
  (city tiles), `FOG 70` (edge mist), `RESOURCES 80` (screen-space icons), `LABELS 90` (state names). A layer with z
  between two steps draws after the lower one; equal to a step = right after it. Suggested slots: 45 terrain
  improvements, **55 roads and rail**, 58 protected land hatching, **65 sites** (ports, airports, wonders, plaques).
* The cache key includes every layer's id, `visible()` and `sig()`, so toggling or restyling re-renders the cache and
  nothing else does. Errors in `draw`/`hit`/`sig`/... are logged once per layer and the layer is skipped.
* **Performance**: nothing may animate continuously (an idle map draws no frames); keep each layer under ~3 ms per cache
  render at typical zooms (time it with `drawStatic(..., {layers: app.staticLayers(), timings: T})`: it reports
  `layer:<id>`); precompute geometry once (not per draw); cull to `vp`.
* `app.staticLayers()` lists the registered layers; `app.hitLayer(mx, my)` (screen css px) → `{layer: id, item} | null`.

**Hover and click.** The hover tooltip asks the layers (highest z first, only those drawn at the current zoom) after the
city banners: the first non-null `hit()` wins and its `tooltip(item)` is shown (the cell tooltip otherwise). The
`"hover"` event payload is `{cell, city, resource, x, y, layer, item}` (`layer` = id or null). A click builds
`ev = {cell, city, resource, state, x, y, pointerType, layer, item}`; outside a mode the layer's `click(item, ev)` goes
first (true consumes it), then the `"mapclick"` handlers, then the default (select city/state). While a mode is active
(City View, advisors) the `"mapclick"` handlers go first and the layer's `click` only after them.

**Map toggles.** `app.ui.addMapToggle({id, label, icon, get() → bool, set(on), title?, default?}) → remove()`: a switch
in the "Map" menu next to the Resources toggle in the lens dock (one button + a small menu, so it fits phones). `set` is
yours (flip the state your layer's `visible()` reads); main redraws. The hash key `layers` lists the switches that are on
(`#layers=roads,rail,hubs`, `layers=none`) and is written only while some switch differs from its default; switches
added after load are set from it, and ids whose extension has not loaded yet stay in the URL. `app.ui.mapToggles()` →
`[{id, label, on}]`. `app.ui.setMapToggle(id, on) → bool` switches one from code exactly as the menu would (redraw,
hash), e.g. an advisor's "show roads and rail" button; false if no toggle has that id (yet).

The switches of the two data layers have the ids **`subway`** (`ext/transit`, transit.json) and **`migration`**
(`ext/flows`, flows.json). Both are off by default, appear only when their file exists (`app.hasData`), and load
the file the first time they are switched on.

**Place sections** (`web/js/app/placeSections.js`). An extension adds a section to the panel of a city or a 시도:

```js
registerPlaceSection({
  key: "subway", order: 10,          // unique key (registering it again replaces the section); lower order first
  title: () => "Subway", icon: "l-subway_distance",
  city(city) { return html; },       // or a Promise; "" when there is nothing to say: the section is left out
  state(info) { return html; },      // info = {index, abbr, fips, name}
});
```

`sectionsFor("city" | "state", place) → Promise<[{key, title, icon, html}]>` gives the sections that have something
for a place, in order; the quick panel appends them before its footer and the City View's Moves tab shows the same
ones. The sections today: `subway` (order 10) and `migration` (order 20). A provider that throws is logged and
skipped.

**Listings** (`web/js/app/listings.js`, `ui/listing.js`; `app.listing = {open(address), openBadge(cityId), close(),
address, isOpen}`). A listing is the page a category label or a rank figure opens, and its address is the hash key
`list=`. `<origin>` is optional everywhere: the place the listing was opened from, marked in its rows.

| address | lists | reads |
|---|---|---|
| `badge.<district>.<sub or ->.<origin>` | the cities with the same city-type badge | districts.json |
| `district.<district>.<origin>` | the cities that have this district | districts.json |
| `specialty.<ksic>.<origin>` | the cities with a district whose named industry is this one | districts.json |
| `rank.city.<key>.<origin>`, `rank.state.<key>.<origin>` | every city, or every 시도, in rank order on `key` (`population`, `gdp`, `gdp_per_capita`, `growth` or a yield key) | cities.json, states.json |
| `line.<line id>` | the stations of one line, following `lines[].order` (run 0, then each branch from where it leaves) | transit.json |
| `stations.<origin>` | every station with a figure, busiest first; `<origin>` is a city id or `s<station index>` | transit.json |
| `system.<system id>` | the lines of one system with their passengers in the latest year | transit.json |
| `moves.to.<city id>`, `moves.from.<city id>` | where the people who left a city went; where its arrivals came from | flows.json |
| `migration.rate.<origin>`, `migration.net.<origin>` | every city by net migration per 1,000 residents, or in people | flows.json |
| `flows.count`, `flows.net` | the pairs of cities in flows.json, by people moved or by the difference | flows.json |

* Any element with `data-list="<address>"` opens that listing when clicked.
* A listing object is `{spec, kind, label, text, vintage, measure, format, rows, origin}` and may carry `layer` (a map
  toggle id the listing switches on: `subway`, `migration`), `focus`, `select`, `bounds` and `zoom` for the layer
  that draws its members. A row is `{place, id, name, name_en, sub, value, …}` with `place` one of `"city"`,
  `"state"` (a click selects the place and flies there), `"station"` (`index`, `x`, `y`, `cell`) or `"pair"` (`from`,
  `to`, `cells`); a row with `list` opens another listing instead.
* **Events.** `"listing"` fires with the listing object when one opens or changes, and with `null` when it closes: a
  layer uses it to outline or focus what is listed. `"listrow"` fires with `{listing, row}` when a `station` or
  `pair` row is clicked, after the camera has been sent there: such a row has no panel, so the layer that draws the
  thing shows it (the subway layer opens the station's card, the migration layer the arc's).

**The map card** (`web/js/ui/mapCard.js`; `mapCard(app)` creates it on first use as `app.mapCard`). What a click or a
tap on something a layer draws opens: one card per app, a bottom sheet on phones.
* `app.mapCard.show(html, {at: {x, y} | null, label, closed(), address})`, `hide()`, `isOpen`, `address`.
* A card with an `address` is written to the hash key `card=` in the listings' form (`card=station.s247`,
  `card=line.capital-2`, `card=flow.11000-28000`), so a link opens it again and Back closes it.
  `app.mapCard.resolve(kind, open(rest))` registers how to open one kind of address; an address whose kind has no
  resolver yet waits for it.
* A card opened under a listing closes when another listing takes over; a button with `data-list` inside it closes it.

**Search** (`web/js/app/search.js`, `searchText.js`). The box looks through cities, 시도, the 구 and 군 of the
metropolitan cities (world.json `counties`) and the 35 일반구 of world.json `general_gu` (`code`, `name`, `name_en`,
`geoid` and `cbsa` of its 시, `cell`), which have no row in `counties`. An index over `general_gu` holds, per entry,
the name, the name with its city in front (`경기도 성남시 분당구`), `name_en` and the 초성 of both names; a pick opens
the panel of the 시 (`cbsa`) and frames the one hex `cell` names.

**URL.** Core keys: `lens`, `city` (a cities.json id), `state`, `at`, plus extension keys (`advisor`, `layers`, `list`,
`card`, ...).
* `#state=` accepts a 시도 code (`11`), a short name (`서울`) or a full name (`서울특별시`); a link keeps the form it
  was opened with.
* `at=x,y,z`: `x`, `y` = the map-km point at the centre of the screen (rounded), and `z` = **log2(camera scale ÷
  home-fit scale)**, the zoom relative to the "whole country fits" view: `0` = home framing, `1` = twice as close,
  negative = zoomed out past it. It is relative so a link frames the same area on any screen size; it is *not* the
  absolute scale (css px per km) that `app.flyTo(x, y, scale)` and `camera.scale` use. Convert with
  `scale = fitScale × 2^z`. `at` is written only once the user (or an extension) has moved the camera.
* When the hash is written: during a fly-to the link names the **destination** right away (within one 350 ms debounce
  of the flight starting); after a pan or wheel zoom it catches up 350 ms after the camera settles; `app.setMode`
  writes it on the next task. Lens, selection and mode changes push a history entry (Back undoes them); camera moves
  replace the current one. `app.hash.flush()` writes immediately (Share calls it before copying).

**Optional state and debug handles** (not data contracts; don't rely on them from other extensions without asking):
* `state.cityBadges`: an optional `Map<city id, {label, color: "#rrggbb"}>` that `render/banners.js` reads to draw a
  city-type tab on banners that show their yield row. Filled by `ext/cityView` from districts.json; absent = no tabs.
* `app.cityView.model`: read-only getter on the City View's current model (debugging).
* `app.mapArt = {model, on, layers}`: added by `ext/layers` for debugging. `model` holds `ports`, `airports`,
  `wonders`, each item `{data (the json row), cell, x, y}`. The layers' hit items have the shape
  `{kind: "port"|"airport"|"wonder", data}`; the advisors rely on that shape for map-to-dashboard links, so keep it.

**Who reads which fields.** The advisors read every counties.json column after `cell`, districts.json `cities` and
`counties`, and citizens.json `cities`; the City View reads citizens.json, districts.json and infrastructure.json `cbsa`. Update `web/js/ext/advisors` and `web/js/ext/cityView`
when renaming a field in those files.

**Lenses.** Legend ticks print numbers only (plus short units: %, km, 곳, /km²); a `unit` longer than four characters
is printed once under the ticks instead. `lens.note` is shown in the legend, with a line saying whose figure a hex
shows (`basis`); `format: "category"` lenses get a swatch legend (see lenses2.json).
