// The interface in two languages. Three things live here:
//   t(key, params)  an interface string from the dictionaries in i18n/<area>.js ("topbar.share")
//   L(value)        text from a data file, which is a plain string or {en, ko}
//   localize(tree)  makes every {en, ko} in a parsed data file read as the current language's string
// plus the current language, how it is chosen, and a change event. Nothing here touches the DOM at import, so the
// tests under web/dev load it with plain node (and await loadAreas(...AREA_NAMES) to read every dictionary).
import common from "./i18n/common.js";
import layers from "./i18n/layers.js";
import lenses from "./i18n/lenses.js";
import map from "./i18n/map.js";
import panel from "./i18n/panel.js";
import search from "./i18n/search.js";
import start from "./i18n/start.js";
import topbar from "./i18n/topbar.js";

export const LANGS = ["ko", "en"];
// The dictionaries the first screen is written from. The others arrive with the feature that speaks them
// (loadAreas, lazy): the advisors' alone is as large as these eight together.
export const AREAS = { common, layers, lenses, map, panel, search, start, topbar };
const LAZY_AREAS = {
  advisors: () => import("./i18n/advisors.js"),
  almanac: () => import("./i18n/almanac.js"),
  city: () => import("./i18n/city.js"),
  flows: () => import("./i18n/flows.js"),
  help: () => import("./i18n/help.js"),
  list: () => import("./i18n/list.js"),
  report: () => import("./i18n/report.js"),
  share: () => import("./i18n/share.js"),
  transit: () => import("./i18n/transit.js"),
};
export const AREA_NAMES = [...Object.keys(AREAS), ...Object.keys(LAZY_AREAS)].sort();
const areaLoads = new Map(); // name → Promise

/** Resolves once every named dictionary is in. A feature awaits its own before it renders a word. */
export function loadAreas(...names) {
  return Promise.all(names.map((name) => {
    if (AREAS[name]) return null;
    if (!LAZY_AREAS[name]) return Promise.reject(new Error(`i18n: no dictionary "${name}"`));
    if (!areaLoads.has(name)) {
      areaLoads.set(name, LAZY_AREAS[name]().then((m) => {
        AREAS[name] = m.default;
        // index.html names some of these in data-i18n attributes (the labels of dialogs that are still closed).
        if (typeof document !== "undefined") applyDom(document);
      }));
    }
    return areaLoads.get(name);
  }));
}

/**
 * A module that loads when it is first asked for, together with the dictionaries it speaks:
 *   const pedia = lazy(() => import("./ui/pedia.js"), ["almanac"]);  ...  const m = await pedia();
 * web/dev/imports.check.mjs checks that the list names every area the module and its imports use.
 */
export function lazy(load, areas = []) {
  let p = null;
  return () => (p ??= Promise.all([load(), loadAreas(...areas)]).then(([m]) => m, (err) => { p = null; throw err; }));
}
export const STORAGE_KEY = "koreaciv.lang";

let lang = "en";
const listeners = new Set();

export const getLang = () => lang;
export const isLang = (v) => LANGS.includes(v);

/**
 * The language to start in: ?lang= in the address, then the saved choice, then the browser's list (Korean when any
 * entry starts with "ko"), then English.
 */
export function detectLang({ search = "", stored = null, languages = [] } = {}) {
  const fromUrl = new URLSearchParams(search).get("lang");
  if (isLang(fromUrl)) return fromUrl;
  if (isLang(stored)) return stored;
  return (languages || []).some((l) => String(l).toLowerCase().startsWith("ko")) ? "ko" : "en";
}

/** Sets the language and tells every listener. Returns true when it changed. */
export function setLang(next) {
  if (!isLang(next) || next === lang) return false;
  lang = next;
  for (const fn of [...listeners]) fn(lang);
  return true;
}

/** fn(lang) runs after each change. Returns the function that removes it. */
export function onLangChange(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

const HOLE = /\{(\w+)(?:\|([^|}]*)\|([^}]*))?\}/g;

/**
 * The names a template substitutes, sorted: "{n} {n|city|cities} in {name}" → ["n", "name"]. A name used only to pick
 * a plural form ("{n|is|are}") is not listed: Korean has one form and needs no such hole.
 */
export const templateParams = (s) => [...new Set([...String(s).matchAll(HOLE)].filter((m) => m[3] === undefined).map((m) => m[1]))].sort();

function lookup(key, l) {
  const dot = key.indexOf(".");
  return AREAS[key.slice(0, dot)]?.[l]?.[key.slice(dot + 1)];
}

const warned = new Set();
/** True when the key's dictionary has not arrived: the caller rendered before awaiting loadAreas(). */
function areaMissing(key) {
  const area = key.slice(0, key.indexOf("."));
  if (AREAS[area] || !LAZY_AREAS[area]) return false;
  if (!warned.has(area)) {
    warned.add(area);
    console.warn(`i18n: "${key}" was asked for before the "${area}" dictionary loaded`);
  }
  return true;
}

/**
 * The string for `key` ("area.id") in the current language. {name} takes params.name; {n|one|other} picks a word by
 * whether params.n is 1, for English plurals. A key missing from the current language reads from English; a key in
 * neither comes back as the key itself, so the gap is visible on screen. A key whose dictionary is still on its way
 * reads as "" (and warns once in the console): a raw key never reaches a visitor.
 */
export function t(key, params) {
  const s = lookup(key, lang) ?? lookup(key, "en") ?? (areaMissing(key) ? "" : key);
  if (!params) return s;
  const out = s.replace(HOLE, (whole, name, one, other) => {
    if (!(name in params)) return whole;
    if (other !== undefined) return Number(params[name]) === 1 ? one : other;
    return String(params[name]);
  });
  return lang === "ko" ? out.replace(COUNTER_AFTER_UNIT, "$1 ") : out;
}

// Korean spacing: a counter word stands apart from 만, 억 or 조 ("5,112만 명") and joins a bare number ("8,500명").
// Templates write "{n}명"; which case applies depends on the number that fills it.
const COUNTER_AFTER_UNIT = /(\d[만억조])(?=[명개곳칸편톤])/g;

/** True when `key` has a string in English (for ids that come from data and may have no entry). */
export const hasKey = (key) => lookup(key, "en") !== undefined;

const isText = (v) => typeof v === "string";
/** True for the data files' bilingual form: an object whose only keys are `en` and `ko`, holding strings. */
export function isBilingual(v) {
  if (v === null || typeof v !== "object" || Array.isArray(v)) return false;
  const keys = Object.keys(v);
  return keys.length > 0 && keys.length <= 2 && keys.every((k) => (k === "en" || k === "ko") && isText(v[k]));
}

/** Text from a data file: a string as it is, {en, ko} in the current language (then English, Korean, ""). */
export function L(value) {
  if (value == null) return "";
  if (isBilingual(value)) return value[lang] ?? value.en ?? value.ko ?? "";
  return isText(value) ? value : String(value);
}

// A list of numbers (a lens's values, a grid) holds no text; looking at its first entries is enough to skip it.
const isNumeric = (a) => a.length > 0 && typeof (a[0] ?? a[1] ?? a[2]) === "number";

/**
 * Replaces every {en, ko} inside a parsed data file with a property that reads L() of it, in place, and returns the
 * tree. Called once where a file is loaded, so no code downstream can meet the object form, and a field the pipeline
 * turns bilingual later needs no change here. The text follows the language without reloading the file.
 */
export function localize(tree) {
  if (tree === null || typeof tree !== "object") return tree;
  if (Array.isArray(tree) && isNumeric(tree)) return tree;
  for (const key of Object.keys(tree)) {
    const v = tree[key];
    if (v === null || typeof v !== "object") continue;
    if (isBilingual(v)) Object.defineProperty(tree, key, { get: () => L(v), enumerable: true, configurable: true });
    else localize(v);
  }
  return tree;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
/** "2025년 12월" or "Dec 2025". `month` is 1 to 12; without it, "2025년" or "2025". */
export function yearMonth(year, month) {
  if (lang === "ko") return month ? `${year}년 ${month}월` : `${year}년`;
  return month ? `${MONTHS[month - 1]} ${year}` : String(year);
}

/**
 * Fills the page's own markup: data-i18n="key" sets the element's text, data-i18n-<attr>="key" sets that attribute
 * (title, aria-label, placeholder). Run at start and after each language change.
 */
export function applyDom(root) {
  const here = (key) => !!AREAS[key.slice(0, key.indexOf("."))]; // a dictionary still on its way fills in when it lands
  for (const el of root.querySelectorAll("[data-i18n]")) if (here(el.dataset.i18n)) el.textContent = t(el.dataset.i18n);
  for (const attr of ["title", "aria-label", "placeholder"]) {
    for (const el of root.querySelectorAll(`[data-i18n-${attr}]`)) {
      const key = el.getAttribute(`data-i18n-${attr}`);
      if (here(key)) el.setAttribute(attr, t(key));
    }
  }
}

/**
 * Browser start-up: picks the language, keeps <html lang> in step, and returns choose(lang), which the switch calls.
 * A choice is saved, and written to ?lang= when the address already names a language, so a reload keeps it.
 */
export function initLang(win = window) {
  const read = () => { try { return win.localStorage.getItem(STORAGE_KEY); } catch { return null; } };
  const doc = win.document;
  lang = detectLang({ search: win.location.search, stored: read(), languages: win.navigator.languages || [win.navigator.language] });
  doc.documentElement.lang = lang;
  onLangChange((l) => { doc.documentElement.lang = l; });
  return function choose(next) {
    if (!setLang(next)) return;
    try { win.localStorage.setItem(STORAGE_KEY, next); } catch { /* private mode: the choice lasts for this visit */ }
    const url = new URL(win.location.href);
    if (url.searchParams.has("lang")) {
      url.searchParams.set("lang", next);
      try { win.history.replaceState(win.history.state, "", url); } catch { /* sandboxed history */ }
    }
  };
}

/** The address of this view with the language named, for a link someone else opens. */
export function withLang(href) {
  const url = new URL(href);
  url.searchParams.set("lang", lang);
  return url.toString();
}
