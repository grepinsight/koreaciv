// The city screen: a docked dashboard (a bottom sheet on phones) with the header (and its city-type badge),
// Citizens (figure rows from citizens.json), Districts (districts.json), Economy, Workforce,
// Resources and Compare. Plain HTML strings + inline SVG charts; render(el, model, handlers) fills `el`. The
// citizens and districts files load on demand (h.loadData) and fill their sections when they arrive.
import { esc, int, pct } from "../../format.js";
import { compact, money, popShort, yieldValue } from "./fmt.js";
import { icon, glyph } from "../../ui/icon.js";
import { css } from "../../color.js";
import { isCapital } from "../../world.js";
import { sparkline, meter, bar } from "./charts.js";
import { popSeries, rankCount, resourceValue, LAND } from "./model.js";
import { citizensHtml, mountCitizens } from "./citizens.js";
import { badgeHtml, cityDistricts, districtsHtml } from "./districts.js";
import { rankButton } from "../../ui/listingLinks.js";
import { sectionsFor } from "../../app/placeSections.js";
import { t } from "../../i18n.js";
import { cityFull, countyOf, placeAlt, placeHtml, placeName, stateOf, stateShort, statesShort } from "../../place.js";
import { NATION, TERMS } from "../../locale.js";

const vsNation = (value) => t("city.nation_value", { nation: NATION.abbr, value });

const TABS = [
  ["citizens", "pop"],
  ["districts", "l-developed"],
  ["economy", "y-gold"],
  ["workforce", "y-production"],
  ["resources", "resources"],
  ["moves", "l-net_migration", "flows.tab_moves"],
  ["compare", "layers"],
];

const signed = (g, d = 1) => (g == null ? "–" : `${g >= 0 ? "+" : "−"}${Math.abs(g * 100).toFixed(d)}%`);
const rankCache = new WeakMap();
function countOf(cities, key) {
  let m = rankCache.get(cities);
  if (!m) rankCache.set(cities, (m = new Map()));
  if (!m.has(key)) m.set(key, rankCount(cities, key));
  return m.get(key);
}

// A medal is a button: it opens the full ranking for its measure with this city marked (ui/listing.js).
function rankBadge(rank, of, label, tip, key, c, nat) {
  if (rank == null) return "";
  const tier = rank <= 10 ? "gold" : rank <= 50 ? "silver" : "bronze";
  return rankButton("city", key, c.id, rank, of, nat, `<span class="cv-rank ${tier}" title="${esc(tip || t("city.rank_title", { label, rank, n: of }))}">
    <span class="cv-medal">#${rank}</span><span class="cv-rank-l">${esc(label)}</span></span>`, "cv-rank-btn");
}

function lqBadge(lq) {
  if (lq == null) return "";
  const tip = t("city.lq_title", { x: lq.toFixed(2) });
  const cls = lq >= 1.25 ? "hi" : lq <= 0.75 ? "lo" : "mid";
  return `<span class="cv-lq ${cls}" title="${esc(tip)}">×${lq.toFixed(1)}</span>`;
}

function medallion(id, fallback, bg, size = 18) {
  return `<span class="cv-med" style="--bg:${esc(bg)}">${icon(id, fallback, { size })}</span>`;
}

// --- header --------------------------------------------------------------------------------------------------------
function header(m) {
  const c = m.city, n = m.nation.nation;
  const cities = m.cityList;
  const col = css(m.stateRGB);
  const chips = m.states.map((s) => (s.index >= 0
    ? `<button class="chip" data-state="${s.index}" title="${esc(t("panel.open_state", { name: placeName(s.place) }))}">${esc(stateShort(s.place))}</button>`
    : `<span class="chip">${esc(stateShort(s.place))}</span>`)).join("");
  const g = Number.isFinite(c.growth) ? c.growth : null;
  const yrs = Array.isArray(c.growth_years) ? c.growth_years : null;
  const growth = g == null ? "" : `<span class="cv-growth ${g >= 0 ? "good" : "bad"}" title="${yrs ? t("city.growth_title", { period: t("panel.growth_range", { from: yrs[0], to: yrs[1] }), nation: signed(n.growth) }) : t("city.growth_title_plain", { nation: signed(n.growth) })}">${g >= 0 ? "▲" : "▼"} ${Math.abs(g * 100).toFixed(1)}%${yrs ? ` <small>${t("panel.since", { year: yrs[0] })}</small>` : ""}</span>`;
  const perCap = c.gdp != null && c.population ? c.gdp / c.population : null;
  const r = c.ranks || {};
  const N = (k) => countOf(cities, k);
  return `
  <div class="sheet-grip cv-grip" aria-hidden="true"></div>
  <header class="cv-head" style="--sc:${col}">
    <div class="cv-ribbon" aria-hidden="true"></div>
    <button class="icon-btn cv-close" data-close aria-label="${t("city.close_label")}" title="${t("city.close_title")}">${icon("close", "✕", { size: 13 })}</button>
    <div class="cv-kind">${t("city.kind")}</div>
    <div class="cv-title">
      <div class="cv-crest" aria-hidden="true"><span>${esc(popShort(c.population))}</span></div>
      <div class="cv-tt">
        <h2 class="cv-name" tabindex="-1">${isCapital(c) ? `<span class="cv-cap" title="${t("panel.capital")}">★</span> ` : ""}${placeHtml(c)}</h2>
        <div class="cv-full">${esc(cityFull(c))}${placeAlt(c) && c.full && c.full !== c.name ? ` <span class="alt-name" lang="ko">${esc(c.full)}</span>` : ""}</div>
        <div class="cv-typeslot" data-ctype></div>
        ${chips ? `<div class="chips">${chips}</div>` : ""}
      </div>
    </div>
    <div class="cv-headline">
      <div class="cv-big"><span class="lbl">${icon("pop", "👥", { size: 13 })} ${t("city.population")}</span><b>${int(c.population)}</b>${growth}</div>
      <div class="cv-big"><span class="lbl">${icon("y-gold", "💰", { size: 13 })} ${c.gdp_year ? t("city.gdp_year", { year: c.gdp_year }) : t("city.gdp")}</span><b>${money(c.gdp)}</b>${
        perCap != null ? `<span class="cv-sub">${t("city.per_person", { value: money(perCap) })}</span>` : ""}</div>
    </div>
    <div class="cv-ranks" aria-label="${t("city.ranks_label", { n: cities.length })}">
      ${rankBadge(r.population, N("population"), t("panel.rank_population"), "", "population", c, m.nation)}
      ${rankBadge(r.gdp, N("gdp"), t("panel.rank_gdp"), "", "gdp", c, m.nation)}
      ${rankBadge(r.gdp_per_capita, N("gdp_per_capita"), t("panel.rank_gdp_per"), "", "gdp_per_capita", c, m.nation)}
      ${rankBadge(r.growth, N("growth"), t("panel.rank_growth"), r.growth != null ? t("city.rank_growth_title", { rank: r.growth, n: N("growth") }) : "", "growth", c, m.nation)}
    </div>
  </header>
  <nav class="cv-tabs" aria-label="${t("city.tabs_label")}">
    ${TABS.map(([id, ic, key]) => `<button type="button" data-tab="${id}">${icon(ic, "•", { size: 14 })}<span>${t(key || `city.tab_${id}`)}</span></button>`).join("")}
  </nav>`;
}

// --- citizens ------------------------------------------------------------------------------------------------------
function citizens(m) {
  const c = m.city, n = m.nation.nation;
  const series = popSeries(c);
  const ch = series.length >= 2 ? series.at(-1).value / series[0].value - 1 : null;
  // sub: the small line beside the value; by default the national value, left out when there is none.
  const row = (ic, fb, label, v, us, fmt, better, max, sub = us != null ? vsNation(fmt(us)) : "", tick = us) => `
    <div class="cv-stat">
      <div class="cv-stat-top"><span class="sl">${icon(ic, fb, { size: 14 })}${esc(label)}</span>
        <span class="sv"><b>${v == null ? "–" : fmt(v)}</b>${sub ? `<small>${sub}</small>` : ""}</span></div>
      ${meter(v, tick, max ?? Math.max(v || 0, us || 0) * 1.35, better)}
    </div>`;
  // Workers at establishments: no national figure to set beside a count, so the ratio to residents (and the national one).
  const empShare = c.employed != null && c.population > 0 ? c.employed / c.population : null;
  const usEmpShare = n.employed != null && n.population > 0 ? n.employed / n.population : null;
  const empSub = empShare == null ? ""
    : usEmpShare != null ? t("city.emp_ratio_nation", { share: pct(empShare), nation: NATION.abbr, nshare: pct(usEmpShare) }) : t("city.emp_ratio", { share: pct(empShare) });
  const multi = m.tiles.length > 1;
  const tilesNote = multi
    ? (m.residentsSum > 0 ? t("city.tiles_multi_sum", { n: m.tiles.length, people: compact(m.residentsSum) }) : t("city.tiles_multi"))
    : t("city.tiles_single", { area: compact(m.hexArea) });
  return `
  <section class="cv-sec" id="cv-citizens" data-sec="citizens" aria-labelledby="cv-h-citizens">
    <h3 id="cv-h-citizens">${icon("pop", "👥", { size: 15 })}${t("city.tab_citizens")}</h3>
    <div class="cv-citizens" data-citizens>${citizensHtml(m, undefined)}</div>
    <h4 class="cv-h4">${t("city.population")}</h4>
    <div class="cv-card">
      <div class="cv-card-h"><span>${series.length ? t("city.pop_years", { from: series[0].year, to: series.at(-1).year }) : t("city.population")}</span>${
        ch != null ? `<span class="${ch >= 0 ? "good" : "bad"}">${signed(ch)}</span>` : ""}</div>
      ${sparkline(series, { fmt: (v) => popShort(v), title: t("city.pop_chart_title", { city: placeName(c) }) })}
      <p class="cv-note">${t("city.pop_note")}</p>
    </div>
    <div class="cv-stats">
      ${row("pop", "👥", t("city.workers_at"), c.employed, null, int, null, c.population, empSub, usEmpShare != null ? usEmpShare * c.population : null)}
    </div>
    <div class="cv-legend-tiles">${tileLegend(m)}<p>${tilesNote}</p></div>
    <h4 class="cv-h4">${t("city.members")} <span class="muted">(${(c.counties || []).length})</span></h4>
    <div class="cv-counties" data-counties><p class="muted cv-note">${t("city.members_loading")}</p></div>
  </section>`;
}

function tileLegend(m) {
  const counts = new Map();
  for (const t of m.tiles) if (t.land) counts.set(t.land.key, (counts.get(t.land.key) || 0) + 1);
  return `<div class="cv-tl">${LAND.filter((g) => counts.has(g.key)).map((g) =>
    `<span class="cv-tl-i"><i style="background:${esc(m.landColor(g.key))}"></i>${t(`city.land_${g.key}`)} <small>${counts.get(g.key)}</small></span>`).join("")}</div>`;
}

export function countiesTable(m, data) {
  const c = m.city;
  if (!data || !Array.isArray(data.rows)) return `<p class="muted cv-note">${t("city.members_unavailable")}</p>`;
  const col = Object.fromEntries(data.columns.map((k, j) => [k, j]));
  const want = new Set(c.counties || []);
  const rows = data.rows.filter((r) => want.has(r[col.geoid])).sort((a, b) => (b[col.population] || 0) - (a[col.population] || 0));
  if (!rows.length) return `<p class="muted cv-note">${t("city.members_none")}</p>`;
  const maxPop = rows[0][col.population] || 1;
  const show = rows.slice(0, 8);
  return `<div class="cv-ctable" role="table" aria-label="${t("city.members")}">
    <div class="cv-cr cv-cr-h" role="row"><span role="columnheader">${TERMS.county}</span><span role="columnheader">${t("city.th_people")}</span><span role="columnheader">/km²</span><span role="columnheader" title="${t("city.th_wage_title")}">${t("city.th_wage")}</span></div>
    ${show.map((r) => `<div class="cv-cr" role="row">
      <span role="cell" class="cv-cn">${placeHtml(countyOf(r[col.geoid]) || { name: r[col.name] })} <small>${esc(stateShort(stateOf(r[col.state]) || { abbr: r[col.state] }))}</small>${bar(r[col.population] / maxPop, "var(--sc, #c9a45c)")}</span>
      <span role="cell">${compact(r[col.population])}</span><span role="cell">${r[col.density] != null ? int(r[col.density]) : "–"}</span>
      <span role="cell">${money(r[col.income])}</span></div>`).join("")}
    ${rows.length > show.length ? `<p class="muted cv-note">${t("city.members_more", { n: rows.length - show.length })}</p>` : ""}
    <p class="cv-note">${data.vintage ? t("city.members_note_vintage", { vintage: esc(data.vintage) }) : t("city.members_note")}</p>
  </div>`;
}

// --- districts -----------------------------------------------------------------------------------------------------
function districts(m) {
  return `
  <section class="cv-sec" id="cv-districts" data-sec="districts" aria-labelledby="cv-h-districts">
    <h3 id="cv-h-districts">${icon("l-developed", "🏙", { size: 15 })}${t("city.tab_districts")}</h3>
    <div data-districts>${districtsHtml(m, undefined)}</div>
  </section>`;
}

// --- economy -------------------------------------------------------------------------------------------------------
function economy(m) {
  const c = m.city, nat = m.nation, n = nat.nation;
  const r = c.ranks || {};
  const cities = m.cityList;
  const perCap = c.gdp != null && c.population ? c.gdp / c.population : null;
  const usPerCap = n.gdp && n.population ? n.gdp / n.population : null;
  const yields = nat.yields.map((y) => {
    const v = c.yields?.[y.key];
    const rk = r[y.key];
    return `<div class="cv-yield" style="--yc:${esc(y.color)}" title="${esc(t("panel.tile_title", { label: y.label, description: y.description || "" }))}">
      <div class="ico">${glyph(y, 20)}</div><div class="val">${yieldValue(y, v)}</div>
      <div class="lbl">${esc(y.key === "gold" ? t("panel.rank_gdp") : y.label)}</div>
      ${rk != null ? `<div class="rk">${rankButton("city", y.key, c.id, rk, countOf(cities, y.key), nat, t("city.rank_of", { rank: rk, n: countOf(cities, y.key) }))}</div>` : ""}</div>`;
  }).join("");
  const gi = m.gdpInds;
  const maxShare = gi.length ? Math.max(...gi.map((d) => Math.max(d.share, d.natShare))) : 1;
  const gdpRow = (d) => d.undisclosed
    ? `<div class="cv-ind und" title="${esc(t("city.und_title", { list: d.missing.map((k) => nat.industries?.[k] || k).join(", ") || t("city.und_several") }))}">
      <span class="cv-ind-ic" style="--bg:${esc(d.color)}">${icon(d.icon, "?", { size: 13 })}</span>
      <span class="cv-ind-n">${esc(d.short)}</span>
      <span class="cv-ind-v">${money(d.value)} <small>${pct(d.share, 0)}</small></span>
      ${bar(d.share / maxShare, "#7c8494", 0)}
    </div>`
    : `<div class="cv-ind" title="${esc(t("city.ind_title", { label: d.label, value: money(d.value), share: pct(d.share), nshare: pct(d.natShare) }))}">
      <span class="cv-ind-ic" style="--bg:${esc(d.color)}">${icon(d.icon, "•", { size: 13 })}</span>
      <span class="cv-ind-n">${esc(d.short)}${lqBadge(d.lq)}</span>
      <span class="cv-ind-v">${d.estimated ? "≈" : ""}${money(d.value)} <small>${pct(d.share, 0)}</small></span>
      ${bar(d.share / maxShare, d.lq != null && d.lq >= 1.25 ? "#9fd76a" : "#c9a45c", d.natShare / maxShare)}
    </div>`;
  return `
  <section class="cv-sec" id="cv-economy" data-sec="economy" aria-labelledby="cv-h-economy">
    <h3 id="cv-h-economy">${icon("y-gold", "💰", { size: 15 })}${t("city.tab_economy")}</h3>
    <div class="cv-gdp">
      <div><span class="lbl">${c.gdp_year ? t("city.gdp_year_paren", { year: c.gdp_year }) : t("city.gdp")}</span><b>${money(c.gdp)}</b>${r.gdp != null ? `<small>${rankButton("city", "gdp", c.id, r.gdp, countOf(cities, "gdp"), null, t("city.rank_of", { rank: r.gdp, n: countOf(cities, "gdp") }))}</small>` : ""}</div>
      <div><span class="lbl">${t("city.gdp_per_person")}</span><b>${money(perCap)}</b>${
        usPerCap ? `<small class="${perCap >= usPerCap ? "good" : "bad"}">${vsNation(money(usPerCap))}</small>` : ""}</div>
      <div><span class="lbl">${t("city.gdp_share")}</span><b>${c.gdp != null && n.gdp ? pct(c.gdp / n.gdp, 2) : "–"}</b><small>${t("city.of_people", { share: pct(c.population / n.population, 2) })}</small></div>
    </div>
    <h4 class="cv-h4">${t("city.yields")} <span class="muted">${t("city.yields_note")}</span></h4>
    <div class="cv-yields">${yields}</div>
    <h4 class="cv-h4">${t("city.gdp_by_industry")} <span class="muted">${t("city.gdp_by_industry_note")}</span></h4>
    ${gi.length ? `<div class="cv-inds">${gi.slice(0, 8).map(gdpRow).join("")}</div>
      ${gi.length > 8 ? `<details class="cv-more"><summary>${t("city.all_industries", { n: gi.length })}</summary><div class="cv-inds">${gi.slice(8).map(gdpRow).join("")}</div></details>` : ""}`
      : `<p class="muted cv-note">${t("city.no_breakdown")}</p>`}
    <p class="cv-note">${t("city.economy_note", { vintage: esc(nat.gdp_vintage || t("city.vintage_default")) })}${
      gi.some((d) => d.undisclosed) ? ` ${t("city.economy_note_und")}` : ""}</p>
  </section>`;
}

// --- workforce -----------------------------------------------------------------------------------------------------
function workforce(m) {
  const cards = m.inds.map((d) => {
    const spec = d.lq != null && d.lq >= 1.25;
    return `<div class="cv-bld${spec ? " spec" : ""}" title="${esc(t("city.workforce_card", { label: d.label, jobs: int(d.jobs), share: pct(d.share), nshare: pct(d.natShare) }))}">
      ${medallion(d.icon, "•", d.color, 17)}
      <div class="cv-bld-t"><span class="cv-bld-n">${esc(d.short)}</span>
        <span class="cv-bld-v">${compact(d.jobs)} <small>${pct(d.share, 1)}</small></span></div>
      ${lqBadge(d.lq)}
    </div>`;
  }).join("");
  return `
  <section class="cv-sec" id="cv-workforce" data-sec="workforce" aria-labelledby="cv-h-workforce">
    <h3 id="cv-h-workforce">${icon("y-production", "⚙️", { size: 15 })}${t("city.tab_workforce")}</h3>
    <p class="cv-lead">${t("city.workforce_lead", { n: int(m.city.employed) })}</p>
    <div class="cv-blds">${cards || `<p class="muted cv-note">${t("city.no_industry")}</p>`}</div>
    <p class="cv-note">${t("city.workforce_note", { vintage: esc(m.nation.jobs_vintage || "") })}</p>
  </section>`;
}

// --- resources -----------------------------------------------------------------------------------------------------
function resources(m) {
  const list = m.sites.map((s, k) => {
    const type = s.type;
    const val = resourceValue(s.item, type, compact);
    return `<button type="button" class="cv-site" data-site="${k}" title="${esc(t("city.fly_to", { name: s.item.name }))}">
      <span class="cv-med" style="--bg:${esc(type?.color || "#3a4a5e")}">${glyph(type, 16)}</span>
      <span class="cv-site-t"><b>${esc(s.item.name)}</b><small>${esc(type?.name || s.item.type)}${s.item.state ? `, ${esc(stateShort(stateOf(s.item.state) || { abbr: s.item.state }))}` : ""}</small>
        ${s.item.detail ? `<small class="cv-site-d">${esc(s.item.detail)}</small>` : ""}</span>
      <span class="cv-site-v">${esc(val)}<i aria-hidden="true">›</i></span>
    </button>`;
  }).join("");
  const cats = {};
  for (const s of m.sites) cats[s.type?.category || "other"] = (cats[s.type?.category || "other"] || 0) + 1;
  const mw = m.sites.filter((s) => s.type?.unit === "MW").reduce((a, s) => a + (s.item.value || 0), 0);
  const summary = m.sites.length
    ? `<p class="cv-lead">${mw
      ? t("city.sites_capacity", { n: m.sites.length, capacity: mw >= 1000 ? `${(mw / 1000).toFixed(1)} GW` : `${Math.round(mw)} MW` })
      : t("city.sites", { n: m.sites.length })}</p>`
    : `<p class="muted cv-note">${t("city.no_sites")}</p>`;
  return `
  <section class="cv-sec" id="cv-resources" data-sec="resources" aria-labelledby="cv-h-resources">
    <h3 id="cv-h-resources">${icon("resources", "⛏️", { size: 15 })}${t("city.tab_resources")}</h3>
    ${summary}
    <div class="cv-sites">${list}</div>
    ${m.sites.length ? `<p class="cv-note">${t("city.sites_note")}</p>` : ""}
  </section>`;
}

// --- compare -------------------------------------------------------------------------------------------------------
const COMPARE = {
  size: [
    ["panel.rank_population", (c) => c.population, (v) => popShort(v)],
    ["panel.rank_gdp", (c) => c.gdp, money],
    ["panel.rank_gdp_per", (c) => (c.gdp != null && c.population ? c.gdp / c.population : null), money],
    ["panel.rank_growth", (c) => (Number.isFinite(c.growth) ? c.growth : null), (v) => signed(v)],
  ],
  yields: [
    ["city.cmp_food", (c) => c.yields?.food, money],
    ["city.cmp_production", (c) => c.yields?.production, money],
    ["city.cmp_science", (c) => c.yields?.science, money],
    ["city.cmp_culture", (c) => c.yields?.culture, money],
  ],
};

export function compareTable(m, set = "size") {
  const rows = [m.city, ...m.peers];
  const cols = COMPARE[set] || COMPARE.size;
  const max = cols.map(([, f]) => Math.max(...rows.map((c) => Math.abs(f(c) ?? 0))) || 1);
  return `<div class="cv-cmp" role="table" aria-label="${esc(t("city.cmp_label", { city: placeName(m.city) }))}">
    <div class="cv-cmp-r cv-cmp-h" role="row"><span role="columnheader">${t("city.cmp_city")}</span>${cols.map(([l]) => `<span role="columnheader">${t(l)}</span>`).join("")}</div>
    ${rows.map((c, k) => `<div class="cv-cmp-r${k === 0 ? " me" : ""}" role="row">
      <span role="cell">${k === 0 ? `<b class="cv-cmp-n">${esc(placeName(c))}</b>` : `<button type="button" class="cv-cmp-n" data-peer="${esc(c.id)}" title="${esc(t("city.cmp_open", { city: cityFull(c) }))}">${esc(placeName(c))}</button>`}<small>${esc(statesShort(c.states))}</small></span>
      ${cols.map(([, f, fmt], j) => {
        const v = f(c);
        const col = v != null && v < 0 ? "#f08a6a" : k === 0 ? "#ecd08e" : "#8fa6bd";
        return `<span role="cell"><em>${v == null ? "–" : esc(fmt(v))}</em>${bar(v == null ? 0 : Math.abs(v) / max[j], col)}</span>`;
      }).join("")}
    </div>`).join("")}
  </div>`;
}

function compare(m) {
  return `
  <section class="cv-sec" id="cv-compare" data-sec="compare" aria-labelledby="cv-h-compare">
    <h3 id="cv-h-compare">${icon("layers", "⚖️", { size: 15 })}${t("city.tab_compare")}</h3>
    <p class="cv-lead">${t("city.compare_lead", { n: m.peers.length })}</p>
    <div class="cv-seg" role="group" aria-label="${t("city.metrics")}">
      <button type="button" data-set="size" aria-pressed="true">${esc(t("city.set_size"))}</button>
      <button type="button" data-set="yields" aria-pressed="false">${t("city.set_yields")}</button>
    </div>
    <div data-compare>${compareTable(m, "size")}</div>
  </section>`;
}

// --- moves ---------------------------------------------------------------------------------------------------------
// Migration and the subway: sections that extensions supply (app/placeSections.js), filled when their files arrive.
function moves() {
  return `
  <section class="cv-sec cv-moves" id="cv-moves" data-sec="moves" aria-labelledby="cv-h-moves">
    <h3 id="cv-h-moves">${icon("l-net_migration", "•", { size: 15 })}${t("flows.tab_moves")}</h3>
    <div data-moves></div>
  </section>`;
}

function footer(m) {
  const nat = m.nation;
  return `<div class="cv-foot">${nat.gdp_vintage ? t("city.foot_gdp", { vintage: esc(nat.vintage), gdp: esc(nat.gdp_vintage) }) : t("city.foot", { vintage: esc(nat.vintage) })}
    ${t("city.foot_ranks", { n: m.cityList.length })}
    <a href="#" data-pedia>${t("panel.almanac_link")}</a></div>`;
}

/**
 * Fill the dock. handlers: {onClose, onState(idx), onPeer(id), onSite(site), onSiteHover(site|null), onPedia,
 * loadCounties() → Promise<counties.json|null>, loadData(name) → Promise<data|null>, onDistricts(list)} (the
 * metro's districts once districts.json is in, for the map plaques).
 */
/**
 * Scrolls the dock to a section (its tab id, e.g. "districts"). Citizens and districts arrive later and change the
 * heights above, so the section is re-aligned as they do, for up to 4 s or until the user scrolls themselves.
 */
export function goToSection(el, id) {
  const sec = el?.querySelector(`[data-sec="${id}"]`);
  if (!sec) return false;
  const align = () => {
    const nav = el.querySelector(".cv-tabs");
    el.scrollTop = Math.max(0, sec.offsetTop - (nav?.offsetHeight || 0) - 4);
    el.onscroll?.(); // the tab spy (a scroll event is not always sent for a programmatic jump)
  };
  align();
  let ro = null;
  const stop = () => {
    ro?.disconnect();
    ro = null;
    for (const t of ["wheel", "touchstart", "keydown", "pointerdown"]) el.removeEventListener(t, stop);
  };
  for (const t of ["wheel", "touchstart", "keydown", "pointerdown"]) el.addEventListener(t, stop, { passive: true });
  if (typeof ResizeObserver === "function") {
    ro = new ResizeObserver(() => { if (sec.isConnected) align(); else stop(); });
    for (const c of el.children) ro.observe(c);
  }
  setTimeout(stop, 4000);
  return true;
}

export function render(el, m, h) {
  el.classList.add("cv-dock");
  el.style.setProperty("--sc", css(m.stateRGB));
  el.innerHTML = header(m) + citizens(m) + districts(m) + economy(m) + workforce(m) + resources(m) + moves() + compare(m) + footer(m);
  el.scrollTop = 0;

  el.querySelector("[data-close]").onclick = () => h.onClose();
  el.querySelectorAll("[data-state]").forEach((b) => (b.onclick = () => h.onState(+b.dataset.state)));
  el.querySelector("[data-pedia]").onclick = (e) => { e.preventDefault(); h.onPedia(); };

  // Sites: hover lights the hex on the map, click flies there.
  el.querySelectorAll("[data-site]").forEach((b) => {
    const s = m.sites[+b.dataset.site];
    b.onclick = () => h.onSite(s);
    b.onmouseenter = b.onfocus = () => h.onSiteHover(s);
    b.onmouseleave = b.onblur = () => h.onSiteHover(null);
  });

  // Compare: metric sets and peer links (delegated, the table is re-rendered).
  const cmp = el.querySelector("[data-compare]");
  el.querySelectorAll("[data-set]").forEach((b) => (b.onclick = () => {
    el.querySelectorAll("[data-set]").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    cmp.innerHTML = compareTable(m, b.dataset.set);
  }));
  cmp.addEventListener("click", (e) => {
    const b = e.target.closest("[data-peer]");
    if (b) h.onPeer(b.dataset.peer);
  });

  // Tabs scroll to their section; the active tab follows the scroll position.
  const nav = el.querySelector(".cv-tabs");
  const tabs = [...el.querySelectorAll("[data-tab]")];
  const secs = tabs.map((t) => el.querySelector(`[data-sec="${t.dataset.tab}"]`));
  tabs.forEach((t, k) => (t.onclick = () => {
    const top = secs[k].offsetTop - nav.offsetHeight - 4;
    el.scrollTo({ top, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }));
  const spy = () => {
    const y = el.scrollTop + nav.offsetHeight + 24;
    let k = 0;
    secs.forEach((s, j) => { if (s.isConnected && s.offsetTop <= y) k = j; });
    if (el.scrollTop + el.clientHeight >= el.scrollHeight - 4) k = secs.length - 1;
    tabs.forEach((t, j) => t.classList.toggle("on", j === k));
  };
  el.onscroll = spy;
  spy();

  // Citizens and districts arrive with their files (each loaded once, on demand).
  const czHost = el.querySelector("[data-citizens]");
  Promise.resolve(h.loadData?.("citizens")).then((data) => {
    if (!czHost.isConnected) return;
    czHost.innerHTML = citizensHtml(m, data ?? null);
    mountCitizens(czHost, m, data);
  }, () => { if (czHost.isConnected) czHost.innerHTML = citizensHtml(m, null); });
  const dHost = el.querySelector("[data-districts]");
  const typeSlot = el.querySelector("[data-ctype]");
  Promise.resolve(h.loadData?.("districts")).then((dd) => {
    if (!dHost.isConnected) return;
    dHost.innerHTML = districtsHtml(m, dd ?? null);
    typeSlot.innerHTML = badgeHtml(m, dd ?? null);
    h.onDistricts?.(dd ? cityDistricts(dd, m.city.id) : []);
  }, () => { if (dHost.isConnected) dHost.innerHTML = districtsHtml(m, null); });

  // Migration and the subway arrive with their files; a city with neither loses the tab.
  const mvHost = el.querySelector("[data-moves]");
  sectionsFor("city", m.city).then((list) => {
    if (!mvHost.isConnected) return;
    if (!list.length) {
      el.querySelector('[data-sec="moves"]').remove();
      el.querySelector('[data-tab="moves"]').remove();
      return;
    }
    mvHost.innerHTML = list.map((s) => `<div class="mv-sec" data-ext-sec="${esc(s.key)}"><h4 class="cv-h4">${icon(s.icon, "•", { size: 13 })} ${esc(s.title)}</h4>${s.html}</div>`).join("");
  });

  // Member 시군구 arrive with counties.json (loaded once, on demand).
  const host = el.querySelector("[data-counties]");
  Promise.resolve(h.loadCounties()).then((data) => {
    if (host.isConnected) host.innerHTML = countiesTable(m, data);
  }, () => { if (host.isConnected) host.innerHTML = `<p class="muted cv-note">${t("city.members_unavailable")}</p>`; });
}
