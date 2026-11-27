"""Residents per hex: each 읍면동's registered residents, divided among the hexes it touches.

The count is official and the shape is modelled. 행정안전부 publishes residents per 읍면동; a rural 면 covers
many hexes and an urban hex holds many 동. Every 읍면동 is cut into pieces (the part of it in each land hex) and
its residents are divided among its pieces in proportion to the WorldPop 1 km population inside each piece;
where the grid shows nobody in the whole 읍면동, in proportion to the area of each piece. Every resident of a
읍면동 lands on a hex, so the totals of every 읍면동, 시군구 and 시도 and of the nation stay exactly the official ones.

Pieces are measured on a lattice laid over the WorldPop grid: SUBDIVIDE × SUBDIVIDE points per pixel, about
230 m by 185 m apart, some 550 points per hex. Each point carries its share of its pixel's people, belongs to
one 읍면동 (scanline fill of the outlines) and to one hex. A 읍면동 no lattice point on a land hex falls in (an
islet whose hexes are all water, a 동 smaller than the lattice step) goes whole to the land hex nearest its
centre, in its own 시도 where there is one; an island with no land hex within 8 hexes (연평도) goes to the nearest
hex of its own 시군구.

Lenses, counties and cities all read the `_residents` interim this builder writes: nobody spreads residents twice.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from typing import Callable, Iterable, Iterator

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, save_interim
from .cities import nearest_land, nearest_of
from .counties import ELDER_FROM, YOUNG_WOMEN, band_range

REQUIRES = ["_world", "kr_boundaries", "mois_population", "worldpop"]
PRODUCES = ["_residents"]

SUBDIVIDE = 4  # lattice points per WorldPop pixel side; dev/residents_report.py measures what 8 would change

Ring = list[tuple[float, float]]


def fill_runs(rings: Iterable[Ring]) -> Iterator[tuple[int, int, int]]:
    """(row, first column, end column) of the integer lattice points inside the rings, by the even-odd rule.

    Points are at integer (column, row); a point on an edge belongs to the shape on its right or below, so two
    shapes that share an edge never both hold it."""
    crossings: dict[int, list[float]] = defaultdict(list)
    for ring in rings:
        for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
            if y1 == y2:
                continue
            if y1 > y2:
                x1, y1, x2, y2 = x2, y2, x1, y1
            slope = (x2 - x1) / (y2 - y1)
            for row in range(math.ceil(y1), math.ceil(y2)):
                crossings[row].append(x1 + (row - y1) * slope)
    for row, xs in crossings.items():
        xs.sort()
        for a, b in zip(xs[::2], xs[1::2]):
            first, end = math.ceil(a), math.ceil(b)
            if end > first:
                yield row, first, end


def apportion(total: int, weights: dict[int, float]) -> dict[int, int]:
    """`total` whole people divided in proportion to `weights` (largest remainder): the parts sum to `total`."""
    whole = sum(weights.values())
    if not weights or whole <= 0:
        raise ValueError("apportion: no positive weight")
    exact = {key: total * w / whole for key, w in weights.items()}
    out = {key: int(v) for key, v in exact.items()}
    spare = total - sum(out.values())
    for key in sorted(exact, key=lambda k: (out[k] - exact[k], k))[:spare]:
        out[key] += 1
    return out


def piece_weights(pieces: dict[int, tuple[float, int]]) -> dict[int, float]:
    """The share of a 읍면동 each of its pieces takes: by grid population, or by area when the grid is empty.

    `pieces` is {cell: (grid people in the piece, lattice points in the piece)}."""
    people = sum(p for p, _ in pieces.values())
    raw = {cell: (p if people > 0 else n) for cell, (p, n) in pieces.items()}
    whole = sum(raw.values())
    return {cell: w / whole for cell, w in raw.items() if w > 0}


def dong_pieces(rings: Iterable[Ring], grid_pop, cell_of: Callable[[float, float], int], subdivide: int
                ) -> tuple[dict[int, tuple[float, int]], tuple[float, float, int]]:
    """({land cell: (grid people, lattice points)}, (Σ lon, Σ lat, points) of every lattice point in the outline).

    `grid_pop` is the WorldPop interim (west, north, dx, dy, width, height, values); `cell_of(lon, lat)` is the
    land hex at that place, or -1 on water and off the map."""
    west, north = grid_pop["west"], grid_pop["north"]
    step_x, step_y = grid_pop["dx"] / subdivide, grid_pop["dy"] / subdivide
    width, height, values = grid_pop["width"], grid_pop["height"], grid_pop["values"]
    per_point = 1 / (subdivide * subdivide)
    lattice = [[((lon - west) / step_x - 0.5, (north - lat) / step_y - 0.5) for lon, lat in ring] for ring in rings]
    people: dict[int, float] = defaultdict(float)
    points: Counter = Counter()
    sum_lon = sum_lat = 0.0
    inside = 0
    for row, first, end in fill_runs(lattice):
        lat = north - (row + 0.5) * step_y
        pixel_row = row // subdivide
        for col in range(first, end):
            lon = west + (col + 0.5) * step_x
            sum_lon += lon
            sum_lat += lat
            inside += 1
            cell = cell_of(lon, lat)
            if cell < 0:
                continue
            points[cell] += 1
            pixel_col = col // subdivide
            if 0 <= pixel_row < height and 0 <= pixel_col < width:
                people[cell] += values[pixel_row * width + pixel_col] * per_point
    return {cell: (people[cell], n) for cell, n in points.items()}, (sum_lon, sum_lat, inside)


def allocate(dongs: list[dict], grid_pop: dict, cell_of: Callable[[float, float], int],
             anchor_cell: Callable[[dict, float, float], int], subdivide: int = SUBDIVIDE) -> tuple[list[dict], list[str]]:
    """Per 읍면동 (in the order given): {cell: share of the 읍면동}, shares summing to 1, and how each was divided:
    "grid" (by grid population), "area" (the grid is empty there) or "centre" (placed whole by its centre).

    `dongs` are {name, rings (lon/lat)}; `anchor_cell(dong, lon, lat)` is the land hex for a 읍면동 with no piece
    on land, or -1 when there is none (its residents are then nowhere, and the caller must say so)."""
    shares, basis = [], []
    for d in dongs:
        pieces, (sum_lon, sum_lat, inside) = dong_pieces(d["rings"], grid_pop, cell_of, subdivide)
        if pieces:
            shares.append(piece_weights(pieces))
            basis.append("grid" if any(people > 0 for people, _ in pieces.values()) else "area")
            continue
        if inside:
            lon, lat = sum_lon / inside, sum_lat / inside
        else:
            vertices = [p for ring in d["rings"] for p in ring]
            lon, lat = sum(p[0] for p in vertices) / len(vertices), sum(p[1] for p in vertices) / len(vertices)
        cell = anchor_cell(d, lon, lat)
        shares.append({cell: 1.0} if cell >= 0 else {})
        basis.append("centre")
    return shares, basis


def age_counts(bands: list[str], rec: dict | None) -> tuple[int, int]:
    """(residents aged 65 and over, women aged 20 to 39) of one 읍면동's five-year bands."""
    if not rec:
        return 0, 0
    return (sum(rec["age"][k] for k in band_range(bands, ELDER_FROM, None)),
            sum(rec["age_female"][k] for k in band_range(bands, *YOUNG_WOMEN)))


def hex_totals(shares: list[dict], dongs: list[dict], size: int) -> dict:
    """The per-hex sums. `dongs` are {county (index), residents, elders, young_women}, aligned with `shares`.

    residents: whole people (largest remainder inside each 읍면동). elders and young_women: the same shares of
    each 읍면동's count, not rounded, so a hex's ratio is the mix of its 읍면동 and nothing else.
    dong_parts and county_parts: per hex [[읍면동 or county index, residents]], largest first for 읍면동."""
    residents = [0] * size
    elders, women = [0.0] * size, [0.0] * size
    by_dong: list[list] = [[] for _ in range(size)]
    by_county: list[Counter] = [Counter() for _ in range(size)]
    for k, (share, d) in enumerate(zip(shares, dongs)):
        if not share:
            continue
        for cell, people in apportion(d["residents"], share).items():
            if people:
                residents[cell] += people
                by_dong[cell].append([k, people])
                by_county[cell][d["county"]] += people
        for cell, s in share.items():
            elders[cell] += s * d["elders"]
            women[cell] += s * d["young_women"]
    return {
        "residents": residents, "elders": [round(v, 3) for v in elders], "young_women": [round(v, 3) for v in women],
        "dong_parts": [sorted(parts, key=lambda part: (-part[1], part[0])) for parts in by_dong],
        "county_parts": [sorted(c.items()) for c in by_county],
    }


def build() -> None:
    world = load_interim("_world")
    bounds = load_interim("kr_boundaries")
    population = load_interim("mois_population")
    grid_pop = load_interim("worldpop")
    grid, proj, owner = HexGrid(**world["grid"]), MapProjection(**world["projection"]), world["owner"]
    state_index = {fips: k for k, fips in enumerate(world["states"])}
    county_index = {geoid: k for k, geoid in enumerate(world["counties"])}

    def cell_of(lon: float, lat: float) -> int:
        cell = grid.cell_at(*proj(lon, lat))
        return cell if cell >= 0 and owner[cell] >= 0 else -1

    own_cells: dict[int, list[int]] = defaultdict(list)
    for cell, k in enumerate(world["county"]):
        if k >= 0 and owner[cell] >= 0:
            own_cells[k].append(cell)

    def anchor_cell(d: dict, lon: float, lat: float) -> int:
        x, y = proj(lon, lat)
        cell = nearest_land(grid, owner, max(grid.cell_at(x, y), 0), x, y, state_index.get(d["county"][:2], -1))
        if cell < 0:  # an island far out at sea (연평도): the nearest hex of its own 시군구, however far
            cell = nearest_of(grid, own_cells[county_index[d["county"]]], x, y)
        return -1 if cell is None else cell

    shares, basis = allocate(bounds["dongs"], grid_pop, cell_of, anchor_cell)
    bands = population["five_year"]["bands"]
    rows = []
    for d in bounds["dongs"]:
        old, young = age_counts(bands, population["dong_age"].get(d["code"]))
        rows.append({"county": county_index[d["county"]], "residents": population["dongs"].get(d["code"], 0),
                     "elders": old, "young_women": young})
    lost = [d["name"] for d, s, r in zip(bounds["dongs"], shares, rows) if not s and r["residents"]]
    if lost:
        raise RuntimeError(f"읍면동 with residents and no land hex within reach: {', '.join(lost)}")
    out = hex_totals(shares, rows, grid.size)

    anchored = [d["name"] for d, how in zip(bounds["dongs"], basis) if how == "centre"]
    by_area = [d["name"] for d, how in zip(bounds["dongs"], basis) if how == "area"]
    placed = sum(out["residents"])
    print(f"    {placed:,} residents of {sum(r['residents'] for r in rows):,} on "
          f"{sum(1 for v in out['residents'] if v):,} of {sum(1 for o in owner if o >= 0):,} land hexes")
    for label, names in (("placed whole by their centre", anchored), ("divided by area (empty grid)", by_area)):
        print(f"    {len(names)} 읍면동 {label}{': ' if names else ''}{', '.join(names[:12])}{' ...' if len(names) > 12 else ''}")
    save_interim("_residents", {
        **out, "subdivide": SUBDIVIDE, "anchored": anchored, "by_area": by_area, "grid_year": grid_pop["year"],
        "dongs": [{"code": d["code"], "name": d["name"]} for d in bounds["dongs"]],
    })


def check(web_dir) -> list[tuple[str, str]]:
    """The `_residents` interim against 행정안전부's own totals at four levels, and that nobody stands on water."""
    try:
        res, world = load_interim("_residents"), load_interim("_world")
        bounds, population = load_interim("kr_boundaries"), load_interim("mois_population")
    except FileNotFoundError as exc:
        return [("NOTE", f"residents: {exc}")]
    out = []
    wet = [i for i, v in enumerate(res["residents"]) if v and world["owner"][i] < 0]
    out.append(("FAIL", f"{len(wet)} hexes hold residents and are not South Korean land") if wet
               else ("PASS", "every hex with residents is a South Korean land hex"))
    per_dong: Counter = Counter()
    for parts in res["dong_parts"]:
        for k, people in parts:
            per_dong[k] += people
    county_of = {d["code"]: d["county"] for d in bounds["dongs"]}
    levels = {"읍면동": (Counter(), dict(population["dongs"])),
              "시군구": (Counter(), {g: u["total"] for g, u in population["counties"].items()}),
              "시도": (Counter(), {f: s["total"] for f, s in population["states"].items()}),
              "nation": (Counter(), {"": population["nation"]})}
    for k, people in per_dong.items():
        code = res["dongs"][k]["code"]
        for level, key in (("읍면동", code), ("시군구", county_of[code]), ("시도", county_of[code][:2]), ("nation", "")):
            levels[level][0][key] += people
    for level, (placed, official) in levels.items():
        off = [key for key in official if placed[key] != official[key]] + [key for key in placed if key not in official]
        out.append(("FAIL", f"{level}: {len(off)} of {len(official)} totals differ from 행정안전부 ({', '.join(off[:5])})") if off
                   else ("PASS", f"{level}: {len(official):,} totals equal 행정안전부's, {sum(placed.values()):,} residents"))
    old = sum(res["elders"]), sum(res["young_women"])
    bands = population["five_year"]["bands"]
    want = age_counts(bands, population["five_year"]["nation"])
    for label, got, official in (("aged 65 and over", old[0], want[0]), ("women aged 20 to 39", old[1], want[1])):
        ok = abs(got - official) < 1
        out.append(("PASS" if ok else "FAIL", f"{label}: {got:,.1f} on hexes, {official:,} in the national row"))
    return out
