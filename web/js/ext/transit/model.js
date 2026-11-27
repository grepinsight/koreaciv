// The subway model: transit.json turned into what the layers draw and hit-test, once per load. Nothing here touches
// the DOM or the canvas (web/dev/transit.test.mjs runs it with plain node); render/art/transit.js draws it.
//
//   prepareTransit(data) → {data, lines: [{k, line, paths: [{shared, pts, bbox}], bbox}], stations: [{k, st, style}],
//                           maxRiders, covered: Set<"a,b">}
//   uncoveredRail(rail, covered) → the infrastructure.json rail rows the railway layer still draws
//   stationRadius(riders, Rpx, maxRiders) → css px; stationStyle(st) → "hollow" | "transfer" | "plain"
//   hitStation(model, x, y, Rpx) / hitLine(model, x, y, tol) → item or null (x, y, tol in map units)

/** Hex radius (css px) from which the layer draws: the region view, where roads and rail start too. */
export const LINES_MIN_RPX = 10;
/** Stations appear once a hex is about 55 px wide: below that the 수도권 dots merge into one blob. */
export const STATIONS_MIN_RPX = 27;
/** Station names need about 40 px between neighbouring stations of the centre of 서울. */
export const NAMES_MIN_RPX = 84;

export const linkKey = (a, b) => (a < b ? `${a},${b}` : `${b},${a}`);

/** The railway links that carry only subway track (transit.json rail_links_covered), as a set of "a,b" keys. */
export function coveredLinks(transit) {
  return new Set((transit?.rail_links_covered || []).map(([a, b]) => linkKey(a, b)));
}

/** The rail rows ([a, b, class, …]) left for the railway layer while the subway layer is on. */
export function uncoveredRail(rail, covered) {
  if (!covered?.size) return rail || [];
  return (rail || []).filter(([a, b]) => !covered.has(linkKey(a, b)));
}

const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

/** A station with no figure is drawn hollow at this radius (css px) at every zoom: small, and never as zero. */
export const HOLLOW_R = 2.3;

/**
 * Dot radius in css px. The area follows the riders (radius by the square root), between a floor that stays
 * visible and a ceiling that grows with the zoom. `riders` null (no figure) gives the fixed hollow radius.
 */
export function stationRadius(riders, Rpx, maxRiders) {
  if (riders == null) return HOLLOW_R;
  const top = clamp(Rpx * 0.16, 5.5, 15);
  const floor = clamp(Rpx * 0.045, 1.9, 3.4);
  return Math.max(floor, top * Math.sqrt(Math.max(0, riders) / (maxRiders || 1)));
}

/** How a station is drawn: no figure, a transfer between lines, or one line's stop. */
export const stationStyle = (st) => (st.riders == null ? "hollow" : (st.lines || []).length > 1 ? "transfer" : "plain");

function bboxOf(pts) {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (let i = 0; i < pts.length; i += 2) {
    if (pts[i] < x0) x0 = pts[i];
    if (pts[i] > x1) x1 = pts[i];
    if (pts[i + 1] < y0) y0 = pts[i + 1];
    if (pts[i + 1] > y1) y1 = pts[i + 1];
  }
  return [x0, y0, x1, y1];
}

export function prepareTransit(data) {
  const lines = (data?.lines || []).map((line, k) => {
    const paths = (line.paths || []).filter((p) => p.pts?.length >= 4).map((p) => ({ shared: !!p.shared, pts: p.pts, bbox: bboxOf(p.pts) }));
    const all = paths.map((p) => p.bbox);
    const bbox = all.length
      ? [Math.min(...all.map((b) => b[0])), Math.min(...all.map((b) => b[1])), Math.max(...all.map((b) => b[2])), Math.max(...all.map((b) => b[3]))]
      : [0, 0, 0, 0];
    return { k, line, paths, bbox };
  });
  const stations = (data?.stations || []).map((st, k) => ({ k, st, style: stationStyle(st) }));
  // Largest first, so a small dot is never painted under a large one and a hit test meets the small one first.
  const drawOrder = [...stations].sort((a, b) => (b.st.riders ?? -1) - (a.st.riders ?? -1));
  const maxRiders = Math.max(1, ...stations.map((s) => s.st.riders || 0));
  return { data, lines, stations, drawOrder, maxRiders, covered: coveredLinks(data) };
}

/** The station under (x, y), smallest dot first; the pointer may miss a small dot by a few px. */
export function hitStation(model, x, y, Rpx, s) {
  let best = null, bestD = Infinity;
  for (const it of model.stations) {
    const r = (stationRadius(it.st.riders, Rpx, model.maxRiders) + 3.5) / s;
    const d = Math.hypot(it.st.x - x, it.st.y - y);
    if (d <= r && d < bestD) { best = it; bestD = d; }
  }
  return best;
}

function segDist(px, py, ax, ay, bx, by) {
  const dx = bx - ax, dy = by - ay;
  const l2 = dx * dx + dy * dy;
  const t = l2 ? clamp(((px - ax) * dx + (py - ay) * dy) / l2, 0, 1) : 0;
  return Math.hypot(px - ax - t * dx, py - ay - t * dy);
}

/** The line whose path passes nearest to (x, y), within `tol` map units; among ties the one drawn last (on top). */
export function hitLine(model, x, y, tol) {
  let best = null, bestD = tol;
  for (const ln of model.lines) {
    const [x0, y0, x1, y1] = ln.bbox;
    if (x < x0 - tol || x > x1 + tol || y < y0 - tol || y > y1 + tol) continue;
    for (const p of ln.paths) {
      const b = p.bbox;
      if (x < b[0] - tol || x > b[2] + tol || y < b[1] - tol || y > b[3] + tol) continue;
      const q = p.pts;
      for (let i = 2; i < q.length; i += 2) {
        const d = segDist(x, y, q[i - 2], q[i - 1], q[i], q[i + 1]);
        if (d <= bestD) { bestD = d; best = ln; }
      }
    }
  }
  return best;
}

/** The periods (transit.json `periods` rows) a station's figure covers, in the order its count rows name them. */
export function stationPeriods(data, st) {
  const seen = new Set();
  for (const row of st.by_line || []) seen.add(row[3]);
  return [...seen].map((k) => data.periods?.[k]).filter(Boolean);
}

/** A line's `yearly` as [{year, value}] for the years it has a figure. */
export function lineSeries(data, line) {
  const years = data?.years || [];
  return (line?.yearly || []).map((value, k) => ({ year: years[k], value })).filter((p) => p.value != null && p.year != null);
}
