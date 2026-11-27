// The interface in two languages. Three things live here:
//   t(key, params)  an interface string from the dictionaries in i18n/<area>.js ("topbar.share")
//   L(value)        text from a data file, which is a plain string or {en, ko}
//   localize(tree)  makes every {en, ko} in a parsed data file read as the current language's string
// plus the current language, how it is chosen, and a change event. Nothing here touches the DOM at import, so the
// tests under web/dev load it with plain node.
import advisors from "./i18n/advisors.js";
import almanac from "./i18n/almanac.js";
import city from "./i18n/city.js";
import common from "./i18n/common.js";
import flows from "./i18n/flows.js";
import help from "./i18n/help.js";
import layers from "./i18n/layers.js";
import lenses from "./i18n/lenses.js";
import list from "./i18n/list.js";
import map from "./i18n/map.js";
import panel from "./i18n/panel.js";
import report from "./i18n/report.js";
import search from "./i18n/search.js";
import share from "./i18n/share.js";
import start from "./i18n/start.js";
import topbar from "./i18n/topbar.js";
import transit from "./i18n/transit.js";

export const LANGS = ["ko", "en"];
export const AREAS = { advisors, almanac, city, common, flows, help, layers, lenses, list, map, panel, report, search, share, start, topbar, transit };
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

/**
 * The string for `key` ("area.id") in the current language. {name} takes params.name; {n|one|other} picks a word by
 * whether params.n is 1, for English plurals. A key missing from the current language reads from English; a key in
 * neither comes back as the key itself, so the gap is visible on screen.
 */
export function t(key, params) {
  const s = lookup(key, lang) ?? lookup(key, "en") ?? key;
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

/** "서울 (Seoul)" in English when the place has an English name and there is room for it; the Korean name otherwise. */
export function placeName(place, { both = true } = {}) {
  const name = place?.name ?? "";
  const en = place?.name_en;
  return both && lang === "en" && en && en !== name ? `${name} (${en})` : name;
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
  for (const el of root.querySelectorAll("[data-i18n]")) el.textContent = t(el.dataset.i18n);
  for (const attr of ["title", "aria-label", "placeholder"]) {
    for (const el of root.querySelectorAll(`[data-i18n-${attr}]`)) el.setAttribute(attr, t(el.getAttribute(`data-i18n-${attr}`)));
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
