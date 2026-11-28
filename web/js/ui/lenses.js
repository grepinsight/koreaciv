// Lens dock: a quick row (Terrain + the lenses used last), a chooser of every group and lens that stays open while
// lenses are switched, and a legend with a histogram of hex values whose ramp can be hovered or dragged to
// highlight a band of values on the map. Lenses, groups and their order all come from the data (lensData.js).
import { compact, esc, int, isMoney, money } from "../format.js";
import { lensScale, LENS_NO_DATA, LENS_NONE } from "../world.js";
import { groupLenses, dockLenses, logTicks, isNone } from "../lensData.js";
import { rampColor, parseHex } from "../color.js";
import { icon, glyph } from "./icon.js";
import { hasIcon } from "../icons.js";
import { t, onLangChange } from "../i18n.js";

export { glyph };

// Whole numbers read as integers, but a real fractional value under 10 keeps 1–2 significant digits so a sparse
// cell (0.34 people/km²) never shows as "0".
// A whole count under 10,000 is written out (1,000 shops, not 1K).
const intish = (v) =>
  Number.isInteger(v) && Math.abs(v) < 1e4 ? int(v)
    : Number.isInteger(v) || Math.abs(v) >= 10 ? compact(v) : Math.abs(v) < 1 ? String(+v.toPrecision(1)) : v.toFixed(1);

// A density's unit ("people / km²", "명 / km²") is shortened to "/km²" beside the number; km² reads the same in both
// languages, so the test does not depend on the unit's wording.
// A screen without hover (a phone) gets the words for touch: "Tap", not "Hover or drag".
const noHover = () => typeof matchMedia === "function" && matchMedia("(hover: none)").matches;
const perArea = (lens) => /\/\s*km²/.test(lens.unit || "");
const withUnit = (n, unit) => (unit ? t("lenses.with_unit", { n, unit }) : n);

export function formatLensValue(lens, v) {
  if (v == null || !Number.isFinite(v)) return t("lenses.no_value");
  if (isMoney(lens.format)) return money(v, lens.format);
  switch (lens.format) {
    case "category": return lens.categories?.[Math.round(v)]?.name ?? t("lenses.no_data");
    case "pct": return (v * 100).toFixed(v < 0.1 ? 1 : 0) + "%";
    case "int": return perArea(lens) ? t("lenses.per_km2", { n: intish(v) }) : withUnit(intish(v), lens.unit);
    case "minutes": return t("lenses.minutes", { n: v.toFixed(0) });
    case "years": return t("lenses.years", { n: v.toFixed(1) });
    case "float": return withUnit(Math.abs(v) < 10 ? v.toFixed(1) : compact(v), lens.unit);
  }
  if (/[$₩]/.test(lens.unit || "")) return money(v);
  const n = v < 10 ? v.toFixed(1) : compact(v);
  return perArea(lens) ? t("lenses.per_km2", { n }) : n;
}

// A legend tick: the number alone (a long unit such as "adherents per 100 residents" is printed once on the legend's
// unit line instead, so five ticks never overprint), "0" rather than "≤ 0.0" when the scale starts at zero, and
// ≤ / ≥ on the ends because the ramp clamps values beyond its domain.
export function formatLensTick(lens, t, k = -1) {
  const raw = lensValueAt(lens, t);
  const v = lens.format === "int" && Number.isFinite(raw) ? Math.round(raw) : raw; // a count never reads "4.5"
  let s = formatLensNumber(lens, v);
  const zero = Number.isFinite(v) && Math.abs(v) < 1e-9;
  if (zero) s = s.replace(/^([$₩]?)0\.0+(?!\d)/, (_, d) => d + "0");
  if (k === 0 && !zero) s = "≤ " + s;
  else if (k === 4) s = "≥ " + s;
  return s;
}

// The number alone where the unit is a phrase ("in the hex", "children per woman"): the legend prints that once.
function formatLensNumber(lens, v) {
  const short = (lens.format === "int" || lens.format === "float") && lens.unit && lens.unit.length > 4
    && !(lens.format === "int" && perArea(lens)) ? { ...lens, unit: null } : lens;
  return formatLensValue(short, v);
}

/**
 * The legend's ticks as [{at: 0..1 along the ramp, label}]: round values on a log scale where three of them fit
 * (1, 10, 100, 1,000), else five evenly spaced along the ramp.
 */
export function legendTicks(lens) {
  const round = logTicks(lens);
  if (round) return round.map(({ v, t: at }) => ({ at, label: trimZero(formatLensNumber(lens, v)) }));
  return [0, 0.25, 0.5, 0.75, 1].map((at, k) => ({ at, label: formatLensTick(lens, at, k) }));
}
const trimZero = (s) => s.replace(/(\d)\.0(?!\d)/, "$1");

/**
 * What a hex's tooltip says under a lens, as HTML: the value with its unit, and whose figure it is. countyName and
 * countyIndex: the 시군구 at the hex's centre (world.json counties).
 */
export function lensTipHtml(lens, v, stats, countyName, countyIndex = -1) {
  const p = { lens: esc(lens.name), value: `<b>${esc(formatLensValue(lens, v))}</b>`, county: esc(countyName || "") };
  if (!Array.isArray(lens.values)) return t("lenses.tip_loading", p);
  if (v == null || lens.format === "category") return t("lenses.tip_plain", p);
  // A hex across a border holds the mean of the 시군구 in it: the name at its centre is then only where it lies.
  if (stats?.basis === "county" && countyName) return t(stats.own?.get(countyIndex) === v ? "lenses.tip_county" : "lenses.tip_blend", p);
  return t(stats?.basis === "hex" ? "lenses.tip_hex" : "lenses.tip_plain", p);
}

// Value at position t (0..1) along the lens ramp: the inverse of world.js lensScale().
export function lensValueAt(lens, t) {
  const [d0, d1] = lens.domain;
  if (lens.scale === "log") return Math.exp(Math.log(d0) + t * (Math.log(d1) - Math.log(d0)));
  return d0 + t * (d1 - d0);
}

const TERRAIN = { id: null, icon: "terrain", emoji: "🗺️", get name() { return t("lenses.terrain"); } };
const RECENT_KEY = "koreaciv.recentLenses";
// The dock on a first visit: where people live, 지방소멸, pay, 사교육 and the last election. One lens from each of five
// groups, and the questions a Korean reader brings to a map of the country. An id the data lacks is skipped.
export const DEFAULT_DOCK = ["density", "extinction_risk", "income", "academies", "vote_margin"];
const DOCK_MAX = 5;
const BINS = 40;
const HOVER_HALF = 0.08; // half-width of the hover band, in ramp units
const QUANT = 80; // band edges snap to 1/80 of the ramp so tiny mouse moves don't re-render the map
const BEYOND_SHARE = 0.2; // this share of hexes past the top of the scale gets a swatch of its own
const NONE_BAND = [-Infinity, -1e-6]; // a log lens places zero far below its ramp
const BEYOND_BAND = [1 + 1e-6, Infinity];

const loadRecent = () => {
  try {
    const v = JSON.parse(localStorage.getItem(RECENT_KEY) || "null");
    return Array.isArray(v) ? v.filter((x) => typeof x === "string") : null;
  } catch {
    return null;
  }
};
const saveRecent = (ids) => {
  try { localStorage.setItem(RECENT_KEY, JSON.stringify(ids)); } catch { /* private mode: fine */ }
};

/**
 * opts: {catalogue (lensData.js createLensCatalogue), sources (sources.json list), w (prepared world),
 * onPick(lens|null), onBand(band|null)}
 */
export function initLensDock(opts) {
  const { catalogue, w } = opts;
  const lensFile = catalogue.file;
  const lenses = lensFile.lenses;
  const byId = catalogue.byId;
  const sources = opts.sources || [];
  const quick = document.getElementById("lens-quick");
  const moreBtn = document.getElementById("btn-lenses");
  const picker = document.getElementById("lens-picker");
  const legend = document.getElementById("legend");
  const area = document.getElementById("lens-area");
  let active = null;
  let band = null;
  let failed = false; // the active lens's values did not load
  let arrived = false; // the lens file is in (or known to be missing)
  let used = loadRecent(); // null until the visitor picks a lens: the defaults follow the data until then
  let recent = [];
  let restoreFocus = null;
  let openGroup = null; // id of the group whose lenses the chooser shows
  let query = "";
  const histCache = new Map();

  const ready = (l) => catalogue.ready(l);
  const stats = (l) => catalogue.stats(l);

  // ---- quick row ------------------------------------------------------------------------------------------------
  // CSS gradient stops: a smooth ramp, or hard-edged blocks for a categorical lens.
  const rampStops = (l) => (l.format === "category"
    ? l.ramp.map((c, k, a) => `${esc(c)} ${(k / a.length) * 100}% ${((k + 1) / a.length) * 100}%`).join(",")
    : l.ramp.map(esc).join(","));
  const isActive = (l) => (l.id ?? null) === (active?.id ?? null);
  const quickBtn = (l) =>
    `<button class="lens-btn ${isActive(l) ? "active" : ""}" data-id="${esc(l.id ?? "")}" aria-pressed="${isActive(l)}"
      title="${esc(t(l.id ? "lenses.quick_title_lens" : "lenses.quick_title_none", { name: l.name }))}">${glyph(l, 15)}<span>${esc(l.name)}</span></button>`;

  function renderQuick() {
    const row = [TERRAIN, ...recent.map((id) => byId.get(id)).filter(Boolean)];
    quick.innerHTML = row.map(quickBtn).join("");
    const inRow = !active || recent.includes(active.id);
    moreBtn.classList.toggle("active", !inRow);
    moreBtn.classList.toggle("loading", !arrived);
    moreBtn.disabled = !arrived;
    const label = !arrived ? t("lenses.loading_catalogue") : inRow ? t("lenses.more") : esc(active.name);
    moreBtn.innerHTML = `${icon("layers", "▤", { size: 15 })}<span>${label}</span>${arrived ? `<span class="lens-count">${lenses.length}</span>` : ""}<span class="caret" aria-hidden="true">▾</span>`;
    moreBtn.title = arrived ? t("lenses.more_title", { lenses: lenses.length, groups: groupLenses(lensFile).length }) : t("lenses.loading_catalogue");
    moreBtn.hidden = arrived && !lenses.length;
    // The row scrolls sideways where it does not fit (a phone): the lit lens is brought whole into view.
    const lit = quick.querySelector(".lens-btn.active");
    if (lit) {
      const a = lit.getBoundingClientRect(), q = quick.getBoundingClientRect();
      if (a.right > q.right) quick.scrollLeft += a.right - q.right;
      else if (a.left < q.left) quick.scrollLeft -= q.left - a.left;
    }
  }

  function remember(id) {
    if (!byId.has(id) || recent.includes(id)) return false;
    used = [id, ...recent].slice(0, DOCK_MAX);
    recent = used;
    saveRecent(used);
    return true;
  }

  function pick(id, fromChooser) {
    const lens = id ? byId.get(id) || null : null;
    if (lens && fromChooser) remember(lens.id);
    opts.onPick(lens);
  }

  quick.onclick = (e) => {
    const b = e.target.closest("button[data-id]");
    if (b) pick(b.dataset.id, false);
  };

  // ---- chooser ----------------------------------------------------------------------------------------------------
  // Every group is a tab, always on screen; the open group's lenses are chips under them. Picking a chip leaves the
  // chooser open, so lenses can be compared one after another with the map in view. Typing searches every group.
  // A group's drawing is named g-<group id>; a group without one borrows its first lens's.
  const groupGlyph = (g, size) => (hasIcon(`g-${g.id}`) ? icon(`g-${g.id}`, "", { size }) : glyph(g.lenses[0], size));
  const chip = (l, groupName) => `<button type="button" class="lc-chip ${isActive(l) ? "active" : ""}" data-id="${esc(l.id)}" aria-pressed="${isActive(l)}"
      title="${esc(l.description || l.name)}"><span class="lc-ic">${glyph(l, 17)}</span><span class="lc-nm">${esc(l.name)}</span>${groupName ? `<span class="lc-of">${esc(groupName)}</span>` : ""}
      <i class="lc-ramp" style="background:linear-gradient(90deg, ${rampStops(l)})"></i></button>`;

  function renderChooserBody() {
    const groups = groupLenses(lensFile);
    if (!groups.some((g) => g.id === openGroup)) openGroup = (groups.find((g) => g.lenses.includes(active)) || groups[0])?.id ?? null;
    const searching = query.trim() !== "";
    const tabs = groups.map((g) => {
      const on = !searching && g.id === openGroup;
      return `<button type="button" role="tab" class="lc-group ${on ? "on" : ""} ${g.lenses.includes(active) ? "has-active" : ""}" data-g="${esc(g.id)}"
        aria-selected="${on}" tabindex="${on || (searching && g === groups[0]) ? 0 : -1}" title="${esc(t("lenses.group_title", { name: g.name, n: g.lenses.length }))}">
        <span class="lc-gic">${groupGlyph(g, 16)}</span><span class="lc-gnm">${esc(g.name)}</span><small>${g.lenses.length}</small></button>`;
    }).join("");
    let chips, label;
    if (searching) {
      const hits = catalogue.search(query);
      const groupOf = new Map(groups.flatMap((g) => g.lenses.map((l) => [l, g.name])));
      label = hits.length ? t("lenses.chooser_results", { n: hits.length }) : t("lenses.chooser_none", { q: query.trim() });
      chips = hits.length ? hits.map((l) => chip(l, groupOf.get(l))).join("") : `<p class="lc-empty">${esc(label)}</p>`;
    } else {
      const g = groups.find((x) => x.id === openGroup);
      label = g ? t("lenses.group_title", { name: g.name, n: g.lenses.length }) : "";
      chips = (g?.lenses || []).map((l) => chip(l)).join("");
    }
    picker.querySelector(".lc-groups").innerHTML = tabs;
    const panel = picker.querySelector(".lc-lenses");
    panel.setAttribute("aria-label", label);
    panel.innerHTML = chips;
    picker.querySelector(".lc-status").textContent = searching ? label : "";
  }

  function renderChooser() {
    picker.innerHTML = `<div class="lc-head">
        <label class="lc-find">${icon("search", "⌕", { size: 13 })}<input type="search" class="lc-search" autocomplete="off" spellcheck="false" enterkeyhint="search"
          placeholder="${esc(t("lenses.chooser_search"))}" aria-label="${esc(t("lenses.chooser_search"))}" value="${esc(query)}"></label>
        <span class="lc-total">${esc(t("lenses.chooser_count", { lenses: lenses.length, groups: groupLenses(lensFile).length }))}</span>
        <button type="button" class="icon-btn lc-close" aria-label="${esc(t("lenses.close_picker"))}" title="${esc(t("lenses.close_picker"))}">${icon("close", "✕", { size: 12 })}</button>
      </div>
      <div class="lc-groups" role="tablist" aria-label="${esc(t("lenses.chooser_groups"))}"></div>
      <div class="lc-lenses" role="tabpanel"></div>
      <span class="sr-only lc-status" aria-live="polite"></span>`;
    renderChooserBody();
  }

  // The lens changed while the chooser is open: only the lit chip and the marked group move. The chips are not
  // rebuilt, so the one that was pressed keeps the focus.
  function syncChooser() {
    for (const b of picker.querySelectorAll(".lc-chip")) {
      const on = isActive(byId.get(b.dataset.id));
      b.classList.toggle("active", on);
      b.setAttribute("aria-pressed", String(on));
    }
    const lit = groupLenses(lensFile).find((g) => g.lenses.includes(active))?.id;
    for (const tab of picker.querySelectorAll(".lc-group")) tab.classList.toggle("has-active", tab.dataset.g === lit);
  }

  const chooserItems = (sel) => [...picker.querySelectorAll(sel)];
  function showGroup(id, focus) {
    openGroup = id;
    query = "";
    const input = picker.querySelector(".lc-search");
    if (input) input.value = "";
    renderChooserBody();
    if (focus) picker.querySelector(".lc-group.on")?.focus();
  }

  picker.addEventListener("click", (e) => {
    if (e.target.closest(".lc-close")) return closePicker();
    const tab = e.target.closest(".lc-group");
    if (tab) return showGroup(tab.dataset.g, true);
    const b = e.target.closest(".lc-chip");
    if (!b) return;
    const id = b.dataset.id;
    pick(isActive(byId.get(id)) ? null : id, true); // a second press on the lit chip goes back to terrain
  });
  picker.addEventListener("input", (e) => {
    if (!e.target.classList.contains("lc-search")) return;
    query = e.target.value;
    renderChooserBody();
  });
  picker.addEventListener("keydown", (e) => {
    const el = document.activeElement;
    if (el?.classList.contains("lc-search")) {
      if (e.key === "Escape" && query) {
        e.preventDefault(); // the first Escape empties the box, the next one closes the chooser
        showGroup(openGroup, false);
      } else if (e.key === "Enter") {
        const first = picker.querySelector(".lc-chip");
        if (first) { e.preventDefault(); first.click(); }
      } else if (e.key === "ArrowDown") {
        e.preventDefault();
        (picker.querySelector(".lc-chip") || picker.querySelector(".lc-group[tabindex='0']"))?.focus();
      }
      return;
    }
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (el?.classList.contains("lc-group")) {
      const tabs = chooserItems(".lc-group");
      const i = tabs.indexOf(el);
      if (step) {
        e.preventDefault();
        showGroup(tabs[(i + step + tabs.length) % tabs.length].dataset.g, true);
      } else if (e.key === "ArrowDown") {
        e.preventDefault();
        (picker.querySelector(".lc-chip.active") || picker.querySelector(".lc-chip"))?.focus();
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        picker.querySelector(".lc-search")?.focus();
      } else if (e.key === "Home" || e.key === "End") {
        e.preventDefault();
        showGroup(tabs.at(e.key === "Home" ? 0 : -1).dataset.g, true);
      }
    } else if (el?.classList.contains("lc-chip")) {
      const chips = chooserItems(".lc-chip");
      const i = chips.indexOf(el);
      if (step) {
        e.preventDefault();
        chips[(i + step + chips.length) % chips.length].focus();
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        (picker.querySelector(".lc-group[tabindex='0']") || picker.querySelector(".lc-search"))?.focus();
      }
    }
  });
  moreBtn.onclick = () => (picker.hidden ? openPicker() : closePicker());

  function openPicker() {
    if (!arrived || !lenses.length) return;
    query = "";
    openGroup = groupLenses(lensFile).find((g) => g.lenses.includes(active))?.id ?? openGroup;
    renderChooser();
    restoreFocus = document.activeElement;
    picker.hidden = false;
    area.classList.add("choosing");
    moreBtn.setAttribute("aria-expanded", "true");
    // A touch keyboard would cover the sheet it was opened to show: there the first group takes the focus.
    const fine = matchMedia("(hover: hover) and (pointer: fine)").matches;
    (fine ? picker.querySelector(".lc-search") : picker.querySelector(".lc-group.on"))?.focus({ preventScroll: true });
    drawHist();
  }
  function closePicker(restore = true) {
    if (picker.hidden) return;
    picker.hidden = true;
    area.classList.remove("choosing");
    moreBtn.setAttribute("aria-expanded", "false");
    if (restore && restoreFocus && document.contains(restoreFocus)) restoreFocus.focus();
    else if (restore) moreBtn.focus();
    drawHist();
  }

  // ---- legend ---------------------------------------------------------------------------------------------------
  // Bars over the ramp count the hexes the ramp places. Hexes with none (a zero on a log scale) are never bars, and
  // a crowd beyond the top of the scale is left out too: each has a swatch that says how many they are.
  const beyondApart = (l) => {
    const s = stats(l);
    return !!s && s.n > 0 && s.beyond / s.n >= BEYOND_SHARE;
  };
  function histogram(lens) {
    if (histCache.has(lens.id)) return histCache.get(lens.id);
    const counts = new Array(BINS).fill(0);
    const pos = lensScale(lens);
    const owner = w.raw.owner;
    const apart = beyondApart(lens);
    let n = 0;
    for (let i = 0; i < lens.values.length; i++) {
      const v = lens.values[i];
      if (v == null || owner[i] < 0) continue;
      const tv = pos(v);
      if (!Number.isFinite(tv) || isNone(lens, v) || (apart && tv > 1)) continue;
      counts[Math.max(0, Math.min(BINS - 1, Math.floor(tv * BINS)))]++;
      n++;
    }
    const h = { counts, n, max: Math.max(1, ...counts) };
    histCache.set(lens.id, h);
    return h;
  }

  function sourceLine(lens) {
    const src = sources.find((s) => s.id === lens.source);
    const name = src ? src.publisher && src.title.length > 44 ? src.publisher : src.title : lens.source;
    const vintage = src?.vintage || lensFile?.vintage || "";
    // A vintage that opens with the source's own name ("소상공인시장진흥공단 상가(상권)정보, 2026년 9월 말") says both.
    return (name && vintage.startsWith(name) ? [vintage] : [name, vintage]).filter(Boolean).map(esc).join(", ");
  }

  // Categorical lenses (format "category"): values are indices into lens.categories, whose colours are the ramp
  // stops (domain [0, n-1], linear), so world.js colours them exactly. The legend is a row of swatches; clicking
  // one shows only that category (the same band mechanism as the histogram).
  const isCategorical = (l) => l?.format === "category" && Array.isArray(l.categories) && l.categories.length > 0;
  const catBand = (l, k) => {
    const n = l.categories.length;
    if (n < 2) return [-Infinity, Infinity];
    const h = 0.5 / (n - 1);
    return [k === 0 ? -Infinity : k / (n - 1) - h, k === n - 1 ? Infinity : k / (n - 1) + h];
  };
  const catCounts = (l) => {
    const key = `cat:${l.id}`;
    if (histCache.has(key)) return histCache.get(key);
    const counts = new Array(l.categories.length).fill(0);
    const owner = w.raw.owner;
    for (let i = 0; i < l.values.length; i++) {
      const v = l.values[i];
      if (v == null || owner[i] < 0) continue;
      const k = Math.round(v);
      if (k >= 0 && k < counts.length) counts[k]++;
    }
    histCache.set(key, counts);
    return counts;
  };
  const noteHtml = (l) => (l.note ? `<div class="lg-note">${esc(l.note)}</div>` : "");
  const headHtml = (l) => `<div class="lg-head"><span class="lg-ic">${glyph(l, 18)}</span><span class="title">${esc(l.name)}</span>
        <button class="icon-btn lg-more" aria-expanded="${legendExpanded}" aria-label="${t("lenses.full_legend")}" title="${t("lenses.details")}">${legendExpanded ? "−" : "+"}</button>
        <button class="icon-btn lg-close" aria-label="${t("lenses.lens_off")}" title="${t("lenses.back_to_terrain")}">${icon("close", "✕", { size: 11 })}</button></div>
      <div class="desc">${esc(l.description || l.unit || "")}</div>`;
  function wireHead() {
    legend.querySelector(".lg-close").onclick = () => opts.onPick(null);
    legend.classList.toggle("expanded", legendExpanded);
    legend.querySelector(".lg-more").onclick = () => {
      // Beside a docked dashboard the legend is a compact strip; this expands it (and remembers it for the session).
      legendExpanded = !legendExpanded;
      renderLegend();
    };
  }

  // What the map's two colours outside the ramp mean, each with how many hexes wear it: dark for "none here" on a
  // count lens, grey for a hex with no value (the lens's note, printed under it, says why), and the ramp's last
  // colour for a crowd beyond the top of the scale. The first and the last filter the map when pressed.
  function keysHtml(l) {
    const s = stats(l);
    if (!s) return "";
    const keys = [];
    const hexes = (label, n) => esc(t("lenses.key_hexes", { label, n: int(n) }));
    if (s.none) keys.push(`<button type="button" class="lg-key" data-key="none" aria-pressed="false"><i style="background:${LENS_NONE}"></i><span>${hexes(t("lenses.key_none", { value: formatLensNumber(l, 0) }), s.none)}</span></button>`);
    if (beyondApart(l)) keys.push(`<button type="button" class="lg-key" data-key="beyond" aria-pressed="false"><i style="background:${esc(l.ramp.at(-1))}"></i><span>${hexes(t("lenses.key_beyond", { value: trimZero(formatLensNumber(l, l.domain[1])) }), s.beyond)}</span></button>`);
    if (s.nulls) keys.push(`<span class="lg-key static"><i style="background:${LENS_NO_DATA}"></i><span>${hexes(t("lenses.key_no_value"), s.nulls)}</span></span>`);
    return keys.length ? `<div class="lg-keys">${keys.join("")}</div>` : "";
  }

  function renderCategoricalLegend(l) {
    const counts = catCounts(l);
    const sw = l.categories.map((c, k) => `<button type="button" class="lg-cat" data-k="${k}" aria-pressed="false"
        title="${esc(t("lenses.cat_title", { text: c.description || c.name, n: counts[k] }))}"><i style="background:${esc(c.color || l.ramp[k] || "#888")}"></i><span>${esc(c.name)}</span><small>${int(counts[k])}</small></button>`).join("");
    legend.innerHTML = `${headHtml(l)}
      ${keysHtml(l)}
      ${noteHtml(l)}
      <div class="lg-cats" role="group" aria-label="${esc(t("lenses.cats_label", { name: l.name }))}">${sw}</div>
      <div class="lg-meta"><span class="src">${sourceLine(l)}</span></div>
      <div class="lg-hint" aria-live="polite">${(noHover() ? t("lenses.hint_category_touch") : t("lenses.hint_category"))}</div>`;
    wireHead();
    legend.querySelector(".lg-cats").onclick = (e) => {
      const b = e.target.closest(".lg-cat");
      if (!b) return;
      const nb = catBand(l, +b.dataset.k);
      setBand(same(nb, band) ? null : nb);
    };
  }

  function showCategoricalBand() {
    const l = active;
    const hint = legend.querySelector(".lg-hint");
    let picked = -1;
    legend.querySelectorAll(".lg-cat").forEach((b) => {
      const on = !!band && same(catBand(l, +b.dataset.k), band);
      if (on) picked = +b.dataset.k;
      b.classList.toggle("on", on);
      b.setAttribute("aria-pressed", String(on));
    });
    legend.querySelector(".lg-cats")?.classList.toggle("filtered", !!band);
    if (hint) {
      hint.textContent = picked >= 0 ? t("lenses.showing_only", { what: l.categories[picked].name }) : (noHover() ? t("lenses.hint_category_touch") : t("lenses.hint_category"));
      hint.classList.toggle("on", picked >= 0);
    }
  }

  // The lens is chosen and its values are on their way (or did not come): the legend says so in place of the scale.
  function renderWaitingLegend(l) {
    legend.innerHTML = `${headHtml(l)}
      ${noteHtml(l)}
      ${failed
        ? `<div class="lg-wait failed" role="alert"><span>${esc(t("lenses.load_failed"))}</span><button type="button" class="lg-retry">${esc(t("lenses.retry"))}</button></div>`
        : `<div class="lg-wait" role="status"><i class="lg-spin" aria-hidden="true"></i><span>${esc(t("lenses.loading_values", { name: l.name }))}</span></div>`}`;
    wireHead();
    const retry = legend.querySelector(".lg-retry");
    if (retry) retry.onclick = () => opts.onPick(l);
  }

  let legendExpanded = false;
  function renderLegend() {
    legend.hidden = !active;
    legend.setAttribute("aria-busy", String(!!active && !ready(active) && !failed));
    if (!active) {
      legend.innerHTML = "";
      return;
    }
    const l = active;
    if (!ready(l)) return renderWaitingLegend(l);
    if (isCategorical(l)) return renderCategoricalLegend(l);
    const ticks = legendTicks(l)
      .map(({ at, label }) => `<span style="left:${at * 100}%;transform:translateX(-${at * 100}%)">${esc(label)}</span>`)
      .join("");
    const hib = l.higher_is === "good" ? `<span class="hib good">${t("lenses.higher_better")}</span>`
      : l.higher_is === "bad" ? `<span class="hib bad">${t("lenses.higher_worse")}</span>` : "";
    const basis = stats(l)?.basis;
    legend.innerHTML = `${headHtml(l)}
      ${keysHtml(l)}
      ${noteHtml(l)}
      <div class="lg-scale" role="slider" tabindex="0" aria-label="${esc((noHover() ? t("lenses.scale_label_touch", { name: l.name }) : t("lenses.scale_label", { name: l.name })))}"
        aria-valuemin="0" aria-valuemax="100" aria-valuenow="50">
        <canvas class="lg-hist" aria-hidden="true"></canvas>
        <div class="ramp" style="background:linear-gradient(90deg, ${l.ramp.map(esc).join(",")})"><div class="band-mark" hidden></div></div>
      </div>
      <div class="ticks">${ticks}</div>
      ${l.unit ? `<div class="lg-unit">${esc(l.unit)}</div>` : ""}
      <div class="lg-meta">${hib}<span class="src">${l.unit ? esc(l.unit) + ", " : ""}${sourceLine(l)}</span>${basis ? `<span class="lg-basis">${t(`lenses.basis_${basis}`)}</span>` : ""}</div>
      <div class="lg-hint" aria-live="polite">${(noHover() ? t("lenses.hint_scale_touch") : t("lenses.hint_scale"))}</div>`;
    wireHead();
    legend.querySelector(".lg-keys")?.addEventListener("click", (e) => {
      const key = e.target.closest("button.lg-key")?.dataset.key;
      if (!key) return;
      const nb = key === "none" ? NONE_BAND : BEYOND_BAND;
      setBand(same(nb, band) ? null : nb);
    });
    wireScale(legend.querySelector(".lg-scale"));
    drawHist();
  }

  function drawHist() {
    const cv = legend.querySelector(".lg-hist");
    if (!cv || !active || !ready(active)) return;
    const dpr = window.devicePixelRatio || 1;
    const cssW = cv.clientWidth || 256, cssH = cv.clientHeight || 38;
    if (cv.width !== Math.round(cssW * dpr)) cv.width = Math.round(cssW * dpr);
    if (cv.height !== Math.round(cssH * dpr)) cv.height = Math.round(cssH * dpr);
    const ctx = cv.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    if (!active.ramp) return;
    ctx.clearRect(0, 0, cssW, cssH);
    const h = histogram(active);
    const stops = active.ramp.map(parseHex);
    const bw = cssW / BINS;
    for (let b = 0; b < BINS; b++) {
      const c = h.counts[b];
      if (!c) continue;
      const tc = (b + 0.5) / BINS;
      const hh = Math.max(1.5, Math.sqrt(c / h.max) * (cssH - 2));
      const inBand = !band || (tc >= band[0] && tc <= band[1]);
      const [r, g, bl] = rampColor(stops, tc);
      ctx.fillStyle = `rgba(${r | 0},${g | 0},${bl | 0},${inBand ? 1 : 0.22})`;
      ctx.fillRect(b * bw + 0.5, cssH - hh, Math.max(1, bw - 1), hh);
    }
    ctx.fillStyle = "rgba(201,164,92,.45)";
    ctx.fillRect(0, cssH - 1, cssW, 1);
  }

  function showBand() {
    if (!active || !ready(active)) return;
    if (isCategorical(active)) return showCategoricalBand();
    const mark = legend.querySelector(".band-mark");
    const hint = legend.querySelector(".lg-hint");
    const scale = legend.querySelector(".lg-scale");
    if (!mark) return;
    const key = same(band, NONE_BAND) ? "none" : same(band, BEYOND_BAND) ? "beyond" : null;
    legend.querySelectorAll("button.lg-key").forEach((b) => {
      b.classList.toggle("on", b.dataset.key === key);
      b.setAttribute("aria-pressed", String(b.dataset.key === key));
    });
    if (!band || key) {
      mark.hidden = true;
      hint.textContent = key === "none" ? t("lenses.showing_none") : key ? t("lenses.showing_only", { what: "≥ " + formatLensValue(active, active.domain[1]) }) : (noHover() ? t("lenses.hint_scale_touch") : t("lenses.hint_scale"));
      hint.classList.toggle("on", !!key);
    } else {
      const a = Math.max(0, band[0]), b = Math.min(1, band[1]);
      mark.hidden = false;
      mark.style.left = a * 100 + "%";
      mark.style.width = Math.max(0.5, (b - a) * 100) + "%";
      const lo = band[0] <= 0 ? "≤ " + formatLensValue(active, lensValueAt(active, b)) : null;
      const hi = band[1] >= 1 ? "≥ " + formatLensValue(active, lensValueAt(active, a)) : null;
      const txt = band[0] <= 0 && band[1] >= 1 ? t("lenses.all_values")
        : lo || hi || t("lenses.range", { from: formatLensValue(active, lensValueAt(active, a)), to: formatLensValue(active, lensValueAt(active, b)) });
      hint.textContent = t("lenses.showing_only", { what: txt });
      hint.classList.add("on");
      scale.setAttribute("aria-valuenow", String(Math.round(((a + b) / 2) * 100)));
    }
    drawHist();
  }

  // Normalise a raw [t0, t1] into a quantised band that reaches past the ends of the ramp when it touches them
  // (so "the top" includes values above the domain). Where the lens has hexes with none, the low end stops at the
  // ramp's first value: "up to 3 shops" does not mean "no shop".
  function normBand(t0, t1) {
    let a = Math.min(t0, t1), b = Math.max(t0, t1);
    a = Math.round(a * QUANT) / QUANT;
    b = Math.round(b * QUANT) / QUANT;
    if (b - a < 1 / QUANT) b = a + 1 / QUANT;
    const s = stats(active);
    return [a <= 0 ? (s?.none ? -1e-9 : -Infinity) : a, b >= 1 ? (beyondApart(active) ? 1 + 1e-9 : Infinity) : b];
  }
  const same = (p, q) => (p === q) || (p && q && p[0] === q[0] && p[1] === q[1]);
  function setBand(b) {
    if (same(b, band)) return;
    band = b;
    showBand();
    opts.onBand(b);
  }

  function wireScale(el) {
    let dragFrom = null;
    let center = 0.5;
    const tAt = (e) => {
      const r = el.getBoundingClientRect();
      return Math.max(0, Math.min(1, (e.clientX - r.left) / Math.max(1, r.width)));
    };
    el.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      el.setPointerCapture(e.pointerId);
      dragFrom = tAt(e);
      setBand(normBand(dragFrom - HOVER_HALF / 2, dragFrom + HOVER_HALF / 2));
    });
    el.addEventListener("pointermove", (e) => {
      const t = tAt(e);
      center = t;
      if (dragFrom != null) {
        if (Math.abs(t - dragFrom) > 0.01) setBand(normBand(dragFrom, t));
      } else if (e.pointerType === "mouse") {
        // Near either end the band runs off the ramp, so "the top" includes values above the domain.
        let a = t - HOVER_HALF, b = t + HOVER_HALF;
        if (b > 0.96) b = 1;
        if (a < 0.04) a = 0;
        setBand(normBand(a, b));
      }
    });
    const end = (e) => {
      if (dragFrom == null) return;
      const wasTap = Math.abs(tAt(e) - dragFrom) <= 0.01;
      dragFrom = null;
      // Touch: a tap with no drag clears the highlight; a drag keeps it until the next tap.
      if (e.pointerType !== "mouse" && wasTap) setBand(null);
    };
    el.addEventListener("pointerup", end);
    el.addEventListener("pointercancel", () => (dragFrom = null));
    el.addEventListener("pointerleave", (e) => {
      if (e.pointerType === "mouse" && dragFrom == null) setBand(null);
    });
    el.addEventListener("keydown", (e) => {
      const step = { ArrowRight: 0.05, ArrowUp: 0.05, ArrowLeft: -0.05, ArrowDown: -0.05 }[e.key];
      if (step) {
        e.preventDefault();
        center = Math.max(0, Math.min(1, center + step));
        setBand(normBand(center - HOVER_HALF, center + HOVER_HALF));
      } else if (e.key === "Escape" && band) {
        e.stopPropagation();
        setBand(null);
      }
    });
    el.addEventListener("blur", () => band && dragFrom == null && setBand(null));
  }

  window.addEventListener("resize", () => drawHist());

  onLangChange(() => { if (!picker.hidden) renderChooser(); });

  return {
    // Called by main whenever the lens changes (band is reset by main at the same time), when its values arrive,
    // and with {failed: true} when they did not.
    render(lens, b = null, { failed: bad = false } = {}) {
      active = lens;
      band = b;
      failed = bad;
      renderQuick();
      if (!picker.hidden) syncChooser();
      renderLegend();
      showBand();
    },
    // The lens file is in: the dock gets its lenses, the last used first and the first-visit set after them.
    catalogue() {
      arrived = true;
      recent = dockLenses(byId, used, DEFAULT_DOCK, DOCK_MAX);
      histCache.clear();
      renderQuick();
    },
    remember(id) {
      if (remember(id)) renderQuick();
    },
    openPicker,
    closePicker,
    clearBand() { setBand(null); },
    get pickerOpen() { return !picker.hidden; },
    get band() { return band; },
  };
}
