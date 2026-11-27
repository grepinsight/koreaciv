// Two small inline-SVG charts for tooltips, cards and panel sections. Both return HTML strings and take
// series = [{year, value}]; the caller formats values for the <title> of each mark.
import { esc } from "../format.js";

/** A line over the years with its last point marked: a line's passengers per year. */
export function miniLine(series, { w = 132, h = 30, color = "#ecd08e", fmt = String, label = "" } = {}) {
  if (series.length < 2) return "";
  const vals = series.map((p) => p.value);
  const lo = Math.min(...vals), hi = Math.max(...vals);
  const span = hi - lo || 1;
  const X = (k) => 3 + (k / (series.length - 1)) * (w - 6);
  const Y = (v) => 4 + (1 - (v - lo) / span) * (h - 8);
  const d = series.map((p, k) => `${k ? "L" : "M"}${X(k).toFixed(1)} ${Y(p.value).toFixed(1)}`).join("");
  const last = series.at(-1);
  return `<svg class="mini-chart" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" role="img" aria-label="${esc(label)}">
    <path d="${d}" fill="none" stroke="${esc(color)}" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"/>
    ${series.map((p, k) => `<circle cx="${X(k).toFixed(1)}" cy="${Y(p.value).toFixed(1)}" r="${p === last ? 2.6 : 1.2}" fill="${esc(color)}"><title>${esc(`${p.year}: ${fmt(p.value)}`)}</title></circle>`).join("")}
  </svg>`;
}

/** Bars above and below a zero line: a signed series such as net migration per year. */
export function miniBars(series, { w = 300, h = 64, up = "#3fa9f5", down = "#f08a24", fmt = String, label = "" } = {}) {
  if (!series.length) return "";
  const max = Math.max(1e-9, ...series.map((p) => Math.abs(p.value)));
  const hasUp = series.some((p) => p.value > 0), hasDown = series.some((p) => p.value < 0);
  const top = 4, bottom = h - 14;
  const zero = hasUp && hasDown ? (top + bottom) / 2 : hasDown ? top : bottom;
  const reach = hasUp && hasDown ? (bottom - top) / 2 : bottom - top;
  const step = (w - 4) / series.length, bw = Math.max(2, step - 3);
  const bars = series.map((p, k) => {
    const len = Math.max(1, (Math.abs(p.value) / max) * reach);
    const x = 2 + k * step + (step - bw) / 2;
    return `<rect x="${x.toFixed(1)}" y="${(p.value >= 0 ? zero - len : zero).toFixed(1)}" width="${bw.toFixed(1)}" height="${len.toFixed(1)}" rx="1" fill="${p.value >= 0 ? up : down}"><title>${esc(`${p.year}: ${fmt(p.value)}`)}</title></rect>`;
  }).join("");
  const first = series[0], last = series.at(-1);
  return `<svg class="mini-chart mini-bars" viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(label)}">
    <line x1="2" x2="${w - 2}" y1="${zero.toFixed(1)}" y2="${zero.toFixed(1)}" class="mini-zero"/>
    ${bars}
    <text x="2" y="${h - 2}" class="mini-ax">${esc(first.year)}</text><text x="${w - 2}" y="${h - 2}" text-anchor="end" class="mini-ax">${esc(last.year)}</text>
  </svg>`;
}
