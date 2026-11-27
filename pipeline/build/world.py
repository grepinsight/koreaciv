"""The map itself: hex grid, land/water, relief, land cover, 시도, 시군구, rivers.

Also saves interim "_world" (grid + projection + per-cell state/county/water/cover)
so the other builders can drop their data onto the same hexes.

Distances: the grid and every coordinate written out are in map units (25 per hex radius, see
core/geo.py). Real-world steps and thresholds are stated in km here and converted with units().
"""

from __future__ import annotations

import math
from collections import Counter

from ..core.admin import AdminIndex
from ..core.geo import DATA_WINDOW, HEX_RADIUS_KM, HEX_RADIUS_UNITS, Albers, MapProjection, Shape, ShapeIndex, units
from ..core.hexgrid import SQRT3, HexGrid
from ..core.store import load_interim, save_interim, write_web

REQUIRES = ["kr_boundaries", "natural_earth", "etopo", "modis_landcover", "osm_rivers"]
PRODUCES = ["_world", "world.json"]

# Sea (or foreign land) kept around South Korea's outermost points: 백령도 in the west, 독도 in the east,
# 마라도 in the south, the DMZ in the north. 50 km is about ten hexes: enough to frame 독도 and to show
# the North beyond the DMZ, without a grid that is mostly open sea.
MARGIN_KM = 50.0

# Cell owner codes (besides state index >= 0)
WATER, FOREIGN = -1, -2

# --- tables (written to world.json so the frontend and Almanac read one definition) ---------

LAND, OCEAN, COAST, LAKE = range(4)
TIDAL_SEA_SHARE = 0.5  # share of ETOPO samples below 0 m that keeps a sea-centred hex as water
COAST_DEPTH_M = -200
LAKE_WATER_SHARE = 0.5  # share of a hex's land-cover points that are open water for it to be a lake
WATER_TABLE = [
    {"id": LAND, "name": "Land", "rule": "At least 4 of the hex's 7 sample points (centre + 6) fall inside a 행정동 outline or a Natural Earth country outline, unless the centre is sea and the ETOPO 2022 mean is at or below sea level, or at least half its ETOPO samples are (tidal bays and flats such as 아산만 and 강화 stay water)."},
    {"id": OCEAN, "name": "Ocean", "color": "#1b4266", "rule": "Sea deeper than 200 m and not next to land."},
    {"id": COAST, "name": "Coast", "color": "#2d6d97", "rule": "Sea next to a land hex, or shallower than 200 m (ETOPO 2022 mean). The Yellow Sea and the Korea Strait are coast throughout; the East Sea drops to ocean within a few hexes."},
    {"id": LAKE, "name": "Lake", "color": "#3a80b0", "rule": "South Korean hex with no sea hex beside it where at least half of the MODIS land-cover points are open water: reservoirs and sea-dike lakes wide enough to fill a hex."},
]

# Islands that the sampling rule leaves as sea and that the map shows anyway, each as ONE land hex. A short
# named list on purpose: applied to every islet, the rule would speckle the sea with thousands of rocks.
# The point must lie inside the island's 행정동 outline; the hex takes that point's 시군구 and 시도.
NAMED_ISLANDS = [
    {"name": "독도", "lon": 131.8697, "lat": 37.2404, "area_km2": 0.19},  # 동도, the eastern of its two islets
]
NAMED_ISLAND_RULE = (
    "Exception, by name: " + ", ".join(f"{i['name']} ({i['area_km2']} km²)" for i in NAMED_ISLANDS) + " is given the one "
    "hex it stands in, as land of its own 시군구 and 시도, although it fills under 1% of that hex. The hex is drawn as "
    "barren rock and its elevation is the mean of its ETOPO samples above sea level."
)
NAMED_ISLAND_COVER = 10  # barren

WATER_NOTE = (
    "South Korea's coast is the outline of its 행정동 (2025-12-31); the North and Japan come from Natural Earth 1:10m. "
    "The two don't meet exactly along the DMZ: a sea hex whose ETOPO 2022 mean is above sea level (and under half of its "
    "samples below it) becomes land when at least 4 of its 6 neighbours are land, or when it touches both South Korean "
    "and foreign land; it takes the neighbours' majority owner. Islands smaller than about half a hex (12 km²) have no "
    "land hex of their own. " + NAMED_ISLAND_RULE + " Tidal bays and flats stay water when the hex centre is sea and its ETOPO "
    "mean is at or below sea level or at least half of its samples are. A sea hex's elevation is the mean of its ETOPO "
    "samples below sea level (its water depth)."
)

FLAT, HILLS, MOUNTAINS, PEAKS = range(4)
LAND_MIN_ALT_M = -100  # ETOPO samples below this inside a land hex are treated as sea floor
HILLS_STD_M, MOUNTAINS_STD_M = 35, 110
MOUNTAINS_MEAN_M, PEAKS_MAX_M = 800, 1400
RELIEF_TABLE = [
    {"id": FLAT, "name": "Flat", "rule": f"Elevation standard deviation inside the hex under {HILLS_STD_M} m."},
    {"id": HILLS, "name": "Hills", "rule": f"Elevation standard deviation ≥ {HILLS_STD_M} m."},
    {"id": MOUNTAINS, "name": "Mountains", "rule": f"Elevation standard deviation ≥ {MOUNTAINS_STD_M} m, or mean elevation ≥ {MOUNTAINS_MEAN_M} m."},
    {"id": PEAKS, "name": "Peaks", "rule": f"Highest elevation sample ≥ {PEAKS_MAX_M:,} m: the summits of about 1,500 m and more (한라산, 지리산, 설악산, 덕유산, 태백산, 오대산, 가리왕산)."},
]
RELIEF_NOTE = (
    "From ETOPO 2022 samples (30 arc-seconds apart, about 34 per hex) with altitude ≥ -100 m, so bays and sea floor "
    "don't count; all samples are used if none qualify. Thresholds are set for 3 km hexes: across South Korea's land "
    "hexes the median spread is 75 m. A hex whose lower 60% of samples is flat lowland (within 60 m, under 400 m) is "
    "eased one class, so basins such as 서울, 대구 and 춘천 read flat inside their rims. A sample every 30 arc-seconds "
    "misses the summit itself: sampled maxima run 70 to 140 m under surveyed heights. Water hexes are always flat."
)

URBAN_MIN_PCT = 30
# id, key, name, colour, NLCD codes, rule. Ids are fixed by docs/DATA_CONTRACTS.md. The land-cover source maps
# IGBP classes onto NLCD codes (sources/modis_landcover.py CROSSWALK); numbers in the rules are IGBP classes.
COVER = [
    (1, "forest_deciduous", "Deciduous forest", "#4f7a35", [41], "Forest is the largest group and deciduous forest (IGBP 4 broadleaf, 3 needleleaf) its largest type."),
    (2, "forest_evergreen", "Evergreen forest", "#2f5a3a", [42], "Forest is the largest group and evergreen forest (IGBP 1 needleleaf, 2 broadleaf) its largest type."),
    (3, "forest_mixed", "Mixed forest", "#43703f", [43], "Forest is the largest group and its largest type is mixed forest (IGBP 5) together with woody savanna (IGBP 8: 30 to 60% tree cover, in Korea hill forest broken up by fields and villages)."),
    (4, "scrub", "Scrub", "#c9b07a", [52], "Closed and open shrublands (IGBP 6, 7) are the largest group."),
    (5, "grassland", "Grassland", "#a9b35a", [71, 21], "Grasslands (IGBP 10) plus savannas (IGBP 9: 10 to 30% tree cover) are the largest group."),
    (6, "pasture", "Pasture", "#8fb04e", [81], "Never assigned: IGBP has no pasture class. The id is kept so cover ids stay fixed."),
    (7, "cropland", "Cropland", "#c2b84e", [82], "Croplands (IGBP 12) plus cropland/natural vegetation mosaics (IGBP 14) are the largest group. Rice paddy is not separated from dry fields."),
    (8, "wetland", "Wetland", "#4f8a6e", [90, 95], "Permanent wetlands (IGBP 11) are the largest group."),
    (9, "urban", "Urban", "#8a8378", [22, 23, 24], f"Urban and built-up land (IGBP 13) is ≥ {URBAN_MIN_PCT}% of the hex's land, whatever else is there."),
    (10, "barren", "Barren", "#bfae95", [31], "Barren land (IGBP 16) is the largest group."),
    (11, "ice", "Ice & snow", "#e8eef2", [12], "Permanent snow and ice (IGBP 15) is the largest group."),
]
COVER_NOTE = (
    "From MODIS MCD12Q1 2024 (IGBP classes, 15 arc-second pixels, about 460 m), sampled on a 0.5 km lattice inside each "
    "land hex (about 92 points). Water (IGBP 17) and unclassified pixels are ignored; shares are of the remaining land "
    "points, rounded to whole percent, and the urban threshold is applied to the rounded built-up share. Foreign hexes "
    "(North Korea, Japan) get a cover class so they read as terrain, but no shares. Each class lists its IGBP classes "
    "(igbp) and the NLCD codes the pipeline groups them under (nlcd)."
)
# Groups competing for the dominant cover (urban is decided by its threshold first).
GROUPS = {
    "forest": (41, 42, 43), "scrub": (52,), "grassland": (71, 21), "pasture": (81,), "cropland": (82,),
    "wetland": (90, 95), "barren": (31,), "ice": (12,),
}
FOREST_ID = {41: 1, 42: 2, 43: 3}
GROUP_ID = {"scrub": 4, "grassland": 5, "pasture": 6, "cropland": 7, "wetland": 8, "barren": 10, "ice": 11}
URBAN_ID = 9
PCT = {
    "forest": (41, 42, 43), "crop": (82,), "pasture": (81,), "grass": (71, 21), "shrub": (52,),
    "wetland": (90, 95), "developed": (22, 23, 24),
}
COVER_STEP_KM = 0.5
RIVER_VERTEX_KM = 0.5  # river vertices closer together than this are dropped
RIVER_MIN_PIECE_KM = 0.5


def classify_relief(mean: float, std: float, highest: float) -> int:
    if highest >= PEAKS_MAX_M:
        return PEAKS
    if std >= MOUNTAINS_STD_M or mean >= MOUNTAINS_MEAN_M:
        return MOUNTAINS
    if std >= HILLS_STD_M:
        return HILLS
    return FLAT


def is_valley_floor(samples: list) -> bool:
    """True when the lower 60% of a hex's land samples is flat lowland (within 60 m, under 400 m): the hex is mostly
    valley floor even if a range at its edge makes the whole hex's spread look hilly or mountainous."""
    if len(samples) < 6:
        return False
    v = sorted(samples)
    lo = v[: max(3, int(len(v) * 0.6))]
    return lo[-1] < 400 and lo[-1] - lo[0] < 60


def dominant_cover(counts: Counter, land: int) -> int:
    """Cover id for a hex from its class counts, keyed by NLCD code (land = points that are not water or no-data)."""
    if not land:
        return 0
    if round(100 * sum(counts[c] for c in (22, 23, 24)) / land) >= URBAN_MIN_PCT:  # same rounding as pct.developed
        return URBAN_ID
    best, best_n = None, 0
    for g, codes in GROUPS.items():  # dict order breaks ties
        n = sum(counts[c] for c in codes)
        if n > best_n:
            best, best_n = g, n
    if best is None:
        return 0  # only developed land below the urban threshold
    if best == "forest":
        return FOREST_ID[max((41, 42, 43), key=lambda c: counts[c])]
    return GROUP_ID[best]


def simplify(points: list[tuple[float, float]], min_dist: float) -> list[tuple[float, float]]:
    out = [points[0]]
    for p in points[1:-1]:
        if math.dist(p, out[-1]) >= min_dist:
            out.append(p)
    out.append(points[-1])
    return out


def clip_segment(p, q, w, h):
    """Liang–Barsky: the part of segment p→q inside [0,w]×[0,h], or None."""
    (x0, y0), (x1, y1) = p, q
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for pk, qk in ((-dx, x0), (dx, w - x0), (-dy, y0), (dy, h - y0)):
        if pk == 0:
            if qk < 0:
                return None
            continue
        t = qk / pk
        if pk < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return None
    return (x0 + t0 * dx, y0 + t0 * dy), (x0 + t1 * dx, y0 + t1 * dy)


def clip_polyline(pts, w, h) -> list[list[tuple[float, float]]]:
    """Split a polyline into the pieces that lie inside the map rectangle."""
    pieces, cur = [], []
    for p, q in zip(pts, pts[1:]):
        seg = clip_segment(p, q, w, h)
        if seg is None:
            if len(cur) >= 2:
                pieces.append(cur)
            cur = []
            continue
        a, b = seg
        if cur and math.dist(cur[-1], a) < 1e-9:
            cur.append(b)
        else:
            if len(cur) >= 2:
                pieces.append(cur)
            cur = [a, b]
        if b != q:  # left the map inside this segment
            pieces.append(cur)
            cur = []
    if len(cur) >= 2:
        pieces.append(cur)
    return pieces


def inland_runs(pts: list[tuple[float, float]], inland) -> list[list[tuple[float, float]]]:
    """The stretches of a polyline whose vertices satisfy inland(point), each with one vertex beyond
    either end so that a river still reaches the water it flows into."""
    runs, start = [], None
    for k, pt in enumerate(pts + [None]):
        if pt is not None and inland(pt):
            start = k if start is None else start
        elif start is not None:
            runs.append(pts[max(0, start - 1) : min(len(pts), k + 1)])
            start = None
    return [r for r in runs if len(r) >= 2]


def hex_lattice(radius: float, step: float) -> list[tuple[float, float]]:
    """Offsets of a square lattice (spacing `step`) that fall inside a pointy-top hex."""
    half_w = SQRT3 / 2 * radius
    n = int(radius // step) + 1
    out = []
    for iy in range(-n, n + 1):
        for ix in range(-n, n + 1):
            x, y = (ix + 0.5) * step, (iy + 0.5) * step
            if abs(x) <= half_w and abs(y) <= radius - abs(x) / SQRT3:
                out.append((x, y))
    return out


def majority(values: list, centre) -> object:
    """Most common value; ties go to `centre` if it is among the tied, else to the first seen."""
    counts = Counter(values)
    top = max(counts.values())
    tied = [v for v in counts if counts[v] == top]
    return centre if centre in tied else tied[0]


def named_island_hexes(islands: list[dict], cell_at, county_at) -> list[tuple[str, int, int]]:
    """(name, cell, county index) for each named island. `cell_at(lon, lat)` gives the hex under a point and
    `county_at(lon, lat)` the 시군구 index there (-1 outside every 행정동).

    An island whose point is off the grid or in no 행정동 is an error: the rule would otherwise hand a patch
    of open sea to nobody, silently."""
    out = []
    for isl in islands:
        cell, county = cell_at(isl["lon"], isl["lat"]), county_at(isl["lon"], isl["lat"])
        if cell < 0 or county < 0:
            raise ValueError(f"named island {isl['name']} at ({isl['lon']}, {isl['lat']}) is off the map or inside no "
                             "행정동 outline: fix its point in NAMED_ISLANDS")
        out.append((isl["name"], cell, county))
    return out


def build() -> None:
    bounds = load_interim("kr_boundaries")
    ne = load_interim("natural_earth")
    etopo = load_interim("etopo")
    landcover = load_interim("modis_landcover")
    osm = load_interim("osm_rivers")

    states, counties = bounds["states"], bounds["counties"]  # sorted by code in the source

    # Projection: fit South Korea's outline with a margin.
    albers = Albers()
    xs, ys = zip(*(albers(lon, lat) for d in bounds["dongs"] for ring in d["rings"] for lon, lat in ring))
    margin = units(MARGIN_KM)
    proj = MapProjection(min(xs), max(ys), margin)
    width = units(max(xs) - min(xs)) + 2 * margin
    height = units(max(ys) - min(ys)) + 2 * margin
    grid = HexGrid.covering(width, height, HEX_RADIUS_UNITS)
    print(f"    grid {grid.cols}×{grid.rows} = {grid.size} hexes of {HEX_RADIUS_KM:g} km ({HEX_RADIUS_UNITS:g} map units)")

    # The rasters and the neighbours were fetched for DATA_WINDOW; a map that reaches past it would
    # get sea-floor defaults and missing land without any error.
    far_x, far_y = grid.center(grid.cols, 0)[0], grid.center(0, grid.rows)[1]
    west, south, east, north = DATA_WINDOW
    for x, y in ((0, 0), (far_x, 0), (0, far_y), (far_x, far_y), (far_x / 2, 0), (far_x / 2, far_y)):
        lon, lat = proj.inverse(x, y)
        if not (west <= lon <= east and south <= lat <= north):
            raise ValueError(f"map point ({lon:.2f}, {lat:.2f}) lies outside core.geo.DATA_WINDOW {DATA_WINDOW}: "
                             "widen the window and re-fetch etopo, modis_landcover and natural_earth")

    admin = AdminIndex(bounds, proj)
    foreign_idx = ShapeIndex(
        [Shape([[proj(lon, lat) for lon, lat in r] for r in c["rings"]]) for c in ne["countries"]], cell=units(100)
    )

    # --- elevation statistics per hex (land samples and all samples) -----------------------------
    stats_all = [[0, 0.0, 0.0] for _ in range(grid.size)]
    stats_land = [[0, 0.0, 0.0] for _ in range(grid.size)]
    samples_land = [[] for _ in range(grid.size)]  # land altitudes, for the peak height and the valley-floor test
    below_sea = [0] * grid.size  # ETOPO samples below 0 m ...
    below_sum = [0.0] * grid.size  # ... and their altitude sum
    alts = iter(etopo["alt"])
    for lat in etopo["lat"]:
        for lon in etopo["lon"]:
            alt = next(alts)
            i = grid.cell_at(*proj(lon, lat))
            if i < 0:
                continue
            if alt < 0:
                below_sea[i] += 1
                below_sum[i] += alt
            for st in (stats_all[i], stats_land[i]) if alt >= LAND_MIN_ALT_M else (stats_all[i],):
                st[0] += 1
                st[1] += alt
                st[2] += alt * alt
            if alt >= LAND_MIN_ALT_M:
                samples_land[i].append(alt)

    def sea_share(i):
        return below_sea[i] / stats_all[i][0] if stats_all[i][0] else 0.0

    def mean_std(st):
        n, s1, s2 = st
        if not n:
            return None, None
        m = s1 / n
        return m, math.sqrt(max(0.0, s2 / n - m * m))

    # --- ownership: majority of 7 sample points --------------------------------------------------
    # The centre plus six points 60% of the way to each corner. Each point is in a 시군구 (and so a
    # 시도), on foreign land, or on water; the majority decides (the centre breaks ties). All seven
    # also give an area-weighted 시군구 mix for lenses.
    reach = 0.6 * HEX_RADIUS_UNITS
    offsets = [(0.0, 0.0)] + [
        (reach * math.cos(math.radians(60 * k - 30)), reach * math.sin(math.radians(60 * k - 30))) for k in range(6)
    ]
    owner = [WATER] * grid.size
    water = [OCEAN] * grid.size
    county_samples: list[list[int]] = [[] for _ in range(grid.size)]
    for i in range(grid.size):
        cx, cy = grid.center(*grid.col_row(i))
        kinds, units_hit = [], []
        for dx, dy in offsets:
            x, y = cx + dx, cy + dy
            c = admin.county_at(x, y)
            units_hit.append(c)
            if c >= 0:
                kinds.append(admin.county_state[c])
            elif foreign_idx.locate(x, y) >= 0:
                kinds.append(FOREIGN)
            else:
                kinds.append("sea")
        land = [k for k in kinds if k != "sea"]
        m_all, _ = mean_std(stats_all[i])
        # Tidal bays and flats (아산만, 강화, 순천만) are narrower than a hex or drawn as land in neither
        # dataset; keep them water when the centre is sea and the hex is mostly at or below sea level.
        tidal = kinds[0] == "sea" and m_all is not None and (m_all <= 0 or sea_share(i) >= TIDAL_SEA_SHARE)
        if len(land) * 2 > len(kinds) and not tidal:
            home = [k for k in land if k >= 0]
            n_foreign = len(land) - len(home)
            if len(home) > n_foreign or (len(home) == n_foreign and kinds[0] != FOREIGN):
                owner[i] = majority(home, kinds[0])
                county_samples[i] = units_hit
            else:
                owner[i] = FOREIGN
            water[i] = LAND

    # Sliver fix: the 행정동 outlines stop at the Military Demarcation Line and Natural Earth's North
    # Korea starts a little beyond it, leaving water hexes on land. A water hex whose ETOPO mean is above
    # sea level becomes land if at least 4 of its neighbours are land, or if it touches both South Korean
    # and foreign land. It takes its land neighbours' majority owner.
    slivers = []
    for i in range(grid.size):
        if water[i] != OCEAN:
            continue
        m, _ = mean_std(stats_all[i])
        land_nb = [owner[j] for j in grid.neighbours(i) if water[j] == LAND]
        border = FOREIGN in land_nb and any(o >= 0 for o in land_nb)
        if m is not None and m > 0 and sea_share(i) < TIDAL_SEA_SHARE and (len(land_nb) >= 4 or border):
            slivers.append((i, Counter(land_nb).most_common(1)[0][0]))
    for i, o in slivers:
        owner[i], water[i] = o, LAND
        if o >= 0:
            cx, cy = grid.center(*grid.col_row(i))
            county_samples[i] = [admin.county_at(cx + dx, cy + dy) for dx, dy in offsets]
    print(f"    {len(slivers)} sliver water hexes turned into land: {[i for i, _ in slivers]}")

    # Named islands (see NAMED_ISLANDS): one land hex each, with a single 시군구 sample, the island's own, so
    # lenses weigh the hex as one seventh land.
    island_cells = {}
    for name, i, c in named_island_hexes(
        NAMED_ISLANDS, lambda lon, lat: grid.cell_at(*proj(lon, lat)), lambda lon, lat: admin.county_at(*proj(lon, lat))
    ):
        if water[i] == LAND:
            continue  # the sampling rule already made it land
        owner[i], water[i] = admin.county_state[c], LAND
        county_samples[i] = [c] + [-1] * (len(offsets) - 1)
        island_cells[i] = name
    print(f"    named islands given a land hex: {', '.join(f'{n} (cell {i})' for i, n in island_cells.items()) or 'none needed'}")

    # --- land cover from MODIS IGBP --------------------------------------------------------------
    # Sampled for South Korean and foreign land alike (the raster covers the whole window), so the
    # North and Japan read as terrain. Shares (pct) are kept for South Korean hexes only.
    rows, legend = landcover["rows"], landcover["legend"]
    x0, dx, y0, dy = landcover["x0"], landcover["dx"], landcover["y0"], landcover["dy"]
    ncols, nrows = landcover["cols"], len(rows)
    lattice = hex_lattice(HEX_RADIUS_UNITS, units(COVER_STEP_KM))
    cover = [0] * grid.size
    pct = {k: [0] * grid.size for k in PCT}
    no_cover, lakes = 0, []
    for i in range(grid.size):
        if water[i] != LAND:
            continue
        cx, cy = grid.center(*grid.col_row(i))
        counts: Counter = Counter()
        for ox, oy in lattice:
            lon, lat = proj.inverse(cx + ox, cy + oy)
            c, r = round((lon - x0) / dx), round((lat - y0) / dy)
            if 0 <= c < ncols and 0 <= r < nrows:
                counts[rows[r][c]] += 1
        counts = Counter({legend[ch]: n for ch, n in counts.items()})
        land = sum(n for code, n in counts.items() if code not in (0, 11))
        # 행정동 outlines include sea-dike lakes (새만금호, 시화호), reservoirs and harbour basins. A South
        # Korean hex that is mostly open water in the land cover is water, decided below.
        if i in island_cells:
            cover[i] = NAMED_ISLAND_COVER  # a 500 m pixel of rock and surf classifies as anything; no shares either
            continue
        if owner[i] >= 0 and counts[11] >= LAKE_WATER_SHARE * sum(counts.values()) and sum(counts.values()):
            lakes.append(i)
            continue
        cover[i] = dominant_cover(counts, land)
        if not land:
            no_cover += 1
            continue
        if owner[i] >= 0:
            for k, codes in PCT.items():
                pct[k][i] = round(100 * sum(counts[c] for c in codes) / land)
    by_sea = {i for i in lakes if any(water[j] == OCEAN for j in grid.neighbours(i))}
    for i in lakes:
        owner[i], county_samples[i] = WATER, []
        water[i] = OCEAN if i in by_sea else LAKE
    print(f"    {len(lattice)} land-cover points per hex; {no_cover} land hexes without land-cover samples; "
          f"{len(lakes)} mostly-water hexes inside 행정동 outlines became water ({len(lakes) - len(by_sea)} lakes, {len(by_sea)} sea)")

    # --- 시군구 for South Korean cells ------------------------------------------------------------
    county = [-1] * grid.size
    # Hexes whose seven points all miss the 행정동 polygons (reclaimed slivers) borrow the most common
    # 시군구 of their same-시도 neighbours for the centre sample.
    borrowed = 0
    for i in range(grid.size):
        smp = county_samples[i]
        if smp and max(smp) < 0:
            nb = [k for j in grid.neighbours(i) if owner[j] == owner[i] for k in county_samples[j] if k >= 0]
            if nb:
                smp[0] = Counter(nb).most_common(1)[0][0]
                borrowed += 1
    # The hex's 시군구 must lie in its owner 시도 (majority ownership can differ from the centre point):
    # the centre if it does, else the most common in-시도 sample, else any sample. county_samples keep
    # every point, so lenses still area-weight across 시도 lines.
    off_state = 0
    for i, smp in enumerate(county_samples):
        valid = [k for k in smp if k >= 0]
        if not valid:
            continue
        same = [k for k in valid if admin.county_state[k] == owner[i]]
        pool = same or valid
        county[i] = smp[0] if smp[0] in pool else Counter(pool).most_common(1)[0][0]
        off_state += not same
    print(f"    {borrowed} hexes borrowed a neighbour's 시군구; {off_state} have no 시군구 in their own 시도")

    # --- elevation, water depth classes and relief -------------------------------------------------
    elev = [0] * grid.size
    relief = [FLAT] * grid.size
    elev_max = [0] * grid.size  # highest land sample (m)
    valley_floor = 0
    no_elev = 0
    for i in range(grid.size):
        if water[i] == LAND:
            if i in island_cells:  # the hex is nearly all sea floor: only the samples on the island count
                samples_land[i] = [a for a in samples_land[i] if a > 0]
                stats_land[i] = [len(samples_land[i]), sum(samples_land[i]), sum(a * a for a in samples_land[i])]
            m, sd = mean_std(stats_land[i])
            if m is None:
                m, sd = mean_std(stats_all[i])
                m = None if m is None else max(m, 0.0)
            if m is None:
                no_elev += 1
                continue  # elev 0, flat
            elev[i] = round(m)
            if samples_land[i]:
                elev_max[i] = max(0, round(max(samples_land[i])))
            relief[i] = classify_relief(max(m, 0.0), sd, elev_max[i])
            if relief[i] in (HILLS, MOUNTAINS) and is_valley_floor(samples_land[i]):
                relief[i] -= 1  # mostly flat lowland with a range at one edge (a basin's rim)
                valley_floor += 1
        else:
            m, _ = mean_std(stats_all[i])
            if m is None:
                no_elev += 1
                elev[i] = -4000  # outside the elevation window: assume deep ocean
            elif water[i] != LAKE and below_sea[i]:
                elev[i] = round(below_sum[i] / below_sea[i])  # sea: mean depth of the samples under water
            else:
                elev[i] = min(round(m), 0)
            if water[i] == OCEAN:
                near_land = any(water[j] == LAND for j in grid.neighbours(i))
                water[i] = COAST if near_land or elev[i] > COAST_DEPTH_M else OCEAN
    print(f"    {no_elev} hexes without elevation samples; {valley_floor} valley-floor hexes eased one relief class")

    # --- rivers ----------------------------------------------------------------------------------
    # OSM carries river centre lines on through estuaries and sea-dike lakes (만경강 runs out to the 새만금
    # dike). Over sea hexes they would be lines on open water, so a river is cut where the sea begins.
    def inland(pt):
        c = grid.cell_at(*pt)
        return c >= 0 and water[c] in (LAND, LAKE)

    rivers = []
    for r in osm["rivers"]:
        for line in r["lines"]:
            clipped = clip_polyline([proj(lon, lat) for lon, lat in line], width, height)
            for piece in (run for part in clipped for run in inland_runs(part, inland)):
                if sum(math.dist(a, b) for a, b in zip(piece, piece[1:])) < units(RIVER_MIN_PIECE_KM):
                    continue  # a braid or a corner clipped down to nothing
                pts = simplify(piece, units(RIVER_VERTEX_KM))
                rivers.append({"name": r["name"], "rank": r["rank"], "pts": [round(v, 1) for q in pts for v in q]})

    igbp_by_nlcd: dict[int, list[int]] = {}
    for igbp, entry in landcover["igbp"].items():
        igbp_by_nlcd.setdefault(entry["nlcd"], []).append(int(igbp))
    cover_table = [{"id": 0, "key": "none", "name": "None", "rule": "Water, or land with no classified land-cover points."}] + [
        {"id": cid, "key": key, "name": name, "color": color, "nlcd": codes, "igbp": sorted(k for c in codes for k in igbp_by_nlcd.get(c, [])), "rule": rule}
        for cid, key, name, color, codes, rule in COVER
    ]
    tables = {
        "water": WATER_TABLE,
        "relief": RELIEF_TABLE,
        "cover": cover_table,
        "notes": {"water": WATER_NOTE, "relief": RELIEF_NOTE, "cover": COVER_NOTE},
    }
    write_web(
        "world.json",
        {
            "version": 2,
            "grid": grid.to_dict(),
            "width": round(width, 1),
            "height": round(height, 1),
            "margin": round(margin, 1),
            "projection": proj.to_dict(),
            "owner": owner,
            "county": county,
            "elev": elev,
            "elev_max": elev_max,
            "water": water,
            "relief": relief,
            "cover": cover,
            "pct": pct,
            "tables": tables,
            "states": [{"fips": s["fips"], "abbr": s["abbr"], "name": s["name"]} for s in states],
            "counties": [{"geoid": c["geoid"], "name": c["name"], "state_fips": c["state_fips"]} for c in counties],
            "rivers": rivers,
        },
    )
    save_interim(
        "_world",
        {
            "grid": grid.to_dict(),
            "projection": proj.to_dict(),
            "owner": owner,
            "county": county,
            "county_samples": county_samples,
            "states": [s["fips"] for s in states],
            "counties": [c["geoid"] for c in counties],
            "water": water,
            "cover": cover,
            "pct": pct,
        },
    )
