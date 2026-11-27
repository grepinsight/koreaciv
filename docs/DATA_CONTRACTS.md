# Data contracts (v2)

The pipeline (Python) and the browser (web/js) agree on these files in `web/data/`. Change a contract here first, then on
both sides. All coordinates are **map units**: Albers equal-area centred on Korea, magnified so that one unit is 0.12 km
and a hex radius is 25 units (3 km), origin top-left, y **down** (see `pipeline/core/geo.py`: `km()` and `units()` convert).
Per-cell arrays have length `grid.cols * grid.rows`, with index `row * cols + col` (pointy-top, odd-r layout, see
`pipeline/core/hexgrid.py` ⇄ `web/js/hex.js`). `null` always means "no data". Never write `0` as a stand-in for "unknown".

**Port status.** This is a fork of usaciv. Ported to Korean data so far: `world.json`, `cities.json`, `states.json`,
`nation.json`, `sources.json` and the `_world` interim. Every other file below (from `lenses.json` on) still describes
the US original; its builder is parked (`PARKED` in `pipeline/build/__init__.py` and `pipeline/sources/__init__.py`) and
`pipeline check` skips it.

**Names kept from usaciv.** `states` are the 17 시도 and `counties` the 229 시군구 units (a 시 with 일반구, such as 수원시,
is one unit). `fips` holds the 2-digit 행정안전부 시도 code, `geoid` the 5-digit 행정안전부 시군구 code (for a merged 시, its
시-level code, e.g. `41110`), `abbr` the short 시도 name (`서울`, `경기`). `cbsa`, where a file uses it, holds a city id
(see cities.json). Money is in won; a yield in won has `unit: "krw"`.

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
* **Parked modules.** A module named in `PARKED` (in `pipeline/sources/__init__.py` or `pipeline/build/__init__.py`) is
  not imported, run or checked. Take a name off the list when its module is ported.
* The **`_world` interim** (made by `world`) holds: `grid`, `projection` (`MapProjection` kwargs: `min_x`, `max_y` in
  Albers km, `margin` in map units, `scale` in map units per km), `owner`, `county`, `county_samples` (7 county indices per
  South Korean cell, `[]` for other cells; sample 0 = centre; -1 = the point is outside every 행정동), `states` (fips list,
  same order as world.json states), `counties` (geoid list), `water`, `cover`, `pct` (same as world.json). Builders that
  need to know whether a cell is land must use `owner[cell] >= 0`.
* The **`kr_boundaries` interim** is the admin table: `states` (`fips`, `abbr`, `name`), `counties` (`geoid`, `name`,
  `state_fips`, `kostat` = the 5-digit Statistics Korea code census and GRDP tables use, `sgg` = member 행안부 시군구 codes
  each with its own `kostat` (more than one only for a 시 with 일반구), `dongs` = member 10-digit 행정동 codes) and `dongs`
  (`code`, `kostat` 8-digit, `name`, `county` geoid, `rings` in lon/lat). 시군구 and 시도 outlines are **not** dissolved:
  there are no `rings` on states or counties. To find the unit at a point use `core.admin.AdminIndex(bounds, proj)`
  (`county_at(x, y)`, `state_at(x, y)`, `county_state[county]`).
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
    2025 on today's codes) and `dongs[10-digit 행정동 code]` = residents (an 읍면 출장소 counts in its 읍면).
  * `kosis_grdp`: `year` (2023), `industries` (key → label, 16), `counties[geoid]`, `states[fips]`, `provinces[fips]`
    (each province's own 시도 row) and `nation`, each `{total, taxes, by_industry}` in won; `from_sido` (units that took
    their 시도 figure: 세종), `moved` (units counted under another 시도 than in the 2023 accounts: 군위군), `tables`.
    `states` are on the 2025-12-31 map: a moved unit is taken out of its old 시도 and added to the new one.
  * `kosis_jobs`: `year` (2024), `sections` (key → label, 18 KSIC sections), `counties[geoid]` for the 153 시 and 군 of
    the nine 도 and `states[fips]` for all 17, each `{total, by_section}`. **No entry for the 76 구 and 군 inside the
    metropolitan cities.** Public administration (section O) is outside the survey.
  * `kosis_farm`: `year` (2025), `counties[geoid]`, `states[fips]`, `nation`, each
    `{members_15_plus, farming, forestry, fishing}` (farm-household members aged 15+ by main field of work).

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
  "states":   [{"fips": "11", "abbr": "서울", "name": "서울특별시"}],                 // 17, sorted by fips
  "counties": [{"geoid": "11110", "name": "종로구", "state_fips": "11"}],             // 229, sorted by geoid
  "rivers":   [{"name": "낙동강", "rank": 2, "pts": [x0, y0, x1, y1, ...]}]          // clipped to the map
}
```

Sizes on the 2025-12-31 map: 144 x 160 = 23,040 hexes; 4,258 South Korean land hexes, 2,751 foreign, 16,031 water.

**States and counties.** Names repeat across 시도 (`중구` exists six times), so a county is identified by `geoid`, and
`state_fips` says which 시도 it is in. Nine 구 are smaller than a hex and are the `county` of no cell (`pipeline check`
lists them); their data needs the 7-point `county_samples` in `_world`, or an anchor at their own centre. One of them,
부산 중구 (`26110`), is hit by no sample point at all.

**Water.** South Korea's land is the union of its 행정동 outlines; foreign land is Natural Earth 1:10m. A South Korean hex
where at least half of the land-cover points are open water is water: a lake (3) when no sea hex is beside it (영암호,
아산호), otherwise sea. Islands under about half a hex (12 km²) have no land hex. **Named islands** are the exception:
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
populations, GRDP and farm workers add up to the national figures (`pipeline check` verifies it).

```jsonc
{
  "id": "11000",                  // 시도 code + "000", or the unit's geoid ("41110" 수원시)
  "name": "서울",                 // without the suffix (서울, 수원, 평창). NOT unique: two 고성, two 광주
  "full": "서울특별시",           // "경기도 수원시", "강원특별자치도 고성군": tells same-named cities apart
  "states": ["서울"],             // the 시도 abbr, always one
  "metro": true,                  // true for a 시 or a metropolitan city, false for a 군
  "capital": true,                // 서울 only
  "x": 2158.0, "y": 1408.2,       // where the city stands (map units), see below
  "cell": 5522,                   // land cell (owner >= 0), unique per city; banners anchor here
  "population": 9299548,          // registered residents, sum of the member 시군구 (mois_population)
  "employed": 4766023,            // workers at establishments here (kosis_jobs total), not employed residents
  "yields": {"food": 18753, "production": 545175, "gold": 5.53e14, "science": 1040294, "culture": 62628},  // any may be null
  "jobs": {"agriculture": 362, "manufacturing": 199805, "...": 0},   // by KSIC section (nation.json industries)
  "farm": {"farming": 18662, "forestry": 80, "fishing": 11},        // farm-household members by main work
  "gdp": 5.53e14, "gdp_year": 2023,                       // GRDP in won, current prices
  "gdp_by_industry": {"manufacturing": 2.0e13, "...": null},  // by nation.json gdp_industries (16); null = the
                                                               // provincial table leaves that cell blank
  "gdp_taxes": 4.1e13,              // net taxes on products: gdp = taxes + the industries
  "gdp_undisclosed": null,          // gdp - taxes - the industries with a figure, when some are null; else null
  "growth": -0.0221, "growth_years": [2021, 2025],        // population change, see below
  "counties": ["11110", "11140", "..."],                  // member 시군구 geoids, sorted
  "footprint": [5090, 5091, 5233, "..."],                 // land cells of the city, sorted (see below)
  "pop_series": {"2020": 9668465, "...": 9299548},        // registered residents each December
  "ranks": {"population": 1, "gdp": 1, "gdp_per_capita": 30, "growth": 64,
            "food": 18, "production": 1, "gold": 1, "science": 1, "culture": 1},     // 1 = top; null if value null
  "peers": ["26000", "28000", "..."]                      // ids of the 5 cities closest in population
}
```

* **Where the numbers come from.** `population`, `gdp*` and `farm` are sums over the member 시군구; a member without a
  figure makes the sum null, never smaller. `jobs` and `employed` come from the one table row that describes the city
  whole: the 시군 table for a 시 or 군, the 시도 row for a metropolitan city (its 구 are not published key-free, so they
  cannot be summed). 세종's GRDP is its 시도 figure. 군위군 is a member of 대구, although the 2023 accounts list it
  under 경북.
* **`x`, `y`, `cell`** (nation.json `rules.position` carries this text for the UI): the city stands at the geometric
  median of its 행정동, each at the centre of its outline and weighted by registered residents (the point with the
  smallest total distance to everyone in the city). The banner `cell` is the hex under that point; when that hex is sea
  or belongs to another city, the city's own hex nearest to it (own = in the `footprint` and with a member as its
  world.json `county`); when a bigger city already holds it, the nearest free hex of the city.
* **`footprint`**: a land cell (`owner >= 0`) belongs to a city when at least 4 of its 7 county samples
  (`_world.county_samples`) fall in the member 시군구. The city's own `cell` is always included, so `footprint` is never
  empty. The nine 구 that are the `county` of no hex still count through the samples. A named island's hex (독도) has
  one sample of seven, so it is in no footprint.
* **`pop_series`**: `{year (string): residents}` for each December of the series (2020 … 2025), summed over the member
  units on today's codes. A year is `null` when any member has no count for it.
* **`ranks`**: rank among all cities, 1 = highest, for `population`, `gdp`, `gdp_per_capita` (`gdp / population`),
  `growth` (1 = fastest growing) and each yield key. `null` where the value is null; non-null ranks are a permutation of
  1..N, ties broken by population.
* **`peers`**: the 5 other cities whose population is closest to this one's, by ratio (|log(p / q)|), nearest first.

**Yields.** Defined once in `pipeline/build/yields.py` and exported in nation.json `yields`:

| key | measure | source |
|---|---|---|
| `food` | farm-household members aged 15+ whose main work is farming, forestry or fishing, where they live | `kosis_farm` |
| `production` | workers at establishments in KSIC sections C, F, B | `kosis_jobs` |
| `gold` | GRDP in won (`unit: "krw"`), where the work is done | `kosis_grdp` |
| `science` | workers at establishments in sections M, J | `kosis_jobs` |
| `culture` | workers at establishments in section R | `kosis_jobs` |

The establishment survey counts workers where the establishment is and leaves out public administration and family
farms, which is why Food uses the farm census. Food is therefore not a subset of `employed`: a yield definition's `per`
says what a share of it is taken of (`"population"` for food and gold, `"employed"` for the others).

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
`gdp_undisclosed`) plus `fips`, `abbr`, `name`, `growth`/`growth_years` (as above), `ranks: {yieldKey: 1..17}`
(1 = largest), and `label: {x, y, angle, size}` (null for a 시도 without hexes; none today). `label` is an optional
suggested anchor for the big 시도 name: `angle` in degrees clockwise, `size` a suggested font height in map units,
clamped to 14..110 and sized for one em per Hangul syllable. The minimum can exceed a small 시도, so the frontend should
still clamp or hide those labels. The frontend may compute its own.

`population` is the sum of the 시도's 시군구. `gdp*` is Statistics Korea's 시도 figure on the 2025-12-31 map (대구 includes
군위군, 경북 does not). `jobs` and `farm` are the 시도 rows of their tables.

Also, per 시도:

```jsonc
"land": {"forest": 0.312, "crop": 0.204, "pasture": 0.0, "grass": 0.12, "shrub": 0.08, "wetland": 0.06,
         "developed": 0.044},   // or null (no hexes)
"energy": null                  // until resources.json is built; then {unit, total, by_type, sites, note} as below
```

* **`land`**: land-cover shares as **0..1 fractions**: the mean of world.json `pct` over the 시도's cells
  (`owner == index`) that have land-cover samples (`cover > 0`). Keys are world.json `pct` keys.
* **`energy`**: `null` while the resources builder is parked. Once built: MW summed from resources.json items in the
  시도, for every resource type with unit `MW`: `{"unit": "MW", "total", "by_type": {type: MW}, "sites": {type: count},
  "note"}`. It counts only the mapped sites above each type's threshold, so it is not the 시도's total capacity; `note`
  says so for the UI.

## nation.json

```jsonc
{
  "vintage": "행정안전부 주민등록 인구통계, 2025-12", "year": 2025,     // the population the panels show
  "gdp_vintage": "KOSIS 지역소득 2023, current prices (101/DT_1C91 and 16 provincial 시군구 tables)",
  "jobs_vintage": "사업체노동실태현황 2024 (KOSIS 118/DT_118N_SAUPM78, 118/DT_118N_SAUPM75)",
  "farm_vintage": "농림어업총조사 2025 (KOSIS 101/DT_1AG25204)",
  "nation": { /* same economic shape as a city, plus growth and growth_years */ },
  "yields": [{"key": "food", "icon": "y-food", "emoji": "🌾", "label": "Food", "color": "#7fbf3f",
              "unit": "workers|krw", "industries": ["..."], "gdp_industries": ["..."],
              "per": "population|employed", "description": "..."}],
  "industries": {"manufacturing": "Manufacturing (C)"},         // job keys: the 18 KSIC sections of kosis_jobs
  "gdp_industries": {"business": "Business services: ... (M, N)"},  // GRDP keys: the 16 industries of the accounts
  "rules": {"cities": "...", "position": "..."}                 // the city model and where a city stands, for the UI
}
```

`nation.nation`: `population` is the sum of the 17 시도 rows of the resident count; `gdp*` is the 전국 row of
`101/DT_1C91`; `jobs` and `employed` are the sums of the 17 시도; `farm` is the 전국 row of the farm census. A yield's
`description` is shown verbatim in the top-bar reports and the Almanac and names its table and year. `industries` and
`gdp_industries` are different key sets: jobs split business services into `professional` (M) and `admin` (N) and have
`water_waste` (E); GRDP has `business` (M, N), `government` (O) and `culture_other` (E, R, S).

## lenses.json

Produced by `pipeline/build/lenses.py` from the 시군구 columns of `counties.py` (one definition per measure: a lens
takes its value, unit, format, source and description from its column) and from world.json's land-cover shares.

```jsonc
{
  "vintage": "행정안전부 주민등록 인구통계, 2025-12",
  "groups": [{"id": "people", "name": "People"}, {"id": "prosperity", "name": "Prosperity"}, {"id": "knowledge", "name": "Knowledge"},
             {"id": "life", "name": "Daily life"}, {"id": "faith", "name": "Faith"}, {"id": "politics", "name": "Politics"},
             {"id": "land", "name": "Land"}],
  "lenses": [{
    "id": "density", "group": "people", "name": "Population", "icon": "l-people", "emoji": "👥",
    "unit": "people / km²", "format": "int|krw|pct|float|category",   // pct values are fractions
    "scale": "log|linear", "domain": [lo, hi], "ramp": ["#..", "..."], "higher_is": "good|bad|neutral",
    "source": "mois_population", "description": "...",
    "values": [number|null],       // per cell; null outside South Korea
    "note": "..."                  // optional: a short caveat the legend always shows
  }]
}
```

| id | group | column | format | domain |
|---|---|---|---|---|
| `density` | people | residents ÷ the hex's land km² | int, log | 2nd to 98th percentile |
| `elderly` | people | `elderly` | pct | percentile |
| `extinction_risk` | people | `extinction_risk` (women 20 to 39 ÷ residents 65+) | float | fixed `[0, 1]`: 0.5, the at-risk line, is the middle of the ramp |
| `growth` | people | `growth` | pct, signed | symmetric around 0 |
| `fertility` | people | `fertility` | float | percentile |
| `foreign` | people | `foreign` | pct | percentile |
| `income` | prosperity | `income` (wage income per employee) | krw | percentile |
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

* **Spreading.** A 시군구's residents are spread over the hexes in proportion to its sample points in each (world.py
  takes 7 per hex), so everyone is counted once. A 구 no sample hits (부산 중구) goes whole to the hex under the centre
  of its residents (`_county_points` interim, written by counties.py), or to the nearest land hex of its 시도. Every
  lens but density is the mean of the 시군구 in the hex weighted by those residents.
* **Signed pct lenses** (`growth`, `vote_margin`) hold fractions between -1 and 1, and their domain is `[-m, m]`
  with m the 98th percentile of the absolute values. `check` fails a pct lens with negative values whose domain does
  not reach below zero.
* **Money** lenses use `"format": "krw"` (won, not thousands).
* **Categorical lenses** (`"format": "category"`): each value is an integer index into `categories` (or null);
  `"categories": [{"id", "name", "color", "description"?}]` (≥ 2), `ramp` = the categories' colours in the same order,
  `"scale": "linear"`, `"domain": [0, n - 1]`. `religion` is the largest of the three, not a majority.
* Lens ids are a contract with the frontend (`ui/lenses.js` recents, the advisors' lens buttons, URLs).
  `lenses.py` defines `check(web_dir)`: every 시군구 lens present, required notes, symmetric domains, coverage.
* Not carried over from usaciv: faith traditions, wellbeing, disasters, veterans, broadband, home value, poverty.

## resources.json

Built by `pipeline/build/resources.py` from `wri_power` (WRI Global Power Plant Database, the fleet of about 2019),
`nssc_nuclear` (the regulator's reactor units, current) and `kpx_capacity` (published national capacity). Power plants
only: mines, steel mills, fabs and shipyards have no key-free point data with a size and are left out (`notes`).

```jsonc
{
  "version": 1, "vintage": {"plants": "…", "nuclear": "…"}, "sources": ["wri_power", "nssc_nuclear", "kpx_capacity"],
  "notes": "Mines, steel mills … are not shown …",
  "types": [{"id": "nuclear", "name": "Nuclear plant", "category": "energy", "emoji": "☢️", "icon": "r-nuclear",
             "color": "#e8d44d", "unit": "MW", "description": "… the rule and the floor …", "source": "nssc_nuclear"}],
  "items": [{"type": "nuclear", "name": "한울", "value": 8700, "detail": "8 reactors in operation (1988 to 2024), …",
             "plants": 1, "source_note": "…", "x": 3012.5, "y": 1790.4, "cell": 8123,
             "county": "47930", "cbsa": "47930", "state": "경북", "place": "경북 울진군"}]
}
```

* Type ids, in rank order: `nuclear`, `coal_plant`, `gas_plant`, `oil_plant`, `pumped_storage`, `hydro`, `tidal`, `wind`,
  `solar`, `biomass`, `waste` (only types with an item are listed). Every unit is MW.
* **One item per hex and type**: plants of one type in one hex are summed (`plants` = how many; `name` is `A`, `A + B`
  or `A (+n)`, largest first). A hex is shown when its total reaches the type's floor (`MIN_MW`: coal 300, gas 500,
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
              "source": "mois_population", "description": "..."}],    // one entry per column, in column order
  "columns": ["geoid", "name", "state", "population", "land_km2", "density", "growth", "elderly", "children",
              "extinction_risk", "fertility", "foreign", "gdp", "gdp_per_capita", "income", "bachelors", "professionals",
              "farmers", "transit", "car", "long_commute", "religious", "buddhist", "protestant", "catholic", "religion",
              "vote_lee_jm", "vote_kim_ms", "vote_lee_js", "vote_margin", "turnout", "forest", "farmland", "developed",
              "cbsa", "cell"],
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
| `gdp`, `gdp_per_capita` | GRDP 2023; ÷ registered residents | `kosis_grdp` |
| `income` | 급여총계 ÷ 인원, employees by residence, 2023 (133/DT_133001N_4215) | `nts_income` |
| `bachelors` | four-year university or graduate school ÷ people 15+ (101/DT_1PC2504) | `kosis_census` |
| `professionals`, `farmers` | occupation group ÷ employed residents, 2026 H1 (101/DT_1ES3A31S) | `kosis_occupation` |
| `transit`, `car` | bus, coach, subway, rail and 복합수단; car and truck ÷ commuters (101/DT_1PA2504) | `kosis_census` |
| `long_commute` | trips of 60 minutes or more ÷ commuters | `kosis_census` |
| `religious`, `buddhist`, `protestant`, `catholic` | share of Korean nationals (101/DT_1PM2508) | `kosis_census` |
| `religion` | text: the largest of the three | `kosis_census` |
| `vote_*`, `vote_margin`, `turnout` | 21st presidential election, shares of valid votes; ballots ÷ electors | `nec_election` |
| `forest`, `farmland`, `developed` | mean of the hex shares over the unit's sample points; null when no sample hits | `modis_landcover` |
| `cbsa` | cities.json id of its city (its 특별시 or 광역시, otherwise itself) | |
| `cell` | the hex under the centre of its residents, or the nearest land hex of its 시도 | |

`_county_points` (interim): `{"counties": {geoid: {"x", "y", "km2", "name"}}}`, the centre of each unit's residents in
map units (the city banner rule) and its area. lenses.py places unsampled units by it and `check` tests it.

A census cell the sample withholds is restored when it is the only one missing from a row that adds up to its total
(`kosis_census.restore_withheld`); two or more stay null.

## Optional map-layer files

Every file below is **optional**: the app and `check` work without it, and each owning builder validates its own file with
a `check(web_dir)` (see Pipeline conventions). Shared rules:

* Top level always has `"version": 1`, `"vintage"` (a human string, or `{part: string}`), and `"sources": [source ids]`
  (sources.json ids, so the Almanac can cite them).
* `cell` = a world.json cell index (pointy-top odd-r, `row * cols + col`); a site's `cell` is a Korean land cell (`owner >= 0`)
  unless stated. `x`, `y` = map units (1 unit = 0.12 km). `county` = 5-digit GEOID from world.json `counties` (or null), `cbsa` = a cities.json
  `id` (or null), `state` = postal abbr.
* Money is **US dollars** (not thousands or millions) unless the key says otherwise (`_musd`); shares are 0..1 fractions;
  `null` = unknown, never `0`. A value that is a **lower bound** (suppressed parts left out) says so (`lower_bound: true`
  or a `suppressed` count).
* Rules that pick things (districts, wonders, routes) are published inside the file as text (`rule` / `rules`) so the UI
  and the Almanac can quote them.
* **Loading** (browser): `infrastructure` and `wonders` load eagerly right after the first frame (`military` and
  `trade` have no Korean builder and are not requested; their sections below describe usaciv's files) (keep
  each **under ~300 kB**); `citizens`, `districts`, `disasters` load on demand with `app.loadData(name)`.

### citizens.json (lazy)

Per city, the citizen mix for the City View's person icons, built by `pipeline/build/citizens.py`. A city's row adds
up its member 시군구 (a 특별시 or 광역시 is the sum of its 구 and 군). Figures are computed in the pipeline with
**largest-remainder rounding**. About 270 kB: load on demand.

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
national ratio). About 190 kB: load on demand.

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
  IPEDS college rule, the Encampment district (military.json may still add one in the City View).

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

### trade.json (eager)

Freight "trade routes" between FAF5 zones (`faf5`), domestic flows only (`trade_type` 1), newest FAF year. Built by
`pipeline/build/trade.py` (after infrastructure, whose road links the drawn paths follow). About 70 kB.

```jsonc
{
  "version": 1, "vintage": "FAF5.7.1, 2024", "year": 2024, "sources": ["faf5"],
  "rule": "The 40 largest domestic freight flows by value between FAF zones in different states …",   // quote in the UI
  "path_note": "FAF gives a shipment's start and end zones, not its route: …",                          // quote in the UI
  "units": {"value_musd": "million current US dollars", "tons_k": "thousand short tons", "tmiles_m": "million ton-miles"},
  "modes": [{"id": "truck", "name": "Truck"}, {"id": "rail", …}, {"id": "water"}, {"id": "air"}, {"id": "multiple"},
            {"id": "pipeline"}, {"id": "other"}],                  // FAF dms_mode 1..7, in this order
  "commodities": {"43": "Mixed freight"},                          // SCTG2 code → FAF's short name (codes used below)
  "national_musd": {"domestic": 19788731.6, "import": 3134841.1, "export": 2045950.5},   // all zones incl. AK and HI
  "zones": [{"id": "092", "faf": ["092", "341", "363", "423"], "name": "New York-Newark, NY-NJ-CT-PA", "short": "New York",
             "kind": "metro|rest_of_state", "states": ["CT", "NJ", "NY", "PA"], "cities": ["35620", "…"],   // population order
             "counties": 30,                                          // member counties on the map
             "anchor": {"cell": 3845, "x": …, "y": …, "city": "35620" | null} | null,
             "partners": [["251", 61923.5, "truck"]],                // top 5 partner zones, any state: [zone, value_musd, top mode]
             "totals_musd": {"within": …, "other_zones": …, "import": …, "export": …}}],   // sorted by id
  "routes": [{"a": "092", "b": "251", "rank": 1, "value_musd": 61923.5, "tons_k": 15089.1, "tmiles_m": 3471.2,
              "modes": {"truck": 0.7268, "rail": 0.01, "...": 0}, "top_mode": "truck", "top_commodity": "43",
              "dist_km": 306, "path": [3845, 3846, "…"]}]           // rank order (value, desc)
}
```

* **Zones**: Alaska and Hawaii are dropped (115 zones remain). The parts of one CFS area split by a state line
  (same CSA/CBSA code) are **merged** into one zone: `id` = its lowest FAF code, `faf` lists the parts. Member counties
  come from the 2023 OMB delineation (CSA or CBSA code within the part's state; Knoxville's 2017 CSA 314 is today's 315);
  a rest-of-state zone holds the state's other counties. Each cities.json city joins the zone holding most of its
  member counties. `anchor` = the biggest city's banner cell, or (no city) the land cell nearest the middle of the
  zone's cells; `null` only if neither exists.
* **Routes**: only flows between FAF parts in **different states** count, the two zones may share no state, and their
  anchors must be ≥ 250 km apart; both directions are summed; the 40 largest by value are kept. `modes` are value
  shares (sum to 1). `top_commodity` is the largest SCTG2 by value among each part pair's top 5. `path` is a chain of
  neighbouring cells from `a`'s anchor to `b`'s along the cheapest road links (Interstate < major < rail < cross-country
  < water steps): a drawing aid, not data (FAF assigns no route).
* Values are FAF model estimates in **million current dollars** (`value_musd`) and **thousand short tons** (`tons_k`), as
  FAF publishes them; say so in the UI. Pipeline-dominated routes (crude, gas) are real and should get their own style.

### military.json (eager)

Built by `pipeline/build/military.py` from `mirta` (`sources/mirta.py`), `dmdc_personnel` (`sources/dmdc.py`),
`oldcc_spending` (`sources/oldcc.py`) and `acs_5yr`. About 280 kB (mostly installations).

```jsonc
{
  "version": 1,
  "vintage": {"installations": "DoD MIRTA FY2025 (layer edited …)", "personnel": "DMDC, as of September 30, 2026",
              "spending": "OLDCC FY2024", "acs": "ACS 2024 5-year"},
  "sources": ["mirta", "dmdc_personnel", "oldcc_spending", "acs_5yr"],
  "rule": "A metro gets an Encampment when …",           // the Encampment rule, quotable as is
  "rules": {"tier": "…", "ranges": "…", "encampment": "…", "installations": "…",   // every selection rule as text
            "names": "…"},                       // the 2025 Army renames applied to MIRTA names, with the source URL
  "flagships": ["Naval Station Norfolk", …],             // the curated flagship list (names as in MIRTA)
  "caveats": "…",                                         // show where installation/personnel numbers appear
  "components": [{"id": "army", "name": "Army", "codes": ["usa"]}, {"id": "navy"}, {"id": "air_force"}, {"id": "marines"},
                 {"id": "army_reserve"}, {"id": "navy_reserve"}, {"id": "air_force_reserve"}, {"id": "marine_reserve"},
                 {"id": "army_guard"}, {"id": "air_guard"}, {"id": "other"}],   // Space Force sites are filed as air_force
  "installations": [{"id": "fort-bragg-usa", "name": "Fort Bragg", "component": "army", "joint": false,
                     "name_mirta": "Fort Cavazos",          // optional: only when `name` differs (see rules.names);
                                                           // ids keep the MIRTA spelling (fort-cavazos-usa = Fort Hood)
                     "status": "act|semi|care",           // closed (clsd) and excess (excs) sites are left out
                     "tier": "major|base|site",            // rules.tier: by boundary area / component, never headcount
                     "curated": false,                     // true: a flagship base made 'major' by the published list
                     "area_km2": 628.4 | null,             // null: MIRTA has no boundary for the site (incl. folded parts)
                     "parts": ["NNSY St Helena", …],       // optional: small parcels folded into this installation
                     "components": ["air_force", "marines"],   // optional: when the folded parts span components
                     "cells": [..] | null,                 // hexes whose centre the boundary covers (boundaries >= 200 km²)
                     "x": …, "y": …, "cell": …, "county": "37051" | null, "cbsa": "22180" | null,
                     "state": "NC",                        // where the point lies (county, else hex owner)
                     "state_filed": "NC"}],                // the state MIRTA files it under (UTTR: NV)
                                                           // sorted major → base → site, then by area
  "ranges": [{"id": "nevada-test-and-training-range-usaf", "name": "Nevada Test and Training Range",
              "component": "air_force", "area_km2": 11702.8, "cells": [..],   // never empty (see rules.ranges)
              "state": "NV",                  // its installation's point state when mapped (Fort Bliss: TX), else hex_state
              "hex_state": "NV",              // the state holding most of its hexes (Fort Bliss: NM)
              "installation": "…" | null, "name_mirta": "…",   // name_mirta optional, as for installations
              "components": ["air_force", "marines"]}],   // optional; the 30 largest boundaries: restricted ground
  "states": {"NC": {                                       // postal abbr; 50 states, DC and PR (no data → null)
    "personnel": {"active": {"army": …, "navy": …, "marines": …, "air_force": …, "space_force": …, "coast_guard": …, "total": …},
                  "guard_reserve": {"army_guard": …, "army_reserve": …, "navy_reserve": …, "marine_reserve": …,
                                    "air_guard": …, "air_force_reserve": …, "coast_guard_reserve": …, "total": …},
                  "civilian": {"army": …, "navy": …, "marines": …, "air_force": …, "defense_wide": …, "total": …},
                  "total": …} | null,                     // DMDC, by duty state
    "spending": {"total": 1.2e10, "contracts": …, "grants": …, "payroll": …,          // OLDCC, US dollars
                 "payroll_parts": {"civilian": …, "active_duty": …, "guard_reserve": …},
                 "pct_gdp": 0.021, "per_resident": 1150, "personnel": …,              // OLDCC's own personnel count
                 "top_counties": [{"name": "Onslow", "county": "37133" | null, "contracts": …}],   // top 10, OLDCC names
                 "top_vendors": [{"name": "Austal", "contracts": …}]} | null}},       // top 5 contractors
  "national": {"personnel": {…same shape…}, "personnel_scope": "50 states, DC and US territories …",
               "spending": {"total": …, "contracts": …, "grants": …, "payroll": …, "pct_gdp": …, "per_resident": …,
                            "scope": "50 states and DC"},
               "veterans": 16900000, "armed_forces_resident": 1100000, "acs_scope": "…"},   // ACS 5-year, 50 states + DC
  "cities": {"22180": {"tier": "garrison|fortress", "armed_forces": 36721, "share": 0.1212, "naval": false,
                       "installations": ["fort-bragg-usa"],   // up to 8 ids, largest first
                       "installation_count": 1}}             // only cities that pass the Encampment rule
}
```

* Tiers: `major` = active-duty (or other DoD) boundary ≥ 100 km², or one of the curated `flagships` (large bases on
  small land: Naval Station Norfolk, Naval Base San Diego, Wright-Patterson …; `curated: true`). Guard and Reserve
  sites are never `major` (`base` from 10 km², else `site`). Other active-duty sites are `base` from 1 km², else `site`.
  Parcels under 1 km² sharing a hex and component with a larger installation are folded into the nearest one
  (`parts`); the two Barry M. Goldwater Range halves (Air Force, Marine Corps) are one installation and one range.
* Encampment (cities): (a) an active non-Guard installation of tier `major` or `base` in one of the metro's member
  counties, or a range covering one of its hexes, **and** (b) ACS armed forces (`B23025_006`, by residence, summed over
  member counties) ≥ 1% of the 16+ population, or ≥ 2,000 **and** ≥ 0.3%: `fortress` at ≥ 3%, else `garrison`.
  `naval` when the qualifying Navy and Marine installations outweigh the Army and Air Force ones, a `major` counting 4
  and a `base` 1 (so a cluster of small Navy parcels does not make Washington naval). New York and Detroit do not
  qualify; the smallest qualifying shares are about 0.3% (Tampa, Kansas City, Providence).
* Installation-level headcounts are not published; never invent them. Veterans and armed forces by county live in
  counties.json (`veterans`, `armed_forces`), not here.
* `top_counties[].county` is null where OLDCC's county name does not match one on the map (Connecticut: OLDCC uses the
  old counties, the map the 2022 planning regions; Alaska and Hawaii are not on the map). Contract dollars are by place
  of performance, not where bases are.
* Not on the map: sites outside the lower 48 and a few island sites with no US land hex within two rings (Key West,
  San Clemente and San Nicolas Islands).

### wonders.json (eager)

Built by `pipeline/build/wonders.py` from `knps_visitors`, `academyinfo` and `wikidata_points`. About 21 kB, 44 wonders.
Three families, each picked by a rule published in `rules`; nothing is hand-picked (`notes` says why there is no
landmark family).

```jsonc
{
  "version": 1,
  "vintage": {"parks": "2025 (KOSIS 355/TX_35501_A042)", "universities": "대학알리미 2026 공시 …", "points": "Wikidata …"},
  "sources": ["knps_visitors", "academyinfo", "wikidata_points"],
  "rules": [{"id": "national_park", "kind": "natural", "year": 2025, "text": "The 12 national parks …"},
            {"id": "world_heritage", "kind": "landmark", "text": "Every UNESCO World Heritage site …"},
            {"id": "university", "kind": "university", "year": 2026, "text": "The 15 universities …"}],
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

### disasters.json (lazy)

Built by `pipeline/build/disasters.py` from the sources `fema_declarations` (`pipeline/sources/openfema.py`) and
`noaa_billions` (`pipeline/sources/noaa_billion.py`). About 160 kB.

```jsonc
{
  "version": 1, "sources": ["fema_declarations", "noaa_billions"],
  "vintage": {"fema": "OpenFEMA declarations as of 2026-11-25", "noaa": "NOAA NCEI billion-dollar disasters 1980–2024 (final release)"},
  "fema": {
    "window": ["2000-01-01", "2026-11-25"], "as_of": "2026-11-25",     // as_of = the day the declarations were fetched
    "rule": "Distinct major-disaster (DR) declarations naming the county …",   // full text, quote it in the UI
    "types": [{"id": "hurricane", "name": "Hurricanes & tropical storms", "incident_types": ["Hurricane", "Tropical Storm", "Tropical Depression", "Typhoon"]},
              {"id": "flood", …}, {"id": "fire", …}, {"id": "severe_storm", …}, {"id": "winter", …},
              {"id": "other", "incident_types": []}],          // other = every FEMA incidentType not listed above
    "counties": {"columns": ["geoid", "total", "hurricane", "flood", "fire", "severe_storm", "winter", "other", "last_date"],
                 "rows": [["01001", 14, 3, 2, 0, 8, 1, 0, "2025-04-02"]]},   // world.json counties order; 0 = none declared; last_date null if none
    "states": {"TX": {"total": 120, "statewide": 3, "by_type": {"hurricane": 30, "...": 0}}},   // every DR disaster in the state (incl. AK, HI, territories)
    "recent_days": 365,
    "recent": [{"disaster": 4870, "type": "hurricane", "incident_type": "Hurricane", "title": "Severe Storms And Flooding",
                "date": "2026-10-02", "state": "FL", "counties": ["12086"], "statewide": false, "areas": 1}]
                // declared within recent_days of as_of, newest first; counties = map GEOIDs only (CT mapped to regions),
                // areas = FEMA's designated-county count (also counts areas off the map, e.g. Alaska or Puerto Rico)
  },
  "noaa": {
    "years": [1980, 2024], "final": true, "unit": "USD, CPI-adjusted", "rule": "…",
    "types": [{"id": "drought", "name": "Drought"}, {"id": "flooding"}, {"id": "freeze"}, {"id": "severe_storm"},
              {"id": "tropical_cyclone"}, {"id": "wildfire"}, {"id": "winter_storm"}],
    "states": {"TX": {"count": {"drought": 20, "...": 0}, "cost_usd": {"drought": 4.4e10, "...": 0}}},   // incl. AK, HI, PR, VI, GU
    "national": {"events": 403, "cost_usd": 2.92e12, "deaths": 16000,
                 "by_year": [{"year": 1980, "events": 3, "cost_usd": …}],      // from the national event list
                 "costliest": [{"name": "Hurricane Katrina (August 2005)", "type": "Tropical Cyclone", "begin": "2005-08-25",
                                "cost_usd": 2.0e11, "deaths": 1833}]}          // top 10 by CPI-adjusted cost
  }
}
```

NOAA events span many states: never add state costs together into a national figure (use `national`). The shared
helper `disasters.county_declarations(fema_interim, geoids)` gives the per-county counts used by the `disasters` lens,
the counties.json column and this file, so the three always agree.

## sources.json

A list of `{id, title, publisher, homepage, license, description, used_for, vintage, files: [{file, url, retrieved, sha256, bytes}]}`.
`files` lists only files the latest `process()` used (`_files`), or every manifest entry if the source didn't say. A file
saved by `download_prefix()` has a `partial` note in the manifest, and its `sha256`/`bytes` describe the saved part.

## Browser module boundaries (web/js)

* `world.js`: `prepareWorld(world, cities, extras) → w` with `w.grid`, `w.raw`, `w.stateColor[]`, `w.cityByCell: Map<cell, city>`;
  `applyLens(w, lens, band = null)` sets `w.colors`/`w.rgb`; exports `WATER = -1`, `FOREIGN = -2`.
* `camera.js`: `Camera` with `fit()`, `toScreen()`, `toWorld()`, `zoomAt()`, `panBy()`, `centerOn()`, `flyTo(x, y, scale, ms)`,
  `step(dt) → bool stillMoving`, `view()`.
* `render/*`: map drawing and banners. `main.js` owns input, state and wiring. `ui/*` owns DOM panels.
* The `state` object (owned by `main.js`, read by `render/*`): `cities`, `lens` (a lenses.json lens or null = terrain),
  `band` (`[t0, t1]` in normalised lens units 0..1, or null: cells outside are dimmed, see `applyLens`), `hoverCell`,
  `selectedCity` (a city object or null), `selectedState` (a state index, abbr, fips or `{index|abbr|fips}`, or null;
  resolved with `world.js` `stateIndex(w, ref)`), `showResources`.
* `render/snapshot.js`: `renderToCanvas(target, cam, w, state, nation, opts) → {cam, hits}` draws a full frame off-screen
  (share images, OG cards) without touching the on-screen cache. `target` is a canvas, OffscreenCanvas or 2D context;
  `opts`: `banners = true`, `overlay = true`, `dpr = 1`, `fit = "contain"|"cover"|"same"`, or an explicit `scale`, `x`, `y`.

## Browser extension API (window.__app; main.js "extension API", app/api.js)

Extensions live in `web/js/ext/<name>/index.js` and export `install(app)`; `ext/index.js` loads `cityView`, `advisors` and
`layers` (roads, rail, forts, ports, airports, wonders and trade routes). The API:

**Data.**
* `app.data.<name>`: the core files (`world`, `cities`, `states`, `nation`, `lenses`, `resources`, `sources`) are loaded
  before anything runs. Optional files: `undefined` until loaded, `null` when missing (404) or invalid.
* `app.loadData(name) → Promise<data | null>`: loads `data/<name>.json` once (cached promise; later calls return the same
  promise) and sets `app.data[name]`. Emits `"data"` `{name, data}` when it arrives. `infrastructure`, `military`,
  `wonders`, `trade` are requested automatically right after the first frame; `citizens`, `districts`, `disasters` (and
  `counties`) only when something calls `loadData`. `app.loadCounties()` = `app.loadData("counties")`.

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

* `o` = `{Rpx, s, dpr, lod, lens, selectedCity, showResources, snapshot, app, cells, range: {r0, r1, c0, c1},
  world(), screen(), toScreen(x, y) → [css px]}`. `cells` are the visible cell indices; `o.screen()` switches ctx to
  screen css px of the cache canvas (use `o.toScreen`), `o.world()` back. Use sprites (`render/art/sprites.js`
  getSprite/drawSprite) for anything richer than a few paths.
* Built-in z steps: `WATER 10`, `LAND 20` (land tiles), `GRID 30`, `GLYPHS 40` (terrain), `RIVERS_BORDERS 50`, `CITIES 60`
  (city tiles), `FOG 70` (edge mist), `RESOURCES 80` (screen-space icons), `LABELS 90` (state names). A layer with z
  between two steps draws after the lower one; equal to a step = right after it. Suggested slots: 45 terrain
  improvements, **55 roads and rail**, 58 restricted ground / protected land hatching, **65 sites** (ports, airports,
  forts, wonders, plaques), **85 trade routes** (above resources, under state names).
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
(`#layers=roads,rail,military`, `layers=none`) and is written only while some switch differs from its default; switches
added after load are set from it, and ids whose extension has not loaded yet stay in the URL. `app.ui.mapToggles()` →
`[{id, label, on}]`. `app.ui.setMapToggle(id, on) → bool` switches one from code exactly as the menu would (redraw,
hash), e.g. an advisor's "show roads, rail and forts" button; false if no toggle has that id (yet).

**URL.** Core keys: `lens`, `city` (CBSA id), `state`, `at`, plus extension keys (`advisor`, `layers`, ...).
* `#state=` accepts a FIPS code (`48`, `6`), a postal code (`TX`, `tx`) or a state name; a link keeps the form it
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
* `app.mapArt = {model, on, layers}`: added by `ext/layers` for debugging. `model` holds `installations`, `ports`,
  `airports`, `wonders`, each item `{data (the json row), cell, x, y}`. The layers' hit items have the shape
  `{kind: "fort"|"range"|"port"|"airport"|"wonder"|"route", data}` (route items: `data.route` with `a`/`b`); the
  advisors rely on that shape for map-to-dashboard links, so keep it.

**Who reads which fields.** The advisors read every counties.json column after `cell`, military.json `states`, districts.json
`cities` and `counties`, and citizens.json `cities`; the City View reads citizens.json, districts.json, military.json
`cities`, trade.json zones and infrastructure.json `cbsa`. Update `web/js/ext/advisors` and `web/js/ext/cityView`
when renaming a field in those files.

**Lenses.** Legend ticks print numbers only (plus short units: %, $, min, /km²); a longer `unit` is printed once under
the ticks, so keep `unit` a plain phrase ("adherents per 100 residents"), not part of the number. `lens.note` is shown in the legend; `format: "category"` lenses get a swatch legend (see lenses.json).
