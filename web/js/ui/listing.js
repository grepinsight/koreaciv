// The listing page: what a category label or a rank figure opens. One view for every kind (app/listings.js builds
// the rows): a title with the count, the rule or description the data carries, and every member as a row that
// flies to the place and opens its panel. The listing then waits one step back: the back control (or the
// browser's) returns to it at the same scroll position. Its address is `list=` in the URL hash. While it is open
// its members are outlined on the map. The rows reuse the report leaderboard's row styles (.yr-list, .yr-row).
import { esc, compact, money, popShort, yieldValue, int } from "../format.js";
import { icon } from "./icon.js";
import { t, L, getLang, onLangChange } from "../i18n.js";
import { parseListing, formatListing, buildListing, badgeListing } from "../app/listings.js";

const RANK_LABEL = { population: "city.rank_population", gdp: "city.rank_gdp", gdp_per_capita: "city.rank_gdp_per", growth: "city.rank_growth" };

/** The words for a rank's measure: the yield's own label from the data, or the dictionary's for the other four. */
export const rankLabel = (key, nation) => {
  const y = (nation?.yields || []).find((x) => x.key === key);
  return y ? (key === "gold" ? t("city.rank_gdp") : L(y.label)) : RANK_LABEL[key] ? t(RANK_LABEL[key]) : key;
};

/**
 * A rank figure as a button that opens its full ranking: rankButton("city", "gold", city.id, 3, 161, nation, html).
 * Returns `inner` unchanged when there is no rank, so a place without one shows no button.
 */
export function rankButton(set, key, origin, rank, n, nation, inner, cls = "") {
  if (rank == null) return inner;
  const spec = formatListing({ kind: "rank", set, key, origin });
  return `<button type="button" class="ls-open ${cls}" data-list="${esc(spec)}" aria-label="${esc(t("list.open_rank", { label: rankLabel(key, nation), rank, n }))}">${inner}</button>`;
}

/** A category label as a button that opens the listing at `spec` (null: `inner` unchanged). */
export function categoryButton(spec, label, inner, cls = "") {
  if (!spec) return inner;
  return `<button type="button" class="ls-open ${cls}" data-list="${esc(spec)}" aria-label="${esc(t("list.open_category", { label }))}">${inner}</button>`;
}

export function initListing(app) {
  const el = document.getElementById("listing");
  const backEl = document.getElementById("listing-back");
  if (!el || !backEl) return { open() {}, close() {}, get address() { return null; } };
  let address = null; // the open listing's address, in front or one step back
  let listing = null;
  let scroll = 0;
  let marked = null;
  let seq = 0;

  const selected = () => !!app.state.selectedCity || app.state.selectedState != null;
  const inFront = () => !!address && !selected() && !app.mode;
  const name = (r) => (getLang() === "en" && r.name_en && r.name_en !== r.name ? `${r.name} (${r.name_en})` : r.name);

  function title(l) {
    const n = l.rows.length;
    if (l.kind === "rank") return t(`list.title_rank_${l.set}`, { label: rankLabel(l.key, app.data.nation), n });
    return t(`list.title_${l.kind}`, { label: L(l.label), n });
  }
  function value(l, r) {
    if (l.format === "jobs") return t("list.jobs", { n: compact(Math.max(0, r.value)) });
    if (l.format === "lq") return t("list.lq", { x: r.value.toFixed(1) });
    if (l.format === "people") return popShort(r.value);
    if (l.format === "signed") return `${r.value >= 0 ? "+" : "−"}${Math.abs(r.value * 100).toFixed(1)}%`;
    if (l.format === "yield") return yieldValue(l.yield, r.value);
    return money(r.value);
  }

  function render() {
    const l = listing;
    if (!l) {
      el.innerHTML = `<div class="ls-head"><p class="ls-text">${esc(t("list.missing"))}</p><button type="button" class="icon-btn ls-close" aria-label="${esc(t("list.close"))}">${icon("close", "✕", { size: 13 })}</button></div>`;
      return;
    }
    const max = Math.max(...l.rows.map((r) => Math.abs(r.value) || 0), 1e-9);
    const sorted = l.kind === "rank" ? t("list.ranked") : t("list.sorted", { measure: t(`list.col_${l.measure}`) });
    el.innerHTML = `<div class="ls-head">
        <div class="ls-kind">${esc(t(l.kind === "rank" ? "list.kind_rank" : "list.kind_category"))}</div>
        <h2 id="listing-title">${esc(title(l))}</h2>
        <button type="button" class="icon-btn ls-close" aria-label="${esc(t("list.close"))}" title="${esc(t("list.close"))}">${icon("close", "✕", { size: 13 })}</button>
      </div>
      ${l.text ? `<p class="ls-text">${esc(L(l.text))}</p>` : ""}
      ${l.rule ? `<details class="ls-rule"><summary>${esc(L(l.rule).split(/(?<=\.)\s/)[0])}</summary><p>${esc(L(l.rule))}</p></details>` : ""}
      <p class="ls-note">${esc(sorted)}${l.vintage ? ` ${esc(t("list.source", { vintage: L(l.vintage) }))}` : ""}</p>
      <ol class="yr-list ls-list">${l.rows.map((r, k) => {
        const v = value(l, r);
        const extra = l.format === "jobs" && r.lq != null ? ` <span class="muted">${esc(t("list.lq", { x: r.lq.toFixed(1) }))}</span>` : "";
        return `<li><button type="button" class="yr-row ls-row${r.here ? " here" : ""}" data-k="${k}" ${r.here ? `aria-current="true" title="${esc(t("list.here"))}"` : ""}
          aria-label="${esc(t("list.row_label", { rank: r.rank, name: r.name, value: v }))}">
          <span class="yr-rk">${int(r.rank)}</span><span class="yr-nm">${esc(name(r))}${r.sub && r.sub !== r.name ? ` <span class="muted">${esc(r.sub)}</span>` : ""}</span>
          <span class="yr-v">${esc(v)}${extra}</span>
          <span class="yr-track"><i style="width:${Math.max(1, ((Math.abs(r.value) || 0) / max) * 100).toFixed(1)}%"></i></span></button></li>`;
      }).join("")}</ol>`;
    backEl.innerHTML = `${icon("back", "←", { size: 14 })}<span>${esc(t("list.back"))}</span>`;
    backEl.title = t("list.back_title", { title: title(l) });
    backEl.setAttribute("aria-label", backEl.title);
  }

  function mark() {
    unmark();
    if (!listing) return;
    const rows = listing.kind === "rank" ? listing.rows.filter((r) => r.here) : listing.rows;
    const cells = new Set(), cities = new Set(), states = new Set();
    for (const r of rows) {
      if (r.place === "state") { states.add(r.index); continue; }
      cities.add(r.id);
      for (const c of r.footprint || (r.cell != null ? [r.cell] : [])) cells.add(c);
    }
    marked = { cells, cities, states };
    app.setHighlight(marked);
  }
  function unmark() {
    if (marked && app.state.highlight === marked) app.setHighlight(null);
    marked = null;
  }

  function sync(restore = true) {
    const front = inFront();
    const was = !el.hidden;
    if (was && !front) scroll = el.scrollTop;
    el.hidden = !front;
    backEl.hidden = !(address && selected() && !app.mode);
    document.body.classList.toggle("listing-open", front);
    if (front && !was && restore) el.scrollTop = scroll;
  }

  async function open(text, { fromLink = false } = {}) {
    const spec = parseListing(text);
    const next = spec ? formatListing(spec) : null;
    if (!next) return close();
    const mine = ++seq;
    const districts = spec.kind === "rank" ? null : await app.loadData("districts");
    if (mine !== seq) return;
    const fresh = next !== address;
    address = next;
    listing = buildListing(spec, { ...app.data, districts });
    // A listing is a page of its own: the City View and the place it was opened from step aside.
    if (!fromLink) {
      if (app.mode) app.setMode(null);
      if (selected()) app.clearSelection();
    }
    render();
    mark();
    if (fresh) scroll = 0;
    sync(!fresh);
    if (fresh && inFront()) {
      const here = el.querySelector(".ls-row.here");
      el.scrollTop = here ? Math.max(0, here.offsetTop - el.clientHeight / 2) : 0;
      if (listing && listing.kind !== "rank") {
        const b = app.highlightBounds(marked);
        const side = app.isMobile() ? 24 : 400;
        if (b) app.fitBounds(b.x0, b.y0, b.x1, b.y1, { padLeft: 40, padRight: side, padTop: 60, padBottom: 60, maxScale: app.cam.fitScale * 2.5 });
      }
      el.querySelector(".ls-close")?.focus({ preventScroll: true });
    }
    app.hash.update();
  }
  function close() {
    seq++;
    if (!address) return;
    address = listing = null;
    unmark();
    sync();
    app.hash.update();
  }

  el.addEventListener("click", (e) => {
    if (e.target.closest(".ls-close")) return close();
    const row = e.target.closest(".ls-row");
    const r = row && listing?.rows[+row.dataset.k];
    if (!r) return;
    scroll = el.scrollTop;
    if (r.place === "state") app.selectState(r.id, { fly: true });
    else app.selectCity(r.id, { fly: true });
  });
  backEl.addEventListener("click", () => app.clearSelection());
  document.addEventListener("click", (e) => {
    const b = e.target.closest?.("[data-list]");
    if (b) open(b.dataset.list);
  });
  app.on("select", () => sync());
  app.on("mode", () => sync());
  app.on("escape", () => (inFront() ? (close(), true) : false));
  onLangChange(() => { if (address) { const y = el.scrollTop; render(); el.scrollTop = y; } });
  app.hash.register("list", {
    get: () => address,
    set(v) {
      if (v && v !== address) open(v, { fromLink: true });
      else if (!v && address) close();
      else sync();
    },
  });

  /** The listing behind a city's badge (the tab on its map plate). Nothing happens for a city without one. */
  async function openBadge(cityId) {
    const a = badgeListing(await app.loadData("districts"), cityId);
    if (a) open(a);
  }
  return { open, openBadge, close, get address() { return address; }, get isOpen() { return inFront(); } };
}
