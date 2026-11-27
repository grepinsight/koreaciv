// The listing behind every category label and rank figure. Run: node web/dev/listings.test.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parseListing, formatListing, buildListing, badgeListing, badgeSub } from "../js/app/listings.js";

const load = (name) => JSON.parse(readFileSync(new URL(`../data/${name}.json`, import.meta.url), "utf8"));
const data = { cities: load("cities"), states: load("states"), nation: load("nation"), districts: load("districts") };
const build = (text) => buildListing(parseListing(text), data);
const ids = (l) => l.rows.map((r) => r.id);
const once = (l) => assert.equal(new Set(ids(l)).size, l.rows.length, "every member exactly once");
const descending = (l) => l.rows.every((r, k) => k === 0 || l.rows[k - 1].value >= r.value);

// The address round-trips.
for (const text of ["badge.industrial_zone.30", "badge.industrial_zone.30.31000", "district.harbor.26000", "specialty.30.31000", "badge.granary.-", "district.harbor", "specialty.30", "rank.city.population.31000", "rank.state.gold", "rank.city.growth"]) {
  assert.equal(formatListing(parseListing(text)), text);
}
assert.equal(parseListing("nonsense"), null);
assert.equal(parseListing("rank.planet.gold"), null);
assert.equal(build("district.no_such_district"), null, "an address that names nothing has no listing");

// 울산's badge: the motor cities, with 울산 among them.
const ulsan = badgeListing(data.districts, "31000");
assert.equal(ulsan, "badge.industrial_zone.30.31000");
const motor = build(ulsan);
assert.equal(motor.rows[motor.origin].id, "31000", "the city the badge was pressed on is marked");
once(motor);
assert.ok(descending(motor), "sorted by jobs above the national norm");
assert.equal(motor.measure, "strength");
assert.equal(motor.label.ko, "자동차 도시");
// Every city of the badge is in exactly one badge listing, and the listings cover every badged city.
const seen = new Map();
for (const c of data.cities) {
  const a = badgeListing(data.districts, c.id);
  if (!a) continue;
  const key = a.split(".").slice(0, 3).join(".");
  if (!seen.has(key)) seen.set(key, build(key));
  assert.ok(ids(seen.get(key)).includes(c.id), `${c.name} is in the listing its badge opens`);
}
assert.equal([...seen.values()].reduce((n, l) => n + l.rows.length, 0), data.cities.filter((c) => data.districts.cities[c.id]?.badge?.district).length);
const single = [...seen.values()].find((l) => l.rows.length === 1);
assert.ok(single && single.rows[0].rank === 1, "a category with one member still works");

// Districts and specialities.
const harbor = build("district.harbor");
once(harbor);
assert.ok(descending(harbor));
assert.equal(harbor.rows.length, data.cities.filter((c) => (data.districts.cities[c.id]?.districts || []).some((d) => d.id === "harbor")).length);
const cars = build("specialty.30");
once(cars);
assert.ok(descending(cars) && cars.measure === "lq", "a speciality is sorted by its location quotient");
assert.ok(cars.rows.every((r) => r.lq === r.value));

// Ranks: the whole set, in order, with the origin marked.
const pop = build("rank.city.population.31000");
assert.equal(pop.rows.length, data.cities.filter((c) => c.ranks?.population != null).length, "as many rows as the set");
assert.deepEqual(pop.rows.map((r) => r.rank), pop.rows.map((_, k) => k + 1));
assert.equal(pop.rows[pop.origin].id, "31000");
assert.equal(pop.rows.filter((r) => r.here).length, 1);
const perHead = build("rank.city.gdp_per_capita.31000");
assert.ok(perHead.rows.every((r, k) => k === 0 || perHead.rows[k - 1].value >= r.value), "the per-resident rank lists per-resident values");
const gold = build("rank.state.gold.41");
assert.equal(gold.rows.length, data.states.length);
assert.equal(gold.rows[gold.origin].name, "경기도");
assert.equal(gold.label.ko, "금");
assert.equal(build("rank.city.population").origin, -1, "no origin, no mark");
assert.equal(build("rank.city.no_such_measure"), null, "a measure nothing is ranked on has no listing, so no button");
assert.equal(badgeSub(data.districts, { badge: null }), null);
console.log(`listings: ${seen.size} badge listings, ${pop.rows.length} ranked cities, ${gold.rows.length} ranked 시도`);
