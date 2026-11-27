// The starting points offered on the first screen: each is a comparison read out of the loaded data by a fixed rule,
// never a sentence written by hand. This file only finds the places and the numbers; app/start.js words and wires
// them. Nothing here touches the DOM, so web/dev/stories.test.mjs runs it against web/data with plain node.
//
//   risk      the 시군구 with the lowest and the highest extinction_risk (low is at risk)
//   income    ...the highest and the lowest income
//   age       ...the lowest and the highest share aged 65+ (elderly)
//   vote      ...the widest lead each way in vote_margin
// These four read the per-시군구 table (counties.json), not a lens's cells: several lenses are drawn per hex, and a
// hex is not a 시군구. The lens of the same id supplies the name and the number format, and is what the line opens.
//   specialty the city whose plate medallion (render/banners.js specialty) has the highest location quotient
//   wonder    the two wonders with the most visits (wonders.json metrics.visits)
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
  { id: "age", lens: "elderly", first: "lo" },
  { id: "vote", lens: "vote_margin", first: "hi" },
];

/**
 * data: {world, cities, nation, lenses (the lenses.json object), counties (counties.json or null), wonders
 * (wonders.json or null)}.
 * Returns the stories that the data can back, in display order:
 *   {id, kind: "lens", lens, a: {county, v}, b: {...}}   county = index into world.counties
 *   {id: "specialty", kind: "city", city, industry, lq}
 *   {id: "wonder", kind: "wonder", a: wonder, b: wonder, year}
 */
export function computeStories({ world, cities, nation, lenses, counties, wonders }) {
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
  if (best) out.push({ id: "specialty", kind: "city", ...best });
  LENS_STORIES.slice(2).forEach(lensStory);
  const visited = (wonders?.wonders || []).filter((x) => Number.isFinite(x.metrics?.visits)).sort((p, q) => q.metrics.visits - p.metrics.visits);
  if (visited.length >= 2) out.push({ id: "wonder", kind: "wonder", a: visited[0], b: visited[1], year: visited[0].metrics.year ?? null });
  return out;
}
