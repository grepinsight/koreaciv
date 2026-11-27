// Run with: node web/dev/yieldReport.test.mjs
// The top-bar reports on the real web/data files: what they rank, and what they leave out.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { buildReport, statDefs } from "../js/ui/yieldReport.js";
import { localize } from "../js/i18n.js";

// The files are read the way the app reads them: a {en, ko} field arrives as the current language's string.
const load = (name) => localize(JSON.parse(readFileSync(new URL(`../data/${name}.json`, import.meta.url), "utf8")));
const data = { nation: load("nation"), states: load("states"), cities: load("cities"), lenses: [] };
const cityById = new Map(data.cities.map((c) => [c.id, c]));
const board = (key, mode, tab) => buildReport(key, data).boards.modes.find((m) => m.id === mode)[tab];

// No labour-force table is built, so the unemployment stat is left out instead of showing a dash.
assert.deepEqual(statDefs(data.nation).map((d) => d.key), ["population", "food", "production", "gold", "science", "culture"]);
assert.equal(statDefs({ ...data.nation, nation: { ...data.nation.nation, unemployment: 0.03 } }).at(-1).key, "unemployment");

// Each yield cites the table its numbers come from.
const source = Object.fromEntries(statDefs(data.nation).map((d) => [d.key, d.source]));
assert.match(source.gold, /DT_1C91/);
assert.match(source.food, /DT_1AG25204/);
assert.match(source.production, /DT_118N_SAUPM78/);
assert.match(source.population, /주민등록/);

// Gold: won, 서울 first among cities, and every ranked city is a 시 or a metropolitan city (a 군 is not ranked).
const gold = buildReport("gold", data);
assert.match(gold.totalText, /^₩[\d,]+조$/);
assert.equal(board("gold", "abs", "metros")[0].name, "서울");
assert.equal(board("gold", "abs", "states")[0].name, "경기도");
for (const key of ["gold", "food", "production", "population"]) {
  for (const row of board(key, "abs", "metros")) assert.notEqual(cityById.get(row.ref).metro, false, `${key}: ${row.name}`);
}
assert.equal(gold.breakdown.groups[0].rows[0].label, "Manufacturing");

// Food is counted per resident (farm-household members), not as a share of the jobs at establishments.
const food = buildReport("food", data);
assert.ok(!food.context.some((line) => /jobs at establishments/.test(line)), food.context.join(" | "));
assert.deepEqual(food.breakdown.groups[0].rows.map((r) => r.label), ["Farming", "Forestry", "Fishing"]);
const top = board("food", "rel", "metros")[0];
const city = cityById.get(top.ref);
const national = data.nation.nation.yields.food / data.nation.nation.population;
assert.ok(Math.abs(top.value - city.yields.food / city.population / national) < 1e-9);
assert.match(top.sub, /per 1,000 residents/);
assert.ok(top.sub.startsWith(city.states[0]), "the 시도 stays beside the city's name");

// Production is a share of jobs, and industrial cities lead it.
const production = buildReport("production", data);
assert.ok(production.context.some((line) => /of the .* jobs at establishments/.test(line)));
assert.ok(board("production", "rel", "metros").slice(0, 3).some((r) => ["아산", "구미", "화성"].includes(r.name)));

console.log("yieldReport: ok");
