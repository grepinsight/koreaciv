// How a place is named on screen. Every place in the data (a 시도, a 시군구, a 일반구, a city, a subway station, line
// or system) carries `name` (Korean) and `name_en`. Nothing else decides which one a reader sees: the map, the
// panels, the lists, the search and the share image all ask here. web/dev/names.check.mjs fails the lint when
// another module reads `name_en` for display.
//   placeName(p)   the name in the interface language: "Suwon" in English, "수원" in Korean
//   placeAlt(p)    in English, the Korean original to print beside it where there is room; "" otherwise
//   placeHtml(p)   both as markup: Suwon <span class="alt-name" lang="ko">수원</span>
//   stateShort(s)  a 시도 in its short form: "Gyeonggi", "경기"
//   cityFull(c)    a city with its 시도: "Suwon, Gyeonggi-do", "경기도 수원시"
//   placeLine(county, state)  a hex's line: "Suwon-si, Gyeonggi-do", "경기도 수원시"
//   countyLine(county)  a 시군구 inside a sentence: "대구 군위군"; "Gunwi-gun", or "Jung-gu, Daegu" when the name is shared
//   areaLine(...)  a 시군구 with its 시도, from a station's codes: "Saha-gu, Busan", "부산 사하구"
import { getLang } from "./i18n.js";
import { esc } from "./format.js";

const english = () => getLang() === "en";

/** The name in the interface language. A place with no English name keeps its Korean one. */
export const placeName = (p) => (english() && p?.name_en ? p.name_en : p?.name ?? "");

/** In English, the Korean name of a place that is shown under its English one; "" in Korean or when they are equal. */
export const placeAlt = (p) => (english() && p?.name_en && p.name && p.name_en !== p.name ? p.name : "");

/** Both names as the data files' bilingual form, for a title that L() reads later. */
export const placeLabel = (p) => ({ ko: p.name, en: p.name_en || p.name });

/** The name, followed in English by the Korean original set small, for a title or a row with room for both. */
export function placeHtml(p) {
  const alt = placeAlt(p);
  return `${esc(placeName(p))}${alt ? ` <span class="alt-name" lang="ko">${esc(alt)}</span>` : ""}`;
}

// The three provinces that are split north and south contract the way Korean does (충청북도 → 충북): the first
// syllable of the region, then the direction.
const SPLIT_REGION = { Chungcheong: "Chung", Jeolla: "Jeon", Gyeongsang: "Gyeong" }; // i18n-ok: romanised syllables, not interface text
const UNIT_SUFFIX = / (?:Special Self-Governing (?:Province|City)|Metropolitan City|Special City|State|Province)$|-(?:do|si)$/;

/**
 * A 시도's English name cut to what fits on the map: the unit word goes ("-do", "State", "Special Self-Governing
 * Province", "Metropolitan City"), and a north or south province contracts (Chungcheongbuk → Chungbuk).
 */
export function shortStateName(nameEn) {
  const base = String(nameEn ?? "").replace(UNIT_SUFFIX, "");
  const m = /^(Chungcheong|Jeolla|Gyeongsang)(buk|nam)$/.exec(base);
  return m ? SPLIT_REGION[m[1]] + m[2] : base;
}

/** A 시도 in its short form: 경기, or Gyeonggi. */
export const stateShort = (st) => (english() && st?.name_en ? shortStateName(st.name_en) : st?.abbr || st?.name || "");

// world.json's 시도 and 시군구, for the lines that name a place by its codes (a station's 시군구, a city's 시도).
let stateByAbbr = new Map(), stateByFips = new Map(), countyByCode = new Map(), sharedCountyNames = new Set();
export function registerPlaces({ states = [], counties = [], general_gu = [] } = {}) {
  stateByAbbr = new Map(states.map((s) => [s.abbr, s]));
  stateByFips = new Map(states.map((s) => [s.fips, s]));
  countyByCode = new Map([...general_gu.map((g) => [g.code, g]), ...counties.map((c) => [c.geoid, c])]);
  const seen = new Set();
  sharedCountyNames = new Set(counties.filter((c) => seen.size === seen.add(c.name).size).map((c) => c.name));
}
export const stateOf = (abbr) => stateByAbbr.get(abbr) ?? null;
/** The 시군구 or 일반구 with that code, from world.json. */
export const countyOf = (code) => countyByCode.get(code) ?? null;
/** Short names of the 시도 a city lies in, from their Korean short names: "Gyeonggi–Chungnam". */
export const statesShort = (abbrs) => (abbrs || []).map((a) => stateShort(stateOf(a) || { abbr: a })).join("–");

/** A city with its 시도. Korean has the data's own line (경기도 수원시); English builds "Suwon, Gyeonggi-do". */
export function cityFull(city) {
  if (!english() || !city?.name_en) return city?.full || city?.name || "";
  const st = stateOf(city.states?.[0]);
  return st?.name_en && st.name_en !== city.name_en ? `${city.name_en}, ${st.name_en}` : city.name_en;
}

/**
 * A 시군구 named by its code with its 시도 named by its short Korean name, as a station or a site carries them.
 * `fallback` is the data's own Korean line, used in Korean and whenever a code is unknown.
 */
export function areaLine({ county, state, fallback = "" }) {
  if (!english()) return fallback;
  const c = countyByCode.get(county), s = stateOf(state);
  const parts = [c?.name_en, s?.name_en && shortStateName(s.name_en)].filter(Boolean);
  return parts.length ? parts.join(", ") : fallback;
}

/** The line under a hex: the larger unit first in Korean (경기도 수원시), the smaller first in English. */
export function placeLine(county, state) {
  const parts = [state, county].map((p) => (p ? placeName(p) : "")).filter(Boolean);
  return english() ? parts.reverse().join(", ") : parts.join(" ");
}

/** A 시군구 inside a sentence. Six are called 중구, so a shared name carries its 시도; Korean always does. */
export function countyLine(county) {
  const st = stateByFips.get(county?.state_fips);
  if (!english()) return `${st?.abbr ?? ""} ${county?.name ?? ""}`.trim();
  return sharedCountyNames.has(county.name) && st?.name_en ? `${placeName(county)}, ${shortStateName(st.name_en)}` : placeName(county);
}
