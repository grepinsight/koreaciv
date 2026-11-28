// Run with: node web/dev/yieldReport.test.mjs
// The top-bar reports on the real web/data files: what they rank, and what they leave out.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { buildReport, statDefs } from "../js/ui/yieldReport.js";
import { AREA_NAMES, loadAreas, localize } from "../js/i18n.js";

await loadAreas(...AREA_NAMES);

// The files are read the way the app reads them: a {en, ko} field arrives as the current language's string.
const load = (name) => localize(JSON.parse(readFileSync(new URL(`../data/${name}.json`, import.meta.url), "utf8")));
const data = { nation: load("nation"), states: load("states"), cities: load("cities"), lenses: [] };
const cityById = new Map(data.cities.map((c) => [c.id, c]));
const board = (key, mode, tab) => buildReport(key, data).boards.modes.find((m) => m.id === mode)[tab];

// No labour-force table is built, so the unemployment stat is left out instead of showing a dash.
assert.deepEqual(statDefs(data.nation).map((d) => d.key), ["population", "food", "production", "gold", "science", "culture"]);
assert.equal(statDefs({ ...data.nation, nation: { ...data.nation.nation, unemployment: 0.03 } }).at(-1).key, "unemployment");

// Every yield is value added from the regional accounts and cites that table.
const source = Object.fromEntries(statDefs(data.nation).map((d) => [d.key, d.source]));
for (const key of ["food", "production", "gold", "science", "culture"]) assert.match(source[key], /DT_1C91/, key);
assert.match(source.population, /주민등록/);

// Gold: won, 서울 first among cities, and every ranked city is a 시 or a metropolitan city (a 군 is not ranked).
const gold = buildReport("gold", data);
assert.match(gold.totalText, /^₩[\d,]+tn$/, "this test runs in English: won in trillions");
assert.equal(board("gold", "abs", "metros")[0].name, "Seoul");
assert.equal(board("gold", "abs", "states")[0].name, "Gyeonggi-do");
for (const key of ["gold", "food", "production", "population"]) {
  for (const row of board(key, "abs", "metros")) assert.notEqual(cityById.get(row.ref).metro, false, `${key}: ${row.name}`);
}
assert.equal(gold.breakdown.groups[0].rows[0].label, "Manufacturing");

// Food, Production, Science and Culture are parts of Gold: won, broken down by their own industries only.
const N = data.nation.nation;
const won = (v) => Math.round(v / 1e10) / 100; // 조, to two places
assert.deepEqual(["food", "production", "gold", "science", "culture"].map((k) => won(N.yields[k])), [34.96, 769.35, 2411.86, 417.2, 136.09]);
for (const key of ["food", "production", "science", "culture"]) {
  const rep = buildReport(key, data);
  const def = data.nation.yields.find((y) => y.key === key);
  assert.match(rep.totalText, /^₩[\d,.]+tn$/, key);
  const rows = rep.breakdown.groups[0].rows;
  assert.equal(rows.length, def.gdp_industries.length, `${key}: only its own industries`);
  assert.ok(Math.abs(rows.reduce((a, r) => a + r.value, 0) - N.yields[key]) < 1e6, `${key}: its industries add up to it`);
  for (const r of rows) assert.ok(r.value <= N.yields[key], `${key}: ${r.label} is a part, never more than the whole`);
  assert.equal(rep.breakdown.note, data.nation.yield_parts.note, `${key}: says how the parts relate to Gold`);
  // The leaderboards rank the yield itself, in total and per resident.
  const top = board(key, "abs", "metros")[0], city = cityById.get(top.ref);
  assert.equal(top.value, city.yields[key]);
  assert.ok(data.cities.every((c) => c.metro === false || !(c.yields[key] > top.value)), `${key}: the largest city leads`);
  const per = board(key, "rel", "metros")[0], pc = cityById.get(per.ref);
  assert.ok(Math.abs(per.value - pc.yields[key] / pc.population) < 1e-6);
}
assert.equal(board("science", "abs", "metros")[0].name, "Seoul");
assert.equal(board("culture", "abs", "metros")[0].name, "Seoul");
assert.equal(board("production", "abs", "metros")[0].name, "Hwaseong");

console.log("yieldReport: ok");
