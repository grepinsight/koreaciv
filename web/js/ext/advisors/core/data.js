// The advisors' data model: three "levels" of rows with typed fields (the 17 시도, the cities, the 시군구; their ids
// stay states, metros and counties, the names the data files use), plus the links
// between rows and the hex map (row → highlight, cell → row). Built once from app.data (counties.json optional).
//
//   level = {id, label, noun, rows: [row], fields: [field], field(key), value(row, key),
//            highlight(rows, opts) → app.state.highlight, rowAtCell(cell) → row | null, focus(row), byKey: Map}
//   row   = {key, name, sub, level, ref, v: {fieldKey: value}}
//   field = {key, label, format, unit, higher_is, source, description, lens?, group, derived?}
import { fin, ratio } from "./util.js";
import { frameBox } from "./frame.js";
import { tr } from "./words.js";
import { countyOf, placeName, stateOf, stateShort, statesShort } from "../../../place.js";

// 시군구 column → the lens of lenses.json that maps it.
const COUNTY_LENS = {
  density: "density", growth: "growth", elderly: "elderly", extinction_risk: "extinction_risk", fertility: "fertility",
  foreign: "foreign", income: "income", gdp_per_capita: "gdp_per_capita", bachelors: "bachelors",
  professionals: "professionals", transit: "transit", long_commute: "long_commute", religious: "religious",
  religion: "religion", vote_margin: "vote_margin", turnout: "turnout",
  forest: "forest", farmland: "farmland", developed: "developed",
};
// 시군구 measures rolled up to 시도 and cities as means weighted by residents.
const ROLLUP = ["density", "elderly", "children", "extinction_risk", "fertility", "foreign", "income", "bachelors", "professionals",
  "farmers", "transit", "car", "long_commute", "religious", "buddhist", "protestant", "catholic", "vote_margin", "turnout"];
// Every rolled-up mean but density only approximates the area's own value: it is weighted by residents, not by
// the measure's own base (employees, commuters, voters, people aged 15 and over).
const APPROX = new Set(ROLLUP.filter((k) => k !== "density"));
// Counts summed to 시도 and cities with their share recomputed from the implied bases. None for Korea yet.
const SUMS = [];
const LAND_KEYS = ["forest", "crop", "pasture", "grass", "shrub", "wetland", "developed"];
export const LAND_LABEL = {
  get forest() { return tr("advisors.data_forest"); }, get crop() { return tr("advisors.data_cropland"); }, get pasture() { return tr("advisors.data_pasture"); }, get grass() { return tr("advisors.data_grassland"); }, get shrub() { return tr("advisors.data_scrub"); }, get wetland() { return tr("advisors.data_wetland"); }, get developed() { return tr("advisors.data_built_up"); },
};
export const LAND_COLOR = {
  forest: "#3f7a3a", crop: "#d2c457", pasture: "#93b852", grass: "#b9b06a", shrub: "#c9a874", wetland: "#4f9a86", developed: "#9a8f9e",
};
export { LAND_KEYS };

export function buildData(app) {
  const { cities = [], states = [], nation = {}, counties, resources, sources = [] } = app.data;
  const w = app.w;
  const grid = w.grid;
  const owner = w.raw.owner;
  const countyAt = w.raw.county || []; // hex → county index
  const n = grid.size;

  // --- cell indexes ---------------------------------------------------------------------------------------------
  const stateCells = new Map();
  const countyCells = new Map();
  for (let i = 0; i < n; i++) {
    const o = owner[i];
    if (!(o >= 0)) continue;
    if (!stateCells.has(o)) stateCells.set(o, []);
    stateCells.get(o).push(i);
    const c = countyAt[i];
    if (c >= 0) {
      if (!countyCells.has(c)) countyCells.set(c, []);
      countyCells.get(c).push(i);
    }
  }
  // cell → metro: footprints, smaller metros first so a bigger metro's majority wins; then every city's own cell.
  const cellMetro = new Map();
  for (let k = cities.length - 1; k >= 0; k--) for (const cell of cities[k].footprint || []) cellMetro.set(cell, cities[k]);
  for (const c of cities) if (c.cell != null) cellMetro.set(c.cell, c);

  const srcTitle = new Map(sources.map((s) => [s.id, s]));
  const nat = nation.nation || {};
  const vintage = nation.vintage || "";
  const countyVintage = counties?.vintage || "";

  // --- fields ---------------------------------------------------------------------------------------------------
  const F = (key, label, format, o = {}) => ({ key, label, format, unit: o.unit || null, higher_is: o.higher_is || "neutral", source: o.source || "", description: o.description || "", lens: o.lens || null, group: o.group || tr("advisors.data_economy"), derived: !!o.derived });
  const partYields = (nation.yields || []).filter((y) => y.key !== "gold");
  const econFields = () => [
    F("population", tr("advisors.data_population"), "int", { unit: "people", source: "mois_population", group: tr("advisors.data_people"), description: tr("advisors.data_registered_residents", { vintage }), lens: "density" }),
    F("growth", tr("advisors.data_growth"), "signed", { unit: tr("advisors.data_population_change"), higher_is: "neutral", source: "mois_population", group: tr("advisors.data_people"), description: tr("advisors.data_change_in_registered_residents", { growth_years: (nat.growth_years || []).join("–") }) }),
    F("gdp", "GDP", "money", { unit: tr("advisors.data_won_per_year"), source: "kosis_grdp", description: tr("advisors.data_gross_regional_domestic_product", { gdp_vintage: nation.gdp_vintage || "GRDP" }) }),
    F("gdp_pc", tr("advisors.data_gdp_per_person"), "krw", { unit: tr("advisors.data_won_per_resident"), higher_is: "good", source: "kosis_grdp", description: tr("advisors.data_grdp_registered_residents_output") }),
    F("employed", tr("advisors.data_workers"), "int", { unit: tr("advisors.data_workers_at_establishments"), source: "kosis_economic_census", description: tr("advisors.data_people_working_at_establishments_3", { jobs_vintage: nation.jobs_vintage || tr("advisors.data_jobs_survey") }) }),
    // Gold is the gdp column; the other four yields are parts of it, in won.
    ...partYields.map((y) => F(`y_${y.key}`, tr("advisors.yield_value", { label: y.label }), "money", { unit: tr("advisors.data_won_per_year"), source: "kosis_grdp", group: tr("advisors.data_yields"), description: y.description })),
    F("farm_workers", tr("advisors.data_farm_workers"), "int", { unit: tr("advisors.data_farm_workers_unit"), source: "kosis_farm", group: tr("advisors.data_land"), description: tr("advisors.land_farm_workers_are_members") }),
  ];
  const rollupFields = () => counties ? [...ROLLUP.map((k) => {
    const f = counties.fields.find((x) => x.key === k);
    if (!f) return null;
    const approx = APPROX.has(k);
    return F(k, f.label + (approx ? " ≈" : ""), f.format, {
      unit: f.unit, higher_is: f.higher_is, source: f.source || "", group: groupOf(k), lens: COUNTY_LENS[k],
      description: k === "density" ? tr("advisors.data_registered_residents_area_summed", { county_vintage: countyVintage })
        : tr("advisors.data_rolled_up_from_as", { description: f.description, approx: approx ? tr("advisors.data_an_approximation_not_weighted") : "" }),
      derived: true,
    });
  }), ...SUMS.flatMap(([n, p]) => {
    const fn = counties.fields.find((x) => x.key === n), fp = counties.fields.find((x) => x.key === p);
    if (!fn || !fp) return [];
    return [
      F(n, fn.label, fn.format, { unit: fn.unit, source: fn.source, group: groupOf(n), description: tr("advisors.data_summed_over_member", { description: fn.description, county_vintage: countyVintage }), derived: true }),
      F(p, fp.label, fp.format, { unit: fp.unit, source: fp.source, group: groupOf(p), lens: COUNTY_LENS[p], description: tr("advisors.data_summed_counts_over_member", { description: fp.description, county_vintage: countyVintage }), derived: true }),
    ];
  })].filter(Boolean) : [];

  // --- roll-ups from counties -------------------------------------------------------------------------------------
  const roll = { states: new Map(), metros: new Map() };
  const cRows = [];
  if (counties) {
    const col = Object.fromEntries(counties.columns.map((k, j) => [k, j]));
    counties.rows.forEach((r, i) => cRows.push({ r, i }));
    const add = (map, key, r) => {
      if (key == null) return;
      let a = map.get(key);
      if (!a) map.set(key, (a = { pop: 0, land: 0, s: {}, wt: {}, n: {}, d: {}, dn: {}, dp: {}, zp: {} }));
      const pop = r[col.population];
      if (fin(pop)) a.pop += pop;
      if (fin(r[col.land_km2])) a.land += r[col.land_km2];
      for (const k of ROLLUP) {
        if (k === "density") continue;
        const v = r[col[k]];
        if (fin(v) && fin(pop) && pop > 0) {
          a.s[k] = (a.s[k] || 0) + v * pop;
          a.wt[k] = (a.wt[k] || 0) + pop;
        }
      }
      for (const [n, p] of SUMS) {
        if (col[n] == null) continue;
        const c = r[col[n]], s = col[p] != null ? r[col[p]] : null;
        if (!fin(c)) continue;
        a.n[n] = (a.n[n] || 0) + c;
        // A county with a zero count (share 0) has no implied base: it is estimated from its population at the
        // base-to-population ratio of the other counties (if every county is zero the share stays null, not 0).
        if (fin(s) && s > 0) {
          a.d[n] = (a.d[n] || 0) + c / s;
          a.dn[n] = (a.dn[n] || 0) + c;
          if (fin(pop)) a.dp[n] = (a.dp[n] || 0) + pop;
        } else if (c === 0 && fin(pop)) a.zp[n] = (a.zp[n] || 0) + pop;
      }
    };
    for (const { r } of cRows) {
      add(roll.states, r[col.state], r);
      add(roll.metros, r[col.cbsa], r);
    }
  }
  const rolled = (map, key) => {
    const a = map.get(key);
    const out = {};
    if (!a) return out;
    out.density = a.land > 0 ? a.pop / a.land : null;
    out.land_km2 = a.land || null;
    for (const k of ROLLUP) if (k !== "density") out[k] = a.wt[k] ? a.s[k] / a.wt[k] : null;
    for (const [n, p] of SUMS) {
      out[n] = a.n[n] ?? null;
      const zeroBase = a.zp[n] && a.dp[n] ? (a.zp[n] * a.d[n]) / a.dp[n] : 0;
      out[p] = a.d[n] > 0 ? a.dn[n] / (a.d[n] + zeroBase) : null;
    }
    return out;
  };

  const econValues = (o) => ({
    population: o.population ?? null,
    growth: o.growth ?? null,
    gdp: o.gdp ?? o.yields?.gold ?? null,
    gdp_pc: ratio(o.gdp ?? o.yields?.gold, o.population),
    employed: o.employed ?? null,
    ...Object.fromEntries(partYields.map((y) => [`y_${y.key}`, o.yields?.[y.key] ?? null])),
    farm_workers: o.farm ? Object.values(o.farm).reduce((sum, v) => sum + (fin(v) ? v : 0), 0) : null,
  });

  // --- resources by place ---------------------------------------------------------------------------------------
  const items = resources?.items || [];
  const typeById = new Map((resources?.types || []).map((t) => [t.id, t]));
  const mwByMetro = new Map();
  items.forEach((it) => {
    if (typeById.get(it.type)?.unit !== "MW" || !fin(it.value) || !it.cbsa) return;
    mwByMetro.set(it.cbsa, (mwByMetro.get(it.cbsa) || 0) + it.value);
  });

  // --- states ---------------------------------------------------------------------------------------------------
  const stateRows = (Array.isArray(states) ? states : []).map((s, idx) => ({
    key: s.abbr, name: placeName(s), sub: stateShort(s), level: "states", ref: idx,
    v: {
      name: placeName(s), abbr: stateShort(s), ...econValues(s), ...rolled(roll.states, s.abbr),
      ...Object.fromEntries(LAND_KEYS.map((k) => [`land_${k}`, s.land?.[k] ?? null])),
      energy_mw: s.energy ? s.energy.total : null,
    },
  }));
  const landFields = LAND_KEYS.map((k) => F(`land_${k}`, LAND_LABEL[k], "pct", { unit: tr("advisors.data_share_of_land"), source: "modis_landcover", group: tr("advisors.data_land"), description: tr("advisors.data_share_of_the_land", { land_label: LAND_LABEL[k].toLowerCase() }), lens: k === "forest" ? "forest" : k === "developed" ? "developed" : null }));
  const energyField = F("energy_mw", tr("advisors.data_mapped_power"), "mw", { unit: tr("advisors.data_mw_of_mapped_sites"), source: "", group: tr("advisors.data_energy"), description: tr("advisors.data_capacity_of_the_power") });
  const states_ = makeLevel({
    id: "states", label: tr("common.term_state"), noun: tr("common.term_state"),
    rows: stateRows,
    fields: [F("name", tr("common.term_state"), "text", { group: tr("advisors.data_name") }), ...econFields(), ...rollupFields(), F("land_km2", tr("advisors.data_area"), "km2", { unit: "km²", source: "kr_boundaries", group: tr("advisors.data_land"), derived: true }), ...landFields, energyField],
    highlight: (rows) => ({ states: new Set(rows.map((r) => r.ref)) }),
    rowAtCell: (cell, byKey) => (owner[cell] >= 0 ? stateRows[owner[cell]] || null : null),
    focus: (row) => app.selectState(row.ref, { fly: true }),
    cellsOf: (row) => stateCells.get(row.ref) || [],
  });

  // --- metros ---------------------------------------------------------------------------------------------------
  const metroRows = cities.map((c) => ({
    key: c.id, name: placeName(c), sub: statesShort(c.states), level: "metros", ref: c,
    v: {
      name: placeName(c), states: statesShort(c.states), kind: tr((c.counties || []).length > 1 ? "advisors.data_kind_metro" : c.metro === false ? "advisors.data_kind_gun" : "advisors.data_kind_si"),
      ...econValues(c), ...rolled(roll.metros, c.id), energy_mw: mwByMetro.get(c.id) ?? 0,
    },
  }));
  const metroByCity = new Map(metroRows.map((r) => [r.ref, r]));
  const metros = makeLevel({
    id: "metros", label: tr("advisors.data_cities"), noun: "city",
    rows: metroRows,
    fields: [F("name", tr("advisors.data_city"), "text", { group: tr("advisors.data_name") }), F("states", tr("common.term_state"), "text", { group: tr("advisors.data_name") }), F("kind", tr("advisors.data_type"), "text", { group: tr("advisors.data_name"), description: tr("advisors.data_a_or_one_city") }), ...econFields(), ...rollupFields(), F("land_km2", tr("advisors.data_area"), "km2", { unit: "km²", source: "kr_boundaries", group: tr("advisors.data_land"), derived: true }), energyField],
    highlight: (rows, o = {}) => {
      const cells = new Set();
      for (const r of rows) for (const c of r.ref.footprint || [r.ref.cell]) cells.add(c);
      return { cells, cities: rows.length <= (o.ringMax ?? 30) ? new Set(rows.map((r) => r.key)) : undefined };
    },
    rowAtCell: (cell) => { const c = cellMetro.get(cell); return c ? metroByCity.get(c) : null; },
    focus: (row) => app.selectCity(row.ref, { fly: true }),
    cellsOf: (row) => row.ref.footprint || [row.ref.cell],
  });

  // --- counties ---------------------------------------------------------------------------------------------------
  let counties_ = null;
  if (counties) {
    const cols = counties.columns;
    const cityName = new Map(cities.map((c) => [c.id, placeName(c)]));
    // counties.json carries the religion category id; tables and filters read better with its name.
    const tradName = new Map((app.lensById?.get("religion")?.categories || []).map((c) => [c.id, c.name]));
    const countyRows = cRows.map(({ r, i }) => {
      const v = {};
      cols.forEach((k, j) => (v[k] = r[j]));
      v.metro = v.cbsa ? cityName.get(v.cbsa) || null : null;
      if (v.religion != null) v.religion = tradName.get(v.religion) || v.religion;
      const place = countyOf(v.geoid) || { name: v.name };
      v.name = placeName(place);
      v.state = stateShort(stateOf(v.state) || { abbr: v.state });
      return { key: v.geoid, name: shortCounty(v.name), full: v.name, sub: v.state, level: "counties", ref: i, v };
    });
    // counties.json rows follow world.json counties; map by geoid anyway in case they ever diverge.
    const worldIdx = new Map((w.raw.counties || []).map((c, k) => [c.geoid, k]));
    for (const row of countyRows) row.ref = worldIdx.get(row.key) ?? row.ref;
    const rowByWorld = new Map(countyRows.map((r) => [r.ref, r]));
    // A 구 smaller than a hex owns no cell: counties.json `cell` (the hex under the centre of its residents) stands in.
    const cellsOfRow = (r) => countyCells.get(r.ref) || (Number.isInteger(r.v.cell) ? [r.v.cell] : []);
    const fields = counties.fields.filter((f) => f.key !== "cbsa" && f.key !== "geoid" && f.key !== "cell").map((f) => ({
      ...F(f.key, f.key === "name" ? tr("common.term_county") : f.label, f.format, { unit: f.unit, higher_is: f.higher_is, source: f.source, description: f.description, lens: COUNTY_LENS[f.key], group: groupOf(f.key) }),
    }));
    fields.splice(2, 0, F("metro", tr("advisors.data_city"), "text", { group: tr("advisors.data_name"), description: tr("advisors.data_the_city_the_belongs") }));
    counties_ = makeLevel({
      id: "counties", label: tr("common.term_county"), noun: tr("common.term_county"),
      rows: countyRows, fields,
      highlight: (rows) => {
        const cells = new Set();
        for (const r of rows) for (const c of cellsOfRow(r)) cells.add(c);
        return { cells };
      },
      rowAtCell: (cell) => (countyAt[cell] >= 0 ? rowByWorld.get(countyAt[cell]) || null : null),
      focus: (row) => {
        let cells = cellsOfRow(row);
        // A 구 smaller than a hex owns no cell: frame its city instead, or open its 시도.
        if (!cells.length && row.v.cbsa) cells = cities.find((c) => c.id === row.v.cbsa)?.footprint || [];
        if (!cells.length) return app.selectState(row.v.state, { fly: true });
        let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
        for (const c of cells) {
          const x = grid.cx(c), y = grid.cy(c);
          x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y);
        }
        const R = grid.R * 6;
        frameBox(app, { x0: x0 - R, y0: y0 - R, x1: x1 + R, y1: y1 + R }, { pad: 24, maxScale: 2.4 });
      },
      cellsOf: (row) => cellsOfRow(row),
    });
  }

  const countiesOffMap = counties_ ? counties_.rows.filter((r) => !counties_.cellsOf(r).length).length : 0; // no hex, not even a stand-in
  return {
    app, nation, nat, vintage, countyVintage, countiesOffMap,
    levels: { states: states_, metros, counties: counties_ },
    stateCells, countyCells, cellMetro, metroByCity,
    items, typeById,
    source: (id) => srcTitle.get(id) || null,
  };
}

/** The name used in tables and chart labels. Hangul 시군구 names are short already, so nothing is abbreviated. */
export function shortCounty(name) {
  return String(name || "");
}

function groupOf(k) {
  if (["population", "density", "growth", "elderly", "children", "extinction_risk", "fertility", "foreign"].includes(k)) return tr("advisors.data_people");
  if (["income", "gdp", "gdp_per_capita"].includes(k)) return tr("advisors.data_prosperity");
  if (["bachelors", "professionals", "farmers"].includes(k)) return tr("advisors.data_knowledge");
  if (["transit", "car", "long_commute"].includes(k)) return tr("advisors.data_daily_life");
  if (["forest", "farmland", "developed", "land_km2"].includes(k)) return tr("advisors.data_land");
  if (["name", "state", "metro"].includes(k)) return tr("advisors.data_name");
  if (["religious", "buddhist", "protestant", "catholic", "religion"].includes(k)) return tr("advisors.data_faith");
  if (k.startsWith("vote_") || k === "turnout") return tr("advisors.data_politics");
  return tr("advisors.data_other");
}

function makeLevel(def) {
  const fieldByKey = new Map(def.fields.map((f) => [f.key, f]));
  const byKey = new Map(def.rows.map((r) => [r.key, r]));
  return {
    ...def,
    byKey,
    field: (k) => fieldByKey.get(k) || null,
    value: (row, k) => row.v[k] ?? null,
    numericFields: () => def.fields.filter((f) => f.format !== "text"),
    /** Add fields after the fact (optional files that load on demand); a key already present is skipped. */
    addFields(list) {
      for (const f of list) {
        if (fieldByKey.has(f.key)) continue;
        def.fields.push(f);
        fieldByKey.set(f.key, f);
      }
    },
  };
}

// --- fields from files that load on demand ------------------------------------------------------------------------
// extendData(data, names) loads the named files (districts, citizens) through app.loadData and adds their
// columns to the levels once per data model. Missing files (null) add nothing. Returns the loaded files by name.
const F4 = (key, label, format, o = {}) => ({ key, label, format, unit: o.unit || null, higher_is: o.higher_is || "neutral", source: o.source || "", description: o.description || "", lens: o.lens || null, group: o.group || tr("advisors.data_other"), derived: !!o.derived });

export async function extendData(data, names) {
  const app = data.app;
  const files = Object.fromEntries(await Promise.all(names.map(async (n) => [n, await app.loadData(n).catch(() => null)])));
  data.extended ??= new Set();
  for (const n of names) {
    if (data.extended.has(n) || !files[n]) continue;
    data.extended.add(n);
    try {
      if (n === "districts") extendDistricts(data, files[n]);
      if (n === "citizens") extendCitizens(data, files[n]);
    } catch (err) {
      console.error(`advisors: could not add the ${n} columns`, err);
    }
  }
  return files;
}

function extendDistricts(data, d) {
  const { metros, counties } = data.levels;
  const cat = new Map((d.catalog || []).map((c) => [c.id, c]));
  const vint = d.vintage || "";
  const src = d.sources?.[0] || "";
  metros.addFields([
    F4("city_type", tr("advisors.data_city_type"), "text", { source: src, group: tr("advisors.data_districts"), description: tr("advisors.data_the_city_s_badge", { vint }) }),
    F4("districts", tr("advisors.data_districts"), "text", { source: src, group: tr("advisors.data_districts"), description: tr("advisors.data_industry_districts_the_city", { text: d.rule?.text || "" }) }),
    F4("n_districts", tr("advisors.data_number_of_districts"), "int", { source: src, group: tr("advisors.data_districts"), description: tr("advisors.data_how_many_districts_pass") }),
    F4("census_jobs", tr("advisors.data_jobs_census"), "int", { unit: tr("advisors.data_jobs_where_the_establishment"), source: src, group: tr("advisors.data_districts"), description: tr("advisors.data_people_working_at_establishments_2", { vint }) }),
    F4("top_industry", tr("advisors.data_most_specialised_industry"), "text", { source: src, group: tr("advisors.data_districts"), description: tr("advisors.data_the_industry_of_those") }),
    F4("top_lq", tr("advisors.data_its_location_quotient"), "lq", { unit: tr("advisors.data_the_national_share_of"), source: src, group: tr("advisors.data_districts"), description: tr("advisors.data_location_quotient_of_the") }),
  ]);
  for (const r of metros.rows) {
    const c = d.cities?.[r.key];
    const top = c?.top?.[0];
    Object.assign(r.v, {
      city_type: c?.badge?.label ?? null,
      districts: c ? (c.districts || []).map((x) => cat.get(x.id)?.name || x.id).join(", ") || null : null,
      n_districts: c ? (c.districts || []).length : null,
      census_jobs: c?.emp ?? null,
      top_industry: top ? d.industries?.[top.ksic]?.title || top.ksic : null,
      top_lq: top?.lq ?? null,
    });
  }
  // A file without 시군구 rows (or a 시군구 without districts) adds blanks, never zeros.
  if (counties && d.counties) {
    counties.addFields([
      F4("districts", tr("advisors.data_districts"), "text", { source: src, group: tr("advisors.data_districts"), description: tr("advisors.data_industry_districts_the_qualifies", { vint, county_note: d.rule?.county_note || "" }) }),
      F4("census_jobs", tr("advisors.data_jobs_census"), "int", { unit: tr("advisors.data_jobs_where_the_establishment"), source: src, group: tr("advisors.data_districts"), description: tr("advisors.data_people_working_at_establishments", { vint }) }),
    ]);
    for (const r of counties.rows) {
      const c = d.counties[r.key];
      r.v.districts = c ? (c.districts || []).map((x) => cat.get(x[0])?.name || x[0]).join(", ") || null : null;
      r.v.census_jobs = c?.emp ?? null;
    }
  }
}

// Citizens: a few telling shares of each row (the City View draws the whole mix as person icons).
const CZ = [
  ["workforce", "professional", "advisors.data_managers_professionals"], ["workforce", "office", "advisors.data_office_workers"], ["workforce", "service_sales", "advisors.data_service_sales_workers"],
  ["workforce", "farming", "advisors.data_farm_fishery_workers"], ["workforce", "craft", "advisors.data_craft_workers_machine_operators"], ["workforce", "labourer", "advisors.data_labourers"],
  ["age", "child", "advisors.data_children_under_15"], ["age", "young", "advisors.data_young_adults_15_34"], ["age", "elder", "advisors.data_elders_65"],
  ["commute", "car", "advisors.data_drive_to_work"], ["commute", "transit", "advisors.data_bus_subway_or_rail"], ["commute", "mixed", "advisors.data_two_or_more_means"], ["commute", "walk", "advisors.data_walk_to_work"],
  ["commute", "shuttle", "advisors.data_company_shuttle"],
  ["education", "graduate", "advisors.data_graduate_school"],
  ["religion", "none", "advisors.data_no_religion"], ["religion", "protestant", "advisors.data_protestant"], ["religion", "buddhist", "advisors.data_buddhist"], ["religion", "catholic", "advisors.data_catholic"],
];
function extendCitizens(data, cz) {
  const { metros } = data.levels;
  const label = new Map(Object.entries(cz.groups || {}).flatMap(([row, list]) => list.map((g) => [`${row}.${g.key}`, g.label])));
  const rowDesc = cz.rows || {};
  const rowSrc = cz.row_sources || {};
  const grp = { workforce: tr("advisors.data_citizens_work"), age: tr("advisors.data_citizens_age"), commute: tr("advisors.data_citizens_commute"), education: tr("advisors.data_citizens_education"), religion: tr("advisors.data_citizens_religion") };
  metros.addFields([
    ...CZ.map(([row, key, id]) => [row, key, tr(id)]).map(([row, key, lbl]) => F4(`cz_${row}_${key}`, lbl, "pct", {
      unit: tr("advisors.data_share_of_the_row"), source: rowSrc[row] || "", group: grp[row],
      description: tr("advisors.data_share_of_the_city", { lbl: label.get(`${row}.${key}`) || lbl, row_desc: rowDesc[row] || row, note: row === "commute" ? tr("advisors.data_shares_of_people_who") : "" }),
    })),
    F4("cz_degree", tr("advisors.data_university_or_more_city"), "pct", { unit: tr("advisors.data_of_people_15"), source: rowSrc.education || "", group: grp.education, description: tr("advisors.data_people_aged_15_and", { education: rowDesc.education || "" }) }),
    F4("cz_specialist", tr("advisors.data_most_over_represented_citizen"), "text", { source: rowSrc.workforce || "", group: tr("advisors.data_citizens"), description: tr("advisors.data_the_category_most_over", { text: cz.rule?.text || "" }) }),
  ]);
  for (const r of metros.rows) {
    const c = cz.cities?.[r.key];
    for (const [row, key] of CZ) r.v[`cz_${row}_${key}`] = c?.[row]?.shares?.[key] ?? null;
    r.v.cz_degree = c?.education?.bachelors_plus ?? null;
    const sp = (c?.specialists || []).find((s) => s.ratio >= 1);
    r.v.cz_specialist = sp ? `${label.get(`${sp.row}.${sp.key}`) || sp.key} ×${sp.ratio.toFixed(1)}${c.reliable === false ? tr("advisors.data_small_city_rough") : ""}` : null;
  }
}

/** The highlight for a set of rows of one level, with defaults (gold outline, other land dimmed when asked). */
export function rowsHighlight(level, rows, opts = {}) {
  if (!level || !rows || !rows.length) return null;
  const one = rows.length === 1 ? rows[0] : null;
  const label = opts.label ?? (one ? (one.level === "states" ? one.name : `${one.full || one.name}${one.sub ? `, ${one.sub}` : ""}`) : "");
  return { ...level.highlight(rows, opts), dimOthers: !!opts.dim, color: opts.color, label };
}
