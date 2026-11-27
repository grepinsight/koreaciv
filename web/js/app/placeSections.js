// Extra sections of a place's panels, supplied by extensions: the subway and migration sections today. A provider
// answers for a city or a 시도 with the section's HTML, or "" when it has nothing to say about that place (the
// section is then left out: no heading, no row of dashes). The quick panel (ui/cityPanel.js, ui/statePanel.js) gets
// them appended here; the City View asks renderSections() for its own dock.
//
//   registerPlaceSection({key, order, title() → text, icon, city(city) → html | Promise, state(info) → html | Promise})
//   info = {index, abbr, fips, name}: the 시도 as world.json names it
import { icon } from "../ui/icon.js";
import { esc } from "../format.js";

const providers = [];
const changed = new Set();

export function registerPlaceSection(p) {
  const k = providers.findIndex((x) => x.key === p.key);
  if (k >= 0) providers.splice(k, 1);
  providers.push(p);
  providers.sort((a, b) => (a.order ?? 0) - (b.order ?? 0));
  for (const fn of changed) fn();
}

/** [{key, title, icon, html}] for the providers that have something for this place, in order. */
export async function sectionsFor(kind, place) {
  const out = await Promise.all(providers.map(async (p) => {
    try {
      const html = typeof p[kind] === "function" ? await p[kind](place) : "";
      return html ? { key: p.key, title: p.title(), icon: p.icon, html } : null;
    } catch (err) {
      console.error(`place section "${p.key}" failed`, err);
      return null;
    }
  }));
  return out.filter(Boolean);
}

/**
 * Keeps the quick panel's extension sections in place: whenever the panel is filled (a selection, a language
 * change, a re-render), the sections for the selected place are added before its footer, once the footer is near
 * the part of the panel on screen.
 */
export function installPanelSections(app) {
  const panel = app.panels.element;
  if (!panel || typeof MutationObserver !== "function") return;
  let seq = 0;
  async function fill() {
    const foot = panel.querySelector(".cp-foot");
    if (panel.hidden || !foot || panel.querySelector("[data-ext-sec]")) return;
    const city = app.state.selectedCity, sIdx = app.state.selectedState;
    const kind = panel.dataset.kind;
    const info = sIdx != null ? { index: sIdx, ...app.w.raw.states[sIdx] } : null;
    const place = kind === "city" ? city : kind === "state" ? info : null;
    if (!place) return;
    const mine = ++seq;
    const list = await sectionsFor(kind, place);
    const now = panel.querySelector(".cp-foot");
    if (mine !== seq || !now || panel.hidden || panel.querySelector("[data-ext-sec]")) return;
    if ((kind === "city" ? app.state.selectedCity : app.state.selectedState) !== (kind === "city" ? city : sIdx)) return;
    for (const s of list) {
      const sec = document.createElement("section");
      sec.className = "cp-section mv-sec";
      sec.dataset.sec = s.key;
      sec.dataset.extSec = s.key;
      sec.innerHTML = `<h3>${icon(s.icon, "•", { size: 14 })}${esc(s.title)}</h3>${s.html}`;
      now.before(sec);
    }
  }
  // The sections stand at the foot of the panel and their files are large (the subway's is 350 kB, and for most
  // cities it only says there is no station). They are asked for when the foot comes near the visible part of the
  // panel, not when the panel opens: a glance at a city's numbers fetches nothing.
  const near = typeof IntersectionObserver === "function"
    ? new IntersectionObserver((entries) => { if (entries.some((e) => e.isIntersecting)) fill(); }, { root: panel, rootMargin: "0px 0px 240px 0px" })
    : null;
  const arm = () => {
    const foot = panel.querySelector(".cp-foot");
    if (!foot || panel.hidden) return;
    if (!near) return void fill();
    near.disconnect();
    near.observe(foot);
  };
  new MutationObserver(arm).observe(panel, { childList: true });
  changed.add(() => { panel.querySelectorAll("[data-ext-sec]").forEach((el) => el.remove()); arm(); });
  arm();
}
