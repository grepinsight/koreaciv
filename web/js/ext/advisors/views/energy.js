// Energy advisor: the mapped power plants of South Korea by fuel and by 시도, beside the published national capacity.
import { esc, fin } from "../core/util.js";
import { fmtValue, mw, int, count3 } from "../core/fmt.js";
import { barList, shareBar, stackedBars, sizeLegend } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { section, tiles, chips, sourcesHtml } from "../core/view.js";
import { frameBox, focusPoint } from "../core/frame.js";
import { glyph } from "../../../ui/icon.js";
import { tr } from "../core/words.js";

const GROUPS = [
  { id: "thermal", get label() { return tr("advisors.energy_nuclear_thermal"); }, types: ["nuclear", "coal_plant", "gas_plant", "oil_plant"] },
  { id: "water", get label() { return tr("advisors.energy_hydro_tidal"); }, types: ["hydro", "pumped_storage", "tidal"] },
  { id: "renew", get label() { return tr("advisors.energy_wind_solar_biomass"); }, types: ["wind", "solar", "biomass", "waste"] },
];

export function mount(ctx) {
  const { app, data, el, link } = ctx;
  const res = app.data.resources;
  if (!res) {
    el.innerHTML = `<p class="adv-empty pad">${tr("advisors.energy_not_built")}</p>`;
    return {};
  }
  const types = res.types;
  const typeById = new Map(types.map((t) => [t.id, t]));
  const items = res.items.map((it, i) => ({ ...it, idx: i, key: String(i) }));
  const nat = res.summary?.national || {};
  const isMW = (t) => typeById.get(t)?.unit === "MW";
  const mwTypes = types.filter((t) => t.unit === "MW");
  const states = app.data.states || [];
  const stateIdx = new Map(states.map((s, i) => [s.abbr, i]));
  // Draw groups in GROUPS order, plus any type the groups do not list.
  const listed = new Set(GROUPS.flatMap((g) => g.types));
  const groups = GROUPS.map((g) => ({ ...g, types: g.types.filter((t) => typeById.has(t)) })).filter((g) => g.types.length);
  const extra = types.filter((t) => !listed.has(t.id)).map((t) => t.id);
  if (extra.length) groups.push({ id: "other", label: tr("advisors.energy_other"), types: extra });

  const st = { on: new Set(types.map((t) => t.id)), min: 0, state: null };
  ctx.setShowResources(true);

  // --- headline -------------------------------------------------------------------------------------------------
  const totalMW = mwTypes.reduce((a, t) => a + (nat[t.id]?.value || 0), 0);
  const sites = mwTypes.reduce((a, t) => a + (nat[t.id]?.count || 0), 0);
  const top = el.appendChild(document.createElement("div"));
  const published = res.summary?.published || {};
  const pubYear = res.summary?.published_year;
  const pubTotal = published[pubYear];
  top.innerHTML = tiles([
    { label: tr("advisors.energy_mapped_power"), value: mw(totalMW), sub: tr("advisors.n_sites", { n: int(sites) }) },
    { label: tr("advisors.energy_national_capacity"), value: fin(pubTotal) ? mw(pubTotal) : "–", sub: fin(pubTotal) ? tr("advisors.energy_published_end_of", { pub_year: pubYear }) : tr("advisors.energy_not_published_in_this") },
    { label: tr("advisors.energy_nuclear"), value: mw(nat.nuclear?.value || 0), sub: tr("advisors.energy_sites_current_units", { count: int(nat.nuclear?.count || 0) }) },
  ]) + `<p class="adv-callout">${esc(res.summary?.note || tr("advisors.energy_totals_of_the_mapped"))}</p>`;

  // --- national mix ---------------------------------------------------------------------------------------------
  const mixBody = section(el, { title: tr("advisors.energy_the_national_power_mix"), kicker: tr("advisors.energy_mapped_sites_above_thresholds"), note: tr("advisors.energy_mix_note") });
  const mixParts = mwTypes.map((t) => ({ key: t.id, label: t.name, value: nat[t.id]?.value || 0, color: t.color, text: mw(nat[t.id]?.value), icon: glyph(t, 14) })).sort((a, b) => b.value - a.value);
  const mixHover = (p) => {
    if (!p) { link.hover(null); bubbles.setSelected(null); return; }
    const set = new Set(visible().filter((it) => it.type === p.key).map((it) => it.idx));
    link.hover({ resources: set, dimOthers: true });
    bubbles.setSelected(new Set(visible().filter((it) => it.type === p.key).map((it) => it.key)));
  };
  const solo = (typeId) => {
    const only = st.on.size === 1 && st.on.has(typeId);
    st.on = only ? new Set(types.map((t) => t.id)) : new Set([typeId]);
    typeChips.set(st.on);
    apply();
  };
  shareBar(mixBody, { parts: mixParts, legend: false, onHover: mixHover, onClick: (p) => solo(p.key) });
  const mixBars = barList(mixBody, {
    rows: mixParts.map((p) => ({ ...p, sub: tr("advisors.n_sites", { n: int(nat[p.key]?.count || 0) }) })),
    onHover: mixHover, onClick: (p) => solo(p.key), ariaLabel: tr("advisors.energy_mapped_capacity_by_type"),
  });

  // --- filters --------------------------------------------------------------------------------------------------
  const fBody = section(el, { title: tr("advisors.energy_filter_the_map"), note: tr("advisors.energy_toggle_types_alt_click") });
  const typeChips = chips(fBody, {
    label: tr("advisors.energy_resource_types"),
    items: groups.flatMap((g) => g.types.map((t) => {
      const ty = typeById.get(t);
      return { key: t, label: ty.name, color: ty.color, icon: glyph(ty, 13), count: nat[t]?.count ?? null };
    })),
    onChange: (on) => { st.on = on; apply(); },
  });
  const quick = document.createElement("div");
  quick.className = "adv-row";
  quick.innerHTML = groups.map((g) => `<button type="button" class="adv-mini" data-g="${g.id}">${esc(g.label)}</button>`).join("") +
    `<button type="button" class="adv-mini" data-g="all">${tr("advisors.energy_all")}</button><button type="button" class="adv-mini" data-g="none">${tr("advisors.energy_none")}</button>`;
  fBody.appendChild(quick);
  quick.addEventListener("click", (e) => {
    const g = e.target.closest("[data-g]")?.dataset.g;
    if (!g) return;
    st.on = g === "all" ? new Set(types.map((t) => t.id)) : g === "none" ? new Set() : new Set(groups.find((x) => x.id === g).types);
    typeChips.set(st.on);
    apply();
  });
  const slider = document.createElement("div");
  slider.className = "adv-slider";
  slider.innerHTML = `<label><span>${tr("advisors.energy_min_size")}</span><input type="range" min="0" max="3000" step="100" value="0" aria-label="${tr("advisors.energy_min_aria")}"><b>${tr("advisors.energy_any_size")}</b></label>`;
  fBody.appendChild(slider);
  const range = slider.querySelector("input");
  range.addEventListener("input", () => {
    st.min = +range.value;
    slider.querySelector("b").textContent = st.min ? `≥ ${int(st.min)} MW` : tr("advisors.energy_any_size");
    apply();
  });
  const stateChip = document.createElement("div");
  stateChip.className = "adv-row adv-filterbar";
  fBody.appendChild(stateChip);
  stateChip.addEventListener("click", (e) => { if (e.target.closest("[data-clear-state]")) setState(null); });
  const legendBox = document.createElement("div");
  fBody.appendChild(legendBox);

  // --- top sites ------------------------------------------------------------------------------------------------
  const tBody = section(el, { title: tr("advisors.energy_sites"), note: tr("advisors.energy_every_mapped_site_that") });
  const sizeSort = (r) => (isMW(r.type) && fin(r.value) ? r.value : null);
  const table = createTable(tBody, {
    caption: tr("advisors.energy_mapped_resource_sites"),
    search: tr("advisors.energy_search_sites_operators"),
    searchText: (r) => `${r.name} ${r.place || r.state || ""} ${r.detail || ""} ${typeById.get(r.type)?.name || ""}`,
    rank: true,
    columns: [
      { key: "name", label: tr("advisors.energy_site"), align: "l", width: "minmax(0,1.7fr)", value: (r) => r.name, html: (r) => `<span class="ic">${glyph(typeById.get(r.type), 13)}</span>${esc(r.name)}` },
      { key: "type", label: tr("advisors.energy_type"), align: "l", width: "minmax(0,1fr)", value: (r) => typeById.get(r.type)?.name, text: (r) => typeById.get(r.type)?.name || r.type },
      { key: "state", label: tr("advisors.energy_where"), align: "l", width: "minmax(0,.9fr)", value: (r) => r.place || r.state, text: (r) => r.place || r.state || "–" },
      { key: "value", label: tr("advisors.energy_size"), width: "minmax(0,.95fr)", value: sizeSort, text: (r) => sizeText(r), title: tr("advisors.energy_sort_by_capacity_mw") },
    ],
    rows: [],
    sort: { key: "value", dir: "desc" },
    maxHeight: 300,
    onHover: (r) => {
      link.hover(r ? { resources: new Set([r.idx]), dimOthers: true, label: r.name } : null);
      bubbles.setHot(r ? r.key : null);
    },
    onClick: (r) => flyTo(r),
  });
  function sizeText(r) {
    if (!fin(r.value)) return "–";
    return typeById.get(r.type)?.unit === "MW" ? mw(r.value) : fmtValue("float", r.value);
  }
  function flyTo(r) {
    focusPoint(app, r.x, r.y, Math.min(app.cam.maxScale, Math.max(app.cam.scale, (app.cam.fitScale || 1) * 3.2)));
  }

  // --- per state ------------------------------------------------------------------------------------------------
  const sBody = section(el, { title: tr("advisors.energy_power_by"), note: tr("advisors.energy_mapped_capacity_per_by") });
  const stateRows = states
    .map((s, i) => ({ key: s.abbr, label: s.name, idx: i, parts: s.energy?.by_type || {}, total: s.energy?.total || 0, text: mw(s.energy?.total) }))
    .filter((r) => r.total > 0)
    .sort((a, b) => b.total - a.total);
  const stacks = stackedBars(sBody, {
    rows: stateRows, keys: mwTypes.map((t) => ({ key: t.id, label: t.name, color: t.color })), fmt: (v) => mw(v),
    ariaLabel: tr("advisors.energy_mapped_power_capacity_by"),
    onHover: (x) => {
      if (!x) return link.hover(null);
      const sIdx = x.row.idx;
      const set = x.part ? new Set(items.filter((it) => it.state === x.row.key && it.type === x.part).map((it) => it.idx)) : undefined;
      link.hover({ states: new Set([sIdx]), resources: set, dimOthers: true, label: x.part ? `${x.row.label}: ${typeById.get(x.part)?.name || x.part}` : x.row.label });
    },
    onClick: (x) => setState(st.state === x.row.key ? null : x.row.key, true),
  });
  const noPower = states.filter((s) => !(s.energy?.total > 0)).map((s) => s.abbr);
  if (noPower.length) sBody.insertAdjacentHTML("beforeend", `<p class="adv-note">${tr("advisors.energy_no_power", { list: esc(noPower.join(", ")) })}</p>`);

  // --- explainer ------------------------------------------------------------------------------------------------
  const eBody = section(el, { title: tr("advisors.energy_what_the_symbols_mean"), note: tr("advisors.energy_each_resource_type_the") });
  eBody.innerHTML = groups.map((g) => `<h4 class="adv-h4">${esc(g.label)}</h4>${g.types.map((t) => {
    const ty = typeById.get(t);
    const s = nat[t] || {};
    const src = data.source(ty.source);
    const total = fin(s.value) ? (ty.unit === "MW" ? mw(s.value) : `${count3(s.value)} ${ty.unit}`) : "";
    return `<div class="adv-explain" style="--cc:${esc(ty.color)}"><span class="ic">${glyph(ty, 22)}</span><div>
      <b>${esc(ty.name)}</b> <span class="sub">${tr(total ? "advisors.energy_explain_total" : "advisors.energy_explain", { n: int(s.count || 0), total: esc(total), unit: esc(ty.unit) })}</span>
      <p>${esc(ty.description)}</p><span class="src">${tr("report.source", { source: esc(src ? `${src.title} (${src.vintage || src.publisher})` : ty.source) })}</span></div></div>`;
  }).join("")}`).join("");

  const pubLine = Object.keys(published).sort().map((y) => tr("advisors.energy_at_the_end_of", { published: mw(published[y]), year: y })).join(", ");
  el.insertAdjacentHTML("beforeend", sourcesHtml(data, res.sources || [], [
    tr("advisors.energy_floor_caveat"),
    pubLine ? tr("advisors.energy_published_national_capacity_the", { pub_line: esc(pubLine), total_mw: esc(mw(totalMW)) }) : "",
    tr("advisors.energy_capacity_is_installed_capacity"),
    tr("advisors.energy_nuclear_sites_use_the"),
    esc(res.notes || ""),
  ].filter(Boolean)));

  // --- map ------------------------------------------------------------------------------------------------------
  const bubbles = ctx.bubbles("sites", {
    rMax: 24,
    tip: (b) => {
      const it = b.it, t = typeById.get(it.type);
      return `<b>${esc(it.name)}</b><br>${esc(t.name)}, <b>${esc(mw(it.value))}</b>${it.place || it.state ? `, ${esc(it.place || it.state)}` : ""}${it.detail ? `<br><span class="sub">${esc(it.detail)}</span>` : ""}`;
    },
    onHover: (b) => table.setHot(b ? b.key : null),
    onClick: (b) => { table.setHot(b.key); flyTo(b.it); },
  });

  function visible() {
    return items.filter((it) => st.on.has(it.type) && (!st.min || (isMW(it.type) && fin(it.value) && it.value >= st.min)) && (!st.state || it.state === st.state));
  }

  function setState(abbr, fly = false) {
    st.state = abbr;
    stacks.setSelected(abbr);
    apply();
    if (abbr && fly) {
      const b = app.highlightBounds({ states: new Set([stateIdx.get(abbr)]) });
      if (b) frameBox(app, b, { pad: 30, maxScale: 2.6 });
    }
  }

  function apply() {
    const typesOn = st.min ? new Set([...st.on].filter(isMW)) : st.on;
    const all = typesOn.size === types.length && !st.min;
    ctx.setResourceFilter(all ? null : { types: new Set(typesOn), minValue: st.min || undefined });
    const vis = visible();
    table.setRows(vis);
    const mwVis = vis.filter((it) => isMW(it.type) && fin(it.value));
    const vMax = Math.max(1, ...items.filter((it) => isMW(it.type) && fin(it.value)).map((it) => it.value));
    bubbles.set(mwVis.map((it) => ({ key: it.key, x: it.x, y: it.y, value: it.value, color: typeById.get(it.type).color, it })), { vMax });
    const sIdx = st.state ? stateIdx.get(st.state) : null;
    link.base({ dimOthers: true, states: sIdx != null ? new Set([sIdx]) : undefined });
    stateChip.innerHTML = st.state
      ? `<span class="adv-fchip">${tr("advisors.energy_state_chip", { name: esc(states[sIdx]?.name || st.state), n: int(vis.length) })}<button type="button" data-clear-state aria-label="${tr("advisors.energy_clear_state")}">✕</button></span>`
      : "";
    const r = (v) => 24 * Math.sqrt(v / vMax);
    legendBox.innerHTML = sizeLegend([250, 1000, 4000].filter((v) => v <= vMax * 1.2), r, (v) => `${int(v)} MW`, tr("advisors.energy_circle_area_capacity"));
    mixBars.setSelected(st.on.size === 1 ? [...st.on][0] : null);
  }
  apply();

  return {
    onMapHover(h) {
      if (h.resource) {
        const it = items[res.items.indexOf(h.resource)];
        if (it) table.setHot(it.key);
      }
    },
    onEscape() {
      if (st.state) { setState(null); return true; }
      return false;
    },
    destroy() {},
  };
}
