// People advisor: population, growth, density, ageing and births.
import { esc, fin, colorScale, robustDomain, RAMPS } from "../core/util.js";
import { pct, int, signedPct, count3, fmtShort, fmtValue } from "../core/fmt.js";
import { barList, histogram, rampLegend } from "../core/charts.js";
import { createScatter } from "../core/scatter.js";
import { section, tiles, segmented, mapPicker, frameBtn, sourcesHtml, topBy } from "../core/view.js";
import { rowsHighlight } from "../core/data.js";
import { growthLens } from "../core/lenses.js";
import { tr } from "../core/words.js";

const METRO_MIN = 100000;

export function mount(ctx) {
  const { app, data, el, link } = ctx;
  const n = data.nat;
  const { states, metros, counties } = data.levels;
  const yrs = n.growth_years || [];

  el.insertAdjacentHTML("beforeend", tiles([
    { label: tr("advisors.people_residents"), value: count3(n.population), sub: data.vintage },
    { label: tr("advisors.people_growth", { yrs: yrs.join("–") }), value: signedPct(n.growth, 2), sub: tr("advisors.people_registered_residents") },
    { label: tr("advisors.people_cities"), value: int(metros.rows.length), sub: counties ? tr("advisors.people_n_counties", { rows: int(counties.rows.length) }) : "" },
  ]));

  // --- the map: growth by default, so the map tells the same story as the first chart ---------------------------
  let gLevel = "metros";
  const mapRow = document.createElement("div");
  mapRow.className = "adv-sec adv-mapsec";
  el.appendChild(mapRow);
  const lensOpt = (value, label, id) => ({ value, label, lens: () => id });
  const picker = mapPicker(ctx, mapRow, {
    value: "growth",
    options: [
      { value: "growth", label: tr("advisors.people_growth_2"), lens: () => growthLens(data, gLevel) },
      ...(counties ? [lensOpt("density", tr("advisors.people_density"), "density"), lensOpt("elderly", tr("advisors.people_aged_65"), "elderly"), lensOpt("extinction_risk", tr("advisors.people_extinction_risk"), "extinction_risk"), lensOpt("fertility", tr("advisors.people_fertility"), "fertility")] : []),
      { value: "terrain", label: tr("advisors.people_terrain"), lens: () => null },
    ],
  });

  // --- growth ---------------------------------------------------------------------------------------------------
  const gBody = section(el, { title: tr("advisors.people_who_is_growing_who"), note: tr("advisors.people_change_in_registered_residents", { yrs: yrs.join("–"), metro_min: count3(METRO_MIN) }) });
  const gHost = document.createElement("div");
  segmented(gBody, { label: tr("advisors.people_areas"), value: gLevel, options: [{ value: "metros", label: tr("advisors.people_cities") }, { value: "states", label: tr("common.term_state") }], onChange: (v) => { gLevel = v; drawGrowth(); if (picker.value === "growth") picker.refresh(); } });
  gBody.appendChild(gHost);
  function drawGrowth() {
    gHost.innerHTML = "";
    const lv = gLevel === "metros" ? metros : states;
    const min = gLevel === "metros" ? METRO_MIN : 0;
    const fast = topBy(lv.rows, (r) => r.v.growth, { n: 8, min });
    const slow = topBy(lv.rows, (r) => r.v.growth, { n: 8, min, asc: true });
    const max = Math.max(...[...fast, ...slow].map((x) => Math.abs(x.v)));
    const mk = (list) => list.map((x) => ({ key: x.r.key, label: x.r.name, sub: gLevel === "metros" ? x.r.sub : "", value: x.v, text: signedPct(x.v), tone: x.v >= 0 ? "good" : "bad", row: x.r }));
    const opts = {
      diverging: true, max,
      onHover: (r) => link.hover(r ? rowsHighlight(lv, [r.row]) : null),
      onClick: (r) => lv.focus(r.row),
    };
    gHost.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">${tr("advisors.people_fastest_growing")}</h4>`);
    barList(gHost, { ...opts, rows: mk(fast), ariaLabel: tr("advisors.people_fastest_growing") });
    gHost.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">${slow.every((x) => x.v < 0) ? tr("advisors.people_shrinking") : tr("advisors.people_slowest_growing")}</h4>`);
    barList(gHost, { ...opts, rows: mk(slow), ariaLabel: tr("advisors.people_slowest_growing") });
  }
  drawGrowth();

  if (!counties) {
    el.insertAdjacentHTML("beforeend", `<p class="adv-empty pad">${tr("advisors.counties_missing")}</p>`);
    el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["mois_population"], []));
    return {};
  }

  // --- density --------------------------------------------------------------------------------------------------
  const dBody = section(el, { title: tr("advisors.people_how_crowded"), note: tr("advisors.people_crowded_note") });
  const dCtl = document.createElement("div");
  dCtl.className = "adv-row";
  dBody.appendChild(dCtl);
  let weighted = false, pinnedBin = null;
  segmented(dCtl, { label: tr("advisors.people_count"), value: "counties", options: [{ value: "counties", label: tr("common.term_county") }, { value: "people", label: tr("advisors.people_people") }], onChange: (v) => { weighted = v === "people"; drawHist(); } });
  const dLens = document.createElement("button");
  dLens.type = "button";
  dLens.className = "adv-mini";
  dLens.textContent = tr("advisors.people_colour_the_map_by");
  dLens.addEventListener("click", () => picker.set("density"));
  dCtl.appendChild(dLens);
  const histHost = document.createElement("div");
  dBody.appendChild(histHost);
  const binInfo = document.createElement("div");
  binInfo.className = "adv-brushinfo";
  dBody.appendChild(binInfo);
  let hist = null;
  const usDensity = counties.rows.reduce((a, r) => a + (r.v.population || 0), 0) / counties.rows.reduce((a, r) => a + (r.v.land_km2 || 0), 0);
  const cByKey = counties.byKey;
  const densRamp = RAMPS.heat;
  function drawHist() {
    histHost.innerHTML = "";
    const vals = counties.rows.map((r) => ({ key: r.key, v: r.v.density, w: r.v.population }));
    const dom = [10, 30000];
    hist = histogram(histHost, {
      values: vals, log: true, bins: 30, domain: dom, weighted, height: 130,
      fmt: (v) => fmtShort("float", v), unitLabel: tr("common.term_county"), weightFmt: (w) => tr("common.people", { n: count3(w) }),
      label: tr("advisors.people_histogram_of_population_density"),
      colorOf: (_, t) => colorScale({ type: "seq", domain: [0, 1], ramp: densRamp })(t),
      markers: [{ v: usDensity, label: tr("advisors.people_national_average") }],
      onHover: (bin) => link.hover(bin ? rowsHighlight(counties, bin.keys.map((k) => cByKey.get(k)), { dim: true }) : null),
      onClick: (bin) => {
        pinnedBin = pinnedBin === bin.i ? null : bin.i;
        const rows = pinnedBin != null ? bin.keys.map((k) => cByKey.get(k)) : [];
        link.base(rows.length ? rowsHighlight(counties, rows, { dim: true }) : null, { frame: rows.length > 1 });
        binInfo.innerHTML = rows.length ? `${tr("advisors.people_bin", { n: int(rows.length), lo: fmtShort("float", bin.x0), hi: fmtShort("float", bin.x1), pop: count3(rows.reduce((a, r) => a + (r.v.population || 0), 0)) })} ${frameBtn()}<button type="button" class="adv-mini" data-clear>${tr("advisors.clear")}</button>` : "";
      },
    });
  }
  binInfo.addEventListener("click", (e) => { if (e.target.closest("[data-clear]")) { pinnedBin = null; link.base(null); binInfo.innerHTML = ""; } });
  drawHist();

  // --- ageing and births ----------------------------------------------------------------------------------------
  const aBody = section(el, { title: tr("advisors.people_ageing_and_births"), note: tr("advisors.people_each_dot_is_a") });
  const aCtl = document.createElement("div");
  aCtl.className = "adv-row";
  aBody.appendChild(aCtl);
  aCtl.innerHTML = `<span class="adv-note">${tr("advisors.people_colour_by")}</span><button type="button" class="adv-mini" data-map="elderly">${tr("advisors.people_by_elderly")}</button><button type="button" class="adv-mini" data-map="fertility">${tr("advisors.people_by_fertility")}</button><button type="button" class="adv-mini" data-map="extinction_risk">${tr("advisors.people_by_risk")}</button>`;
  aCtl.addEventListener("click", (e) => { const v = e.target.closest("[data-map]")?.dataset.map; if (v) picker.set(v); });
  const dDom = robustDomain(counties.rows.map((r) => r.v.density), 0.02, true) || [1, 2000];
  const dColor = colorScale({ type: "seq", domain: dDom, log: true, ramp: RAMPS.heat });
  const big = topBy(counties.rows, (r) => r.v.population, { n: 6 }).map((x) => x.r.key);
  const scatter = createScatter(aBody, {
    height: 310,
    points: counties.rows.map((r) => ({ key: r.key, x: r.v.elderly, y: r.v.fertility, s: r.v.population, c: r.v.density, label: r.name, sub: r.sub, row: r })),
    x: { label: tr("advisors.people_aged_65"), fmt: (v) => fmtShort("pct", v) },
    y: { label: tr("advisors.people_fertility_rate"), fmt: (v) => v.toFixed(2) },
    size: { label: tr("advisors.people_population"), fmt: count3, max: 14, min: 1.4 },
    color: (c) => dColor(c), colorLabel: tr("advisors.people_density"), colorFmt: (v) => `${fmtValue("float", v)} /km²`,
    labels: big,
    refX: fin(medianOf(counties.rows, "elderly")) ? [{ v: medianOf(counties.rows, "elderly"), label: tr("advisors.people_median") }] : [],
    onHover: (p) => link.hover(p ? rowsHighlight(counties, [p.row]) : null),
    onClick: (p) => counties.focus(p.row),
    onBrush: (set) => {
      const sel = set ? counties.rows.filter((r) => set.has(r.key)) : [];
      link.base(sel.length ? rowsHighlight(counties, sel, { dim: true }) : null, { frame: sel.length > 1 });
      selInfo.innerHTML = sel.length ? selSummary(sel) : "";
    },
  });
  aBody.insertAdjacentHTML("beforeend", rampLegend({ ramp: RAMPS.heat, domain: dDom, log: true, fmt: (v) => fmtShort("float", v), label: tr("advisors.people_people_per_km") }));
  const selInfo = document.createElement("div");
  selInfo.className = "adv-brushinfo";
  aBody.appendChild(selInfo);
  function selSummary(sel) {
    const pop = sel.reduce((a, r) => a + (r.v.population || 0), 0);
    const top = [...sel].sort((a, b) => (b.v.population || 0) - (a.v.population || 0)).slice(0, 5);
    return `${tr("advisors.people_sel", { n: int(sel.length), pop: count3(pop), share: pct(pop / n.population), list: top.map((r) => `${esc(r.name)} (${esc(r.sub)})`).join(", ") })} ${frameBtn()}<button type="button" class="adv-mini" data-clear>${tr("advisors.clear")}</button>`;
  }
  selInfo.addEventListener("click", (e) => { if (e.target.closest("[data-clear]")) { scatter.setSelected(null); link.base(null); selInfo.innerHTML = ""; } });

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["mois_population", "kosis_births", "kr_boundaries"], [
    tr("advisors.people_the_growth_map_colours"),
    tr("advisors.people_population_and_growth_are", { vintage: esc(data.vintage) }),
    tr("advisors.people_the_fertility_rate_of"),
    ...(data.countiesOffMap ? [tr("advisors.people_of_the_smallest_are", { counties_off_map: int(data.countiesOffMap) })] : []),
  ]));

  return {
    onMapHover(h) {
      const r = h.cell >= 0 ? counties.rowAtCell(h.cell) : null;
      scatter.setHot(r ? r.key : null);
      hist?.setHot(r ? hist.binOf(r.v.density)?.i ?? null : null);
    },
    onEscape() {
      if (scatter.selected || pinnedBin != null) {
        scatter.setSelected(null); pinnedBin = null; link.base(null); selInfo.innerHTML = ""; binInfo.innerHTML = "";
        return true;
      }
      return false;
    },
  };
}

function medianOf(rows, k) {
  const s = rows.map((r) => r.v[k]).filter(fin).sort((a, b) => a - b);
  return s.length ? s[Math.floor(s.length / 2)] : null;
}
