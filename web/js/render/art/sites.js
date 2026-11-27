// Sites on hexes: wonder tiles (national parks, World Heritage sites, universities), protected land around big parks,
// and wonder plaques.
// All original art drawn in code; painted once per (kind, size bucket) into sprites (render/art/sprites.js) and
// stamped into the CACHED static map by ext/layers/ (never per frame).
//
//   prepareCellSet(w, cells) → {path: Path2D, edges: Path2D, bbox}   hex area and its outer boundary, world km
//   drawProtected(ctx, set, vp, o)                               protected land: soft green wash + dotted boundary
//   WONDER_KINDS, WONDER_MOTIFS, MOTIF_LABELS, drawWonder(ctx, kind, x, y, size, {rank, motif, variant})
//   drawPlaque(ctx, text, x, y, {kind, sub, scale})              screen-space name plate (css px)
import { bucketPx, deviceScale, getSprite, drawSprite } from "./sprites.js";
import { SERIF, SANS } from "../../fonts.js";

const TAU = Math.PI * 2;

function stamp(ctx, key, x, y, size, box, paint) {
  const k = size / 2;
  const upx = bucketPx(deviceScale(ctx) * k, { min: 3, max: 220 });
  const spr = getSprite(key, upx, box, paint);
  drawSprite(ctx, spr, x, y, k);
}

function ink(g, upx, wPx = 1.1, col = "rgba(28,20,10,.92)") {
  g.lineWidth = wPx / upx;
  g.strokeStyle = col;
  g.stroke();
}

function groundShadow(g, y = 0.72, rx = 0.95, ry = 0.24, a = 0.3) {
  g.fillStyle = `rgba(18,12,4,${a})`;
  g.beginPath();
  g.ellipse(0, y, rx, ry, 0, 0, TAU);
  g.fill();
}

function star(g, x, y, r, n = 5, inner = 0.45, rot = -Math.PI / 2) {
  for (let k = 0; k < n * 2; k++) {
    const a = rot + (k * Math.PI) / n;
    const rr = k % 2 ? r * inner : r;
    k ? g.lineTo(x + rr * Math.cos(a), y + rr * Math.sin(a)) : g.moveTo(x + rr * Math.cos(a), y + rr * Math.sin(a));
  }
  g.closePath();
}

// --- protected land ---------------------------------------------------------------------------------------------

/** A set of hexes as a fill path and its outer boundary (edges whose neighbour is outside the set), world km. */
export function prepareCellSet(w, cells) {
  const { grid } = w;
  const set = new Set(cells);
  const path = new Path2D(), edges = new Path2D();
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  const C = grid.corners;
  for (const i of set) {
    const x = grid.cx(i), y = grid.cy(i);
    path.moveTo(x + C[0][0], y + C[0][1]);
    for (let k = 1; k < 6; k++) path.lineTo(x + C[k][0], y + C[k][1]);
    path.closePath();
    for (let d = 0; d < 6; d++) {
      const j = grid.neighbour(i, d);
      if (j >= 0 && set.has(j)) continue;
      // edge d runs from corner d to corner d+1
      edges.moveTo(x + C[d][0], y + C[d][1]);
      edges.lineTo(x + C[(d + 1) % 6][0], y + C[(d + 1) % 6][1]);
    }
    x0 = Math.min(x0, x - grid.R); y0 = Math.min(y0, y - grid.R);
    x1 = Math.max(x1, x + grid.R); y1 = Math.max(y1, y + grid.R);
  }
  return { path, edges, bbox: [x0, y0, x1, y1], cells: set };
}

const inView = (b, vp, pad) => !(b[2] < vp.x0 - pad || b[0] > vp.x1 + pad || b[3] < vp.y0 - pad || b[1] > vp.y1 + pad);

/** Protected land (big national parks): a soft green wash and a dotted pale-green boundary. */
export function drawProtected(ctx, sets, vp, o) {
  const s = vp.s;
  const pad = 2 * (o.Rpx / s);
  const vis = sets.filter((st) => inView(st.bbox, vp, pad));
  if (!vis.length) return;
  ctx.fillStyle = "rgba(90,170,90,.14)";
  for (const st of vis) ctx.fill(st.path);
  ctx.lineCap = "round";
  ctx.strokeStyle = "rgba(10,40,10,.35)";
  ctx.lineWidth = Math.max(1.4, Math.min(3, o.Rpx * 0.09)) / s;
  for (const st of vis) ctx.stroke(st.edges);
  ctx.strokeStyle = "rgba(170,230,150,.9)";
  ctx.lineWidth = Math.max(1, Math.min(2.2, o.Rpx * 0.06)) / s;
  ctx.setLineDash([0.1 / s, 4 / s]);
  ctx.lineWidth = Math.max(1.8, Math.min(3.2, o.Rpx * 0.08)) / s;
  for (const st of vis) ctx.stroke(st.edges);
  ctx.setLineDash([]);
}

// --- wonders --------------------------------------------------------------------------------------------------------

export const WONDER_KINDS = {
  natural: { name: "National park", ring: "#8fd07a", base: "#3f6a34", icon: "w-park" },
  university: { name: "University", ring: "#8fb8ec", base: "#2c4a78", icon: "w-university" },
  landmark: { name: "World Heritage site", ring: "#ecc46a", base: "#6a4a1c", icon: "w-landmark" },
};

/**
 * Wonder motifs: what stands on the plinth. Each wonder gets the motif that says what the site is (ext/layers/model.js
 * maps wonder ids to motifs); `variant` only picks a fallback for an id it does not know.
 */
export const WONDER_MOTIFS = {
  natural: ["peak", "forest", "coast"],
  university: ["hall", "redhall", "spire"],
  landmark: ["pavilion", "mound", "carved"],
};
export const MOTIF_LABELS = {
  peak: "Snow peak", forest: "Forest", coast: "Coast & lighthouse", hall: "Domed hall", redhall: "Domed hall (red)",
  spire: "Bell tower", mound: "Earth mound", carved: "Carved rock", pavilion: "Tiled-roof hall",
};
const FALLBACK = { natural: ["peak", "forest", "peak"], university: ["hall", "redhall", "spire"], landmark: ["pavilion", "pavilion", "pavilion"] };

/**
 * A wonder tile: a raised round plinth with a gold rim (the wonder "seal"), and the wonder itself on top, drawn from
 * its `motif` (see WONDER_MOTIFS). Without a motif, `variant` picks one of three generic ones for the kind.
 */
export function drawWonder(ctx, kind, x, y, size, { variant = 0, rank = null, motif = null } = {}) {
  const fb = FALLBACK[kind] || FALLBACK.landmark;
  const mo = motif && MOTIF_LABELS[motif] ? motif : fb[((variant % 3) + 3) % 3];
  const top = rank != null && rank <= 3 ? 1 : 0;
  stamp(ctx, `site:wonder:${kind}:${mo}:${top}`, x, y, size, { x0: -1.2, y0: -1.45, x1: 1.2, y1: 1.1 }, (g, upx) => paintWonder(g, upx, kind, mo, top));
}

function plinth(g, upx, pal, top) {
  groundShadow(g, 0.66, 1.05, 0.3, 0.35);
  // drum
  g.fillStyle = "#5a4a32";
  g.beginPath();
  g.ellipse(0, 0.5, 0.98, 0.34, 0, 0, Math.PI);
  g.lineTo(-0.98, 0.36);
  g.ellipse(0, 0.36, 0.98, 0.34, 0, Math.PI, 0, true);
  g.closePath();
  g.fill();
  ink(g, upx, 1);
  g.beginPath();
  g.ellipse(0, 0.36, 0.98, 0.34, 0, 0, TAU);
  g.fillStyle = pal.base;
  g.fill();
  g.lineWidth = Math.max(1.6 / upx, top ? 0.09 : 0.06);
  g.strokeStyle = top ? "#f2d27a" : "#c9a45c";
  g.stroke();
  ink(g, upx, 0.7, "rgba(40,26,6,.8)");
}

function paintWonder(g, upx, kind, motif, top) {
  const pal = WONDER_KINDS[kind] || WONDER_KINDS.landmark;
  plinth(g, upx, pal, top);
  (MOTIF_PAINT[motif] || MOTIF_PAINT.pavilion)(g, upx);
  if (top) {
    // a small gold star for the top three of a rule
    g.beginPath();
    star(g, 0.82, -1.18, 0.2, 5, 0.45);
    g.fillStyle = "#f2d27a";
    g.fill();
    ink(g, upx, 0.8, "rgba(60,40,6,.9)");
  }
}

function pine(g, upx, x, y, h, col = "#2f5a32") {
  g.fillStyle = col;
  g.beginPath();
  g.moveTo(x, y - h); g.lineTo(x + h * 0.32, y - h * 0.35); g.lineTo(x + h * 0.18, y - h * 0.35); g.lineTo(x + h * 0.38, y);
  g.lineTo(x - h * 0.38, y); g.lineTo(x - h * 0.18, y - h * 0.35); g.lineTo(x - h * 0.32, y - h * 0.35); g.closePath();
  g.fill();
  ink(g, upx, 0.8);
}

function paintPeak(g, upx) {
  // mountain
  g.fillStyle = "#7a8494";
  g.beginPath();
  g.moveTo(-0.92, 0.36); g.lineTo(-0.3, -0.85); g.lineTo(-0.05, -0.45); g.lineTo(0.2, -1.05); g.lineTo(0.92, 0.36); g.closePath();
  g.fill();
  ink(g, upx, 1.1);
  // shaded flank
  g.fillStyle = "rgba(0,0,0,.18)";
  g.beginPath();
  g.moveTo(0.2, -1.05); g.lineTo(0.92, 0.36); g.lineTo(0.3, 0.36); g.lineTo(0.35, -0.4); g.closePath();
  g.fill();
  // snow caps
  g.fillStyle = "#f4f6fa";
  g.beginPath();
  g.moveTo(0.2, -1.05); g.lineTo(0.42, -0.62); g.lineTo(0.3, -0.68); g.lineTo(0.18, -0.58); g.lineTo(0.06, -0.7); g.closePath();
  g.moveTo(-0.3, -0.85); g.lineTo(-0.16, -0.58); g.lineTo(-0.28, -0.63); g.lineTo(-0.4, -0.62); g.closePath();
  g.fill();
  // waterfall
  g.fillStyle = "#cfe8f6";
  g.beginPath();
  g.moveTo(-0.08, -0.35); g.lineTo(0.06, -0.35); g.lineTo(0.12, 0.3); g.lineTo(-0.12, 0.3); g.closePath();
  g.fill();
  g.fillStyle = "#5fa8d8";
  g.beginPath();
  g.ellipse(0, 0.36, 0.32, 0.1, 0, 0, TAU);
  g.fill();
  // pines
  pine(g, upx, -0.62, 0.42, 0.52);
  pine(g, upx, -0.38, 0.48, 0.4, "#3a6a3a");
  pine(g, upx, 0.6, 0.44, 0.5);
}

function paintUniversity(g, upx, v) {
  const stone = "#e8dcc2", shade = "#c8b894", roof = v === 1 ? "#8a3a2a" : v === 2 ? "#4a7650" : "#3e6a8a";
  // main hall
  g.fillStyle = stone;
  g.beginPath();
  g.rect(-0.82, -0.2, 1.3, 0.56);
  g.fill();
  ink(g, upx, 1);
  // portico columns
  g.fillStyle = shade;
  for (let c = 0; c < 5; c++) g.fillRect(-0.68 + c * 0.24, -0.08, 0.08, 0.42);
  // pediment
  g.fillStyle = stone;
  g.beginPath();
  g.moveTo(-0.9, -0.18); g.lineTo(-0.17, -0.52); g.lineTo(0.56, -0.18); g.closePath();
  g.fill();
  ink(g, upx, 1);
  // dome
  g.fillStyle = roof;
  g.beginPath();
  g.moveTo(-0.48, -0.42); g.bezierCurveTo(-0.46, -0.95, 0.12, -0.95, 0.14, -0.42); g.closePath();
  g.fill();
  ink(g, upx, 1);
  g.fillStyle = "#f2d27a";
  g.beginPath(); g.arc(-0.17, -0.86, 0.06, 0, TAU); g.fill();
  // bell tower
  g.fillStyle = stone;
  g.beginPath();
  g.rect(0.52, -0.82, 0.3, 1.18);
  g.fill();
  ink(g, upx, 1);
  g.fillStyle = roof;
  g.beginPath();
  g.moveTo(0.48, -0.8); g.lineTo(0.67, -1.22); g.lineTo(0.86, -0.8); g.closePath();
  g.fill();
  ink(g, upx, 1);
  g.beginPath(); g.arc(0.67, -0.6, 0.09, 0, TAU);
  g.fillStyle = "#fbf4e0"; g.fill(); ink(g, upx, 0.8);
  g.fillStyle = "#3a2e20";
  g.fillRect(0.62, -0.38, 0.1, 0.16);
  // steps
  g.fillStyle = "#d4c6a6";
  g.fillRect(-0.86, 0.32, 1.38, 0.08);
}

// --- wonder motifs (all in plinth units: ground at y ≈ 0.36, the top of the box at y = -1.45) -----------------------

function poly(g, pts) {
  g.beginPath();
  for (let k = 0; k < pts.length; k += 2) (k ? g.lineTo : g.moveTo).call(g, pts[k], pts[k + 1]);
  g.closePath();
}
function fillInk(g, upx, fill, w = 1) {
  g.fillStyle = fill;
  g.fill();
  ink(g, upx, w);
}
function roundTree(g, upx, x, y, r, col = "#4f7a3a") {
  g.fillStyle = "#5a3e24";
  g.fillRect(x - r * 0.12, y - r * 0.9, r * 0.24, r * 0.9);
  g.beginPath();
  g.arc(x, y - r * 1.2, r * 0.7, 0, TAU);
  fillInk(g, upx, col, 0.8);
}
function water(g, upx, y0 = 0.2) {
  g.beginPath();
  g.ellipse(0, 0.36, 0.96, 0.33, 0, 0, TAU);
  g.save();
  g.clip();
  g.fillStyle = "#4f9ccc";
  g.fillRect(-1, y0, 2, 1);
  g.strokeStyle = "rgba(230,245,255,.75)";
  g.lineWidth = 0.9 / upx;
  g.beginPath();
  for (const [x, y] of [[-0.6, y0 + 0.14], [0.1, y0 + 0.24], [0.5, y0 + 0.12], [-0.25, y0 + 0.32]]) {
    g.moveTo(x - 0.14, y); g.quadraticCurveTo(x - 0.07, y - 0.05, x, y); g.quadraticCurveTo(x + 0.07, y + 0.05, x + 0.14, y);
  }
  g.stroke();
  g.restore();
}

function paintForest(g, upx) {
  // a blue-green ridge in the haze, then a valley of pines and broadleaf trees
  g.beginPath();
  g.moveTo(-0.95, 0.3); g.bezierCurveTo(-0.7, -0.6, -0.35, -0.75, -0.05, -0.45); g.bezierCurveTo(0.2, -0.85, 0.65, -0.7, 0.95, 0.1);
  g.lineTo(0.95, 0.36); g.lineTo(-0.95, 0.36); g.closePath();
  fillInk(g, upx, "#5d7f86", 1);
  g.fillStyle = "rgba(236,242,246,.55)";
  g.beginPath(); g.ellipse(0, -0.12, 0.92, 0.13, 0, 0, TAU); g.fill();
  g.beginPath();
  g.moveTo(-0.95, 0.36); g.bezierCurveTo(-0.6, -0.05, -0.2, 0.0, 0.1, 0.08); g.bezierCurveTo(0.45, -0.08, 0.75, -0.02, 0.95, 0.2); g.lineTo(0.95, 0.4); g.lineTo(-0.95, 0.4);
  g.closePath();
  fillInk(g, upx, "#4d7a3c", 0.9);
  roundTree(g, upx, -0.2, 0.36, 0.34, "#c8742e");
  pine(g, upx, -0.66, 0.44, 0.62);
  pine(g, upx, -0.44, 0.48, 0.5, "#3a6a3a");
  roundTree(g, upx, 0.3, 0.42, 0.3, "#5f8f3e");
  pine(g, upx, 0.64, 0.42, 0.66);
  pine(g, upx, 0.06, 0.5, 0.42, "#2a5230");
}

function paintCoast(g, upx) {
  water(g, upx, 0.24);
  // dune with sea grass
  g.beginPath();
  g.moveTo(-0.95, 0.32); g.bezierCurveTo(-0.6, 0.02, 0.1, 0.0, 0.55, 0.3); g.closePath();
  fillInk(g, upx, "#e2cc96", 0.9);
  g.strokeStyle = "#7a8a3a";
  g.lineWidth = Math.max(0.9 / upx, 0.04);
  g.beginPath();
  for (const x of [-0.7, -0.62, 0.26, 0.34]) { g.moveTo(x, 0.22); g.lineTo(x - 0.05, 0.06); g.moveTo(x, 0.22); g.lineTo(x + 0.05, 0.08); }
  g.stroke();
  // lighthouse
  poly(g, [-0.36, 0.14, -0.28, -0.82, -0.04, -0.82, 0.04, 0.14]);
  g.fillStyle = "#f4f1ea";
  g.fill();
  g.save();
  g.clip();
  g.fillStyle = "#b8402e";
  g.fillRect(-0.4, -0.58, 0.5, 0.16);
  g.fillRect(-0.4, -0.22, 0.5, 0.16);
  g.restore();
  poly(g, [-0.36, 0.14, -0.28, -0.82, -0.04, -0.82, 0.04, 0.14]);
  ink(g, upx, 1);
  g.beginPath(); g.rect(-0.3, -1.02, 0.28, 0.2);
  fillInk(g, upx, "#f2d27a", 0.9);
  poly(g, [-0.36, -1.02, -0.16, -1.22, 0.04, -1.02]);
  fillInk(g, upx, "#3a3430", 0.9);
  // light beams
  g.fillStyle = "rgba(255,236,160,.45)";
  poly(g, [-0.02, -0.96, 0.7, -1.18, 0.7, -0.82]);
  g.fill();
}

/** A Korean hall (전각): stone terrace, red pillars, green eaves board, and a grey tiled hip-and-gable roof with upturned corners. */
function paintPavilion(g, upx) {
  // stone terrace (월대)
  poly(g, [-0.86, 0.36, -0.8, 0.2, 0.8, 0.2, 0.86, 0.36]);
  fillInk(g, upx, "#cfc6b2", 1);
  // wall: pale panels behind red pillars
  g.beginPath();
  g.rect(-0.62, -0.24, 1.24, 0.44);
  fillInk(g, upx, "#e9dcc0", 1);
  g.fillStyle = "#a8382c";
  for (const x of [-0.62, -0.32, -0.04, 0.24, 0.54]) g.fillRect(x, -0.24, 0.08, 0.44);
  // doors
  g.fillStyle = "#5a3a22";
  g.fillRect(-0.2, -0.1, 0.4, 0.3);
  // eaves board in dancheong green
  g.fillStyle = "#3f7a5a";
  g.fillRect(-0.7, -0.32, 1.4, 0.1);
  // roof: wide eaves that curl up at the corners, a ridge on top
  g.beginPath();
  g.moveTo(-1.02, -0.36);
  g.quadraticCurveTo(-0.84, -0.3, -0.7, -0.3);
  g.lineTo(0.7, -0.3);
  g.quadraticCurveTo(0.84, -0.3, 1.02, -0.36);
  g.quadraticCurveTo(0.7, -0.5, 0.5, -0.86);
  g.lineTo(-0.5, -0.86);
  g.quadraticCurveTo(-0.7, -0.5, -1.02, -0.36);
  g.closePath();
  fillInk(g, upx, "#5d6470", 1.1);
  // tile rows
  g.strokeStyle = "rgba(20,24,30,.45)";
  g.lineWidth = 0.8 / upx;
  g.beginPath();
  for (let k = -3; k <= 3; k++) { g.moveTo(k * 0.13, -0.84); g.lineTo(k * 0.21, -0.32); }
  g.stroke();
  // ridge
  g.beginPath();
  g.rect(-0.54, -0.93, 1.08, 0.09);
  fillInk(g, upx, "#3f444e", 0.9);
}

function paintMound(g, upx) {
  // a flat-topped earthen platform mound with a stair and a thatched temple house
  poly(g, [-0.92, 0.36, -0.52, -0.38, 0.52, -0.38, 0.92, 0.36]);
  fillInk(g, upx, "#7f9048", 1.1);
  g.fillStyle = "rgba(40,50,10,.18)";
  poly(g, [0.52, -0.38, 0.92, 0.36, 0.5, 0.36]);
  g.fill();
  poly(g, [-0.1, 0.36, -0.06, -0.38, 0.06, -0.38, 0.1, 0.36]);
  g.fillStyle = "#b89a62";
  g.fill();
  g.strokeStyle = "rgba(80,60,30,.6)";
  g.lineWidth = 0.7 / upx;
  g.beginPath();
  for (let y = -0.28; y < 0.36; y += 0.12) { g.moveTo(-0.1, y); g.lineTo(0.1, y); }
  g.stroke();
  g.beginPath(); g.rect(-0.3, -0.66, 0.6, 0.28);
  fillInk(g, upx, "#b0844e", 0.9);
  poly(g, [-0.42, -0.62, 0, -1.0, 0.42, -0.62]);
  fillInk(g, upx, "#c9a860", 0.9);
  g.fillStyle = "#3a2a18";
  g.fillRect(-0.06, -0.56, 0.12, 0.18);
}

function paintCarved(g, upx) {
  // a granite ridge with four carved heads
  g.beginPath();
  g.moveTo(-0.95, 0.36); g.lineTo(-0.9, -0.3); g.lineTo(-0.7, -0.62); g.lineTo(-0.3, -0.86); g.lineTo(0.1, -0.9); g.lineTo(0.5, -0.76);
  g.lineTo(0.8, -0.5); g.lineTo(0.95, -0.1); g.lineTo(0.95, 0.36); g.closePath();
  fillInk(g, upx, "#8f959c", 1.1);
  // talus
  g.beginPath(); g.moveTo(-0.9, 0.36); g.quadraticCurveTo(0, -0.02, 0.9, 0.36); g.closePath();
  g.fillStyle = "#b0aaa0"; g.fill();
  for (const [hx, hy, r] of [[-0.54, -0.42, 0.17], [-0.2, -0.5, 0.18], [0.12, -0.48, 0.16], [0.44, -0.4, 0.16]]) {
    g.beginPath(); g.ellipse(hx, hy, r * 0.8, r, 0, 0, TAU);
    fillInk(g, upx, "#c6c8c8", 0.9);
    g.fillStyle = "rgba(40,44,50,.35)";
    g.beginPath(); g.ellipse(hx + r * 0.3, hy + r * 0.1, r * 0.35, r * 0.8, 0, 0, TAU); g.fill();
    g.fillStyle = "rgba(40,44,50,.5)";
    g.fillRect(hx - r * 0.4, hy - r * 0.2, r * 0.25, r * 0.12);
    g.fillRect(hx + r * 0.1, hy - r * 0.2, r * 0.25, r * 0.12);
  }
  pine(g, upx, -0.72, 0.42, 0.42);
  pine(g, upx, 0.66, 0.44, 0.46);
  pine(g, upx, 0.84, 0.4, 0.36, "#3a6a3a");
}

const MOTIF_PAINT = {
  peak: paintPeak, forest: paintForest, coast: paintCoast, mound: paintMound, carved: paintCarved, pavilion: paintPavilion,
  hall: (g, upx) => paintUniversity(g, upx, 0),
  redhall: (g, upx) => paintUniversity(g, upx, 1),
  spire: (g, upx) => paintUniversity(g, upx, 2),
};

// --- plaques --------------------------------------------------------------------------------------------------------

const PLAQUE_FONT = SERIF;

/**
 * A name plate centred under (x, y) in screen css px (call with a screen transform): dark bronze plate, gold rim, the
 * name in small caps-ish serif and an optional second line (sub). `kind` tints the rim (a wonder kind).
 * Returns the plate's box [x0, y0, x1, y1] (css px) for decluttering.
 */
export function drawPlaque(ctx, text, x, y, { kind = "landmark", sub = "", scale = 1, measureOnly = false } = {}) {
  const fs = 10.5 * scale, fs2 = 9 * scale;
  ctx.font = `600 ${fs.toFixed(1)}px ${PLAQUE_FONT}`;
  const tw = ctx.measureText(text).width;
  let sw = 0;
  if (sub) {
    ctx.font = `${fs2.toFixed(1)}px ${SANS}`;
    sw = ctx.measureText(sub).width;
  }
  const w = Math.max(tw, sw) + 14 * scale, h = (sub ? 27 : 16) * scale;
  const x0 = x - w / 2, y0 = y;
  if (measureOnly) return [x0, y0, x0 + w, y0 + h];
  const rim = WONDER_KINDS[kind]?.ring || "#c9a45c";
  const r = 4 * scale;
  ctx.beginPath();
  ctx.moveTo(x0 + r, y0); ctx.lineTo(x0 + w - r, y0); ctx.quadraticCurveTo(x0 + w, y0, x0 + w, y0 + r);
  ctx.lineTo(x0 + w, y0 + h - r); ctx.quadraticCurveTo(x0 + w, y0 + h, x0 + w - r, y0 + h);
  ctx.lineTo(x0 + r, y0 + h); ctx.quadraticCurveTo(x0, y0 + h, x0, y0 + h - r);
  ctx.lineTo(x0, y0 + r); ctx.quadraticCurveTo(x0, y0, x0 + r, y0);
  ctx.closePath();
  const grad = ctx.createLinearGradient(0, y0, 0, y0 + h);
  grad.addColorStop(0, "rgba(46,34,20,.95)");
  grad.addColorStop(1, "rgba(22,16,8,.95)");
  ctx.fillStyle = grad;
  ctx.fill();
  ctx.lineWidth = 1.2;
  ctx.strokeStyle = rim;
  ctx.stroke();
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.font = `600 ${fs.toFixed(1)}px ${PLAQUE_FONT}`;
  ctx.fillStyle = "#f6e7bf";
  ctx.fillText(text, x, y0 + 8.4 * scale);
  if (sub) {
    ctx.font = `${fs2.toFixed(1)}px ${SANS}`;
    ctx.fillStyle = "#c9b98f";
    ctx.fillText(sub, x, y0 + 19.6 * scale);
  }
  return [x0, y0, x0 + w, y0 + h];
}
