// Knowledge advisor: degrees, professional occupations and the Science yield.
import { esc, fin, ratio, colorScale, robustDomain, RAMPS } from "../core/util.js";
import { money, pct, int, count3, fmtShort } from "../core/fmt.js";
import { barList, histogram, rampLegend } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { createScatter } from "../core/scatter.js";
import { section, tiles, segmented, mapPicker, frameBtn, sourcesHtml, topBy } from "../core/view.js";
import { rowsHighlight } from "../core/data.js";
import { scienceLens } from "../core/lenses.js";
import { tr } from "../core/words.js";

const METRO_MIN = 100000;

export function mount(ctx) {
  const { app, data, el, link } = ctx;
  const n = data.nat;
  const nation = app.data.nation;
  const { metros, counties } = data.levels;
  const sci = nation.yields?.find((y) => y.key === "science");
  const usSci = n.yields?.science;
  const usShare = ratio(usSci, n.employed);
  const wavg = (k) => {
    if (!counties) return null;
    let a = 0, w = 0;
    for (const r of counties.rows) if (fin(r.v[k]) && fin(r.v.population)) { a += r.v[k] * r.v.population; w += r.v.population; }
    return w ? a / w : null;
  };

  el.insertAdjacentHTML("beforeend", tiles([
    { label: tr("advisors.knowledge_science_workers"), value: count3(usSci), sub: tr("advisors.knowledge_of_workers", { us_share: pct(usShare) }), color: sci?.color },
    { label: tr("advisors.knowledge_went_to_university_2"), value: pct(wavg("bachelors")), sub: tr("advisors.knowledge_of_people_15_averaged") },
    { label: tr("advisors.knowledge_professionals_2"), value: pct(wavg("professionals")), sub: tr("advisors.knowledge_of_employed_residents") },
  ]));

  // --- the map: degrees by default (the scatter's x axis), or the Science yield's share by city -----------------
  const mapRow = document.createElement("div");
  mapRow.className = "adv-sec adv-mapsec";
  el.appendChild(mapRow);
  const picker = mapPicker(ctx, mapRow, {
    value: counties ? "bachelors" : "science",
    options: [
      ...(counties ? [{ value: "bachelors", label: tr("advisors.knowledge_degrees"), lens: () => "bachelors" }] : []),
      { value: "science", label: tr("advisors.knowledge_science_jobs"), lens: () => scienceLens(data) },
      ...(counties ? [{ value: "professionals", label: tr("advisors.knowledge_professionals"), lens: () => "professionals" }] : []),
      { value: "terrain", label: tr("advisors.knowledge_terrain"), lens: () => null },
    ],
  });

  // --- science yield --------------------------------------------------------------------------------------------
  const sBody = section(el, { title: tr("advisors.knowledge_the_science_yield"), note: tr("advisors.knowledge_cities_of_people_for", { description: esc(sci?.description || tr("advisors.knowledge_workers_in_professional_scientific")), metro_min: count3(METRO_MIN) }) });
  const sHost = document.createElement("div");
  let mode = "share";
  segmented(sBody, { label: tr("advisors.knowledge_rank_by"), value: mode, options: [{ value: "share", label: tr("advisors.knowledge_share_of_jobs") }, { value: "abs", label: tr("advisors.knowledge_most_workers") }], onChange: (v) => { mode = v; drawSci(); } });
  const sMap = document.createElement("button");
  sMap.type = "button";
  sMap.className = "adv-mini";
  sMap.textContent = tr("advisors.knowledge_colour_the_map_by");
  sMap.addEventListener("click", () => picker.set("science"));
  sBody.querySelector(".adv-seg")?.after(sMap);
  sBody.appendChild(sHost);
  const share = (r) => ratio(r.v.y_science, r.v.employed);
  function drawSci() {
    sHost.innerHTML = "";
    const list = mode === "abs" ? topBy(metros.rows, (r) => r.v.y_science, { n: 12 }) : topBy(metros.rows, share, { n: 12, min: METRO_MIN });
    barList(sHost, {
      rank: true, ariaLabel: tr("advisors.knowledge_science_leaders"),
      rows: list.map((x) => ({ key: x.r.key, label: x.r.name, sub: mode === "abs" ? pct(share(x.r)) : `×${(share(x.r) / usShare).toFixed(2)} KR`, value: x.v, text: mode === "abs" ? count3(x.v) : pct(x.v), color: sci?.color, row: x.r })),
      onHover: (r) => link.hover(r ? rowsHighlight(metros, [r.row]) : null),
      onClick: (r) => metros.focus(r.row),
    });
  }
  drawSci();

  if (!counties) {
    el.insertAdjacentHTML("beforeend", `<p class="adv-empty pad">${tr("advisors.counties_missing")}</p>`);
    el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["kosis_jobs"], []));
    return {};
  }

  // --- degrees vs income ----------------------------------------------------------------------------------------
  const dBody = section(el, { title: tr("advisors.knowledge_degrees_and_income"), note: tr("advisors.knowledge_share_of_people_15") });
  const dCtl = document.createElement("div");
  dCtl.className = "adv-row";
  dBody.appendChild(dCtl);
  let level = "counties";
  segmented(dCtl, { label: tr("advisors.knowledge_places"), value: level, options: [{ value: "counties", label: tr("common.term_county") }, { value: "metros", label: tr("advisors.knowledge_cities") }], onChange: (v) => { level = v; drawDeg(); } });
  const lv = () => data.levels[level];
  const inc = (r) => r.v.income;
  const bbDom = robustDomain(counties.rows.map((r) => r.v.professionals), 0.02) || [0.05, 0.4];
  const bbColor = colorScale({ type: "seq", domain: bbDom, ramp: RAMPS.seq });
  const scatter = createScatter(dBody, {
    height: 300, points: [],
    x: { label: tr("advisors.knowledge_went_to_university"), fmt: (v) => fmtShort("pct", v) },
    y: { label: tr("advisors.knowledge_wage_income_per_employee"), fmt: money },
    size: { label: tr("advisors.knowledge_population"), fmt: count3, max: 14, min: 1.4 },
    color: (c) => bbColor(c), colorLabel: tr("advisors.knowledge_professionals"), colorFmt: (v) => pct(v),
    onHover: (p) => link.hover(p ? rowsHighlight(lv(), [p.row]) : null),
    onClick: (p) => lv().focus(p.row),
    onBrush: (set) => {
      const sel = set ? lv().rows.filter((r) => set.has(r.key)) : [];
      link.base(sel.length ? rowsHighlight(lv(), sel, { dim: true }) : null, { frame: sel.length > 1 });
      selInfo.innerHTML = sel.length ? `${tr("advisors.sel_summary", { n: int(sel.length), level: esc(lv().label), pop: count3(sel.reduce((a, r) => a + (r.v.population || 0), 0)) })} ${frameBtn()}<button type="button" class="adv-mini" data-clear>${tr("advisors.clear")}</button>` : "";
    },
  });
  dBody.insertAdjacentHTML("beforeend", rampLegend({ ramp: RAMPS.seq, domain: bbDom, fmt: (v) => fmtShort("pct", v), label: tr("advisors.knowledge_managers_and_professionals_among") }));
  const selInfo = document.createElement("div");
  selInfo.className = "adv-brushinfo";
  dBody.appendChild(selInfo);
  const clearSel = () => { scatter.setSelected(null); link.base(null); selInfo.innerHTML = ""; };
  selInfo.addEventListener("click", (e) => { if (e.target.closest("[data-clear]")) clearSel(); });
  function drawDeg() {
    clearSel();
    const rows = lv().rows;
    scatter.update({
      points: rows.map((r) => ({ key: r.key, x: r.v.bachelors, y: inc(r), s: r.v.population, c: r.v.professionals, label: r.name, sub: r.sub, row: r })),
      labels: topBy(rows, (r) => r.v.population, { n: 6 }).map((x) => x.r.key),
    });
  }
  drawDeg();

  // --- degrees across the 시군구 ---------------------------------------------------------------------------------
  const bBody = section(el, { title: tr("advisors.knowledge_where_the_graduates_live"), note: tr("advisors.knowledge_by_the_share_of") });
  const bHost = document.createElement("div");
  bBody.appendChild(bHost);
  const bbHist = histogram(bHost, {
    values: counties.rows.map((r) => ({ key: r.key, v: r.v.bachelors, w: r.v.population })), bins: 30, domain: [0.1, 0.75], height: 120,
    fmt: (v) => fmtShort("pct", v), unitLabel: tr("common.term_county"), label: tr("advisors.knowledge_histogram_of_degree_shares"),
    colorOf: (_, t) => colorScale({ type: "seq", domain: [0, 1], ramp: RAMPS.seq })(t),
    onHover: (bin) => link.hover(bin ? rowsHighlight(counties, bin.keys.map((k) => counties.byKey.get(k)), { dim: true }) : null),
  });
  const degTable = createTable(bBody, {
    caption: tr("advisors.knowledge_degrees_and_occupations"), rank: true, maxHeight: 240, search: tr("advisors.knowledge_search"),
    rows: counties.rows.filter((r) => fin(r.v.bachelors)),
    columns: [
      { key: "name", label: tr("common.term_county"), align: "l", value: (r) => r.name, html: (r) => `${esc(r.name)} <span class="sub">${esc(r.sub)}</span>` },
      { key: "population", label: tr("advisors.knowledge_people"), value: (r) => r.v.population, text: (r) => count3(r.v.population) },
      { key: "bachelors", label: tr("advisors.knowledge_degrees"), value: (r) => r.v.bachelors, text: (r) => pct(r.v.bachelors), bar: { max: 0.75, color: "rgba(74,134,214,.4)" } },
      { key: "professionals", label: tr("advisors.knowledge_professionals"), value: (r) => r.v.professionals, text: (r) => pct(r.v.professionals) },
    ],
    sort: { key: "bachelors", dir: "desc" },
    onHover: (r) => link.hover(r ? rowsHighlight(counties, [r]) : null),
    onClick: (r) => counties.focus(r),
  });
  ctx.cleanup(() => degTable.destroy());

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["kosis_jobs", "kosis_census", "kosis_occupation", "nts_income"], [
    tr("advisors.knowledge_science_workers_are_counted"),
    tr("advisors.knowledge_degrees_are_the_census"),
    tr("advisors.knowledge_occupation_shares_come_from"),
    ...(data.countiesOffMap ? [tr("advisors.knowledge_of_the_smallest_are", { counties_off_map: int(data.countiesOffMap) })] : []),
  ]));

  return {
    onMapHover(h) {
      const r = h.cell >= 0 ? lv().rowAtCell(h.cell) : null;
      scatter.setHot(r ? r.key : null);
      const c = h.cell >= 0 ? counties.rowAtCell(h.cell) : null;
      bbHist.setHot(c ? bbHist.binOf(c.v.bachelors)?.i ?? null : null);
    },
    onEscape() {
      if (scatter.selected) { clearSel(); return true; }
      return false;
    },
  };
}
