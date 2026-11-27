// The lens catalogue: what the dock, the chooser and the legend know about lenses before any cell value is loaded,
// and how a lens's values arrive. No DOM, so web/dev/lensData.test.mjs runs it under plain node.
//
// The data comes in one of three forms, and the catalogue reads all of them (docs/DATA_CONTRACTS.md, lenses2.json):
//   compact   {cells, lenses: [{..., factor, values}]}      one whole number or null per entry of `cells`
//   index     {cells?, lenses: [{..., factor?, file}]}      no values: `file` names a JSON file under data/ holding
//                                                           {factor?, values} in the same compact form
//   full      {lenses: [{..., values}]} without `cells`     one value per map cell (the old lenses.json)
// A lens is "ready" once `lens.values` holds one value per map cell, which is what world.js applyLens() and the
// tooltip read. Lenses made in the browser (the advisors') are born ready.
import { normalize, initials, initialsQuery, normalizeQuery, matchScore, matchInitials } from "./app/searchText.js";

/** One value per map cell from the compact form: `cells[j]` gets `values[j] / factor`, every other cell null. */
export function expandValues(cells, values, factor, size) {
  if (!Array.isArray(values) || values.length !== cells.length) {
    throw new Error(`lens values: expected ${cells.length} entries, got ${Array.isArray(values) ? values.length : typeof values}`);
  }
  const k = Number.isFinite(factor) && factor > 0 ? factor : 1;
  const full = new Array(size).fill(null);
  for (let j = 0; j < cells.length; j++) {
    const v = values[j];
    if (v !== null) full[cells[j]] = v / k;
  }
  return full;
}

const SAFE_FILE = /^[a-z0-9_-]+(\/[a-z0-9_-]+)*\.json$/i;
const text = (v, lang) => (v && typeof v === "object" ? v[lang] ?? "" : lang === "ko" ? String(v ?? "") : "");

/**
 * opts: {size: cells in the map, landCells(): the map's land cells in ascending order (used when the file lists no
 * `cells`), load(path): Promise of a parsed JSON file under data/, localize(tree): i18n.js localize, owner and
 * county: world.json's per-cell arrays, for stats()}.
 * `file` and `byId` keep their identity for the life of the page and are filled by adopt(), so a module that was
 * handed them before the catalogue arrived reads the lenses once they are there.
 */
export function createLensCatalogue({ size, landCells, load, localize = (x) => x, owner = null, county = null }) {
  const file = { vintage: "", groups: [], lenses: [] };
  const byId = new Map();
  const packed = new WeakMap(); // lens -> compact values waiting to be expanded
  const pending = new WeakMap(); // lens -> Promise while its values are on the way
  const counted = new WeakMap(); // lens -> lensStats()
  const terms = new Map(); // lens id -> search entry (searchText.js): both languages, whatever the page shows
  let cells = null;

  /** Takes a parsed lens file as it came off the network (texts still {en, ko}). Returns the number of lenses. */
  function adopt(raw) {
    if (!raw || !Array.isArray(raw.lenses)) throw new Error("lens file: no `lenses` list");
    cells = Array.isArray(raw.cells) ? raw.cells : null;
    const groupName = new Map((raw.groups || []).map((g) => [g.id, g.name]));
    for (const l of raw.lenses) {
      const g = groupName.get(l.group);
      const ko = text(l.name, "ko"), en = text(l.name, "en");
      terms.set(l.id, {
        n: normalize(ko), en: normalize(en), full: normalize(`${text(g, "ko")} ${text(g, "en")} ${ko}`),
        ini: initials(ko), iniFull: initials(`${text(g, "ko")}${ko}`),
      });
    }
    localize(raw);
    const firstUse = new Set();
    for (const l of raw.lenses) {
      if (Array.isArray(l.values) && cells) {
        packed.set(l, l.values);
        delete l.values;
      }
      // A lens's own drawing is named l-<lens id>. The icon the data names is kept by the first lens that names it:
      // five shop lenses sharing one borrowed icon would be told apart by nothing, so the later ones show their emoji.
      l.icons = [`l-${l.id}`, ...(l.icon && !firstUse.has(l.icon) ? [l.icon] : [])];
      if (l.icon) firstUse.add(l.icon);
      byId.set(l.id, l);
    }
    Object.defineProperty(file, "vintage", { get: () => raw.vintage ?? "", enumerable: true, configurable: true });
    file.groups.splice(0, Infinity, ...(raw.groups || []));
    file.lenses.splice(0, Infinity, ...raw.lenses);
    return raw.lenses.length;
  }

  const ready = (lens) => !lens || Array.isArray(lens.values);

  /** Resolves to the lens once `lens.values` is there; a failed fetch rejects and the next call tries again. */
  function ensure(lens) {
    if (ready(lens)) return Promise.resolve(lens);
    let p = pending.get(lens);
    if (p) return p;
    const own = packed.get(lens);
    const part = own ? Promise.resolve({ values: own })
      : typeof lens.file === "string" && SAFE_FILE.test(lens.file) ? Promise.resolve().then(() => load(lens.file))
      : Promise.reject(new Error(`lens ${lens.id}: no values and no file to read them from`));
    p = part.then((d) => {
      lens.values = expandValues(cells || landCells(), d?.values, d?.factor ?? lens.factor, size);
      packed.delete(lens);
      pending.delete(lens);
      return lens;
    }, (err) => {
      pending.delete(lens);
      throw err;
    });
    pending.set(lens, p);
    return p;
  }

  /**
   * Lenses matching what is typed, best first: Korean name, English name, the group's name, or 초성 ("ㅎㅇ" finds
   * 학원). An empty query matches nothing.
   */
  function search(query) {
    const ini = initialsQuery(query);
    const q = ini ? null : normalizeQuery(query);
    if (!ini && !q) return [];
    const hits = [];
    file.lenses.forEach((lens, k) => {
      const e = terms.get(lens.id);
      if (!e) return;
      const score = ini ? matchInitials(e, ini) : matchScore(e, q);
      if (score >= 0) hits.push({ lens, score, k });
    });
    return hits.sort((a, b) => a.score - b.score || a.k - b.k).map((h) => h.lens);
  }

  /** lensStats() of a ready lens, counted once; null for no lens or one whose values are not in yet. */
  function stats(lens) {
    if (!lens || !Array.isArray(lens.values) || !owner) return null;
    if (!counted.has(lens)) counted.set(lens, lensStats(lens, owner, county));
    return counted.get(lens);
  }

  return { file, byId, adopt, ready, ensure, search, stats };
}

/**
 * The chooser's groups, in order, each with its lenses in the file's order: [{id, name, lenses}].
 * The rule: groups appear in the order the data file lists them; a group id that only lenses name follows, in the
 * order of its first lens, under its own id as the name; a group with no lens is left out.
 */
export function groupLenses(file) {
  const out = (file?.groups || []).map((g) => ({ id: g.id, get name() { return g.name; }, lenses: [] }));
  const at = new Map(out.map((g) => [g.id, g]));
  for (const l of file?.lenses || []) {
    const id = l.group ?? "";
    if (!at.has(id)) {
      const g = { id, name: String(id), lenses: [] };
      at.set(id, g);
      out.push(g);
    }
    at.get(id).lenses.push(l);
  }
  return out.filter((g) => g.lenses.length);
}

/** The lens ids to keep on the dock: `stored` first (most recent first), then `defaults`, unknown ids dropped. */
export function dockLenses(byId, stored, defaults, max) {
  const out = [];
  for (const id of [...(stored || []), ...defaults]) if (byId.has(id) && !out.includes(id)) out.push(id);
  return out.slice(0, max);
}

/** Position 0..1 of a value along a lens's ramp (below 0 and above 1 beyond the domain). */
export function lensScale(lens) {
  const [d0, d1] = lens.domain;
  if (lens.scale === "log") {
    const l0 = Math.log(d0), l1 = Math.log(d1);
    return (v) => (Math.log(Math.max(v, 1e-9)) - l0) / (l1 - l0);
  }
  return (v) => (v - d0) / (d1 - d0);
}

/** True for a value a log lens cannot place: zero or less, which such a lens uses for "none here". */
export const isNone = (lens, v) => lens.scale === "log" && v <= 0;

const MIN_GAP = 0.12; // of the ramp's width, between two tick labels

/**
 * Round ticks for a log lens as [{v, t}] (t = position 0..1): powers of ten where the domain spans three of them,
 * else the 1-2-5 series; null when fewer than three fit, and the caller keeps its evenly spaced ticks.
 */
export function logTicks(lens) {
  if (lens.scale !== "log") return null;
  const [d0, d1] = lens.domain;
  if (!(d0 > 0) || !(d1 > d0)) return null;
  const pos = lensScale(lens);
  const series = (steps) => {
    const out = [];
    for (let e = Math.floor(Math.log10(d0)); e <= Math.ceil(Math.log10(d1)); e++) {
      for (const m of steps) {
        const v = +(m * 10 ** e).toPrecision(12);
        if (v >= d0 * (1 - 1e-9) && v <= d1 * (1 + 1e-9)) out.push({ v, t: Math.min(1, Math.max(0, pos(v))) });
      }
    }
    return out;
  };
  const spaced = (ticks) => {
    const out = [];
    for (const x of ticks) if (!out.length || x.t - out.at(-1).t >= MIN_GAP) out.push(x);
    return out;
  };
  for (const steps of [[1], [1, 2, 5]]) {
    const ticks = spaced(series(steps));
    if (ticks.length >= 3) return ticks;
  }
  return null;
}

const BASIS_MIN_HEXES = 8; // a 시군구 needs this many hexes to say anything about how its hexes vary
const BASIS_SHARE = 0.3;
const OWN_MIN_HEXES = 3;
const OWN_SHARE = 0.5;

/**
 * What a ready lens's values look like, counted once over the land cells: {n, nulls, none, beyond, basis}.
 *   none    cells a log lens holds as zero ("no shop here"); they get their own swatch
 *   beyond  cells above the top of the domain (drawn in the last colour)
 *   own     for a "county" lens: Map<index into world.json counties, that 시군구's own figure>, for the 시군구 with
 *           enough hexes to tell it from a border hex's mean (the others are absent)
 *   basis   "county" when a hex shows its 시군구's figure, "hex" when it shows its own. The file's `basis` wins; without
 *           it a lens counts as per 시군구 when it reports `coverage` (시군구 covered) and, inside a typical 시군구, a
 *           large share of the hexes hold the same value.
 * owner / county: world.json's per-cell arrays.
 */
export function lensStats(lens, owner, county) {
  const pos = lensScale(lens);
  const stats = { n: 0, nulls: 0, none: 0, beyond: 0, basis: lens.basis === "county" || lens.basis === "hex" ? lens.basis : null };
  const perCounty = new Map();
  for (let i = 0; i < lens.values.length; i++) {
    if (owner[i] < 0) continue;
    const v = lens.values[i];
    if (v == null) { stats.nulls++; continue; }
    stats.n++;
    if (isNone(lens, v)) stats.none++;
    else if (pos(v) > 1 + 1e-9) stats.beyond++;
    if (stats.basis === "hex" || !county || (!stats.basis && !lens.coverage)) continue;
    const c = county[i];
    if (c == null || c < 0) continue;
    let m = perCounty.get(c);
    if (!m) perCounty.set(c, (m = new Map()));
    m.set(v, (m.get(v) || 0) + 1);
  }
  if (!stats.basis) {
    const shares = [];
    for (const m of perCounty.values()) {
      let total = 0, top = 0;
      for (const k of m.values()) { total += k; if (k > top) top = k; }
      if (total >= BASIS_MIN_HEXES) shares.push(top / total);
    }
    shares.sort((a, b) => a - b);
    stats.basis = shares.length && shares[shares.length >> 1] >= BASIS_SHARE ? "county" : "hex";
  }
  if (stats.basis === "county") {
    // A hex on a border holds the mean of the 시군구 in it, so its value is not the figure of the 시군구 at its
    // centre. A 시군구's own figure is the value most of its hexes share, where enough of them do to tell.
    stats.own = new Map();
    for (const [c, m] of perCounty) {
      let total = 0, top = 0, value = null;
      for (const [v, k] of m) { total += k; if (k > top) { top = k; value = v; } }
      if (total >= OWN_MIN_HEXES && top / total >= OWN_SHARE) stats.own.set(c, value);
    }
  }
  return stats;
}
