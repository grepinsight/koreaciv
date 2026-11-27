// The starting points offered on the first screen: each is a comparison read out of the loaded data by a fixed rule,
// never a sentence written by hand. This file only finds the places and the numbers; app/start.js words and wires
// them. Nothing here touches the DOM, so web/dev/stories.test.mjs runs it against web/data with plain node.
//
//   risk      the 시군구 with the lowest and the highest value of the extinction_risk lens (low is at risk)
//   income    ...the highest and the lowest of the income lens
//   age       ...the lowest and the highest share aged 65+ (the elderly lens)
//   vote      ...the widest lead each way in the vote_margin lens
//   specialty the city whose plate medallion (render/banners.js specialty) has the highest location quotient
//   wonder    the two wonders with the most visits (wonders.json metrics.visits)
import { specialty } from "../render/banners.js";

/** One value per 시군구 from a lens's per-cell values: [{index, cell, v}] for the 시군구 that own a hex with a value. */
export function countyValues(world, lens) {
  const seen = new Map();
  const county = world.county || [];
  for (let i = 0; i < county.length; i++) {
    const c = county[i], v = lens.values[i];
    if (c >= 0 && Number.isFinite(v) && !seen.has(c)) seen.set(c, { index: c, cell: i, v });
  }
  return [...seen.values()];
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
  { id: "age", lens: "elderly", first: "lo" },
  { id: "vote", lens: "vote_margin", first: "hi" },
];

/**
 * data: {world, cities, nation, lenses (the lenses.json object), wonders (wonders.json or null)}.
 * Returns the stories that the data can back, in display order:
 *   {id, kind: "lens", lens, a: {county, cell, v}, b: {...}}   county = index into world.counties
 *   {id: "specialty", kind: "city", city, industry, lq}
 *   {id: "wonder", kind: "wonder", a: wonder, b: wonder, year}
 */
export function computeStories({ world, cities, nation, lenses, wonders }) {
  const out = [];
  const byId = new Map((lenses?.lenses || []).map((l) => [l.id, l]));
  const lensStory = (def) => {
    const lens = byId.get(def.lens);
    const x = lens && extremes(countyValues(world, lens));
    if (!x) return;
    const [a, b] = def.first === "lo" ? [x.lo, x.hi] : [x.hi, x.lo];
    out.push({ id: def.id, kind: "lens", lens, a: { county: a.index, cell: a.cell, v: a.v }, b: { county: b.index, cell: b.cell, v: b.v } });
  };
  LENS_STORIES.slice(0, 2).forEach(lensStory);
  let best = null;
  for (const city of cities || []) {
    const s = specialty(city, nation);
    if (s && (!best || s.lq > best.lq)) best = { city, industry: s.key, lq: s.lq };
  }
  if (best) out.push({ id: "specialty", kind: "city", ...best });
  LENS_STORIES.slice(2).forEach(lensStory);
  const visited = (wonders?.wonders || []).filter((x) => Number.isFinite(x.metrics?.visits)).sort((p, q) => q.metrics.visits - p.metrics.visits);
  if (visited.length >= 2) out.push({ id: "wonder", kind: "wonder", a: visited[0], b: visited[1], year: visited[0].metrics.year ?? null });
  return out;
}
