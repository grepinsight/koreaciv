// Which country this build draws, in one place: its names, the words for its administrative units, and how a place
// line is ordered. The interface is English; place names and unit names are Korean, because no English word fits
// them (서울특별시 is not a province, a 구 is not a county).

export const PRODUCT = "koreaciv";
export const TAGLINE = "South Korea as a strategy game";

export const NATION = { name: "South Korea", short: "Korea", abbr: "KR" };

/** world.json `states` are the 17 시도; `counties` are the 시군구. The plural is the same word. */
export const TERMS = { state: "시도", states: "시도", county: "시군구", counties: "시군구" };

/** The capital when cities.json does not flag one: 서울. */
export const CAPITAL_CITY_ID = "11000";

/** "경기도 수원시": the larger unit first, no comma. */
export const placeLine = (county, state) => [state, county].filter(Boolean).join(" ");

/** The fork's origin, credited wherever the app describes itself. */
export const CREDIT = "A fork of usaciv by Andrej Karpathy (MIT)";
