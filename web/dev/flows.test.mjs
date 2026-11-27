// The migration layer's rules, against web/data. Run: node web/dev/flows.test.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { localize } from "../js/i18n.js";
import { pickArcs, selectedArcs, cityPartners, layoutArcs, directionStrength, arcWidth, arcPoint, arcDistance, statePartners, netSeries, ringStory, VIEW_LIMIT } from "../js/ext/flows/model.js";
import { parseListing, formatListing, buildListing, listingData } from "../js/app/listings.js";

const load = (name) => localize(JSON.parse(readFileSync(new URL(`../data/${name}.json`, import.meta.url), "utf8")));
const flows = load("flows"), cities = load("cities");
const pos = new Map(cities.map((c) => [c.id, [c.x, c.y]]));
const SEOUL = "11000", BUSAN = "26000", INCHEON = "28000";

// --- which arcs a view draws ----------------------------------------------------------------------------------------
const home = pickArcs(flows, { home: true, pos });
assert.equal(home.length, flows.home_rank, "the whole-country view draws the records up to home_rank");
assert.ok(home.every((f) => f.rank <= flows.home_rank));
assert.deepEqual(pickArcs(flows, { home: true, view: { x0: 0, y0: 0, x1: 1, y1: 1 }, pos }), home, "at home the set does not depend on the viewport");

// A view around the capital region: 서울 and its ring inside, 부산 far outside.
const [sx, sy] = pos.get(SEOUL);
const view = { x0: sx - 400, y0: sy - 350, x1: sx + 400, y1: sy + 350 };
const inside = (id) => { const [x, y] = pos.get(id); return x >= view.x0 && x <= view.x1 && y >= view.y0 && y <= view.y1; };
const near = pickArcs(flows, { view, pos });
assert.ok(near.length > 0 && near.length <= VIEW_LIMIT);
assert.ok(near.every((f) => inside(f.from) && inside(f.to)), "both ends in view: no arc leaves the screen");
assert.ok(!inside(BUSAN) && !near.some((f) => f.from === BUSAN || f.to === BUSAN), "the long arc to 부산 is not drawn here");
const both = flows.flows.filter((f) => inside(f.from) && inside(f.to));
assert.deepEqual(near, both.slice(0, VIEW_LIMIT), "the largest pairs first");
assert.deepEqual(pickArcs(flows, { pos }), [], "no view, nothing to draw");
assert.deepEqual(pickArcs(null, { home: true, pos }), []);

// A selected city: its own arcs take over, whatever the view.
const own = pickArcs(flows, { selected: SEOUL, home: true, view, pos });
const c = flows.cities[SEOUL];
const partners = new Set([...c.to, ...c.from].map((r) => r[0]));
assert.equal(own.length, partners.size, "one arc per partner in its two lists");
assert.ok(own.length <= 10 && own.every((a) => a.from === SEOUL || a.to === SEOUL));
assert.ok(own.some((a) => a.to === BUSAN || a.from === BUSAN), "a partner outside the view is still drawn for a selected city");
for (const a of own) {
  const other = a.from === SEOUL ? a.to : a.from;
  const row = c.to.find((r) => r[0] === other), back = c.from.find((r) => r[0] === other);
  const out = row ? row[1] : back[2], inn = row ? row[2] : back[1];
  assert.equal(a.count, Math.max(out, inn));
  assert.equal(a.back, Math.min(out, inn));
  assert.equal(a.net, a.count - a.back);
  assert.equal(a.from, out >= inn ? SEOUL : other, "the arc points the way more people went");
}
// A city no pair touches still has arcs from its own lists.
const lonely = cities.find((x) => flows.cities[x.id] && !flows.flows.some((f) => f.from === x.id || f.to === x.id));
assert.ok(lonely && selectedArcs(flows, lonely.id).length > 0, "a small city draws arcs from its partner lists");

// --- partners -------------------------------------------------------------------------------------------------------
const ps = cityPartners(flows, SEOUL);
const inc = ps.find((x) => x.id === INCHEON);
assert.deepEqual([inc.out, inc.in, inc.net], [c.to[0][1], c.to[0][2], c.to[0][2] - c.to[0][1]]);
assert.equal(new Set(ps.map((x) => x.id)).size, ps.length, "each partner once");
assert.ok(ps.length >= flows.flows.filter((f) => f.from === SEOUL || f.to === SEOUL).length);

// --- direction, width, geometry -------------------------------------------------------------------------------------
const first = flows.flows[0];
assert.ok(directionStrength(first.net, first.count) > 0.5, "서울 to 인천 is a drain: the direction shows");
assert.equal(directionStrength(763, 20083), 0, "서울 to 용인 is an exchange: no direction cue");
assert.equal(directionStrength(0, 0), 0);
assert.ok(Math.abs(arcWidth(first.count / 4, 5, first.count) / arcWidth(first.count, 5, first.count) - 0.5) < 1e-9, "width by the square root of the count");
const laid = layoutArcs(home, pos);
assert.equal(laid.length, home.length);
const intoSeoul = laid.filter((a) => a.from === SEOUL || a.to === SEOUL);
assert.ok(new Set(intoSeoul.map((a) => a.bow)).size > 1, "arcs that leave a hub side by side bend by different amounts");
assert.ok(laid.every((a) => a.bow > 0 && a.bow <= 0.42));
const a0 = laid[0];
assert.deepEqual(arcPoint(a0, 0).slice(0, 2), pos.get(a0.from));
assert.deepEqual(arcPoint(a0, 1).slice(0, 2).map((v) => +v.toFixed(6)), pos.get(a0.to).map((v) => +v.toFixed(6)));
const mid = arcPoint(a0, 0.5);
assert.ok(arcDistance(a0, mid[0], mid[1]) < 1, "a point on the arc is on the arc");

// --- 시도 and series -------------------------------------------------------------------------------------------------
const st = statePartners(flows, "11");
const i = flows.states.order.indexOf("11");
assert.equal(st.within, flows.states.matrix[i][i]);
assert.equal(st.departures, flows.states.matrix[i].reduce((sum, v, j) => sum + (j === i ? 0 : v), 0));
assert.ok(st.partners.length === 5 && st.partners.every((p) => p.code !== "11"));
assert.equal(statePartners(flows, "99"), null);
assert.equal(netSeries(flows, SEOUL).at(-1).value, c.net, "the series ends on the year's net migration");

// --- listings -------------------------------------------------------------------------------------------------------
for (const text of ["moves.to.11000", "moves.from.11000", "migration.rate", "migration.net.26000", "flows.count", "flows.net"]) {
  assert.equal(formatListing(parseListing(text)), text, `${text} round-trips`);
  assert.deepEqual(listingData(parseListing(text)), ["flows"]);
}
const data = { flows, cities };
const to = buildListing(parseListing("moves.to.11000"), data);
assert.deepEqual(to.rows.slice(0, 5).map((r) => [r.id, r.value, r.back]), c.to.map((r) => [...r]), "the first five are the file's own top destinations");
assert.ok(to.rows.length > 5, "and the pairs carry the list further");
assert.deepEqual(to.rows.map((r) => r.value), [...to.rows.map((r) => r.value)].sort((a, b) => b - a));
assert.equal(to.select, SEOUL);
const from = buildListing(parseListing("moves.from.11000"), data);
assert.deepEqual(from.rows.slice(0, 5).map((r) => [r.id, r.value, r.back]), c.from.map((r) => [...r]));
const rate = buildListing(parseListing("migration.rate.11000"), data);
assert.equal(rate.rows.length, Object.keys(flows.cities).length);
assert.equal(rate.rows[rate.origin].id, SEOUL);
assert.equal(rate.rows[0].value, Math.max(...Object.values(flows.cities).map((x) => x.net_rate)));
const pairs = buildListing(parseListing("flows.count"), data);
assert.equal(pairs.rows.length, flows.flows.length);
assert.deepEqual([pairs.rows[0].from, pairs.rows[0].to, pairs.rows[0].value, pairs.rows[0].back], [first.from, first.to, first.count, first.back]);
assert.equal(buildListing(parseListing("flows.net"), data).rows[0].value, Math.max(...flows.flows.map((f) => f.net)));
assert.equal(buildListing(parseListing("moves.to.00000"), data), null);
assert.equal(buildListing(parseListing("flows.count"), { flows: null, cities }), null, "no file, no listing");

// --- the whole-country headline: the 시도 losing most people and the two it loses them to ---------------------------------
{
  const ring = ringStory(flows);
  const o = flows.states.order, m = flows.states.matrix;
  const i = o.indexOf(ring.from);
  const loss = (k) => o.reduce((n, _, j) => (j === k ? n : n + m[k][j] - m[j][k]), 0);
  assert.equal(loss(i), Math.max(...o.map((_, k) => loss(k))), "the 시도 with the largest net loss");
  assert.deepEqual([ring.from, [...ring.to].sort()], ["11", ["28", "41"]], "in this file: 서울, to 경기 and 인천");
  assert.equal(ring.out, m[i][o.indexOf("41")] + m[i][o.indexOf("28")]);
  assert.equal(ring.net, ring.out - ring.in);
  assert.ok(ring.net > 0);
  assert.equal(ringStory({ states: { order: ["a", "b"], matrix: [[0, 5], [5, 0]] } }), null, "nobody lost anyone: no headline");
  assert.equal(ringStory(null), null);
  // At the whole-country view the arcs between two cities of that region are left to the mark.
  const region = new Set(cities.filter((c) => ["서울", "경기", "인천"].includes(c.states?.[0])).map((c) => c.id));
  const far = pickArcs(flows, { home: true, pos, summarised: region });
  assert.ok(far.length > 0 && far.length < home.length);
  assert.ok(far.every((f) => !(region.has(f.from) && region.has(f.to))), "no arc inside the summarised region");
  assert.deepEqual(far, home.filter((f) => !(region.has(f.from) && region.has(f.to))), "and every other home arc stays");
}

console.log(`flows: ${home.length} arcs at home, ${near.length} in the capital-region view, ${own.length} for a selected city, ${to.rows.length} destinations listed for 서울`);
