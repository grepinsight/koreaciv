// Prosperity advisor: what a place produces (GRDP per resident) against what its residents are paid (wage income).
import { esc, fin, colorScale, robustDomain, RAMPS } from "../core/util.js";
import { money, moneyFull, pct, int, count3, fmtShort } from "../core/fmt.js";
import { barList, histogram, rampLegend } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { createScatter } from "../core/scatter.js";
import { section, tiles, segmented, lensButton, sourcesHtml, topBy, frameBtn } from "../core/view.js";
import { rowsHighlight } from "../core/data.js";
import { tr } from "../core/words.js";

const CITY_MIN = 100000;

export function mount(ctx) {
  const { app, data, el, link } = ctx;
  const n = data.nat;
  const { states, metros, counties } = data.levels;
  const wageField = counties?.field("income");

  // The national wage is the 시군구 wages weighted by residents: an approximation, and labelled as one.
  const natWage = (() => {
    let a = 0, w = 0;
    for (const r of counties?.rows || []) if (fin(r.v.income) && fin(r.v.population)) { a += r.v.income * r.v.population; w += r.v.population; }
    return w ? a / w : null;
  })();
  const gdpPc = fin(n.gdp) && n.population ? n.gdp / n.population : null;
  el.insertAdjacentHTML("beforeend", tiles([
    { label: tr("advisors.prosperity_gdp_per_person"), value: money(gdpPc), sub: tr("advisors.prosperity_grdp_residents", { gdp_year: n.gdp_year || "" }) },
    { label: tr("advisors.prosperity_wage_income"), value: money(natWage), sub: tr("advisors.prosperity_per_employee_averaged") },
    { label: "GDP", value: money(n.gdp), sub: String(n.gdp_year || "") },
  ]));

  // --- output against pay ---------------------------------------------------------------------------------------
  const aBody = section(el, { title: tr("advisors.prosperity_where_it_is_made"), note: tr("advisors.prosperity_grdp_per_resident_across") });
  const aCtl = document.createElement("div");
  aCtl.className = "adv-row";
  aBody.appendChild(aCtl);
  let level = counties ? "counties" : "metros";
  segmented(aCtl, { label: tr("advisors.prosperity_places"), value: level, options: [...(counties ? [{ value: "counties", label: tr("common.term_county") }] : []), { value: "metros", label: tr("advisors.prosperity_cities") }], onChange: (v) => { level = v; drawPay(); } });
  for (const [id, label] of [["income", tr("advisors.prosperity_wage_income_lens")], ["gdp_per_capita", tr("advisors.prosperity_grdp_per_resident_lens")]]) {
    const b = lensButton(app, id, label);
    if (b) aCtl.appendChild(b);
  }
  const lv = () => data.levels[level];
  const out = (r) => (level === "counties" ? r.v.gdp_per_capita : r.v.gdp_pc);
  const wage = (r) => r.v.income;
  const degDomain = robustDomain((counties?.rows || []).map((r) => r.v.bachelors), 0.02) || [0.15, 0.6];
  const degColor = colorScale({ type: "seq", domain: degDomain, ramp: RAMPS.heat });
  const scatter = createScatter(aBody, {
    height: 310, points: [],
    x: { label: tr("advisors.prosperity_grdp_per_resident"), fmt: money, log: true },
    y: { label: tr("advisors.prosperity_wage_income_per_employee"), fmt: money },
    size: { label: tr("advisors.prosperity_population"), fmt: count3, max: 14, min: 1.4 },
    color: (c) => degColor(c), colorLabel: tr("advisors.prosperity_degrees"), colorFmt: (v) => pct(v),
    onHover: (p) => { link.hover(p ? rowsHighlight(lv(), [p.row]) : null); payTable.setHot(p ? p.key : null, false); },
    onClick: (p) => lv().focus(p.row),
    onBrush: (set) => {
      const sel = set ? lv().rows.filter((r) => set.has(r.key)) : [];
      link.base(sel.length ? rowsHighlight(lv(), sel, { dim: true }) : null, { frame: sel.length > 1 });
      payTable.setSelected(set);
      selInfo.innerHTML = sel.length ? `${tr("advisors.prosperity_sel", { n: int(sel.length), level: esc(lv().label), pop: count3(sel.reduce((a, r) => a + (r.v.population || 0), 0)) })} ${frameBtn()}<button type="button" class="adv-mini" data-clear>${tr("advisors.clear")}</button>` : "";
    },
  });
  aBody.insertAdjacentHTML("beforeend", rampLegend({ ramp: RAMPS.heat, domain: degDomain, fmt: (v) => fmtShort("pct", v), label: tr("advisors.prosperity_went_to_university_share") }));
  const selInfo = document.createElement("div");
  selInfo.className = "adv-brushinfo";
  aBody.appendChild(selInfo);
  const clearSel = () => { scatter.setSelected(null); payTable.setSelected(null); link.base(null); selInfo.innerHTML = ""; };
  selInfo.addEventListener("click", (e) => { if (e.target.closest("[data-clear]")) clearSel(); });
  aBody.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">${tr("advisors.prosperity_output_pay")}</h4>`);
  const payTable = createTable(aBody, {
    caption: tr("advisors.prosperity_grdp_per_resident_and"), rank: true, maxHeight: 260, rows: [], search: tr("advisors.prosperity_search_places"),
    columns: [
      { key: "name", label: tr("advisors.prosperity_place"), align: "l", value: (r) => r.name, html: (r) => `${esc(r.name)} <span class="sub">${esc(r.sub)}</span>` },
      { key: "wage", label: tr("advisors.prosperity_wage"), value: wage, text: (r) => money(wage(r)) },
      { key: "out", label: tr("advisors.prosperity_grdp_resident"), value: out, text: (r) => money(out(r)) },
      { key: "deg", label: tr("advisors.prosperity_degrees"), value: (r) => r.v.bachelors, html: (r) => fin(r.v.bachelors) ? `<span class="dot" style="background:${degColor(r.v.bachelors)}"></span>${pct(r.v.bachelors)}` : "–" },
    ],
    sort: { key: "wage", dir: "desc" },
    onHover: (r) => { link.hover(r ? rowsHighlight(lv(), [r]) : null); scatter.setHot(r ? r.key : null); },
    onClick: (r) => lv().focus(r),
  });
  ctx.cleanup(() => payTable.destroy());
  function drawPay() {
    clearSel();
    const rows = lv().rows.filter((r) => fin(out(r)) && fin(wage(r)));
    scatter.update({
      points: rows.map((r) => ({ key: r.key, x: out(r), y: wage(r), s: r.v.population, c: r.v.bachelors, label: r.name, sub: r.sub, row: r })),
      labels: topBy(rows, (r) => r.v.population, { n: 6 }).map((x) => x.r.key),
    });
    payTable.setRows(rows);
  }
  drawPay();

  // --- the spread of wages --------------------------------------------------------------------------------------
  let wageHist = null;
  if (counties) {
    const pBody = section(el, { title: tr("advisors.prosperity_the_spread_of_wages"), note: tr("advisors.prosperity_by_the_average_pay", { description: esc(wageField?.description || "") }) });
    const pHost = document.createElement("div");
    pBody.appendChild(pHost);
    const dom = robustDomain(counties.rows.map((r) => r.v.income), 0, false) || [3e7, 9e7];
    wageHist = histogram(pHost, {
      values: counties.rows.map((r) => ({ key: r.key, v: r.v.income, w: r.v.population })), bins: 30, domain: dom, height: 120,
      fmt: (v) => money(v), unitLabel: tr("common.term_county"), label: tr("advisors.prosperity_histogram_of_wage_income"),
      colorOf: (_, t) => colorScale({ type: "seq", domain: [0, 1], ramp: RAMPS.heat })(t),
      markers: fin(natWage) ? [{ v: natWage, label: tr("advisors.prosperity_national", { nat_wage: money(natWage) }) }] : [],
      onHover: (bin) => link.hover(bin ? rowsHighlight(counties, bin.keys.map((k) => counties.byKey.get(k)), { dim: true }) : null),
    });
  }

  // --- output per person by area --------------------------------------------------------------------------------
  const gBody = section(el, { title: tr("advisors.prosperity_output_per_resident"), note: tr("advisors.prosperity_grdp_registered_residents_cities", { city_min: count3(CITY_MIN) }) });
  const gHost = document.createElement("div");
  let gLevel = "states";
  segmented(gBody, { label: tr("advisors.prosperity_areas"), value: gLevel, options: [{ value: "states", label: tr("common.term_state") }, { value: "metros", label: tr("advisors.prosperity_cities") }], onChange: (v) => { gLevel = v; drawG(); } });
  gBody.appendChild(gHost);
  function drawG() {
    gHost.innerHTML = "";
    const lvG = gLevel === "states" ? states : metros;
    const min = gLevel === "states" ? 0 : CITY_MIN;
    const high = topBy(lvG.rows, (r) => r.v.gdp_pc, { n: 8, min });
    const low = topBy(lvG.rows, (r) => r.v.gdp_pc, { n: 8, min, asc: true });
    const max = Math.max(...high.map((x) => x.v));
    const mk = (list) => list.map((x) => ({ key: x.r.key, label: x.r.name, sub: gLevel === "metros" ? x.r.sub : "", value: x.v, text: moneyFull(x.v), row: x.r }));
    const o = { max, onHover: (r) => link.hover(r ? rowsHighlight(lvG, [r.row]) : null), onClick: (r) => lvG.focus(r.row) };
    gHost.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">${tr("advisors.prosperity_highest")}</h4>`);
    barList(gHost, { ...o, rows: mk(high), ariaLabel: tr("advisors.prosperity_highest_output_per_resident") });
    gHost.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">${tr("advisors.prosperity_lowest")}</h4>`);
    barList(gHost, { ...o, rows: mk(low), ariaLabel: tr("advisors.prosperity_lowest_output_per_resident") });
  }
  drawG();

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["kosis_grdp", "nts_income", "mois_population", "kosis_census"], [
    tr("advisors.prosperity_grdp_is_counted_at"),
    tr("advisors.prosperity_wage_income_covers_employees"),
    tr("advisors.prosperity_a_city_s_wage"),
    ...(data.countiesOffMap ? [tr("advisors.prosperity_of_the_smallest_are", { counties_off_map: int(data.countiesOffMap) })] : []),
  ]));

  return {
    onMapHover(h) {
      const l = lv();
      const r = h.cell >= 0 ? l.rowAtCell(h.cell) : null;
      scatter.setHot(r ? r.key : null);
      payTable.setHot(r ? r.key : null);
      if (wageHist && counties) {
        const c = h.cell >= 0 ? counties.rowAtCell(h.cell) : null;
        wageHist.setHot(c ? wageHist.binOf(c.v.income)?.i ?? null : null);
      }
    },
    onEscape() {
      if (scatter.selected) { clearSel(); return true; }
      return false;
    },
  };
}
