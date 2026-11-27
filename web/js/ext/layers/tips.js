// Hover tooltips for the map-art layers (HTML strings; every data value is escaped). Each says where the number comes
// from and the caveat that matters for it (a port placed at its town; a park drawn at one point inside it).
import { esc, compact, int, pct } from "../../format.js";
import { t, hasKey } from "../../i18n.js";
import { areaLine, placeHtml } from "../../place.js";

const muted = (s) => `<span class="muted">${s}</span>`;
const num = (n) => (n == null || !Number.isFinite(n) ? "–" : compact(n));
const tierName = (tiers, k) => tiers?.[k]?.name || "";
const share = (part, whole) => (Number.isFinite(part) && whole > 0 ? ` (${pct(part / whole, 0)})` : "");

// A site's 시군구 and 시도, from its codes; the data's own Korean line when a code is missing.
const where = (x) => areaLine({ county: x.county, state: x.state, fallback: x.place || x.state || "" });

export const tips = {
  port(p, m) {
    const infra = m.data.infrastructure || {};
    const lines = [
      `<b>${placeHtml(p)}</b> ${muted(esc(where(p)))}`,
      t("layers.port_line", { tier: esc(tierName(infra.port_tiers, p.tier)), rank: esc(p.rank), tons: num(p.tons), year: esc(p.year ?? "") }),
    ];
    if (p.foreign != null || p.coastal != null) lines.push(t("layers.port_foreign", { foreign: num(p.foreign), share: share(p.foreign, p.tons), coastal: num(p.coastal) }));
    if (p.imports != null || p.exports != null) lines.push(t("layers.port_trade", { imports: num(p.imports), exports: num(p.exports) }));
    lines.push(muted(t(p.located_by === "unlocode" ? "layers.port_src_unlocode" : "layers.port_src_wikidata")));
    return lines.join("<br>");
  },
  airport(a, m) {
    const infra = m.data.infrastructure || {};
    const lines = [
      `<b>${placeHtml(a)} (${esc(a.id)})</b> ${muted(esc(where(a)))}`,
      t("layers.airport_line", { tier: esc(tierName(infra.airport_tiers, a.tier)), rank: esc(a.rank) }),
      t("layers.airport_pax", { pax: num(a.passengers), year: esc(a.year ?? ""), flights: num(a.flights) }),
    ];
    if (a.cargo_tons != null) lines.push(t("layers.airport_cargo", { tons: num(a.cargo_tons) }));
    lines.push(muted(t("layers.airport_src")));
    return lines.join("<br>");
  },
  wonder(x, m) {
    const kind = t(hasKey(`layers.kind_${x.kind}`) ? `layers.kind_${x.kind}` : "layers.kind_wonder");
    const rule = m.data.wonders?.rules?.find((r) => r.id === x.rule);
    const mt = x.metrics || {};
    const lines = [`<b>${placeHtml(x)}</b> ${muted(esc(where(x)))}`];
    if (x.rule === "university") {
      lines.push(t("layers.uni_line", { kind, rank: esc(x.rank) }));
      if (mt.students != null) lines.push(t("layers.uni_students", { n: int(mt.students), year: esc(mt.year) }));
    } else if (x.rule === "world_heritage") {
      lines.push(t("layers.whs_line", { kind, id: esc(mt.whs_id) }));
    } else {
      lines.push(t("layers.park_line", { kind, rank: esc(x.rank) }));
      if (mt.visits != null) lines.push(t("layers.park_visits", { n: num(mt.visits), year: esc(mt.year) }));
    }
    if (rule?.text) lines.push(muted(esc(rule.text)));
    return lines.join("<br>");
  },
};
