// Top-bar search over cities, 시도, the 구 and 군 inside the metropolitan cities and the 일반구 of the larger 시:
// prefix matches first, then word-prefix, then substring; ties by population, a 구 after the cities and by its
// city's size (searchText.js builds the entries and ranks them).
// A query of bare consonants ("ㅅㅇ") matches by the first consonant of each syllable (초성 search).
import { esc, popShort } from "../format.js";
import { icon } from "../ui/icon.js";
import { t, onLangChange } from "../i18n.js";
import { cityFull, placeAlt, placeName } from "../place.js";
import { searchEntries, searchRank } from "./searchText.js";

const MAX = 8;

/**
 * opts: {cities, states (the 시도: list of {name, abbr, population?}), counties (the 구 and 군 of the metropolitan
 * cities: list of {index into world.json counties, name, name_en, city}), districts (the 일반구: list of {name,
 * name_en, cell, city}), onPick({kind:'city'|'state'|'county'|'gu', city?, index?, cell?, place?})}
 */
export function initSearch(opts) {
  const input = document.getElementById("search-input");
  const box = document.getElementById("search-results");
  if (!input || !box) return { focus() {}, close() {}, get isOpen() { return false; } };
  // The full placeholder only fits the wide search box; narrower ones say just "Search".
  const narrow = matchMedia("(max-width: 1120px)");
  const setPlaceholder = () => (input.placeholder = t(narrow.matches ? "search.placeholder_short" : "search.placeholder"));
  setPlaceholder();
  narrow.addEventListener?.("change", setPlaceholder);

  const entries = searchEntries(opts);

  let results = [];
  let sel = -1;
  const query = (raw) => searchRank(entries, raw, MAX);

  function position() {
    const r = input.getBoundingClientRect();
    const width = Math.min(Math.max(r.width, 320), window.innerWidth - 16);
    box.style.top = r.bottom + 6 + "px";
    box.style.left = Math.max(8, Math.min(window.innerWidth - width - 8, r.left)) + "px";
    box.style.width = width + "px";
  }

  function render() {
    if (!results.length) {
      box.innerHTML = input.value.trim() ? `<div class="sr-empty">${t("search.empty", { q: esc(input.value.trim()) })}</div>` : "";
      box.hidden = !input.value.trim();
      input.setAttribute("aria-expanded", String(!box.hidden));
      input.removeAttribute("aria-activedescendant");
      if (!box.hidden) position();
      return;
    }
    box.innerHTML = results
      .map((e, i) => `<div class="sr-item ${i === sel ? "sel" : ""}" role="option" id="sr-${i}" aria-selected="${i === sel}" data-i="${i}">
        <span class="sr-ic">${e.kind === "state" ? icon("terrain", "🗺️", { size: 16 }) : icon("pop", "🏙️", { size: 16 })}</span>
        <span class="sr-main"><b>${esc(title(e))}</b><span class="sr-sub">${esc(kindLine(e))}${koreanLine(e) ? ` <span class="alt-name" lang="ko">${esc(koreanLine(e))}</span>` : ""}</span></span>
        <span class="sr-pop">${e.pop ? popShort(e.pop) : ""}</span></div>`)
      .join("");
    box.hidden = false;
    input.setAttribute("aria-expanded", "true");
    if (sel >= 0) input.setAttribute("aria-activedescendant", `sr-${sel}`);
    else input.removeAttribute("aria-activedescendant");
    position();
  }

  // A 일반구 is named with its 시 ("분당구, 성남시"): 포항 and 창원 have a 남구 or a 북구 too.
  const cityUnit = (c) => (placeAlt(c) ? placeName(c) : (c.full || c.name).split(" ").at(-1));
  const title = (e) => (e.kind === "gu" ? t("search.gu_title", { gu: placeName(e.place), city: cityUnit(e.city) }) : placeName(e.place));
  // Under the name: what kind of place it is, and for a 구 the city it belongs to. In English the Korean name
  // follows, for a visitor who goes on to search a Korean site.
  const kindLine = (e) => (e.kind === "state" ? t("search.kind_state")
    : e.kind === "county" || e.kind === "gu" ? t("search.county_of", { city: placeAlt(e.city) ? placeName(e.city) : e.city.full || e.city.name })
      : cityFull(e.city));
  const koreanLine = (e) => (!placeAlt(e.place) ? "" : e.kind === "city" ? e.city.full || e.city.name
    : e.kind === "state" ? e.place.name : `${e.city.full || e.city.name} ${e.place.name}`);

  function choose(i) {
    const e = results[i];
    if (!e) return;
    close();
    input.value = "";
    input.blur();
    opts.onPick(e.kind === "state" ? { kind: "state", index: e.index } : { kind: e.kind, city: e.city, index: e.index, cell: e.cell, place: e.place });
  }

  function close() {
    box.hidden = true;
    results = [];
    sel = -1;
    input.setAttribute("aria-expanded", "false");
    input.removeAttribute("aria-activedescendant");
  }

  input.addEventListener("input", () => {
    results = query(input.value);
    sel = results.length ? 0 : -1;
    render();
  });
  input.addEventListener("focus", () => {
    if (input.value.trim()) {
      results = query(input.value);
      sel = results.length ? 0 : -1;
      render();
    }
  });
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!results.length) return;
      sel = (sel + (e.key === "ArrowDown" ? 1 : -1) + results.length) % results.length;
      render();
      box.querySelector(".sel")?.scrollIntoView({ block: "nearest" });
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (results.length) choose(Math.max(0, sel));
    } else if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      if (!box.hidden && input.value) { input.value = ""; close(); }
      else { close(); input.blur(); }
    }
  });
  input.addEventListener("blur", () => setTimeout(() => {
    if (document.activeElement !== input) close();
  }, 150));
  box.addEventListener("pointerdown", (e) => e.preventDefault()); // keep focus in the input
  box.addEventListener("click", (e) => {
    const it = e.target.closest(".sr-item");
    if (it) choose(+it.dataset.i);
  });
  box.addEventListener("pointermove", (e) => {
    const it = e.target.closest(".sr-item");
    if (it && +it.dataset.i !== sel) {
      sel = +it.dataset.i;
      box.querySelectorAll(".sr-item").forEach((x, i) => {
        x.classList.toggle("sel", i === sel);
        x.setAttribute("aria-selected", String(i === sel));
      });
    }
  });
  window.addEventListener("resize", () => !box.hidden && position());
  onLangChange(() => {
    setPlaceholder();
    if (!box.hidden) render();
  });

  return {
    focus() {
      input.focus();
      input.select();
    },
    close() {
      close();
      input.blur();
    },
    query,
    get isOpen() { return document.activeElement === input || !box.hidden; },
  };
}
