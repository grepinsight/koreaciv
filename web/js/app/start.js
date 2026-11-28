// The starting points: a small strip on the first screen with one line per comparison found in the data
// (app/stories.js). A line flies the camera to the place it names and opens the lens or the panel that shows it.
// The strip can be closed, stays closed on later visits (localStorage), and comes back from the help sheet. On a
// wide screen it is a card over the map's top left corner, so once a line is picked it folds to its title. A line
// hands back the lens or the layer the line before it switched on, unless the visitor has changed it since.
import { esc, compact, int } from "../format.js";
import { icon, glyph } from "../ui/icon.js";
import { formatLensValue } from "../ui/lenses.js";
import { t, getLang, onLangChange } from "../i18n.js";
import { countyLine, placeName } from "../place.js";
import { computeStories } from "./stories.js";

export const STORAGE_KEY = "koreaciv.start";
const CLOSED = "closed";

const stored = () => { try { return localStorage.getItem(STORAGE_KEY); } catch { return null; } };
const store = (v) => {
  try {
    if (v) localStorage.setItem(STORAGE_KEY, v);
    else localStorage.removeItem(STORAGE_KEY);
  } catch { /* private mode: the choice lasts for this visit */ }
};

/**
 * app: the extension API (main.js). opts.linked: the page was opened on a link to a view (a hash), which the strip
 * must not sit on top of. Returns {show(), hide(), get isOpen()}.
 */
export function initStart(app, { linked = false } = {}) {
  const el = document.getElementById("start");
  if (!el) return { show() {}, hide() {}, get isOpen() { return false; } };
  const { world, cities, nation, lenses, states } = app.data;
  let wonders = null, counties = null, districts = null, flows = null; // all arrive after the first frame
  let folded = false; // a line was picked: only the title shows (wide screens; css)
  let stories = [];
  let open = false;
  let marked = null; // the highlight a lens story put on the map...
  let markedLens = null; // ...and the lens it belongs to
  // What the last line switched on, to switch off when the next line is about something else: a lens story's lens
  // must not colour the map under the line about a national park, nor the arcs stay over the line about an election.
  const lent = { lens: null, migration: false };

  const countyName = (index) => countyLine(world.counties[index]);
  // A national park or a museum has a short Korean name for a sentence; cities and English use the place's name.
  const shortName = (p) => (getLang() === "ko" && p.short ? p.short : placeName(p));
  const lensNumber = (lens, v) => {
    if (lens.id === "vote_margin") return `${v >= 0 ? "+" : "−"}${formatLensValue(lens, Math.abs(v))}`;
    return lens.format === "float" ? v.toFixed(2) : formatLensValue(lens, v);
  };
  const industry = (key) => String(nation.industries?.[key] || key).replace(/\s*\(.*\)\s*$/, "");
  // The name of an industry inside an English sentence: "jobs in quarrying & salt", but "IT services" as it is.
  const inSentence = (name) => (getLang() === "en" && /^[A-Z][a-z]/.test(name) ? name[0].toLowerCase() + name.slice(1) : name);

  function line(s) {
    if (s.kind === "lens") {
      const p = { lens: s.lens.name, a: countyName(s.a.county), av: lensNumber(s.lens, s.a.v), b: countyName(s.b.county), bv: lensNumber(s.lens, s.b.v) };
      return { ic: glyph(s.lens, 15), text: t(`start.${s.id}`, p), tip: t("start.tip_lens", { lens: s.lens.name, unit: s.lens.unit, a: p.a }) };
    }
    if (s.kind === "rate") {
      const a = countyName(s.a.county);
      return { ic: glyph(s.lens, 15), text: t("start.shops", { lens: s.lens.name, a, av: s.a.v.toFixed(1), nv: s.national.toFixed(1) }), tip: t("start.tip_rate", { lens: s.lens.name, a }) };
    }
    if (s.kind === "city") {
      const a = shortName(s.city);
      return { ic: icon("pop", "🏙️", { size: 15 }), text: t("start.specialty", { a, industry: inSentence(s.label || industry(s.industry)), lq: int(Math.round(s.lq)) }), tip: t("start.tip_city", { a }) };
    }
    if (s.kind === "flow") {
      const p = { a: shortName(s.a), b: shortName(s.b) };
      return { ic: icon("l-net_migration", "🧳", { size: 15 }), text: t("start.flow", { ...p, n: int(s.count), back: int(s.back), year: s.year }), tip: t("start.tip_flow", p) };
    }
    const a = shortName(s.a);
    return {
      ic: icon("pedia", "🏛️", { size: 15 }),
      text: t("start.wonder", { a, av: compact(s.a.metrics.visits), b: shortName(s.b), bv: compact(s.b.metrics.visits), year: s.year ?? "" }),
      tip: t("start.tip_wonder", { a }),
    };
  }

  function render() {
    stories = computeStories({ world, cities, nation, lenses, counties, wonders, districts, flows });
    el.classList.toggle("folded", folded);
    el.innerHTML = `<span class="st-title">${esc(t("start.title"))}</span>
      <button type="button" class="st-reopen" aria-expanded="${!folded}" title="${esc(t("start.unfold"))}">${icon("layers", "▤", { size: 13 })}<span>${esc(t("start.title"))}</span><span class="caret" aria-hidden="true">▾</span></button>
      <div class="st-list">${stories.map((s, k) => {
        const l = line(s);
        return `<button type="button" class="st-chip" data-k="${k}" title="${esc(l.tip)}"><span class="st-ic">${l.ic}</span><span class="st-tx">${esc(l.text)}</span></button>`;
      }).join("")}</div>
      <button type="button" class="icon-btn st-close" aria-label="${esc(t("start.close"))}" title="${esc(t("start.close"))}">${icon("close", "✕", { size: 12 })}</button>`;
  }

  const cellsOf = (index) => {
    const out = [];
    const county = world.county || [];
    for (let i = 0; i < county.length; i++) if (county[i] === index) out.push(i);
    return out;
  };
  function unmark() {
    if (marked && app.state.highlight === marked) app.setHighlight(null);
    marked = markedLens = null;
  }
  function handBack(s) {
    const lensStory = s.kind === "lens" || s.kind === "rate";
    if (lent.lens && !lensStory && app.state.lens?.id === lent.lens) app.setLens(null);
    if (!lensStory) lent.lens = null;
    if (lent.migration && s.kind !== "flow") app.ui.setMapToggle?.("migration", false);
    if (s.kind !== "flow") lent.migration = false;
  }
  function go(s) {
    unmark();
    handBack(s);
    const fit = app.cam.fitScale;
    if (s.kind === "lens" || s.kind === "rate") {
      app.clearSelection();
      app.setLens(s.lens.id);
      lent.lens = s.lens.id;
      const first = cellsOf(s.a.county);
      marked = { cells: new Set([...first, ...(s.b ? cellsOf(s.b.county) : [])]) };
      markedLens = s.lens;
      app.setHighlight(marked);
      const b = app.highlightBounds({ cells: new Set(first) });
      // The first place with its surroundings: a lens is read against its neighbours.
      if (b) app.fitBounds(b.x0, b.y0, b.x1, b.y1, { padLeft: 90, padRight: 90, padTop: 90, padBottom: 90, maxScale: fit * 3.2 });
    } else if (s.kind === "city") {
      app.selectCity(s.city, { fly: true });
    } else if (s.kind === "flow") {
      // The arcs between the two cities: the migration layer on, both ends in view.
      app.clearSelection();
      if (!app.ui.mapToggles?.().find((x) => x.id === "migration")?.on) lent.migration = true;
      app.ui.setMapToggle?.("migration", true);
      const b = app.highlightBounds({ cells: new Set([s.a.cell, s.b.cell]) });
      if (b) app.fitBounds(b.x0, b.y0, b.x1, b.y1, { padLeft: 140, padRight: 140, padTop: 160, padBottom: 160, maxScale: fit * 6 });
    } else {
      app.clearSelection();
      app.flyTo(s.a.x, s.a.y, Math.min(app.cam.maxScale, fit * 9));
    }
  }

  const sync = () => { el.hidden = !open || !!app.mode || !stories.length; };
  function fold(on, { focus = true } = {}) {
    folded = on;
    el.classList.toggle("folded", on);
    const reopen = el.querySelector(".st-reopen");
    reopen?.setAttribute("aria-expanded", String(!on));
    // Where the fold applies (css shows the title button), the focus must not stay on a line that is now hidden.
    if (focus && on && reopen && getComputedStyle(reopen).display !== "none") reopen.focus({ preventScroll: true });
  }
  // Anything else the visitor opens (a place, a lens, a mode, a listing) folds the strip to its title.
  let following = false; // a line is being followed: what it opens is the line's, not something else
  const foldAside = () => { if (open && !folded && !following) fold(true, { focus: false }); };
  function show() {
    open = true;
    folded = false;
    store(null);
    draw();
  }
  function hide() {
    open = false;
    store(CLOSED);
    unmark();
    sync();
  }

  el.addEventListener("click", (e) => {
    if (e.target.closest(".st-close")) return hide();
    if (e.target.closest(".st-reopen")) return fold(!folded);
    const chip = e.target.closest(".st-chip");
    if (!chip) return;
    following = true;
    try { go(stories[+chip.dataset.k]); } finally { following = false; }
    fold(true);
  });
  onLangChange(() => { if (open) draw(); });
  app.on("mode", sync);
  app.on("mode", foldAside);
  app.on("select", foldAside);
  app.on("lens", foldAside);
  document.addEventListener("click", (e) => { if (e.target.closest?.("[data-list], #btn-lenses, #btn-maplayers, #search-input")) foldAside(); });
  // Another lens takes the map: the two outlines belong to the story's lens.
  app.on("lens", (lens) => { if (marked && lens !== markedLens) unmark(); });
  // The strip is drawn once, when the lens file and its three files are in (77 KB compressed, fetched only while it
  // is wanted), so the lines do not shuffle as they arrive.
  let loading = null;
  // districts.json is here for one thing, the name of a city's speciality; cities that carry it need no such file.
  const needsDistricts = !cities.some((c) => c.speciality !== undefined);
  const load = () => (loading ??= Promise.all([app.loadData("wonders"), app.loadData("counties"), needsDistricts ? app.loadData("districts") : null, app.loadData("lenses"), app.loadData("flows")]).then(([w, c, d, , f]) => {
    wonders = w;
    counties = c;
    districts = d;
    flows = f;
  }, () => {}));
  const draw = () => load().then(() => { if (open) { render(); sync(); } });

  if (!linked && stored() !== CLOSED) {
    open = true;
    draw();
  }
  return { show, hide, get isOpen() { return open && !el.hidden; } };
}
