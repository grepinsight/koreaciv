// Hover tooltips for the map-art layers (HTML strings; every data value is escaped). Each says where the number comes
// from and the caveat that matters for it (a port placed at its town; a park drawn at one point inside it).
import { esc, compact, int, pct } from "../../format.js";
import { WONDER_KINDS } from "../../render/art/sites.js";

const muted = (s) => `<span class="muted">${s}</span>`;
const num = (n) => (n == null || !Number.isFinite(n) ? "–" : compact(n));
const tierName = (tiers, k) => tiers?.[k]?.name || "";
const share = (part, whole) => (Number.isFinite(part) && whole > 0 ? ` (${pct(part / whole, 0)})` : "");

export const tips = {
  port(p, m) {
    const infra = m.data.infrastructure || {};
    const lines = [
      `<b>${esc(p.name)}</b> ${muted(esc(p.place || p.state || ""))}`,
      `${esc(tierName(infra.port_tiers, p.tier))} · #${esc(p.rank)} by cargo · <b>${num(p.tons)}</b> R/T in ${esc(p.year ?? "")}`,
    ];
    if (p.foreign != null || p.coastal != null) lines.push(`Foreign ${num(p.foreign)}${share(p.foreign, p.tons)} · coastal ${num(p.coastal)}`);
    if (p.imports != null || p.exports != null) lines.push(`Imports ${num(p.imports)} · exports ${num(p.exports)}`);
    const where = p.located_by === "unlocode" ? "placed at its UN/LOCODE location, which can be the town rather than the quay" : "placed at its Wikidata point";
    lines.push(muted(`해양수산부 port cargo table (KOSIS), revenue tons; ${where}.`));
    return lines.join("<br>");
  },
  airport(a, m) {
    const infra = m.data.infrastructure || {};
    const lines = [
      `<b>${esc(a.id)} · ${esc(a.name)}</b> ${muted(esc(a.place || a.state || ""))}`,
      `${esc(tierName(infra.airport_tiers, a.tier))} · #${esc(a.rank)} by passengers`,
      `<b>${num(a.passengers)}</b> passengers in ${esc(a.year ?? "")} · ${num(a.flights)} flights`,
    ];
    if (a.cargo_tons != null) lines.push(`Cargo ${num(a.cargo_tons)} tons`);
    lines.push(muted("한국공항공사 airport statistics (KOSIS): arrivals plus departures, domestic plus international."));
    return lines.join("<br>");
  },
  wonder(x, m) {
    const k = WONDER_KINDS[x.kind]?.name || "Wonder";
    const rule = m.data.wonders?.rules?.find((r) => r.id === x.rule);
    const mt = x.metrics || {};
    const lines = [`<b>${esc(x.name)}</b> ${muted(esc(x.place || x.state || ""))}`];
    if (x.name_en && x.name_en !== x.name) lines.push(muted(esc(x.name_en)));
    if (x.rule === "university") {
      lines.push(`${esc(k)} · #${esc(x.rank)} by enrolled students`);
      if (mt.students != null) lines.push(`<b>${int(mt.students)}</b> students at the main campus (대학알리미 ${esc(mt.year)})`);
    } else if (x.rule === "world_heritage") {
      lines.push(`UNESCO ${esc(k)} · World Heritage no. ${esc(mt.whs_id)}`);
    } else {
      lines.push(`${esc(k)} · #${esc(x.rank)} by visitors`);
      if (mt.visits != null) lines.push(`<b>${num(mt.visits)}</b> visitors in ${esc(mt.year)} (국립공원공단)`);
    }
    if (rule?.text) lines.push(muted(esc(rule.text)));
    return lines.join("<br>");
  },
};
