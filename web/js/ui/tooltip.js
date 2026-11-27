import { esc, int, popShort, compact } from "../format.js";
import { lensTipHtml } from "./lenses.js";
import { glyph } from "./icon.js";
import { FOREIGN } from "../world.js";
import { cityFull, placeLine, placeName } from "../place.js";
import { t } from "../i18n.js";

const el = () => document.getElementById("tooltip");

const nameOf = (table, id) => table.find((t) => t.id === id)?.name;

export function showCellTooltip(mx, my, w, i, lens, showResources = true, lensStats = null) {
  const raw = w.raw;
  const lines = [];
  const city = w.cityByCell.get(i);
  if (city) lines.push(`<b>${esc(placeName(city))}</b> <span class="muted">${t("common.people", { n: popShort(city.population) })}</span>`);

  const wt = w.water[i];
  if (wt) {
    const depth = raw.elev[i] < 0 ? ` <span class="muted">${t("map.tip_depth", { n: int(-raw.elev[i]) })}</span>` : "";
    lines.push(`<b>${esc(nameOf(w.tables.water, wt) || t("map.tip_water"))}</b>${depth}`);
  } else {
    const cover = w.cover[i] > 0 ? nameOf(w.tables.cover, w.cover[i]) : null;
    const relief = w.relief[i] > 0 ? nameOf(w.tables.relief, w.relief[i]) : null;
    const terrain = [cover, relief].filter(Boolean).join(", ") || (relief ?? t("map.tip_land"));
    lines.push(`<b>${esc(terrain)}</b> <span class="muted">${int(raw.elev[i])} m</span>`);
  }
  const o = raw.owner[i];
  if (o >= 0) {
    const county = raw.county?.[i] >= 0 ? raw.counties?.[raw.county[i]] : null;
    lines.push(esc(placeLine(county, raw.states[o])));
    if (lens) lines.push(`${glyph(lens, 13)} ${lensTipHtml(lens, lens.values?.[i], lensStats, county ? placeName(county) : "", raw.county?.[i] ?? -1)}`);
  } else if (o === FOREIGN) {
    lines.push(`<span class="muted">${t("map.tip_foreign")}</span>`);
  }
  const res = showResources && w.resources?.byCell.get(i);
  if (res) {
    for (const it of res.slice(0, 4)) {
      const type = w.resources.typeById.get(it.type);
      const num = it.value == null ? "" : Math.abs(it.value) < 1e6 ? int(it.value) : compact(it.value);
      const val = !num ? "" : type.unit ? t("map.tip_amount", { n: num, unit: esc(type.unit) }) : num;
      const named = it.name && it.name !== type.name;
      const kind = [named ? esc(type.name) : "", val].filter(Boolean).join(", ");
      lines.push(`<span style="color:${esc(type.color || "#efe4c6")}">${glyph(type, 13)}</span> ${esc(it.name || type.name)} <span class="muted">${kind}</span>`);
      if (it.detail) lines.push(`<span class="muted">${esc(it.detail)}</span>`);
      if (it.source_note) lines.push(`<span class="muted">${esc(it.source_note)}</span>`);
    }
    if (res.length > 4) lines.push(`<span class="muted">${t("map.tip_more", { n: res.length - 4 })}</span>`);
  }
  if (city) lines.push(`<span class="muted">${t("map.tip_open_city")}</span>`);
  else if (o >= 0) lines.push(`<span class="muted">${t("map.tip_open_state", { name: esc(placeName(raw.states[o])) })}</span>`);
  show(mx, my, lines.join("<br>"));
}

/**
 * A tooltip with ready-made content: a string is HTML (escape any data yourself with format.js esc), {text} is
 * plain text. Used for registered static layers' tooltip(item).
 */
export function showHtmlTooltip(mx, my, content) {
  if (content == null || content === "") return hideTooltip();
  const html = typeof content === "string" ? content : esc(content.text ?? "");
  show(mx, my, html);
}

export function showCityTooltip(mx, my, city) {
  show(mx, my, `<b>${esc(cityFull(city))}</b><br><span class="muted">${t("map.tip_open_city")}</span>`);
}

function show(mx, my, html) {
  const tip = el();
  tip.innerHTML = html;
  tip.hidden = false;
  const r = tip.getBoundingClientRect();
  tip.style.left = Math.max(4, Math.min(window.innerWidth - r.width - 8, mx + 16)) + "px";
  tip.style.top = Math.max(4, Math.min(window.innerHeight - r.height - 8, my + 16)) + "px";
}

export function hideTooltip() {
  el().hidden = true;
}
