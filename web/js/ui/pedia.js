// The Almanac: what every number means and exactly where it comes from.
import { resolveTables } from "../terrain.js";
import { esc } from "../format.js";
import { parseHex, luminance } from "../color.js";
import { icon, glyph } from "./icon.js";
import { CREDIT, NATION, PRODUCT, TERMS } from "../locale.js";

const COVER_ICON = { forest_deciduous: "l-forest", forest_evergreen: "l-forest", forest_mixed: "l-forest", cropland: "l-farmland", pasture: "l-farmland", urban: "l-developed" };
// Glyph colour that reads on a resource medallion (dark on light faces such as nuclear yellow or silver).
const inkOn = (hex) => {
  try { return /^#[0-9a-f]{6}$/i.test(hex || "") && luminance(parseHex(hex)) > 0.4 ? "#1c1710" : "#f8f0d8"; } catch { return "#f8f0d8"; }
};
const CATEGORY = { energy: "Energy", mineral: "Minerals", agri: "Agriculture" };
const hexKm = (w) => +(w.hexKm * 2).toFixed(1);

export function initPedia(data) {
  const modal = document.getElementById("pedia");
  const card = modal.querySelector(".modal-card");
  const nav = document.getElementById("pedia-nav");
  const body = document.getElementById("pedia-body");
  const srcName = (id) => data.sources?.find((s) => s.id === id)?.title || id || "";
  let restoreFocus = null;

  // A changelog bullet: escaped text, with `code` spans kept.
  const inline = (s) => esc(s).replace(/`([^`]+)`/g, "<code>$1</code>");
  const h2 = (ic, fb, text) => `<h2>${icon(ic, fb, { size: 24 })}<span>${esc(text)}</span></h2>`;
  const industryTable = (title, labels) => (labels && Object.keys(labels).length
    ? `<table><tr><th>${esc(title)}</th></tr>${Object.values(labels).map((l) => `<tr><td>${esc(l)}</td></tr>`).join("")}</table>` : "");

  const pages = {
    "About this map": () => `
      ${h2("pedia", "📖", "About this map")}
      <p>This is the real ${NATION.name}, drawn like a strategy game. Nothing is invented: every tile, city and
      number comes from public data${data.sources.length ? ", listed under <i>Sources</i>" : ""}.</p>
      <h4>How it's built</h4>
      <p>The country is projected (Albers equal-area) and cut into ${data.world.grid.cols}×${data.world.grid.rows}
      hexes, each ${hexKm(data.w)} km corner to corner. Each hex belongs to the ${TERMS.state} and ${TERMS.county} that most
      of seven points inside it fall in (its centre and six around it). Terrain comes from elevation samples inside each hex.</p>
      <p><b>Cities</b>: ${esc(data.nation.rules?.cities || "each 특별시, 광역시 and 특별자치시 is one city made of its 구 and 군; every other 시 and 군 is a city of its own.")}</p>
      ${data.nation.rules?.position ? `<p><b>Where a city stands</b>: ${esc(data.nation.rules.position)}</p>` : ""}
      <h4>Credits</h4>
      <p>${PRODUCT} is ${CREDIT.replace(/^A /, "a ")}: the renderer, the interface and the idea are his, the Korean data
      pipeline is new. Both are MIT licensed.</p>
      <h4>This build</h4>
      <p id="pedia-build">${data.build?.label ? esc(data.build.label) : "No build stamp: run the pipeline's build step to write one."}</p>
      <h4>Controls</h4>
      <p>Drag or arrow keys / WASD to pan · scroll, +/– or double-click to zoom · click a city or a ${TERMS.state} to open it ·
      / or ⌘K to search · L to cycle lenses · R to show or hide resources · ? for all shortcuts · Esc to close.</p>
      <p>The address bar always holds a link to what you're looking at (lens, selection and view); use <i>Share</i> to copy it
      or to download a picture.</p>`,
    Yields: () => `
      ${h2("y-production", "⚙️", "Yields")}
      <p>Civilization's yields mapped onto real measures. Production, Science and Culture count <i>workers at
      establishments</i> by industry, where the work is done (not where the workers live). Food counts farm-household
      members where they live, because a family farm is not an establishment. <b>Gold is GDP</b> (GRDP, 지역내총생산):
      output per year, counted where the work is done.</p>
      <table>${data.nation.yields.map((y) => `<tr><td class="ic" style="color:${esc(y.color)}">${glyph(y, 26)}</td><td><b style="color:${esc(y.color)}">${esc(y.label)}${y.key === "gold" ? " (GDP)" : ""}</b><br>${esc(y.description)}</td></tr>`).join("")}</table>
      <h4>Industries</h4>
      <p>Jobs are grouped by section of the Korean Standard Industrial Classification (KSIC); the letter is the section.
      GDP comes in the 16 industries of the regional accounts, some of which join two or three sections.</p>
      ${industryTable("Jobs", data.nation.industries)}${industryTable("GDP", data.nation.gdp_industries)}
      <h4>Vintages</h4>
      <p class="muted">${[["Residents", data.nation.vintage], ["GDP", data.nation.gdp_vintage], ["Jobs", data.nation.jobs_vintage], ["Farm workers", data.nation.farm_vintage]]
        .filter(([, v]) => v).map(([k, v]) => `${k}: ${esc(v)}`).join("<br>")}</p>`,
    [TERMS.states]: () => `
      ${h2("terrain", "🗺️", TERMS.states)}
      <p>Click any land hex without a city to open its ${TERMS.state}: one of the ${data.world.states.length} first-level
      divisions (특별시, 광역시, 도, 특별자치시 and 특별자치도). Its numbers are its own totals from the same tables as
      the cities${data.nation.vintage ? ` (${esc(data.nation.vintage)}${data.nation.gdp_vintage ? `; GDP from ${esc(data.nation.gdp_vintage)}` : ""})` : ""}.</p>
      <p><b>Ranks</b> ("#3 of ${data.world.states.length}") compare the ${TERMS.states} on the map; 1 is the largest.</p>
      ${data.states ? "" : `<p class="muted">This data build has no states.json, so ${TERMS.state} panels show names and cities only.</p>`}`,
    Terrain: () => {
      const t = data.w?.tables || resolveTables(data.world.tables);
      const hasCover = Array.isArray(data.world.cover);
      const row = (x) => `<tr><td class="nm">${x.color ? `<span class="swatch" style="background:${esc(x.color)}"></span>` : ""}${
        COVER_ICON[x.key] ? icon(COVER_ICON[x.key], "", { size: 15 }) + " " : ""}<b>${esc(x.name)}</b></td><td>${esc(x.rule || "")}</td></tr>`;
      return `
      ${h2("terrain", "🗺️", "Terrain")}
      <p>Each hex averages the elevation samples inside it. Relief comes from the mean elevation and roughness
      (standard deviation) of those samples; shading comes from elevation differences with neighbouring hexes, lit from the
      north-west.</p>
      <h4>${icon("l-forest", "🌲", { size: 16 })} Land cover</h4>
      ${hasCover
        ? `<p>The base colour of each hex is its dominant land-cover group: the largest group among the land samples inside it.
           Small symbols show the mix: trees scale with the forest share, and fields, reeds, shrubs and grass tufts mark farmland,
           wetland, scrub and grassland.</p>
           <table>${t.cover.filter((x) => x.id > 0).map(row).join("")}</table>`
        : `<p class="muted">This data build has no land-cover layer yet; land is coloured by elevation.</p>`}
      <h4>Relief</h4>
      <table>${t.relief.map(row).join("")}</table>
      <h4>${icon("r-hydro", "💧", { size: 16 })} Water</h4>
      <table>${t.water.filter((x) => x.id > 0).map(row).join("")}</table>
      <h4>Beyond the borders</h4>
      <p class="muted">Foreign land (North Korea, China and Japan) is drawn under a light fog: it is shown for context
      and carries no data.</p>`;
    },
    Lenses: () => `
      ${h2("layers", "▤", "Lenses")}
      <p>Lenses recolour the map by one measure, built from ${TERMS.county} data${data.lenses.vintage ? ` (${esc(data.lenses.vintage)})` : ""}. Each hex is sampled
      at 7 points. A ${TERMS.county} covering some of them is assumed to cover that share of the hex; one too small for any
      sample to hit is added to the hex containing its centre. Averages over the ${TERMS.counties} in a hex are weighted by
      population.</p>
      <p>The legend shows how many hexes fall at each value. Hover or drag on it to show only that range on the map.</p>
      ${(data.lenses.groups || [{ id: null, name: "" }]).map((g) => {
        const ls = data.lenses.lenses.filter((l) => !g.id || l.group === g.id);
        if (!ls.length) return "";
        return `${g.name ? `<h3 class="grp">${icon(`g-${g.id}`, "", { size: 16 })} ${esc(g.name)}</h3>` : ""}${ls.map((l) => `
          <div class="lens-entry"><div class="le-ic">${glyph(l, 26)}</div><div>
          <h4>${esc(l.name)}</h4><p>${esc(l.description)}<br>
          <i class="le-ramp" style="background:linear-gradient(90deg, ${(l.ramp || []).map(esc).join(",")})"></i>
          <span class="muted">Scale: ${esc(l.scale)}, ${l.domain[0].toLocaleString()}–${l.domain[1].toLocaleString()} ${esc(l.unit)}${
            l.higher_is === "good" ? " · higher is better" : l.higher_is === "bad" ? " · higher is worse" : ""}${l.source ? " · " + esc(srcName(l.source)) : ""}</span></p></div></div>`).join("")}`;
      }).join("")}`,
    Resources: () => {
      const r = data.resources;
      if (!r?.types?.length) return `${h2("resources", "⛏️", "Resources")}<p class="muted">This data build has no resources layer.</p>`;
      const count = new Map();
      for (const it of r.items || []) count.set(it.type, (count.get(it.type) || 0) + 1);
      const cats = [...new Set(r.types.map((t) => t.category || "other"))];
      return `
      ${h2("resources", "⛏️", "Resources")}
      <p>Resources mark the country's power plants on the tiles where they stand.
      Only sizeable sites are shown: each type's threshold is in its description. When zoomed out, a hex shows its
      highest-ranked resource; zoom in to see more. Press <b>R</b> to show or hide them.</p>
      ${cats.map((c) => `<h4>${esc(CATEGORY[c] || c)}</h4><table class="res-table">
        <tr><th></th><th>Type</th><th>What counts</th><th>Sites</th></tr>
        ${r.types.filter((t) => (t.category || "other") === c).map((t) => `<tr>
          <td class="ic"><span class="res-ic" style="background:${esc(t.color || "#24384f")};color:${inkOn(t.color)}">${glyph(t, 20)}</span></td>
          <td class="nm"><b>${esc(t.name)}</b>${t.unit ? `<br><span class="muted">value in ${esc(t.unit)}</span>` : ""}</td>
          <td>${esc(t.description || "")}<br><span class="muted">Source: ${esc(srcName(t.source))}</span></td>
          <td class="num">${count.get(t.id) || 0}</td></tr>`).join("")}</table>`).join("")}`;
    },
    Sources: () => `
      ${h2("pedia", "📖", "Sources")}
      ${data.sources.map((s) => `
        <h4>${esc(s.title)}</h4>
        <p>${esc(s.description)}<br>
        <span class="muted">${esc(s.publisher)} · ${esc(s.license)}${s.vintage ? " · " + esc(s.vintage) : ""} ·
        <a href="${esc(s.homepage)}" target="_blank" rel="noopener">homepage</a></span></p>
        <table>${(s.files || []).map((f) => `<tr><td><code>${esc(f.url)}</code></td><td class="muted" style="white-space:nowrap">${esc((f.retrieved || "").slice(0, 10))}<br>${((f.bytes || 0) / 1e6).toFixed(1)} MB</td></tr>`).join("")}</table>`).join("")}`,
    Changelog: () => `
      ${h2("pedia", "📖", "Changelog")}
      <p class="muted">${esc(data.build.label)}</p>
      ${data.build.changelog.map((r) => `
        <h3 class="grp">${esc(r.version)}${r.date ? ` <span class="muted">${esc(r.date)}</span>` : ""}</h3>
        ${r.sections.map((s) => `${s.title ? `<h4>${esc(s.title)}</h4>` : ""}<ul class="changes">${s.items.map((it) => `<li>${inline(it)}</li>`).join("")}</ul>`).join("")}`).join("")}`,
  };
  if (!data.build?.changelog?.length) delete pages.Changelog;

  // A page whose data file is missing is left out of the Almanac instead of rendering empty.
  const absent = data.missing || new Set();
  const NEEDS = { Yields: "nation", Lenses: "lenses", Resources: "resources", Sources: "sources" };
  for (const [page, file] of Object.entries(NEEDS)) if (absent.has(file) || (file === "resources" && !data.resources)) delete pages[page];

  const show = (name) => {
    if (!pages[name]) name = "About this map";
    body.innerHTML = pages[name]();
    body.scrollTop = 0;
    nav.querySelectorAll("button").forEach((b) => {
      const on = b.dataset.page === name;
      b.classList.toggle("active", on);
      b.setAttribute("aria-current", on ? "page" : "false");
    });
  };
  nav.innerHTML = `<div class="hd">Almanac</div>` + Object.keys(pages).map((p) => `<button data-page="${esc(p)}">${esc(p)}</button>`).join("");
  nav.onclick = (e) => {
    const b = e.target.closest("button[data-page]");
    if (b) show(b.dataset.page);
  };
  const close = () => {
    if (modal.hidden) return;
    modal.hidden = true;
    if (restoreFocus && document.contains(restoreFocus)) restoreFocus.focus();
    restoreFocus = null;
  };
  modal.onclick = (e) => {
    if (e.target === modal || e.target.closest("[data-close]")) close();
  };
  // Keep Tab inside the dialog.
  modal.addEventListener("keydown", (e) => {
    if (e.key !== "Tab") return;
    const f = [...card.querySelectorAll("button, a[href], [tabindex]:not([tabindex='-1'])")].filter((x) => x.offsetParent);
    if (!f.length) return;
    const first = f[0], last = f[f.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  });

  return {
    open(page = "About this map") {
      if (modal.hidden) restoreFocus = document.activeElement;
      show(page);
      modal.hidden = false;
      (nav.querySelector("button.active") || card.querySelector("[data-close]"))?.focus();
    },
    close,
    get isOpen() {
      return !modal.hidden;
    },
  };
}
