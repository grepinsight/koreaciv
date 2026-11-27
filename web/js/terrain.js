// Terrain tables. world.json v2 ships its own `tables` (water / relief / cover); these are the fallbacks used
// when a field is missing, and the v1 `terrain` codes, which are translated into the v2 arrays.
import { parseHex } from "./color.js";
import { t, hasKey } from "./i18n.js";

// v1 terrain codes (pipeline/build/world.py before v2), indexed by code. Only used to derive water/relief from old files.
export const V1_TERRAIN = [{ water: 1 }, { water: 2 }, { water: 3 }, {}, {}, {}, {}, { relief: 1 }, { relief: 2 }, { relief: 3 }];

// The fallback rows. Their names and rules are in i18n/map.js under "terrain_<word>" and "terrain_<word>_rule".
const row = (id, word, extra = {}) => Object.defineProperties({ id, ...extra }, {
  name: { get: () => t(`map.terrain_${word}`), enumerable: true, configurable: true },
  ...(hasKey(`map.terrain_${word}_rule`) ? { rule: { get: () => t(`map.terrain_${word}_rule`), enumerable: true, configurable: true } } : {}),
});

export const DEFAULT_TABLES = {
  water: [
    row(0, "land"),
    row(1, "ocean", { color: "#1b4266" }),
    row(2, "coast", { color: "#2d6d97" }),
    row(3, "lake", { color: "#3a80b0" }),
  ],
  relief: [row(0, "flat"), row(1, "hills"), row(2, "mountains"), row(3, "peaks")],
  cover: [
    row(0, "unknown", { key: "none" }),
    row(1, "deciduous", { key: "forest_deciduous", color: "#4f7a35" }),
    row(2, "evergreen", { key: "forest_evergreen", color: "#2f5a3a" }),
    row(3, "mixed", { key: "forest_mixed", color: "#43703f" }),
    row(4, "scrub", { key: "scrub", color: "#c9b07a" }),
    row(5, "grassland", { key: "grassland", color: "#a9b35a" }),
    row(6, "pasture", { key: "pasture", color: "#8fb04e" }),
    row(7, "cropland", { key: "cropland", color: "#c2b84e" }),
    row(8, "wetland", { key: "wetland", color: "#4f8a6e" }),
    row(9, "urban", { key: "urban", color: "#8a8378" }),
    row(10, "barren", { key: "barren", color: "#bfae95" }),
    row(11, "ice", { key: "ice", color: "#e8eef2" }),
  ],
};

// Cover ids (fixed by the data contract).
export const COVER = {
  NONE: 0, DECIDUOUS: 1, EVERGREEN: 2, MIXED: 3, SCRUB: 4, GRASS: 5, PASTURE: 6, CROP: 7, WETLAND: 8, URBAN: 9,
  BARREN: 10, ICE: 11,
};

// Merge the file's tables over the defaults (by id), so a missing colour or name never breaks rendering. Property
// descriptors are merged, not values: a name that follows the language (i18n.js localize) keeps following it.
const describe = Object.getOwnPropertyDescriptors;
export function resolveTables(tables) {
  const out = {};
  for (const key of ["water", "relief", "cover"]) {
    const byId = new Map(DEFAULT_TABLES[key].map((d) => [d.id, d]));
    for (const row of tables?.[key] || []) byId.set(row.id, Object.defineProperties({}, { ...describe(byId.get(row.id) || {}), ...describe(row) }));
    out[key] = [...byId.values()].sort((a, b) => a.id - b.id);
  }
  return out;
}

// Elevation colour ramp for land without land-cover data (Canada, Mexico, v1 files).
const ELEV_STOPS = [
  [-100, "#5d8a39"], [250, "#7c9744"], [700, "#a39c58"], [1400, "#b09366"], [2200, "#9a8068"], [3000, "#8c8078"],
  [3800, "#d8dde0"],
].map(([e, c]) => [e, parseHex(c)]);

export function elevColor(elev) {
  if (elev <= ELEV_STOPS[0][0]) return ELEV_STOPS[0][1];
  for (let k = 1; k < ELEV_STOPS.length; k++) {
    const [e1, c1] = ELEV_STOPS[k];
    if (elev <= e1) {
      const [e0, c0] = ELEV_STOPS[k - 1];
      const t = (elev - e0) / (e1 - e0);
      return [c0[0] + (c1[0] - c0[0]) * t, c0[1] + (c1[1] - c0[1]) * t, c0[2] + (c1[2] - c0[2]) * t];
    }
  }
  return ELEV_STOPS[ELEV_STOPS.length - 1][1];
}

export const OCEAN_DEEP = parseHex("#0d2a47");
export const OCEAN_DEEP_CSS = "#0d2a47";
