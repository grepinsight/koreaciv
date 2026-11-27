// The migration model: which flows.json records a view draws, and the geometry of their arcs. Nothing here touches
// the DOM or the canvas (web/dev/flows.test.mjs runs it with plain node); render/art/flows.js draws the result.
//
//   pickArcs(flows, {home, view, selected, pos, summarised}) → [{from, to, count, back, net, rank?}]   what to draw
//   ringStory(flows) → {from, to, out, in, net} | null        the 시도 losing most people, and the two it loses them to
//   cityPartners(flows, id) → [{id, out, in, net}]            every city the file links `id` with, both directions
//   layoutArcs(arcs, pos) → [{…arc, ax, ay, bx, by, bow}]      curvature fanned around hubs
//   arcPoint(a, t) → [x, y]; directionStrength(net, count) → 0..1; arcWidth(count, Rpx, top) → css px

/** Zoom, as camera scale over the home-fit scale, up to which the whole-country set is drawn. */
export const HOME_ZOOM = 1.45;
/** How many arcs a zoomed-in view draws at most (the largest first): more than this hides the map under them. */
export const VIEW_LIMIT = 36;

const inView = (p, v) => !!p && p[0] >= v.x0 && p[0] <= v.x1 && p[1] >= v.y0 && p[1] <= v.y1;

/**
 * Every city `id` exchanged people with according to the file: the pairs in `flows` that touch it plus its `to` and
 * `from` rows (which reach partners below the pair threshold). out = people who left `id` for the partner, in = people
 * who came from it. Largest exchange first.
 */
export function cityPartners(flows, id) {
  const by = new Map();
  const put = (other, out, inn) => { if (!by.has(other)) by.set(other, { id: other, out, in: inn, net: inn - out }); };
  for (const f of flows?.flows || []) {
    if (f.from === id) put(f.to, f.count, f.back);
    else if (f.to === id) put(f.from, f.back, f.count);
  }
  const c = flows?.cities?.[id];
  for (const [other, out, inn] of c?.to || []) put(other, out, inn);
  for (const [other, inn, out] of c?.from || []) put(other, out, inn);
  return [...by.values()].sort((a, b) => Math.max(b.out, b.in) - Math.max(a.out, a.in));
}

/** A partner row of `id` as an arc record pointing the way more people went. */
const partnerArc = (id, p) => (p.out >= p.in
  ? { from: id, to: p.id, count: p.out, back: p.in, net: p.out - p.in }
  : { from: p.id, to: id, count: p.in, back: p.out, net: p.in - p.out });

/** The partners a selected city shows as arcs: its five largest destinations and five largest origins (up to ten). */
export function selectedArcs(flows, id) {
  const c = flows?.cities?.[id];
  if (!c) return [];
  const ids = new Set([...(c.to || []), ...(c.from || [])].map((r) => r[0]));
  return cityPartners(flows, id).filter((p) => ids.has(p.id)).map((p) => partnerArc(id, p));
}

/**
 * The records to draw.
 *   selected  a city id: its own arcs take over from every other set
 *   home      the whole-country view: the records with rank <= home_rank, whatever the viewport holds, less the
 *             ones between two cities of `summarised` (the capital region, which that view shows as one mark)
 *   view      {x0, y0, x1, y1} in map units: otherwise the records with both ends inside it, the largest VIEW_LIMIT.
 *             A record with one end off screen is never drawn: its arc would cross the view on its way to nowhere.
 *   pos       Map<city id, [x, y]>
 */
export function pickArcs(flows, { home = false, view = null, selected = null, pos, summarised = null } = {}) {
  if (!flows) return [];
  if (selected != null) return selectedArcs(flows, selected).filter((a) => pos.has(a.from) && pos.has(a.to));
  const all = flows.flows || [];
  // summarised: a Set of city ids whose arcs among themselves the whole-country view replaces with one mark.
  const inside = (f) => !!summarised && summarised.has(f.from) && summarised.has(f.to);
  if (home) return all.filter((f) => f.rank <= flows.home_rank && pos.has(f.from) && pos.has(f.to) && !inside(f));
  if (!view) return [];
  const out = [];
  for (const f of all) {
    if (!inView(pos.get(f.from), view) || !inView(pos.get(f.to), view)) continue;
    out.push(f);
    if (out.length >= VIEW_LIMIT) break;
  }
  return out;
}

/** 0 for an exchange (as many came back as went), 1 for a one-way drain: how strongly an arc shows its direction. */
export function directionStrength(net, count) {
  if (!(count > 0)) return 0;
  const r = net / count;
  return Math.max(0, Math.min(1, (r - 0.06) / 0.24));
}

/** Line width in css px at the thick end: the square root of the count, against the largest count drawn. */
export function arcWidth(count, Rpx, top) {
  const base = Math.max(8, Math.min(15, 7.4 + Rpx * 0.09));
  return Math.max(2, base * Math.sqrt(count / (top || count || 1)));
}

const BOW = 0.13; // sideways bend as a share of the chord
const BOW_STEP = 0.075; // added for each arc that leaves a hub within CROWD_DEG of the one before it
const CROWD_DEG = 16;
const BOW_MAX = 0.42;

/**
 * Endpoints and curvature for each arc. Every arc bends to the left of its direction of travel, so the two
 * directions between neighbouring pairs separate. Around a city with several arcs, those that leave within
 * CROWD_DEG of each other bend a step more each, so a bundle into one hub opens like a fan instead of stacking.
 */
export function layoutArcs(arcs, pos) {
  const out = arcs.map((a) => {
    const [ax, ay] = pos.get(a.from), [bx, by] = pos.get(a.to);
    return { ...a, ax, ay, bx, by, bow: BOW, crowd: 0 };
  });
  const hubs = new Map(); // city id → [{arc, deg}]
  for (const a of out) {
    const deg = (Math.atan2(a.by - a.ay, a.bx - a.ax) * 180) / Math.PI;
    for (const [id, d] of [[a.from, deg], [a.to, (deg + 180) % 360]]) {
      if (!hubs.has(id)) hubs.set(id, []);
      hubs.get(id).push({ a, deg: (d + 360) % 360 });
    }
  }
  for (const list of hubs.values()) {
    if (list.length < 3) continue;
    list.sort((p, q) => p.deg - q.deg || q.a.count - p.a.count);
    let run = 0;
    for (let k = 1; k < list.length; k++) {
      run = list[k].deg - list[k - 1].deg < CROWD_DEG ? run + 1 : 0;
      if (run > list[k].a.crowd) list[k].a.crowd = run;
    }
  }
  for (const a of out) a.bow = Math.min(BOW_MAX, BOW + BOW_STEP * a.crowd);
  return out;
}

/** The control point of an arc's quadratic curve. */
export function arcControl(a) {
  const dx = a.bx - a.ax, dy = a.by - a.ay;
  // left of travel with y down: (dy, -dx)
  return [(a.ax + a.bx) / 2 + dy * a.bow, (a.ay + a.by) / 2 - dx * a.bow];
}

/** The point at t (0 = `from`, 1 = `to`) and the unit tangent there: [x, y, tx, ty]. */
export function arcPoint(a, t, c = arcControl(a)) {
  const u = 1 - t;
  const x = u * u * a.ax + 2 * u * t * c[0] + t * t * a.bx;
  const y = u * u * a.ay + 2 * u * t * c[1] + t * t * a.by;
  let tx = 2 * u * (c[0] - a.ax) + 2 * t * (a.bx - c[0]), ty = 2 * u * (c[1] - a.ay) + 2 * t * (a.by - c[1]);
  const l = Math.hypot(tx, ty) || 1;
  tx /= l; ty /= l;
  return [x, y, tx, ty];
}

/** Distance from (x, y) to an arc, sampled; for hover. */
export function arcDistance(a, x, y, n = 20) {
  const c = arcControl(a);
  let best = Infinity, px = a.ax, py = a.ay;
  for (let k = 1; k <= n; k++) {
    const [qx, qy] = arcPoint(a, k / n, c);
    const dx = qx - px, dy = qy - py, l2 = dx * dx + dy * dy;
    const t = l2 ? Math.max(0, Math.min(1, ((x - px) * dx + (y - py) * dy) / l2)) : 0;
    best = Math.min(best, Math.hypot(x - px - t * dx, y - py - t * dy));
    px = qx; py = qy;
  }
  return best;
}

/**
 * A 시도's largest partners from the 17 × 17 matrix: [{code, out, in, net}], by the larger direction, the 시도
 * itself left out. out = people who left `code` for the partner.
 */
export function statePartners(flows, code, limit = 5) {
  const order = flows?.states?.order || [], m = flows?.states?.matrix || [];
  const i = order.indexOf(code);
  if (i < 0) return null;
  const rows = order.map((other, j) => ({ code: other, out: m[i][j], in: m[j][i], net: m[j][i] - m[i][j] })).filter((r, j) => j !== i);
  const arrivals = rows.reduce((s, r) => s + r.in, 0), departures = rows.reduce((s, r) => s + r.out, 0);
  rows.sort((a, b) => Math.max(b.out, b.in) - Math.max(a.out, a.in));
  return { arrivals, departures, net: arrivals - departures, within: m[i][i], partners: rows.slice(0, limit) };
}

/**
 * The whole-country view's headline, from the 17 × 17 matrix: the 시도 that lost the most people to the others, and
 * the two 시도 most of its leavers went to. {from, to: [code, code], out, in, net} with out = people who left `from`
 * for those two, in = people who came from them, net = out - in; null when no 시도 lost people, or when it gained
 * from those two. In 2025 that is 서울 to 경기 and 인천: the capital losing people to its own ring.
 */
export function ringStory(flows) {
  const order = flows?.states?.order || [], m = flows?.states?.matrix || [];
  let from = -1, worst = 0;
  order.forEach((_, i) => {
    let net = 0;
    for (let j = 0; j < order.length; j++) if (j !== i) net += m[i][j] - m[j][i];
    if (net > worst) { worst = net; from = i; }
  });
  if (from < 0) return null;
  const to = order.map((_, j) => j).filter((j) => j !== from).sort((a, b) => m[from][b] - m[from][a]).slice(0, 2);
  const out = to.reduce((n, j) => n + m[from][j], 0), inn = to.reduce((n, j) => n + m[j][from], 0);
  return out > inn ? { from: order[from], to: to.map((j) => order[j]), out, in: inn, net: out - inn } : null;
}

/** A city's net-migration series as [{year, value}]. */
export function netSeries(flows, id) {
  const years = flows?.series?.years || [], v = flows?.series?.cities?.[id] || [];
  return years.map((year, k) => ({ year, value: v[k] })).filter((p) => Number.isFinite(p.value));
}
