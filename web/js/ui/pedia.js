// The Almanac: what every number means and exactly where it comes from.
import { resolveTables } from "../terrain.js";
import { esc } from "../format.js";
import { parseHex, luminance } from "../color.js";
import { icon, glyph } from "./icon.js";
import { PRODUCT, TERMS } from "../locale.js";
import { t, hasKey, onLangChange } from "../i18n.js";
import { buildLine } from "../app/help.js";

const COVER_ICON = { forest_deciduous: "l-forest", forest_evergreen: "l-forest", forest_mixed: "l-forest", cropland: "l-farmland", pasture: "l-farmland", urban: "l-developed" };
// Glyph colour that reads on a resource medallion (dark on light faces such as nuclear yellow or silver).
const inkOn = (hex) => {
  try { return /^#[0-9a-f]{6}$/i.test(hex || "") && luminance(parseHex(hex)) > 0.4 ? "#1c1710" : "#f8f0d8"; } catch { return "#f8f0d8"; }
};
const hexKm = (w) => +(w.hexKm * 2).toFixed(1);
const DEFAULT_PAGE = "about";

export function initPedia(data) {
  const modal = document.getElementById("pedia");
  const card = modal.querySelector(".modal-card");
  const nav = document.getElementById("pedia-nav");
  const body = document.getElementById("pedia-body");
  const srcName = (id) => data.sources?.find((s) => s.id === id)?.title || id || "";
  let restoreFocus = null;
  let current = DEFAULT_PAGE;

  // A changelog bullet: escaped text, with `code` spans kept.
  const inline = (s) => esc(s).replace(/`([^`]+)`/g, "<code>$1</code>");
  const h2 = (ic, fb, text) => `<h2>${icon(ic, fb, { size: 24 })}<span>${esc(text)}</span></h2>`;
  const industryTable = (title, labels) => (labels && Object.keys(labels).length
    ? `<table><tr><th>${esc(title)}</th></tr>${Object.values(labels).map((l) => `<tr><td>${esc(l)}</td></tr>`).join("")}</table>` : "");
  const vintageLines = () => [["src_residents", data.nation.vintage], ["src_gdp", data.nation.gdp_vintage], ["src_jobs", data.nation.jobs_vintage], ["src_farm", data.nation.farm_vintage]]
    .filter(([, v]) => v).map(([k, v]) => t(`panel.${k}`, { v: esc(v) })).join("<br>");

  // Each page: a stable id (links and callers use it), its title in the current language, and its body.
  const pages = {
    about: { title: () => t("almanac.page_about"), body: () => `
      ${h2("pedia", "📖", t("almanac.page_about"))}
      <p>${t(data.sources.length ? "almanac.about_intro_sources" : "almanac.about_intro")}</p>
      <h4>${t("almanac.how_built")}</h4>
      <p>${t("almanac.about_built", { cols: data.world.grid.cols, rows: data.world.grid.rows, km: hexKm(data.w) })}</p>
      <p><b>${t("almanac.cities_label")}</b>: ${data.nation.rules?.cities ? esc(data.nation.rules.cities) : t("almanac.cities_default")}</p>
      ${data.nation.rules?.position ? `<p><b>${t("almanac.position_label")}</b>: ${esc(data.nation.rules.position)}</p>` : ""}
      ${data.world.tables?.notes?.boundaries ? `<p><b>${t("almanac.boundaries_label")}</b>: ${esc(data.world.tables.notes.boundaries)}</p>` : ""}
      <h4>${t("almanac.credits")}</h4>
      <p>${t("almanac.credits_p", { product: PRODUCT })}</p>
      <h4>${t("almanac.this_build")}</h4>
      <p id="pedia-build">${buildLine(data.build)}</p>
      <h4>${t("almanac.controls")}</h4>
      <p>${t("almanac.controls_p")}</p>
      <p>${t("almanac.link_p")}</p>` },
    yields: { title: () => t("almanac.page_yields"), body: () => `
      ${h2("y-production", "⚙️", t("almanac.page_yields"))}
      <p>${t("almanac.yields_p")}</p>
      <table>${data.nation.yields.map((y) => `<tr><td class="ic" style="color:${esc(y.color)}">${glyph(y, 26)}</td><td><b style="color:${esc(y.color)}">${esc(y.key === "gold" ? t("panel.gdp_paren", { label: y.label }) : y.label)}</b><br>${esc(y.description)}</td></tr>`).join("")}</table>
      ${data.nation.yield_parts?.note ? `<p>${esc(data.nation.yield_parts.note)}</p>` : ""}
      <h4>${t("almanac.industries")}</h4>
      <p>${t("almanac.industries_p")}</p>
      ${industryTable(t("almanac.th_jobs"), data.nation.industries)}${industryTable(t("almanac.th_gdp"), data.nation.gdp_industries)}
      <h4>${t("almanac.vintages")}</h4>
      <p class="muted">${vintageLines()}</p>` },
    states: { title: () => TERMS.states, body: () => `
      ${h2("terrain", "🗺️", TERMS.states)}
      <p>${t("almanac.states_p", { n: data.world.states.length })}
      ${!data.nation.vintage ? "" : data.nation.gdp_vintage
        ? t("almanac.states_vintage_gdp", { vintage: esc(data.nation.vintage), gdp: esc(data.nation.gdp_vintage) })
        : t("almanac.states_vintage", { vintage: esc(data.nation.vintage) })}</p>
      <p>${t("almanac.ranks_p", { n: data.world.states.length })}</p>
      ${data.states ? "" : `<p class="muted">${t("almanac.no_states")}</p>`}` },
    terrain: { title: () => t("almanac.page_terrain"), body: () => {
      const tables = resolveTables(data.world.tables);
      const hasCover = Array.isArray(data.world.cover);
      const row = (x) => `<tr><td class="nm">${x.color ? `<span class="swatch" style="background:${esc(x.color)}"></span>` : ""}${
        COVER_ICON[x.key] ? icon(COVER_ICON[x.key], "", { size: 15 }) + " " : ""}<b>${esc(x.name)}</b></td><td>${esc(x.rule || "")}</td></tr>`;
      return `
      ${h2("terrain", "🗺️", t("almanac.page_terrain"))}
      <p>${t("almanac.terrain_p")}</p>
      <h4>${icon("l-forest", "🌲", { size: 16 })} ${t("almanac.land_cover")}</h4>
      ${hasCover
        ? `<p>${t("almanac.cover_p")}</p>
           <table>${tables.cover.filter((x) => x.id > 0).map(row).join("")}</table>`
        : `<p class="muted">${t("almanac.no_cover")}</p>`}
      <h4>${t("almanac.relief")}</h4>
      <table>${tables.relief.map(row).join("")}</table>
      <h4>${icon("r-hydro", "💧", { size: 16 })} ${t("almanac.water")}</h4>
      <table>${tables.water.filter((x) => x.id > 0).map(row).join("")}</table>
      <h4>${t("almanac.beyond")}</h4>
      <p class="muted">${t("almanac.beyond_p")}</p>`;
    } },
    lenses: { title: () => t("almanac.page_lenses"), body: () => `
      ${h2("layers", "▤", t("almanac.page_lenses"))}
      <p>${t("almanac.lenses_p")}${data.lenses.vintage ? ` ${t("almanac.lenses_vintage", { vintage: esc(data.lenses.vintage) })}` : ""}</p>
      <p>${t("almanac.lenses_p2")}</p>
      ${(data.lenses.groups || [{ id: null, name: "" }]).map((g) => {
        const ls = data.lenses.lenses.filter((l) => !g.id || l.group === g.id);
        if (!ls.length) return "";
        return `${g.name ? `<h3 class="grp">${icon(`g-${g.id}`, "", { size: 16 })} ${esc(g.name)}</h3>` : ""}${ls.map((l) => {
          const facts = [
            t("almanac.scale", { scale: t(l.scale === "log" ? "almanac.scale_log" : "almanac.scale_linear"), lo: l.domain[0].toLocaleString(), hi: l.domain[1].toLocaleString(), unit: esc(l.unit) }),
            l.higher_is === "good" ? t("almanac.higher_better") : l.higher_is === "bad" ? t("almanac.higher_worse") : "",
            l.source ? esc(srcName(l.source)) : "",
          ].filter(Boolean).join(", ");
          return `
          <div class="lens-entry"><div class="le-ic">${glyph(l, 26)}</div><div>
          <h4>${esc(l.name)}</h4><p>${esc(l.description)}<br>
          <i class="le-ramp" style="background:linear-gradient(90deg, ${(l.ramp || []).map(esc).join(",")})"></i>
          <span class="muted">${facts}</span></p></div></div>`;
        }).join("")}`;
      }).join("")}` },
    resources: { title: () => t("almanac.page_resources"), body: () => {
      const r = data.resources;
      if (!r?.types?.length) return `${h2("resources", "⛏️", t("almanac.page_resources"))}<p class="muted">${t("almanac.no_resources")}</p>`;
      const count = new Map();
      for (const it of r.items || []) count.set(it.type, (count.get(it.type) || 0) + 1);
      const cats = [...new Set(r.types.map((x) => x.category || "other"))];
      const catName = (c) => (hasKey(`almanac.cat_${c}`) ? t(`almanac.cat_${c}`) : c);
      return `
      ${h2("resources", "⛏️", t("almanac.page_resources"))}
      <p>${t("almanac.resources_p")}</p>
      ${cats.map((c) => `<h4>${esc(catName(c))}</h4><table class="res-table">
        <tr><th></th><th>${t("almanac.th_type")}</th><th>${t("almanac.th_what")}</th><th>${t("almanac.th_sites")}</th></tr>
        ${r.types.filter((x) => (x.category || "other") === c).map((x) => `<tr>
          <td class="ic"><span class="res-ic" style="background:${esc(x.color || "#24384f")};color:${inkOn(x.color)}">${glyph(x, 20)}</span></td>
          <td class="nm"><b>${esc(x.name)}</b>${x.unit ? `<br><span class="muted">${t("almanac.value_in", { unit: esc(x.unit) })}</span>` : ""}</td>
          <td>${esc(x.description || "")}<br><span class="muted">${t("report.source", { source: esc(srcName(x.source)) })}</span></td>
          <td class="num">${count.get(x.id) || 0}</td></tr>`).join("")}</table>`).join("")}`;
    } },
    sources: { title: () => t("almanac.page_sources"), body: () => `
      ${h2("pedia", "📖", t("almanac.page_sources"))}
      ${data.sources.map((s) => `
        <h4>${esc(s.title)}</h4>
        <p>${esc(s.description)}<br>
        <span class="muted">${[s.publisher, s.license, s.vintage].filter(Boolean).map(esc).join(", ")},
        <a href="${esc(s.homepage)}" target="_blank" rel="noopener">${t("almanac.homepage")}</a></span></p>
        <table>${(s.files || []).map((f) => `<tr><td><code>${esc(f.url)}</code></td><td class="muted" style="white-space:nowrap">${esc((f.retrieved || "").slice(0, 10))}<br>${t("almanac.file_size", { n: ((f.bytes || 0) / 1e6).toFixed(1) })}</td></tr>`).join("")}</table>`).join("")}` },
    changelog: { title: () => t("almanac.page_changelog"), body: () => `
      ${h2("pedia", "📖", t("almanac.page_changelog"))}
      <p class="muted">${buildLine(data.build)}</p>
      ${data.build.changelog.map((r) => `
        <h3 class="grp">${esc(r.version)}${r.date ? ` <span class="muted">${esc(r.date)}</span>` : ""}</h3>
        ${r.sections.map((sec) => `${sec.title ? `<h4>${esc(sec.title)}</h4>` : ""}<ul class="changes">${sec.items.map((it) => `<li>${inline(it)}</li>`).join("")}</ul>`).join("")}`).join("")}` },
  };
  if (!data.build?.changelog?.length) delete pages.changelog;

  // A page whose data file is missing is left out of the Almanac instead of rendering empty.
  const absent = data.missing || new Set();
  const NEEDS = { yields: "nation", lenses: "lenses", resources: "resources", sources: "sources" };
  for (const [page, file] of Object.entries(NEEDS)) if (absent.has(file) || (file === "resources" && !data.resources)) delete pages[page];

  const show = (name) => {
    current = pages[name] ? name : DEFAULT_PAGE;
    body.innerHTML = pages[current].body();
    body.scrollTop = 0;
    nav.querySelectorAll("button").forEach((b) => {
      const on = b.dataset.page === current;
      b.classList.toggle("active", on);
      b.setAttribute("aria-current", on ? "page" : "false");
    });
  };
  const renderNav = () => {
    nav.innerHTML = `<div class="hd">${t("almanac.title")}</div>` + Object.entries(pages).map(([id, p]) => `<button data-page="${id}">${esc(p.title())}</button>`).join("");
  };
  renderNav();
  onLangChange(() => {
    renderNav();
    if (!modal.hidden) show(current);
  });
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
    open(page = DEFAULT_PAGE) {
      if (modal.hidden) restoreFocus = document.activeElement;
      show(page);
      modal.hidden = false;
      (nav.querySelector("button.active") || card.querySelector("[data-close]"))?.focus();
    },
    close,
    /** Draw the open page again where it was: the lens file arrives after the first frame, and the page may be open. */
    refresh() {
      if (modal.hidden) return;
      const y = body.scrollTop;
      show(current);
      body.scrollTop = y;
    },
    get isOpen() {
      return !modal.hidden;
    },
  };
}
