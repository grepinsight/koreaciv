// The lens catalogue: decoding, values on demand, group order, search, round ticks. Run: node web/dev/lensData.test.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createLensCatalogue, expandValues, groupLenses, dockLenses, logTicks, lensStats, isNone } from "../js/lensData.js";
import { localize, setLang } from "../js/i18n.js";

const bi = (en, ko) => ({ en, ko });
const fixture = () => ({
  vintage: bi("Dec 2025", "2025년 12월"),
  groups: [{ id: "shops", name: bi("Shops", "가게") }, { id: "people", name: bi("People", "인구") }, { id: "empty", name: bi("Empty", "빈 묶음") }],
  cells: [1, 3, 4, 7],
  lenses: [
    { id: "density", group: "people", name: bi("Population", "인구"), icon: "l-people", emoji: "👥", format: "int", scale: "log", domain: [5, 6800], factor: 100, values: [120345, null, 87, 0] },
    { id: "academies", group: "shops", name: bi("Cram schools", "학원"), icon: "l-amenities", emoji: "📚", format: "int", scale: "log", domain: [1, 2000], factor: 1, values: [0, 12, 2000, 0] },
    { id: "cafes", group: "shops", name: bi("Cafés", "카페"), icon: "l-amenities", emoji: "☕", format: "int", scale: "log", domain: [1, 2200], factor: 1, values: [3, 0, 0, 1] },
    { id: "tides", group: "sea", name: bi("Tides", "조석"), icon: "l-tides", emoji: "🌊", format: "pct", scale: "linear", domain: [0, 1], factor: 10000, values: [2500, 10000, null, 0] },
  ],
});
const make = (opts = {}) => createLensCatalogue({ size: 9, landCells: () => [1, 3, 4, 7], load: () => Promise.reject(new Error("no fetch in this test")), localize, ...opts });

// --- the decoder ---------------------------------------------------------------------------------------------------
assert.deepEqual(expandValues([1, 3, 4, 7], [120345, null, 87, 0], 100, 9), [null, 1203.45, null, null, 0.87, null, null, 0, null],
  "values land on their cells divided by the factor; null stays null, 0 stays 0, every other cell is null");
assert.deepEqual(expandValues([0, 2], [5, 7], undefined, 3), [5, null, 7], "a missing factor is 1");
assert.throws(() => expandValues([1, 3], [1], 1, 9), /expected 2 entries, got 1/, "a values list that does not match the cells is refused");

// --- the compact file: nothing is expanded until a lens is asked for -------------------------------------------------
{
  const cat = make();
  assert.equal(cat.adopt(fixture()), 4);
  const density = cat.byId.get("density");
  assert.equal(cat.ready(density), false, "a lens is not ready before it is asked for");
  assert.equal(density.values, undefined);
  assert.equal(await cat.ensure(density), density);
  assert.deepEqual(density.values, [null, 1203.45, null, null, 0.87, null, null, 0, null]);
  assert.equal(cat.ready(density), true);
  assert.equal(cat.file.lenses.length, 4, "the file object handed out before the catalogue arrived is filled in place");
  setLang("ko");
  assert.equal(density.name, "인구");
  assert.equal(cat.file.vintage, "2025년 12월");
  setLang("en");
  assert.equal(density.name, "Population", "names follow the language");
}

// --- the index file: values come from the file a lens names, once -----------------------------------------------------
{
  const raw = fixture();
  const parts = {};
  for (const l of raw.lenses) {
    parts[`lenses/${l.id}.json`] = { id: l.id, factor: l.factor, values: l.values };
    delete l.values;
    delete l.factor;
    l.file = `lenses/${l.id}.json`;
  }
  delete raw.cells; // an index may leave the cells to the map: its land cells, ascending
  const asked = [];
  let fail = true;
  const cat = make({ load: (path) => { asked.push(path); return fail ? Promise.reject(new Error("offline")) : Promise.resolve(structuredClone(parts[path])); } });
  cat.adopt(raw);
  const tides = cat.byId.get("tides");
  await assert.rejects(cat.ensure(tides), /offline/, "a failed fetch rejects");
  fail = false;
  const [a, b] = await Promise.all([cat.ensure(tides), cat.ensure(tides)]);
  assert.equal(a, b);
  assert.deepEqual(asked, ["lenses/tides.json", "lenses/tides.json"], "one request after the failed one, shared by both callers");
  assert.deepEqual(tides.values, [null, 0.25, null, 1, null, null, null, 0, null], "the part's own factor decodes it");
  await cat.ensure(tides);
  assert.equal(asked.length, 2, "a ready lens is not fetched again");
  const evil = { id: "evil", file: "../../secrets.json" };
  await assert.rejects(cat.ensure(evil), /no values and no file/, "a path that leaves data/ is not requested");
  assert.equal(asked.length, 2);
  const made = { id: "adv", values: [1, 2, 3] };
  assert.equal(await cat.ensure(made), made, "a lens built in the browser is ready as it is");
}

// --- the full form (one value per map cell, no `cells`) --------------------------------------------------------------
{
  const cat = make();
  cat.adopt({ groups: [], lenses: [{ id: "old", group: "g", name: "Old", values: [null, 1, null, 2, 3, null, null, 4, null] }] });
  assert.equal(cat.ready(cat.byId.get("old")), true);
}

// --- groups ----------------------------------------------------------------------------------------------------------
{
  const cat = make();
  cat.adopt(fixture());
  setLang("ko");
  const groups = groupLenses(cat.file);
  assert.deepEqual(groups.map((g) => g.id), ["shops", "people", "sea"],
    "the file's group order; a group only a lens names goes last; a group without lenses is left out");
  assert.deepEqual(groups.map((g) => g.name), ["가게", "인구", "sea"]);
  assert.deepEqual(groups[0].lenses.map((l) => l.id), ["academies", "cafes"], "lenses keep the file's order inside a group");
  assert.deepEqual(groupLenses(null), []);

  // --- search --------------------------------------------------------------------------------------------------------
  const ids = (q) => cat.search(q).map((l) => l.id);
  assert.deepEqual(ids("학원"), ["academies"], "by Korean name");
  assert.deepEqual(ids("학"), ["academies"], "by the start of it");
  assert.deepEqual(ids("cram"), ["academies"], "by English name while the page is Korean");
  assert.deepEqual(ids("Caf"), ["cafes"], "accents and case do not matter");
  assert.deepEqual(ids("ㅎㅇ"), ["academies"], "by 초성");
  assert.deepEqual(ids("ㅇㄱ"), ["density"]);
  assert.deepEqual(ids("ㅋ"), ["cafes"]);
  assert.deepEqual(ids("가게"), ["academies", "cafes"], "a group's name finds its lenses, in the file's order");
  assert.deepEqual(ids("shops"), ["academies", "cafes"]);
  assert.deepEqual(ids("인구"), ["density"]);
  assert.deepEqual(ids(""), []);
  assert.deepEqual(ids("zzz"), []);
  setLang("en");
  assert.deepEqual(ids("학원"), ["academies"], "and by Korean name while the page is English");

  // --- icons: a lens's own drawing first, a borrowed icon only for the first lens that names it ----------------------
  assert.deepEqual(cat.byId.get("academies").icons, ["l-academies", "l-amenities"]);
  assert.deepEqual(cat.byId.get("cafes").icons, ["l-cafes"]);

  // --- the dock ------------------------------------------------------------------------------------------------------
  assert.deepEqual(dockLenses(cat.byId, null, ["density", "gone", "cafes"], 5), ["density", "cafes"], "a default the data lacks is skipped");
  assert.deepEqual(dockLenses(cat.byId, ["tides", "removed"], ["density", "tides", "cafes"], 3), ["tides", "density", "cafes"], "used lenses first, then the defaults");
  assert.deepEqual(dockLenses(cat.byId, ["tides"], ["density", "academies", "cafes"], 2), ["tides", "density"]);
}

// --- round ticks on a log scale --------------------------------------------------------------------------------------
const tickValues = (domain) => logTicks({ scale: "log", domain })?.map((x) => x.v) ?? null;
assert.deepEqual(tickValues([1, 2000]), [1, 10, 100, 1000], "a count from 1 to 2,000 reads in powers of ten");
assert.deepEqual(tickValues([1, 390]), [1, 10, 100]);
assert.deepEqual(tickValues([5, 6800]), [10, 100, 1000]);
assert.deepEqual(tickValues([0.5, 50]), [0.5, 1, 2, 5, 10, 20, 50], "two decades fall back to 1-2-5");
assert.equal(tickValues([25e6, 110e6]), null, "too narrow for three round ticks: the caller keeps even spacing");
assert.equal(logTicks({ scale: "linear", domain: [0, 1] }), null);
{
  const ticks = logTicks({ scale: "log", domain: [1, 2000] });
  assert.equal(ticks[0].t, 0);
  assert.ok(Math.abs(ticks[1].t - Math.log(10) / Math.log(2000)) < 1e-12, "each tick sits at its own place on the log ramp");
  for (let k = 1; k < ticks.length; k++) assert.ok(ticks[k].t - ticks[k - 1].t >= 0.12, "labels keep their distance");
}

// --- what a lens's values look like ----------------------------------------------------------------------------------
{
  const owner = [-1, 0, -1, 0, 0, -1, -1, 0, -1];
  const cat = make();
  cat.adopt(fixture());
  const shop = await cat.ensure(cat.byId.get("academies"));
  assert.deepEqual(lensStats(shop, owner, null), { n: 4, nulls: 0, none: 2, beyond: 0, basis: "hex" });
  assert.equal(isNone(shop, 0), true);
  assert.equal(isNone(shop, 1), false);
  assert.equal(isNone({ scale: "linear" }, 0), false, "zero is a value on a linear scale");
  const tides = await cat.ensure(cat.byId.get("tides"));
  assert.equal(lensStats(tides, owner, null).nulls, 1);
  assert.equal(lensStats({ ...tides, basis: "county" }, owner, null).basis, "county", "the file's own `basis` wins");
}

// --- the real file: which lenses show a 시군구's figure, and that the catalogue decodes every lens --------------------
{
  const load = (name) => JSON.parse(readFileSync(new URL(`../data/${name}.json`, import.meta.url), "utf8"));
  const world = load("world"), raw = load("lenses2");
  const land = [];
  world.owner.forEach((o, i) => { if (o >= 0) land.push(i); });
  const cat = createLensCatalogue({ size: world.owner.length, landCells: () => land, load: (p) => Promise.resolve(load(p.replace(/\.json$/, ""))), localize });
  cat.adopt(raw);
  assert.ok(cat.file.lenses.length >= 26);
  const basis = {};
  for (const lens of cat.file.lenses) {
    await cat.ensure(lens);
    assert.equal(lens.values.length, world.owner.length, `${lens.id}: one value per map cell`);
    assert.ok(lens.values.every((v, i) => v === null || world.owner[i] >= 0), `${lens.id}: values only on land`);
    const stats = lensStats(lens, world.owner, world.county);
    basis[lens.id] = stats.basis;
    assert.equal(stats.own instanceof Map, stats.basis === "county", `${lens.id}: a 시군구 lens knows each 시군구's own figure`);
    if (lens.id === "income") {
      // Most hexes of a rural 군 hold its own figure; a hex across a border holds another value, and the tooltip
      // must not name that hex's figure as the 군's.
      const own = stats.own;
      assert.ok(own.size > 100, "the own figure of most 시군구 is known");
      let pure = 0, blended = 0;
      world.county.forEach((c, i) => { if (c >= 0 && own.has(c) && lens.values[i] != null) (lens.values[i] === own.get(c) ? pure++ : blended++); });
      assert.ok(pure > blended && blended > 0, `some hexes are means across a border (${blended}), most are not (${pure})`);
    }
  }
  // The contract (docs/DATA_CONTRACTS.md, lenses.json): these use the hex's own people, shops or land.
  for (const id of ["density", "elderly", "extinction_risk", "forest", "academies", "cafes", "subway_distance"]) {
    if (id in basis) assert.equal(basis[id], "hex", `${id} is a figure of the hex`);
  }
  // religion is a census table by 시군구; before the file said so (`basis`), the inference took its few categories for a hex figure.
  for (const id of ["income", "growth", "vote_margin", "turnout", "bachelors", "religion"]) {
    if (id in basis) assert.equal(basis[id], "county", `${id} is a 시군구's figure`);
  }
}

console.log("lensData: ok");
