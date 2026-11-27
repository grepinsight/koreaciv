// The subway layer's rules, against web/data. Run: node web/dev/transit.test.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { localize } from "../js/i18n.js";
import { prepareTransit, coveredLinks, uncoveredRail, linkKey, stationRadius, stationStyle, HOLLOW_R, hitStation, hitLine, lineSeries } from "../js/ext/transit/model.js";
import { parseListing, formatListing, buildListing, listingData } from "../js/app/listings.js";
import { ridersOnLine } from "../js/app/transitListings.js";

const load = (name) => localize(JSON.parse(readFileSync(new URL(`../data/${name}.json`, import.meta.url), "utf8")));
const transit = load("transit"), infra = load("infrastructure");
const model = prepareTransit(transit);

// --- shared track: the railway layer skips the links that carry only subway track ---------------------------------
const covered = coveredLinks(transit);
assert.equal(covered.size, transit.rail_links_covered.length, "one key per covered link");
const kept = uncoveredRail(infra.rail, covered);
const railKeys = new Set(infra.rail.map(([a, b]) => linkKey(a, b)));
const skipped = [...covered].filter((k) => railKeys.has(k)).length;
assert.ok(skipped > 0, "the covered links are railway links");
assert.equal(kept.length, infra.rail.length - skipped, "exactly the covered links are left out");
assert.ok(kept.every(([a, b]) => !covered.has(linkKey(a, b))), "no covered link is drawn");
assert.ok(kept.every((row) => infra.rail.includes(row)), "the rows that stay are untouched (class and all)");
assert.equal(linkKey(7, 3), linkKey(3, 7), "a link is the same from either end");
assert.equal(uncoveredRail(infra.rail, new Set()).length, infra.rail.length, "with the subway layer's file absent every link stays");

// --- station dots ---------------------------------------------------------------------------------------------------
const max = model.maxRiders;
assert.equal(max, Math.max(...transit.stations.map((s) => s.riders || 0)));
for (const Rpx of [27, 60, 150]) {
  const big = stationRadius(max, Rpx, max), quarter = stationRadius(max / 4, Rpx, max);
  assert.ok(Math.abs(quarter / big - 0.5) < 1e-9, `at ${Rpx} px a quarter of the riders is a quarter of the area`);
  assert.ok(stationRadius(9, Rpx, max) >= 1.9, "the smallest counted station still shows");
  assert.equal(stationRadius(null, Rpx, max), HOLLOW_R, "no figure: the fixed small ring, at every zoom");
  assert.ok(stationRadius(null, Rpx, max) > 0 && stationRadius(0, Rpx, max) > 0, "never drawn as nothing");
}
const none = transit.stations.filter((s) => s.riders == null);
assert.ok(none.length > 0 && none.every((s) => stationStyle(s) === "hollow"), "a station with no figure is hollow, whatever its lines");
assert.equal(stationStyle({ riders: 0, lines: [1] }), "plain", "a counted zero is a figure, not a missing one");
assert.equal(stationStyle({ riders: 10, lines: [1, 2] }), "transfer");
const gangnam = transit.stations.find((s) => s.name === "강남");
assert.equal(stationStyle(gangnam), "transfer");
assert.ok(gangnam.uncounted.length > 0, "강남's figure leaves a line out, and the data says which");

// --- hit tests ------------------------------------------------------------------------------------------------------
const s = 2.6, Rpx = 65;
assert.equal(hitStation(model, gangnam.x, gangnam.y, Rpx, s).st, gangnam);
assert.equal(hitStation(model, -500, -500, Rpx, s), null);
const line2 = model.lines.find((l) => l.line.id === "capital-2");
const p = line2.paths[0].pts;
assert.ok(hitLine(model, (p[0] + p[2]) / 2, (p[1] + p[3]) / 2, 0.5), "a point on a line's path hits a line");
assert.equal(hitLine(model, -500, -500, 3), null);
assert.equal(lineSeries(transit, line2.line).length, transit.years.length, "one point per year for a line open throughout");

// --- listings -------------------------------------------------------------------------------------------------------
for (const text of ["line.capital-2", "stations", "stations.11000", "stations.s5", "system.busan"]) {
  assert.equal(formatListing(parseListing(text)), text, `${text} round-trips`);
  assert.deepEqual(listingData(parseListing(text)), ["transit"]);
}
const data = { transit, cities: load("cities") };
const k2 = transit.lines.findIndex((l) => l.id === "capital-2");
const l2 = buildListing(parseListing("line.capital-2"), data);
assert.equal(l2.rows.length, transit.lines[k2].stations, "every station of the line, once");
assert.ok(l2.rows.every((r) => transit.stations[r.index].lines.includes(k2)));
assert.ok(l2.rows.every((r) => r.value === ridersOnLine(transit.stations[r.index], k2)), "the value is what the station books to this line");
const vals = l2.rows.filter((r) => r.value != null).map((r) => r.value);
assert.deepEqual(vals, [...vals].sort((a, b) => b - a), "busiest first");
assert.deepEqual(l2.rows.map((r) => r.rank), l2.rows.map((_, i) => i + 1));
assert.equal(l2.layer, "subway");
assert.equal(l2.focus.line, k2);

const uncounted = buildListing(parseListing("line.capital-sinbundang"), data);
assert.ok(uncounted.rows.length > 0 && uncounted.rows.every((r) => r.value == null), "a line no file covers lists its stations without a figure, not as zeros");

const all = buildListing(parseListing("stations.11000"), data);
assert.equal(all.rows.length, transit.stations.filter((x) => x.riders != null).length, "the ranking holds the stations with a figure");
assert.equal(all.rows[0].value, max);
assert.ok(all.rows.filter((r) => r.here).every((r) => transit.stations[r.index].cbsa === "11000") && all.rows.some((r) => r.here), "the city's stations are marked");
assert.equal(buildListing(parseListing("stations.s5"), data).rows.filter((r) => r.here).length, transit.stations[5].riders == null ? 0 : 1);

const busan = buildListing(parseListing("system.busan"), data);
const sys = transit.systems.find((x) => x.id === "busan");
assert.equal(busan.rows.length, sys.lines.length);
assert.ok(busan.rows.every((r) => r.list === `line.${r.id}`), "a line row opens that line's stations");
assert.equal(buildListing(parseListing("line.nowhere"), data), null);
assert.equal(buildListing(parseListing("line.capital-2"), { transit: null }), null, "no file, no listing");

console.log(`transit: ${skipped} covered rail links skipped, ${none.length} hollow stations, ${l2.rows.length} stations on 2호선, ${all.rows.length} ranked`);
