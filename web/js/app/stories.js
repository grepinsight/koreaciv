// The starting points offered on the first screen: each is a comparison read out of the loaded data by a fixed rule,
// never a sentence written by hand. This file only finds the places and the numbers; app/start.js words and wires
// them. Nothing here touches the DOM, so web/dev/stories.test.mjs runs it against web/data with plain node.
//
//   risk      the 시군구 with the lowest and the highest extinction_risk (low is at risk)
//   income    ...the highest and the lowest income
//   vote      ...the widest lead each way in vote_margin
//   shops     the 시군구 with the most 학원 per 1,000 residents, beside the rate of all 시군구 together
// These four read the per-시군구 table (counties.json), not a lens's cells: several lenses are drawn per hex, and a
// hex is not a 시군구. The lens of the same id supplies the name and the number format, and is what the line opens.
//   specialty the city whose plate medallion (render/banners.js specialty) has the highest location quotient,
//             named by its strongest speciality in districts.json where it has one: 신안's mining and quarrying
//             jobs are salt works, and the district catalogue says so
//   wonder    the two wonders with the most visits (wonders.json metrics.visits)
//   moves     the pair of cities between which the most people moved in a year (flows.json, its first record)
import { specialty } from "../render/banners.js";

/** One column of counties.json as [{index into world.counties, v}], for the 시군구 that have a value. */
export function countyValues(world, counties, key) {
  const col = counties?.columns?.indexOf(key) ?? -1, id = counties?.columns?.indexOf("geoid") ?? -1;
  if (col < 0 || id < 0) return [];
  const indexOf = new Map((world.counties || []).map((c, k) => [c.geoid, k]));
  const out = [];
  for (const row of counties.rows || []) {
    const index = indexOf.get(row[id]), v = row[col];
    if (index != null && Number.isFinite(v)) out.push({ index, v });
  }
  return out;
}

const extremes = (rows) => {
  let lo = null, hi = null;
  for (const r of rows) {
    if (!lo || r.v < lo.v) lo = r;
    if (!hi || r.v > hi.v) hi = r;
  }
  return lo && hi && lo !== hi ? { lo, hi } : null;
};

// Lens stories: which end is named first.
const LENS_STORIES = [
  { id: "risk", lens: "extinction_risk", first: "lo" },
  { id: "income", lens: "income", first: "hi" },
  { id: "vote", lens: "vote_margin", first: "hi" },
];
// A rate per 1,000 residents: the lens that maps the count, and the columns of counties.json it is made of.
const RATE_STORY = { id: "shops", lens: "academies", rate: "academies_per_1000", count: "academies", people: "population" };

/**
 * The city's strongest named speciality in districts.json: {label, lq}, or null. A district row carries `sub` (the
 * speciality inside it that stands out most) and the catalogue names it.
 */
export function namedSpeciality(districts, cityId) {
  let best = null;
  for (const row of districts?.cities?.[cityId]?.districts || []) {
    const label = row.sub == null ? null : districts.catalog?.find((c) => c.id === row.id)?.sub?.[row.sub];
    if (label && Number.isFinite(row.sub_lq) && (!best || row.sub_lq > best.lq)) best = { label, lq: row.sub_lq };
  }
  return best;
}

/**
 * data: {world, cities, nation, lenses (the lens file), counties (counties.json or null), wonders (wonders.json or
 * null), districts (districts.json or null)}.
 * Returns the stories that the data can back, in display order:
 *   {id, kind: "lens", lens, a: {county, v}, b: {...}}   county = index into world.counties
 *   {id: "specialty", kind: "city", city, industry, lq, label}   label: the speciality's name, or null
 *   {id: "shops", kind: "rate", lens, unit, a: {county, v}, national}
 *   {id: "wonder", kind: "wonder", a: wonder, b: wonder, year}
 *   {id: "moves", kind: "flow", a: city, b: city, count, back, year}   the largest pair of flows.json
 */
export function computeStories({ world, cities, nation, lenses, counties, wonders, districts, flows }) {
  const out = [];
  const byId = new Map((lenses?.lenses || []).map((l) => [l.id, l]));
  const lensStory = (def) => {
    const lens = byId.get(def.lens);
    const x = lens && extremes(countyValues(world, counties, def.lens));
    if (!x) return;
    const [a, b] = def.first === "lo" ? [x.lo, x.hi] : [x.hi, x.lo];
    out.push({ id: def.id, kind: "lens", lens, a: { county: a.index, v: a.v }, b: { county: b.index, v: b.v } });
  };
  LENS_STORIES.slice(0, 2).forEach(lensStory);
  let best = null;
  for (const city of cities || []) {
    const s = specialty(city, nation);
    if (s && (!best || s.lq > best.lq)) best = { city, industry: s.key, lq: s.lq };
  }
  if (best) {
    // cities.json may carry the name itself (`speciality: {label, lq}`); until it does, districts.json supplies it.
    const named = best.city.speciality?.label ? best.city.speciality : namedSpeciality(districts, best.city.id);
    out.push({ id: "specialty", kind: "city", ...best, lq: named?.lq ?? best.lq, label: named?.label ?? null });
  }
  const rateLens = byId.get(RATE_STORY.lens);
  const rates = rateLens ? countyValues(world, counties, RATE_STORY.rate) : [];
  if (rates.length) {
    const sum = (key) => countyValues(world, counties, key).reduce((a, r) => a + r.v, 0);
    const people = sum(RATE_STORY.people);
    const top = rates.reduce((a, r) => (r.v > a.v ? r : a));
    const unit = counties.fields?.find((f) => f.key === RATE_STORY.rate)?.unit ?? "";
    if (people > 0) out.push({ id: RATE_STORY.id, kind: "rate", lens: rateLens, unit, a: { county: top.index, v: top.v }, national: (1000 * sum(RATE_STORY.count)) / people });
  }
  LENS_STORIES.slice(2).forEach(lensStory);
  const visited = (wonders?.wonders || []).filter((x) => Number.isFinite(x.metrics?.visits)).sort((p, q) => q.metrics.visits - p.metrics.visits);
  if (visited.length >= 2) out.push({ id: "wonder", kind: "wonder", a: visited[0], b: visited[1], year: visited[0].metrics.year ?? null });
  // flows.json lists its pairs largest first; a pair points the way more people went.
  const top = flows?.flows?.[0];
  const from = top && (cities || []).find((c) => c.id === top.from), to = top && (cities || []).find((c) => c.id === top.to);
  if (from && to) out.push({ id: "moves", kind: "flow", a: from, b: to, count: top.count, back: top.back, year: flows.year });
  return out;
}
