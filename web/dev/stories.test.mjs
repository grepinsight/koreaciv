// The starting points come out of web/data by rule. Run: node web/dev/stories.test.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { computeStories, countyValues } from "../js/app/stories.js";

const load = (name) => JSON.parse(readFileSync(new URL(`../data/${name}.json`, import.meta.url), "utf8"));
const data = { world: load("world"), cities: load("cities"), nation: load("nation"), lenses: load("lenses"), counties: load("counties"), wonders: load("wonders") };
const stories = computeStories(data);
const byId = new Map(stories.map((s) => [s.id, s]));

assert.deepEqual(stories.map((s) => s.id), ["risk", "income", "specialty", "age", "vote", "wonder"], "six stories, in display order");

for (const id of ["risk", "income", "age", "vote"]) {
  const s = byId.get(id);
  const all = countyValues(data.world, data.counties, s.lens.id).map((r) => r.v);
  assert.ok(all.length > 200, `${id}: one value per 시군구`);
  const [lo, hi] = [Math.min(...all), Math.max(...all)];
  assert.deepEqual([s.a.v, s.b.v].sort((p, q) => p - q), [lo, hi], `${id} names the two ends of its column`);
  assert.notEqual(s.a.county, s.b.county);
  for (const end of [s.a, s.b]) assert.ok(data.world.counties[end.county]?.name, `${id}: a named 시군구`);
}
assert.ok(byId.get("risk").a.v < byId.get("risk").b.v, "risk names the place most at risk first (the low end)");
assert.ok(byId.get("income").a.v > byId.get("income").b.v, "income names the highest first");
assert.ok(byId.get("vote").a.v > 0 && byId.get("vote").b.v < 0, "the vote story has a lead each way");

const sp = byId.get("specialty");
assert.ok(sp.city.name && sp.lq > 1.15 && data.nation.industries[sp.industry], "a city, its industry and a quotient over the plate's floor");

const w = byId.get("wonder");
assert.ok(w.a.metrics.visits >= w.b.metrics.visits && w.a.name && w.b.name);
assert.equal(w.a.metrics.visits, Math.max(...data.wonders.wonders.map((x) => x.metrics?.visits ?? 0)));

assert.deepEqual(computeStories({ world: data.world, cities: [], nation: data.nation, lenses: { lenses: [] }, counties: null, wonders: null }), [], "no data, no stories");
assert.deepEqual(computeStories({ ...data, counties: null }).map((s) => s.id), ["specialty", "wonder"], "without the 시군구 table the four comparisons are left out");
console.log(`stories: ${stories.length} starting points, each from the data`);
