// Migration arcs: one curve per pair of cities, as the old trade routes were (nothing animates).
//
// Direction is carried three ways, so it never rests on hue alone: the arc swells from a thin tail at the city
// people left to its full width at the city they moved to, it runs from orange to blue (a pair that stays apart
// for colour-blind readers, and differs in lightness), and it ends in an arrowhead. All three fade as the pair
// approaches an exchange (as many came back as went): then the arc is an even, pale band with no head.
//
//   drawFlowArcs(ctx, arcs, s, Rpx, top)   arcs from ext/flows/model.js layoutArcs(); s = css px per map unit;
//                                          top = the count drawn at full width. Works in any world transform.
//   FLOW_COLORS                            for the legend
import { arcControl, arcPoint, arcWidth, directionStrength } from "../../ext/flows/model.js";

export const FLOW_COLORS = { leave: "#f08a24", arrive: "#3fa9f5", even: "#f7f4ee" };
const RGB = Object.fromEntries(Object.entries(FLOW_COLORS).map(([k, c]) => [k, [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16))]));
const mix = (a, b, f) => `rgb(${a.map((v, i) => Math.round(v + (b[i] - v) * f)).join(",")})`;
const RIM = "rgba(16,12,8,.7)";
const STEPS = 22;
const TAIL = 0.34; // width at the origin end of a one-way flow, as a share of the full width

/** The outline of one arc as a Path2D polygon (map units), its head included, and where the body ends. */
function arcShape(a, s, Rpx, top) {
  const c = arcControl(a);
  const chord = Math.hypot(a.bx - a.ax, a.by - a.ay) || 1;
  const str = directionStrength(a.net, a.count);
  const w = arcWidth(a.count, Rpx, top) / s;
  // The arc starts and ends beside the city tiles, not under their centres.
  const gap = Math.min(0.22, (Math.min(Rpx * 0.55, 16) / s) / chord);
  const head = str > 0.15 ? Math.min(chord * 0.3, Math.max(w * 2.4, 7 / s)) : 0;
  const t0 = gap, t1 = 1 - gap - head / chord;
  const left = [], right = [];
  for (let k = 0; k <= STEPS; k++) {
    const f = k / STEPS;
    const [x, y, tx, ty] = arcPoint(a, t0 + (t1 - t0) * f, c);
    const half = (w * (1 - (1 - TAIL) * str * (1 - f))) / 2;
    left.push([x - ty * half, y + tx * half]);
    right.push([x + ty * half, y - tx * half]);
  }
  const p = new Path2D();
  p.moveTo(left[0][0], left[0][1]);
  for (let k = 1; k <= STEPS; k++) p.lineTo(left[k][0], left[k][1]);
  if (head) {
    const [x, y, tx, ty] = arcPoint(a, t1, c);
    const hw = Math.max(w * 1.25, 4.2 / s);
    p.lineTo(x - ty * hw, y + tx * hw);
    p.lineTo(x + tx * head, y + ty * head);
    p.lineTo(x + ty * hw, y - tx * hw);
  }
  for (let k = STEPS; k >= 0; k--) p.lineTo(right[k][0], right[k][1]);
  p.closePath();
  return { path: p, str };
}

export function drawFlowArcs(ctx, arcs, s, Rpx, top, { alpha = 0.92 } = {}) {
  if (!arcs.length) return;
  const a0 = ctx.globalAlpha;
  ctx.lineJoin = "round";
  // Smallest first, so the largest flows lie on top.
  for (const a of [...arcs].sort((p, q) => p.count - q.count)) {
    const { path, str } = arcShape(a, s, Rpx, top);
    ctx.globalAlpha = a0 * alpha;
    ctx.strokeStyle = RIM;
    ctx.lineWidth = 2.2 / s;
    ctx.stroke(path);
    const g = ctx.createLinearGradient(a.ax, a.ay, a.bx, a.by);
    // Each end keeps its colour for a third of the way; the middle passes through the pale tone, not a muddy mix.
    g.addColorStop(0.12, mix(RGB.even, RGB.leave, str));
    g.addColorStop(0.36, mix(RGB.even, RGB.leave, str * 0.85));
    g.addColorStop(0.52, mix(RGB.even, RGB.arrive, str * 0.35));
    g.addColorStop(0.7, mix(RGB.even, RGB.arrive, str * 0.9));
    g.addColorStop(0.9, mix(RGB.even, RGB.arrive, str));
    ctx.fillStyle = g;
    ctx.fill(path);
  }
  ctx.globalAlpha = a0;
}
