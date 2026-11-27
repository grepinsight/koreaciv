// Which country this build draws, in one place: its names, the words for its administrative units, and how a place
// line is ordered. The words themselves are in i18n/common.js; each property here reads the current language's.
// Place names and unit names are Korean in both languages, because no English word fits them (서울특별시 is not a
// province, a 구 is not a county).
import { t } from "./i18n.js";

export const PRODUCT = "koreaciv";

const words = (map) => Object.defineProperties({}, Object.fromEntries(
  Object.entries(map).map(([k, key]) => [k, { get: () => t(key), enumerable: true }]),
));

/** name: the country; short: how a comparison names it ("Korea +0.1%"); abbr: the same in a tight row. */
export const NATION = words({ name: "common.nation", short: "common.nation_short", abbr: "common.nation_abbr" });

/** world.json `states` are the 17 시도; `counties` are the 시군구. The plural is the same word. */
export const TERMS = words({ state: "common.term_state", states: "common.term_state", county: "common.term_county", counties: "common.term_county" });

/** The capital when cities.json does not flag one: 서울. */
export const CAPITAL_CITY_ID = "11000";

/** "경기도 수원시": the larger unit first, no comma. */
export const placeLine = (county, state) => [state, county].filter(Boolean).join(" ");
