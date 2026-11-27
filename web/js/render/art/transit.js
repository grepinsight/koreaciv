// Subway art, drawn into the cached static map (ext/transit registers the layers; nothing animates).
//
//   * A line is its real path in its official colour inside a dark rim and a pale glow, so a yellow or beige line
//     reads on cropland and paving and a navy one on water, and a crossing shows which line passes over.
//   * A stretch on main-line track (paths[].shared) is drawn as a railway in the line's colour: a slimmer stripe
//     with sleepers. The hex-snapped railway beside it is the long-distance service of the same corridor.
//   * Stations are discs whose area follows riders a day; a transfer carries a centre dot; a station with no
//     figure is a small open ring.
//
//   prepareTransitArt(model)                      the paint order, once per data load
//   drawTransitLines(ctx, model, vp, o, opts)     world transform; opts.focus = line index to bring out (or null);
//                                                 o.moving (a render in mid-zoom) leaves out glow, sleepers and names
//   drawTransitStations(ctx, model, vp, o, opts)  world transform, names in screen space; opts.english
//   lineWidth(Rpx) → css px
import { stationRadius, NAMES_MIN_RPX } from "../../ext/transit/model.js";
import { SANS } from "../../fonts.js";

const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const TAU = Math.PI * 2;

export const lineWidth = (Rpx) => clamp(1.7 + Rpx * 0.062, 2.2, 7.5);

const GLOW = "rgba(255,250,236,.62)";
const RIM = "rgba(14,11,9,.92)";
const INK = "#1b1815";
const PAPER = "#fffdf5";
const TIES_MIN_RPX = 30;

export function prepareTransitArt(model) {
  // Commuter rail first, then light rail, then the subways, so the lines a rider follows through a centre lie on top.
  const tier = { train: 0, monorail: 1, light_rail: 1, subway: 2 };
  model.paintOrder = [...model.lines].sort((a, b) => (tier[a.line.kind] ?? 1) - (tier[b.line.kind] ?? 1) || a.k - b.k);
}

const offView = (b, vp, pad) => b[2] < vp.x0 - pad || b[0] > vp.x1 + pad || b[3] < vp.y0 - pad || b[1] > vp.y1 + pad;

// The pieces of a line inside the view as one path (its own track, or its main-line track): a commuter line runs
// 200 km, and stroking, above all dashing, what lies off screen is work nobody sees.
function piecesInView(ln, shared, vp, pad) {
  let path = null;
  for (const p of ln.paths) {
    if (p.shared !== shared || offView(p.bbox, vp, pad)) continue;
    path ??= new Path2D();
    path.moveTo(p.pts[0], p.pts[1]);
    for (let i = 2; i < p.pts.length; i += 2) path.lineTo(p.pts[i], p.pts[i + 1]);
  }
  return path;
}

// One stripe: a pale glow that lifts it off dark water and forest, a dark rim that holds a pale colour together on
// cropland and paving, then the colour.
function stripe(ctx, path, color, w, s, rim, glow) {
  if (glow > 0) {
    ctx.strokeStyle = GLOW;
    ctx.lineWidth = (w + 2 * (rim + glow)) / s;
    ctx.stroke(path);
  }
  ctx.strokeStyle = RIM;
  ctx.lineWidth = (w + 2 * rim) / s;
  ctx.stroke(path);
  ctx.strokeStyle = color;
  ctx.lineWidth = w / s;
  ctx.stroke(path);
}

function strokeLine(ctx, ln, w, vp, Rpx, pad, quick) {
  const s = vp.s;
  const near = Rpx >= 16;
  const rim = near ? 1.15 : 0.8, glow = quick ? 0 : near ? 1.6 : 1; // css px on each side
  ctx.setLineDash([]);
  ctx.lineCap = "round";
  const shared = piecesInView(ln, true, vp, pad), own = piecesInView(ln, false, vp, pad);
  if (shared) {
    // Main-line track: a slimmer stripe, and close up the sleepers of a railway in the line's colour.
    const ws = w * 0.66;
    if (Rpx >= TIES_MIN_RPX && !quick) {
      ctx.lineCap = "butt";
      const gap = clamp(Rpx * 0.085, 3.6, 7.5);
      ctx.setLineDash([Math.max(1.4, gap * 0.34) / s, gap / s]);
      ctx.strokeStyle = RIM;
      ctx.lineWidth = (w + 4.4) / s;
      ctx.stroke(shared);
      ctx.strokeStyle = ln.line.color;
      ctx.lineWidth = (w + 2.6) / s;
      ctx.stroke(shared);
      ctx.setLineDash([]);
      ctx.lineCap = "round";
    }
    stripe(ctx, shared, ln.line.color, ws, s, rim, Rpx >= TIES_MIN_RPX ? 0 : glow);
  }
  if (own) stripe(ctx, own, ln.line.color, w, s, rim, glow);
}

export function drawTransitLines(ctx, model, vp, o, { focus = null } = {}) {
  const s = vp.s, Rpx = o.Rpx;
  const w = lineWidth(Rpx);
  const pad = 12 / s;
  const a0 = ctx.globalAlpha;
  ctx.lineJoin = "round";
  let top = null;
  for (const ln of model.paintOrder) {
    if (offView(ln.bbox, vp, pad)) continue;
    if (focus != null && ln.k === focus) { top = ln; continue; }
    ctx.globalAlpha = a0 * (focus != null ? 0.32 : 1);
    strokeLine(ctx, ln, w, vp, Rpx, pad, o.moving);
  }
  ctx.globalAlpha = a0;
  if (top) strokeLine(ctx, top, w * 1.35, vp, Rpx, pad, o.moving);
}

/** The names fit when no two overlap: the busiest stations are placed first. Returns nothing; draws in css px. */
function drawNames(ctx, list, vp, o, english) {
  o.screen();
  const fs = clamp(o.Rpx * 0.12, 10.5, 13);
  const placed = [];
  ctx.textAlign = "left";
  ctx.textBaseline = "middle";
  ctx.lineJoin = "round";
  for (const it of list) {
    const st = it.st;
    const [sx, sy] = o.toScreen(st.x, st.y);
    const r = it.r;
    const en = english && st.name_en && st.name_en !== st.name ? st.name_en : "";
    ctx.font = `600 ${fs.toFixed(1)}px ${SANS}`;
    const w1 = ctx.measureText(st.name).width;
    ctx.font = `${(fs - 1.5).toFixed(1)}px ${SANS}`;
    const w2 = en ? ctx.measureText(en).width + 4 : 0;
    const w = w1 + w2, h = fs + 3;
    // right of the dot, else left, else below
    const spots = [[sx + r + 3, sy - h / 2], [sx - r - 3 - w, sy - h / 2], [sx - w / 2, sy + r + 2]];
    const box = spots.map(([x, y]) => [x - 1, y, x + w + 1, y + h]).find((b) => !placed.some((p) => b[0] < p[2] && p[0] < b[2] && b[1] < p[3] && p[1] < b[3]));
    placed.push([sx - r - 1, sy - r - 1, sx + r + 1, sy + r + 1]);
    if (!box) continue;
    placed.push(box);
    const x = box[0] + 1, y = box[1] + h / 2;
    ctx.lineWidth = 3;
    ctx.strokeStyle = "rgba(252,247,232,.92)";
    ctx.fillStyle = INK;
    ctx.font = `600 ${fs.toFixed(1)}px ${SANS}`;
    ctx.strokeText(st.name, x, y);
    ctx.fillText(st.name, x, y);
    if (en) {
      ctx.font = `${(fs - 1.5).toFixed(1)}px ${SANS}`;
      ctx.strokeText(en, x + w1 + 4, y);
      ctx.fillStyle = "#4a443c";
      ctx.fillText(en, x + w1 + 4, y);
    }
  }
  o.world();
}

export function drawTransitStations(ctx, model, vp, o, { english = false, focus = null } = {}) {
  const s = vp.s, Rpx = o.Rpx;
  const pad = 20 / s;
  const shown = [];
  for (const it of model.drawOrder) {
    const st = it.st;
    if (st.x < vp.x0 - pad || st.x > vp.x1 + pad || st.y < vp.y0 - pad || st.y > vp.y1 + pad) continue;
    shown.push({ ...it, r: stationRadius(st.riders, Rpx, model.maxRiders), dim: focus != null && !st.lines.includes(focus) });
  }
  const a0 = ctx.globalAlpha;
  for (const it of shown) {
    const { st, r } = it;
    ctx.globalAlpha = a0 * (it.dim ? 0.3 : 1);
    ctx.beginPath();
    ctx.arc(st.x, st.y, r / s, 0, TAU);
    if (it.style === "hollow") {
      // an open ring: the line shows through, so it never reads as a counted station of no riders
      ctx.strokeStyle = INK;
      ctx.lineWidth = 2.6 / s;
      ctx.stroke();
      ctx.strokeStyle = PAPER;
      ctx.lineWidth = 1.3 / s;
      ctx.stroke();
      continue;
    }
    ctx.fillStyle = PAPER;
    ctx.fill();
    ctx.strokeStyle = INK;
    ctx.lineWidth = (it.style === "transfer" ? clamp(r * 0.3, 1.3, 2.6) : clamp(r * 0.2, 0.9, 1.5)) / s;
    ctx.stroke();
    if (it.style === "transfer" && r >= 3) {
      ctx.beginPath();
      ctx.arc(st.x, st.y, (r * 0.36) / s, 0, TAU);
      ctx.fillStyle = INK;
      ctx.fill();
    }
  }
  ctx.globalAlpha = a0;
  // Names are laid out for the settled view only: a render in mid-zoom is replaced as soon as the camera rests.
  if (Rpx >= NAMES_MIN_RPX && !o.moving) drawNames(ctx, shown.filter((it) => !it.dim), vp, o, english);
}
