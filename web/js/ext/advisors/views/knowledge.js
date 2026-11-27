// Knowledge advisor: degrees, professional occupations and the Science yield.
import { esc, fin, ratio, colorScale, robustDomain, RAMPS } from "../core/util.js";
import { money, pct, int, count3, fmtShort } from "../core/fmt.js";
import { barList, histogram, rampLegend } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { createScatter } from "../core/scatter.js";
import { section, tiles, segmented, mapPicker, frameBtn, sourcesHtml, topBy } from "../core/view.js";
import { rowsHighlight } from "../core/data.js";
import { scienceLens } from "../core/lenses.js";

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
    { label: "Science workers", value: count3(usSci), sub: `${pct(usShare)} of workers`, color: sci?.color },
    { label: "Went to university ≈", value: pct(wavg("bachelors")), sub: "of people 15+, 시군구 averaged" },
    { label: "Professionals ≈", value: pct(wavg("professionals")), sub: "of employed residents" },
  ]));

  // --- the map: degrees by default (the scatter's x axis), or the Science yield's share by city -----------------
  const mapRow = document.createElement("div");
  mapRow.className = "adv-sec adv-mapsec";
  el.appendChild(mapRow);
  const picker = mapPicker(ctx, mapRow, {
    value: counties ? "bachelors" : "science",
    options: [
      ...(counties ? [{ value: "bachelors", label: "Degrees", lens: () => "bachelors" }] : []),
      { value: "science", label: "Science jobs", lens: () => scienceLens(data) },
      ...(counties ? [{ value: "professionals", label: "Professionals", lens: () => "professionals" }] : []),
      { value: "terrain", label: "Terrain", lens: () => null },
    ],
  });

  // --- science yield --------------------------------------------------------------------------------------------
  const sBody = section(el, { title: "The Science yield", note: `${esc(sci?.description || "Workers in professional, scientific & technical services and information.")} Cities of ${count3(METRO_MIN)}+ people for the share ranking.` });
  const sHost = document.createElement("div");
  let mode = "share";
  segmented(sBody, { label: "Rank by", value: mode, options: [{ value: "share", label: "Share of jobs" }, { value: "abs", label: "Most workers" }], onChange: (v) => { mode = v; drawSci(); } });
  const sMap = document.createElement("button");
  sMap.type = "button";
  sMap.className = "adv-mini";
  sMap.textContent = "Colour the map by science jobs";
  sMap.addEventListener("click", () => picker.set("science"));
  sBody.querySelector(".adv-seg")?.after(sMap);
  sBody.appendChild(sHost);
  const share = (r) => ratio(r.v.y_science, r.v.employed);
  function drawSci() {
    sHost.innerHTML = "";
    const list = mode === "abs" ? topBy(metros.rows, (r) => r.v.y_science, { n: 12 }) : topBy(metros.rows, share, { n: 12, min: METRO_MIN });
    barList(sHost, {
      rank: true, ariaLabel: "Science leaders",
      rows: list.map((x) => ({ key: x.r.key, label: x.r.name, sub: mode === "abs" ? pct(share(x.r)) : `×${(share(x.r) / usShare).toFixed(2)} KR`, value: x.v, text: mode === "abs" ? count3(x.v) : pct(x.v), color: sci?.color, row: x.r })),
      onHover: (r) => link.hover(r ? rowsHighlight(metros, [r.row]) : null),
      onClick: (r) => metros.focus(r.row),
    });
  }
  drawSci();

  if (!counties) {
    el.insertAdjacentHTML("beforeend", `<p class="adv-empty pad">counties.json is not built, so the 시군구 charts are missing.</p>`);
    el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["kosis_jobs"], []));
    return {};
  }

  // --- degrees vs income ----------------------------------------------------------------------------------------
  const dBody = section(el, { title: "Degrees and income", note: "Share of people 15 and over who went to a four-year university or graduate school, against the average wage of resident employees; colour = managers and professionals among employed residents. Drag to select; hover the map to find a place." });
  const dCtl = document.createElement("div");
  dCtl.className = "adv-row";
  dBody.appendChild(dCtl);
  let level = "counties";
  segmented(dCtl, { label: "Places", value: level, options: [{ value: "counties", label: "시군구" }, { value: "metros", label: "Cities" }], onChange: (v) => { level = v; drawDeg(); } });
  const lv = () => data.levels[level];
  const inc = (r) => r.v.income;
  const bbDom = robustDomain(counties.rows.map((r) => r.v.professionals), 0.02) || [0.05, 0.4];
  const bbColor = colorScale({ type: "seq", domain: bbDom, ramp: RAMPS.seq });
  const scatter = createScatter(dBody, {
    height: 300, points: [],
    x: { label: "Went to university", fmt: (v) => fmtShort("pct", v) },
    y: { label: "Wage income per employee", fmt: money },
    size: { label: "Population", fmt: count3, max: 14, min: 1.4 },
    color: (c) => bbColor(c), colorLabel: "Professionals", colorFmt: (v) => pct(v),
    onHover: (p) => link.hover(p ? rowsHighlight(lv(), [p.row]) : null),
    onClick: (p) => lv().focus(p.row),
    onBrush: (set) => {
      const sel = set ? lv().rows.filter((r) => set.has(r.key)) : [];
      link.base(sel.length ? rowsHighlight(lv(), sel, { dim: true }) : null, { frame: sel.length > 1 });
      selInfo.innerHTML = sel.length ? `<b>${int(sel.length)}</b> ${esc(lv().label)} · ${count3(sel.reduce((a, r) => a + (r.v.population || 0), 0))} people ${frameBtn()}<button type="button" class="adv-mini" data-clear>Clear</button>` : "";
    },
  });
  dBody.insertAdjacentHTML("beforeend", rampLegend({ ramp: RAMPS.seq, domain: bbDom, fmt: (v) => fmtShort("pct", v), label: "Managers and professionals among employed residents" }));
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
  const bBody = section(el, { title: "Where the graduates live", note: "시군구 by the share of people 15 and over who went to a four-year university or graduate school. Hover a bar to outline those 시군구." });
  const bHost = document.createElement("div");
  bBody.appendChild(bHost);
  const bbHist = histogram(bHost, {
    values: counties.rows.map((r) => ({ key: r.key, v: r.v.bachelors, w: r.v.population })), bins: 30, domain: [0.1, 0.75], height: 120,
    fmt: (v) => fmtShort("pct", v), unitLabel: "시군구", label: "Histogram of 시군구 degree shares",
    colorOf: (_, t) => colorScale({ type: "seq", domain: [0, 1], ramp: RAMPS.seq })(t),
    onHover: (bin) => link.hover(bin ? rowsHighlight(counties, bin.keys.map((k) => counties.byKey.get(k)), { dim: true }) : null),
  });
  const degTable = createTable(bBody, {
    caption: "시군구 degrees and occupations", rank: true, maxHeight: 240, search: "Search 시군구",
    rows: counties.rows.filter((r) => fin(r.v.bachelors)),
    columns: [
      { key: "name", label: "시군구", align: "l", value: (r) => r.name, html: (r) => `${esc(r.name)} <span class="sub">${esc(r.sub)}</span>` },
      { key: "population", label: "People", value: (r) => r.v.population, text: (r) => count3(r.v.population) },
      { key: "bachelors", label: "Degrees", value: (r) => r.v.bachelors, text: (r) => pct(r.v.bachelors), bar: { max: 0.75, color: "rgba(74,134,214,.4)" } },
      { key: "professionals", label: "Professionals", value: (r) => r.v.professionals, text: (r) => pct(r.v.professionals) },
    ],
    sort: { key: "bachelors", dir: "desc" },
    onHover: (r) => link.hover(r ? rowsHighlight(counties, [r]) : null),
    onClick: (r) => counties.focus(r),
  });
  ctx.cleanup(() => degTable.destroy());

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["kosis_jobs", "kosis_census", "kosis_occupation", "nts_income"], [
    "Science workers are counted where the establishment is, and cover whole industries (a law firm's receptionist counts; a hospital's researcher does not).",
    `Degrees are the census's highest school attended, so students still enrolled count. City values here are their 시군구 averaged by residents.`,
    "Occupation shares come from a sample survey published in thousands: coarse in a small 군.",
    ...(data.countiesOffMap ? [`${int(data.countiesOffMap)} of the smallest 구 are smaller than one hex, so selecting them outlines nothing on the map.`] : []),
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
