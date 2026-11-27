// The starting points come out of web/data by rule. Run: node web/dev/stories.test.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { computeStories, countyValues, namedSpeciality } from "../js/app/stories.js";

const load = (name) => JSON.parse(readFileSync(new URL(`../data/${name}.json`, import.meta.url), "utf8"));
import { createLensCatalogue } from "../js/lensData.js";
const catalogue = createLensCatalogue({ size: 0, landCells: () => [], load: () => Promise.reject(new Error("unused")) });
catalogue.adopt(load("lenses2"));
const data = { world: load("world"), cities: load("cities"), nation: load("nation"), lenses: catalogue.file, counties: load("counties"), wonders: load("wonders"), districts: load("districts"), flows: load("flows") };
const stories = computeStories(data);
const byId = new Map(stories.map((s) => [s.id, s]));

assert.deepEqual(stories.map((s) => s.id), ["risk", "income", "specialty", "shops", "vote", "wonder", "moves"], "seven stories, in display order");

for (const id of ["risk", "income", "vote"]) {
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
// The speciality is named by the district catalogue where the city has one there, with that speciality's own quotient.
const named = namedSpeciality(data.districts, sp.city.id);
if (named) {
  const labels = data.districts.catalog.flatMap((c) => Object.values(c.sub || {}));
  assert.ok(labels.includes(named.label), "the label is one of the catalogue's speciality names");
  // cities.json carries the same name itself now (`speciality`): its own copy of the text, so compared by content.
  assert.deepEqual(sp.label, named.label);
  assert.equal(sp.lq, named.lq);
  const rows = data.districts.cities[sp.city.id].districts.filter((r) => r.sub != null && Number.isFinite(r.sub_lq));
  assert.equal(named.lq, Math.max(...rows.map((r) => r.sub_lq)), "the strongest of the city's named specialities");
} else assert.equal(sp.label, null);
const plain = computeStories({ ...data, districts: null }).find((s) => s.id === "specialty");
assert.deepEqual(plain.label, sp.city.speciality?.label ?? null, "without districts.json the city's own speciality names it; a city without one is named by its industry section");
assert.equal(namedSpeciality({ catalog: [{ id: "z", sub: { "07": "Quarrying & salt", "30": "Cars" } }], cities: { x: { districts: [{ id: "z", sub: "30", sub_lq: 4 }, { id: "z", sub: "07", sub_lq: 225 }, { id: "q", sub: null }, { id: "z", sub: "99", sub_lq: 900 }] } } }, "x").label,
  "Quarrying & salt", "the highest quotient among the specialities the catalogue names");

const shops = byId.get("shops");
{
  const col = (k) => countyValues(data.world, data.counties, k);
  assert.equal(shops.a.v, Math.max(...col("academies_per_1000").map((r) => r.v)), "the 시군구 with the highest rate");
  const total = (k) => col(k).reduce((a, r) => a + r.v, 0);
  assert.ok(Math.abs(shops.national - (1000 * total("academies")) / total("population")) < 1e-9, "beside the rate of all 시군구 together");
  assert.ok(shops.a.v > shops.national && shops.national > 0);
  assert.equal(shops.lens.id, "academies");
}

const w = byId.get("wonder");
assert.ok(w.a.metrics.visits >= w.b.metrics.visits && w.a.name && w.b.name);
assert.equal(w.a.metrics.visits, Math.max(...data.wonders.wonders.map((x) => x.metrics?.visits ?? 0)));

const mv = byId.get("moves");
assert.equal(mv.count, Math.max(...data.flows.flows.map((f) => f.count)), "the pair with the most movers one way");
assert.ok(mv.count >= mv.back && mv.a.id === data.flows.flows[0].from && mv.b.id === data.flows.flows[0].to, "from the city more people left");
assert.ok(!computeStories({ ...data, flows: null }).some((s) => s.id === "moves"), "no flows.json, no moves line");

assert.deepEqual(computeStories({ world: data.world, cities: [], nation: data.nation, lenses: { lenses: [] }, counties: null, wonders: null }), [], "no data, no stories");
assert.deepEqual(computeStories({ ...data, counties: null }).map((s) => s.id), ["specialty", "wonder", "moves"], "without the 시군구 table the four comparisons are left out");
console.log(`stories: ${stories.length} starting points, each from the data`);
