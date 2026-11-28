// Shared building blocks for the city and state panels (both render into #city-panel).
import { compact, esc, int, money, moneyFull, pct, yieldValue } from "../format.js";
import { NATION, TERMS } from "../locale.js";
import { icon, glyph } from "./icon.js";
import { t } from "../i18n.js";
import { rankButton } from "./listingLinks.js";

// Industry → a "district" glyph: SVG icons i-<key> from icons.js; these emoji are only the fallback.
export const DISTRICT_ICON = {
  agriculture: "🌾", mining: "⛏️", construction: "🏗️", manufacturing: "🏭", wholesale: "📦", retail: "🛍️",
  transportation: "🚢", utilities: "⚡", information: "📡", finance: "🏦", real_estate: "🏘️", professional: "🔬",
  management: "🏢", admin: "🗂️", education: "🎓", health: "🏥", arts: "🎭", accommodation: "🍽️", other: "🔧",
  public_admin: "🏛️", trade: "🛍️", water_waste: "🚰", business: "🔬", government: "🏛️", culture_other: "🎭",
};

const panelEl = () => document.getElementById("city-panel");

// Yield tiles; `ranks` (optional) adds "#3 of 49" under each.
// rankSet: {set: "city" | "state", origin: the place's id} makes each rank a button that opens the full ranking.
// A tile is about 66px wide: the rank is "#12" alone, and the section title says among how many (the hover text and
// the button's label say it in full).
export function yieldGrid(nation, yields, ranks = null, rankOf = 0, rankSet = null) {
  return nation.yields
    .map((y) => {
      const v = yields?.[y.key];
      const r = ranks?.[y.key];
      const gold = y.key === "gold";
      const label = gold ? t("panel.gdp") : y.label;
      const title = t("panel.tile_title", { label: gold ? t("panel.gdp_paren", { label: y.label }) : y.label, description: y.description || "" });
      return `<div class="yield-tile" title="${esc(title)}">
        <div class="ico" style="color:${esc(y.color)}">${glyph(y, 20)}</div>
        <div class="val" style="color:${esc(y.color)}">${yieldValue(y, v)}</div>
        <div class="lbl">${esc(label)}</div>
        ${r ? `<div class="rank" title="${t(rankSet?.set === "city" ? "panel.rank_title_city" : "panel.rank_title", { n: rankOf })}">${
          rankSet ? rankButton(rankSet.set, y.key, rankSet.origin, r, rankOf, nation, t("panel.rank_short", { r })) : t("panel.rank_short", { r })}</div>` : ""}</div>`;
    })
    .join("");
}

// One "value ▲ national value" row. higherIsGood: true / false / null (neutral).
export function statRow(ic, fallback, label, v, nv, fmt, higherIsGood) {
  let cmp = "";
  if (v != null && nv != null && nv !== 0) {
    const ratio = v / nv;
    const cls = Math.abs(ratio - 1) < 0.03 || higherIsGood == null ? "" : (higherIsGood ? ratio >= 1 : ratio <= 1) ? "good" : "bad";
    // Within 3% of the national value reads as level: no arrow, no colour (the colour uses the same band).
    const arrow = Math.abs(ratio - 1) < 0.03 ? "≈" : ratio > 1 ? "▲" : "▼";
    cmp = `<span class="cmp ${cls}">${t("panel.versus_nation", { arrow, nation: NATION.abbr, value: fmt(nv) })}</span>`;
  }
  return `<div class="stat-row"><span class="sl">${icon(ic, fallback, { size: 14 })}${esc(label)}</span><span><b>${fmt(v)}</b>${cmp}</span></div>`;
}

// Rows for the measures the data build carries: a measure no file has yet (income, unemployment) leaves no row.
export function amenities(o, n) {
  const rows = [
    ["unemployment", "😐", t("panel.unemployment"), o.unemployment, n.unemployment, (x) => pct(x), false],
    ["l-income", "💵", t("panel.median_income"), o.median_income, n.median_income, moneyFull, true],
    ["l-home", "🏠", t("panel.home_value"), o.home_value, n.home_value, moneyFull, null],
    ["l-homeownership", "🔑", t("panel.median_rent"), o.median_rent, n.median_rent, moneyFull, false],
    [null, "⚖️", t("panel.rent_burden"), o.rent_burden, n.rent_burden, (x) => pct(x), false],
  ];
  return rows.filter((r) => r[3] != null).map((r) => statRow(...r)).join("");
}

// GDP per person and the farm workers behind the Food yield, each against the national figure.
export function economyRows(o, n) {
  const per = (x) => (x.gdp != null && x.population ? x.gdp / x.population : null);
  // Farm workers are the farm census counts (`farm`), whatever unit the Food yield is in.
  const farmWorkers = (x) => (x.farm ? Object.values(x.farm).reduce((sum, v) => sum + (Number.isFinite(v) ? v : 0), 0) : null);
  const farmShare = (x) => (farmWorkers(x) != null && x.population ? farmWorkers(x) / x.population : null);
  return [
    per(o) != null ? statRow("y-gold", "💰", t("panel.gdp_per_person"), per(o), per(n), money, true) : "",
    farmShare(o) != null ? statRow("y-food", "🌾", t("panel.farm_per_1000"), farmShare(o), farmShare(n), (x) => (x * 1000).toFixed(1), null) : "",
  ].join("");
}

// Workers at establishments by industry, where the work is done, with location quotients vs. the nation
// ("specialisation"). limit = max rows (0 = all).
export function industries(o, nation, limit = 0) {
  const n = nation.nation;
  const total = o.employed || 1;
  const nTotal = n.employed || 1;
  let rows = Object.entries(o.jobs || {})
    .filter(([, v]) => v > 0)
    .sort((a, b) => b[1] - a[1]);
  if (limit) rows = rows.slice(0, limit);
  if (!rows.length) return `<p class="muted">${t("panel.no_industry")}</p>`;
  const maxShare = rows[0][1] / total;
  return rows
    .map(([k, v]) => {
      const share = v / total;
      const nShare = (n.jobs?.[k] || 0) / nTotal;
      const lq = nShare > 0 ? share / nShare : 1;
      const tip = t("panel.lq_tip", { x: lq.toFixed(1) });
      const badge = lq >= 1.3 ? `<span class="lq hi" title="${tip}">×${lq.toFixed(1)}</span>`
        : lq <= 0.6 ? `<span class="lq lo" title="${tip}">×${lq.toFixed(1)}</span>` : "";
      return `<div class="ind"><span aria-hidden="true">${icon(`i-${k}`, DISTRICT_ICON[k] || "•")}</span>
        <span>${esc(nation.industries?.[k] || k)}${badge}</span><span class="n">${t("panel.ind_count", { n: compact(v), share: pct(share, 0) })}</span>
        <div class="bar"><i style="width:${(share / maxShare) * 100}%;background:${lq >= 1.3 ? "#9fd76a" : "#c9a45c"}"></i></div></div>`;
    })
    .join("");
}

export const gdpRow = (o) =>
  o.gdp != null
    ? `<div class="stat-row"><span class="sl">${icon("y-gold", "💰", { size: 14 })}${o.gdp_year ? t("panel.gdp_year", { year: o.gdp_year }) : t("panel.gdp")}</span><span><b>${money(o.gdp)}</b></span></div>`
    : "";

// "▲ 3.4% since 2021" from growth / growth_years (cities and states), compared with the nation in the tooltip.
// Empty when growth is missing (null means "not measured", never zero).
export function growthSpan(o, n = null) {
  if (!Number.isFinite(o?.growth)) return "";
  const yrs = Array.isArray(o.growth_years) && o.growth_years.length === 2 ? o.growth_years : null;
  const p = (g) => `${g >= 0 ? "+" : "−"}${Math.abs(g * 100).toFixed(1)}%`;
  const period = yrs ? t("panel.growth_range", { from: yrs[0], to: yrs[1] }) : t("panel.recent_years");
  const tip = Number.isFinite(n?.growth)
    ? t("panel.growth_tip_nation", { period, change: p(o.growth), nation: NATION.short, nchange: p(n.growth) })
    : t("panel.growth_tip", { period, change: p(o.growth) });
  const cls = o.growth >= 0 ? "good" : "bad";
  return ` <span class="growth ${cls}" title="${esc(tip)}">${o.growth >= 0 ? "▲" : "▼"} ${Math.abs(o.growth * 100).toFixed(1)}%${
    yrs ? ` <span class="since">${t("panel.since", { year: yrs[0] })}</span>` : ""}</span>`;
}

export const popLine = (o, extra = "") =>
  `<div class="cp-pop">${icon("pop", "👥", { size: 16 })} ${o.employed != null
    ? t("panel.pop_jobs", { pop: int(o.population), jobs: int(o.employed), tip: t("panel.jobs_tip") })
    : t("panel.pop", { pop: int(o.population) })}${extra}</div>`;

// "Residents: …; GDP: …; jobs: …; farm workers: …" from nation.json's vintages.
export function sourceLine(nation) {
  const parts = [["src_residents", nation.vintage], ["src_gdp", nation.gdp_vintage], ["src_jobs", nation.jobs_vintage], ["src_farm", nation.farm_vintage]];
  const text = parts.filter(([, v]) => v).map(([k, v]) => t(`panel.${k}`, { v: esc(v) })).join("; ");
  return text ? `${text}.` : "";
}

/**
 * Fill and show the panel.
 * spec: {kind: "city"|"state", kindLabel?, stripe, title, sub, headExtra, sections: [{title, html, key?}], foot, onClose,
 * onPedia, wire(panel)}
 */
export function showPanel(spec) {
  const panel = panelEl();
  panel.dataset.kind = spec.kind;
  const kind = spec.kindLabel || (spec.kind === "state" ? TERMS.state : t("panel.kind_city"));
  panel.setAttribute("aria-label", t("panel.aria", { kind, title: spec.title }));
  panel.innerHTML = `
    <div class="sheet-grip" aria-hidden="true"></div>
    <div class="cp-head">
      <div class="stripe" style="background:${spec.stripe}"></div>
      <button class="icon-btn cp-close" aria-label="${t("panel.close_label")}" title="${t("panel.close_title")}">${icon("close", "✕", { size: 13 })}</button>
      <div class="cp-kind">${esc(kind)}</div>
      <h2 class="cp-name" lang="ko">${spec.titleHtml ?? esc(spec.title)}</h2>
      ${spec.sub ? `<div class="cp-full">${spec.sub}</div>` : ""}
      ${spec.headExtra || ""}
    </div>
    ${spec.sections.filter(Boolean).map((s) => `<section class="cp-section"${s.key ? ` data-sec="${s.key}"` : ""}><h3>${s.title}</h3>${s.html}</section>`).join("")}
    <div class="cp-foot">${spec.foot || ""} <a href="#" data-pedia>${t("panel.almanac_link")}</a></div>`;
  panel.hidden = false;
  panel.scrollTop = 0;
  panel.classList.remove("dragging-sheet");
  panel.style.transform = "";
  document.body.classList.add("panel-open");
  panel.querySelector(".cp-close").onclick = spec.onClose;
  panel.querySelector("[data-pedia]").onclick = (e) => {
    e.preventDefault();
    spec.onPedia?.();
  };
  spec.wire?.(panel);
}

export function hidePanel() {
  const panel = panelEl();
  panel.hidden = true;
  panel.innerHTML = "";
  delete panel.dataset.kind;
  document.body.classList.remove("panel-open");
}

// Bottom-sheet swipe-down to close (mobile). Installed once.
export function installSheetSwipe(onClose) {
  const panel = panelEl();
  let start = null;
  panel.addEventListener("pointerdown", (e) => {
    if (e.pointerType === "mouse" || !matchMedia("(max-width: 700px)").matches) return;
    // Only from the grip/head, or anywhere while the sheet is scrolled to the top.
    const fromHead = e.target.closest(".sheet-grip, .cp-head");
    if (!fromHead && panel.scrollTop > 0) return;
    if (e.target.closest("button, a, input")) return;
    start = { y: e.clientY, id: e.pointerId, dy: 0, head: !!fromHead };
  });
  panel.addEventListener("pointermove", (e) => {
    if (!start || e.pointerId !== start.id) return;
    start.dy = Math.max(0, e.clientY - start.y);
    if (start.dy > 6 && (start.head || panel.scrollTop <= 0)) {
      panel.classList.add("dragging-sheet");
      panel.style.transform = `translateY(${start.dy}px)`;
    }
  });
  const end = (e) => {
    if (!start || e.pointerId !== start.id) return;
    const dy = start.dy;
    start = null;
    panel.classList.remove("dragging-sheet");
    panel.style.transform = "";
    if (dy > 80) onClose();
  };
  panel.addEventListener("pointerup", end);
  panel.addEventListener("pointercancel", end);
}
