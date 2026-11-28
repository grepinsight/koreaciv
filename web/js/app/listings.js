// Listings: the page a category label or a rank figure opens. One builder, four kinds, all read out of the loaded
// data. Nothing here touches the DOM (web/dev/listings.test.mjs runs it with plain node); ui/listing.js draws it.
//
// A listing has an address, the value of `list=` in the URL hash:
//   badge.<district>.<sub or ->.<origin>   the cities that carry the same city-type badge (districts.json
//                                          cities[].badge; the label depends on the badge district's strongest
//                                          industry `sub`)
//   district.<district>.<origin>           the cities that have this district
//   specialty.<ksic>.<origin>              the cities with a district whose named industry (`sub`) is this one
//   rank.city.<key>.<origin>               every city ranked on `key`, in rank order
//   rank.state.<key>.<origin>              the same over the 시도
// <origin> is optional: the id of the place the listing was opened from (a city id, a 시도 code), marked in the rows.
// Category rows are sorted by `strength`, the district's jobs above the national norm, which districts.json
// carries as the measure a district is ordered by; a specialty listing by that industry's location quotient.
// The subway and migration listings have their own modules (transitListings.js, flowListings.js) with the same three
// functions; an address none of the kinds above claims is offered to them.
import * as transit from "./transitListings.js";
import * as flows from "./flowListings.js";
import { rankAddress } from "../ui/listingLinks.js";

const EXTRA = [transit, flows];
const extraOf = (spec) => EXTRA.find((m) => m.format(spec));

/** The optional data files a listing is built from (app.loadData names). */
export function listingData(spec) {
  if (!spec) return [];
  if (spec.kind === "rank") return [];
  return extraOf(spec)?.DATA ?? ["districts"];
}

const SEP = ".";

/** "badge.industrial_zone.30" → {kind, district, sub}; null when the text is not a listing address. */
export function parseListing(text) {
  const p = String(text || "").split(SEP);
  if (p[0] === "badge" && p[1]) return { kind: "badge", district: p[1], sub: p[2] && p[2] !== "-" ? p[2] : null, origin: p[3] || null };
  if (p[0] === "district" && p[1]) return { kind: "district", district: p[1], origin: p[2] || null };
  if (p[0] === "specialty" && p[1]) return { kind: "specialty", ksic: p[1], origin: p[2] || null };
  if (p[0] === "rank" && (p[1] === "city" || p[1] === "state") && p[2]) return { kind: "rank", set: p[1], key: p[2], origin: p[3] || null };
  for (const m of EXTRA) {
    const spec = m.parse(p);
    if (spec) return spec;
  }
  return null;
}

export function formatListing(s) {
  if (!s) return "";
  const from = s.origin ? [s.origin] : [];
  if (s.kind === "badge") return ["badge", s.district, s.sub || "-", ...from].join(SEP);
  if (s.kind === "district") return ["district", s.district, ...from].join(SEP);
  if (s.kind === "specialty") return ["specialty", s.ksic, ...from].join(SEP);
  if (s.kind === "rank") return rankAddress(s.set, s.key, s.origin);
  return extraOf(s)?.format(s) ?? "";
}

const catalogOf = (districts, id) => (districts?.catalog || []).find((c) => c.id === id) || null;

/** The `sub` that picks a city's badge label: its badge district's strongest industry when the catalog names it. */
export function badgeSub(districts, row) {
  const b = row?.badge;
  if (!b?.district) return null;
  const d = (row.districts || []).find((x) => x.id === b.district);
  const labels = catalogOf(districts, b.district)?.badge?.labels || {};
  return d?.sub && labels[d.sub] ? d.sub : null;
}

/** The address of the listing a city's badge opens, or null when it has no badge district. */
export function badgeListing(districts, cityId) {
  const row = districts?.cities?.[cityId];
  return row?.badge?.district ? formatListing({ kind: "badge", district: row.badge.district, sub: badgeSub(districts, row), origin: cityId }) : null;
}

// What a rank is computed on, per set: [value of the place, how the view formats it].
const RANKED = {
  population: [(p) => p.population, "people"],
  gdp: [(p) => p.gdp, "money"],
  gdp_per_capita: [(p) => (p.gdp != null && p.population ? p.gdp / p.population : null), "money"],
  growth: [(p) => p.growth, "signed"],
};
const rankedValue = (key) => RANKED[key] || [(p) => p.yields?.[key], "yield"];

function categoryRows(districts, cities, pick) {
  const rows = [];
  for (const city of cities || []) {
    const row = districts?.cities?.[city.id];
    const d = row && pick(row);
    if (d) rows.push({ place: "city", id: city.id, name: city.name, name_en: city.name_en, sub: city.full, cell: city.cell, footprint: city.footprint, d });
  }
  return rows;
}

/**
 * data: {cities, states, nation, districts}. Returns null when the address names nothing in the data, else
 *   {spec, kind, set ("city" | "state"), label, text (rule or description from the data, or null), vintage,
 *    measure ("strength" | "lq" | the rank key), format, rows: [{place, id, name, name_en, sub, value, lq?, rank?,
 *    here?, cell?, footprint?}], origin: index of the marked row or -1}
 * label, text and vintage are passed through as the data holds them (a string, or {en, ko} in a raw file).
 */
export function buildListing(spec, data) {
  if (!spec) return null;
  const extra = extraOf(spec);
  if (extra) return extra.build(spec, data);
  const { cities, states, nation, districts } = data;
  if (spec.kind === "rank") {
    const yields = nation?.yields || [];
    const y = yields.find((x) => x.key === spec.key);
    const [value, format] = rankedValue(spec.key);
    const pool = spec.set === "city"
      ? (cities || []).map((c) => ({ place: "city", id: c.id, name: c.name, name_en: c.name_en, sub: c.full, cell: c.cell, footprint: c.footprint, o: c }))
      : (states || []).map((s, index) => ({ place: "state", id: s.fips, index, name: s.name, name_en: s.name_en, sub: s.abbr, o: s }));
    const rows = pool.filter((r) => r.o.ranks?.[spec.key] != null)
      .map(({ o, ...r }) => ({ ...r, rank: o.ranks[spec.key], value: value(o), here: spec.origin != null && r.id === spec.origin }))
      .sort((a, b) => a.rank - b.rank);
    if (!rows.length) return null;
    return {
      spec, kind: "rank", ranked: true, set: spec.set, key: spec.key, yield: y || null, label: y ? y.label : null, text: y?.description ?? null,
      vintage: y || spec.key.startsWith("gdp") ? nation?.gdp_vintage ?? null : nation?.vintage ?? null,
      measure: spec.key, format, rows, origin: rows.findIndex((r) => r.here),
    };
  }
  const cat = spec.district ? catalogOf(districts, spec.district) : null;
  let rows, label, text, measure = "strength";
  if (spec.kind === "badge") {
    if (!cat) return null;
    rows = categoryRows(districts, cities, (row) => (row.badge?.district === spec.district && badgeSub(districts, row) === spec.sub
      ? row.districts.find((x) => x.id === spec.district) : null));
    label = (spec.sub && cat.badge?.labels?.[spec.sub]) || cat.badge?.label || cat.name;
    text = cat.description ?? null;
  } else if (spec.kind === "district") {
    if (!cat) return null;
    rows = categoryRows(districts, cities, (row) => (row.districts || []).find((x) => x.id === spec.district));
    label = cat.name;
    text = cat.description ?? null;
  } else if (spec.kind === "specialty") {
    rows = categoryRows(districts, cities, (row) => (row.districts || []).find((x) => x.sub === spec.ksic));
    const named = (districts?.catalog || []).map((c) => c.sub?.[spec.ksic]).find(Boolean);
    label = named || districts?.industries?.[spec.ksic]?.title || spec.ksic;
    text = null;
    measure = "lq";
  } else return null;
  if (!rows.length) return null;
  const by = measure === "lq" ? (r) => r.d.sub_lq ?? r.d.lq ?? 0 : (r) => r.d.strength ?? 0;
  rows = rows.map(({ d, ...r }) => ({ ...r, value: by({ d }), lq: measure === "lq" ? d.sub_lq ?? d.lq : spec.kind === "badge" && spec.sub ? d.sub_lq : d.lq, emp: d.emp }))
    .sort((a, b) => b.value - a.value)
    .map((r, k) => ({ ...r, rank: k + 1, here: spec.origin != null && r.id === spec.origin }));
  return {
    spec, kind: spec.kind, ranked: false, set: "city", label, text, rule: districts?.rule?.text ?? null, vintage: districts?.vintage ?? null,
    measure, format: measure === "lq" ? "lq" : "jobs", rows, origin: rows.findIndex((r) => r.here),
  };
}
