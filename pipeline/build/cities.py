"""Cities = the units of the city model (city_model.py), with their population, yields and a banner hex.

A city's population, GRDP by industry (the five yields) and farm workers are the sums over its member 시군구. Its workers by
industry are the row of the economic census that describes it whole: its own row for a 시 or 군, the 시도 row
for a metropolitan city (a sum of 구 would lose every section the census withholds in one of them).

Each city keeps a true position (x, y) and gets one land cell for its banner; see POSITION_RULE.
For the City view each city also gets its member counties, a hex footprint (cells where most county
samples are member counties) with the residents of each of those hexes (build/residents.py), its yearly population series, ranks among all cities and its 5 nearest
peers by population (see docs/DATA_CONTRACTS.md).
"""

from __future__ import annotations

import math

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, load_interim_payload, write_web
from ..core.romanize import place_name_en, unit_name_en
from ..core.text import bi
from .city_model import CITY_RULE, City, cities_of
from .growth import Growth
from .yields import GDP_INDUSTRIES, JOB_SECTIONS, PARTS_NOTE, UNASSIGNED, YIELDS, economy, sum_farm, sum_gdp

REQUIRES = ["_world", "kr_boundaries", "mois_population", "kosis_grdp", "kosis_economic_census", "kosis_farm",
            "_residents", "_transit"]
PRODUCES = ["cities.json", "nation.json"]

POSITION_RULE = bi(
    "A city stands at the centre of its residents: the point with the smallest total distance to everyone "
    "registered in the city (the geometric median of its 행정동, each at the centre of its outline and weighted "
    "by registered residents). The banner is on the hex under that point; when that hex is sea or belongs to "
    "another city, on the city's own hex nearest to it (a hex is a city's own when most of its seven sample points "
    "and its centre are in the city); when a bigger city already holds it, on the nearest free hex of the city. "
    "A city without 행정동 populations would stand at the centre of its area.",
    "도시는 주민의 중심에 놓입니다. 그 도시에 주민등록을 둔 모든 사람까지의 거리 합이 가장 작은 점으로, 각 행정동을 경계의 "
    "중심에 두고 주민등록인구로 가중한 기하 중앙값입니다. 도시 이름표는 그 점이 놓인 육각형에 답니다. 그 육각형이 바다이거나 "
    "다른 도시에 속하면 가장 가까운 자기 육각형에 답니다(표본점 일곱 개의 과반과 중심이 그 도시 안에 있으면 자기 "
    "육각형입니다). 더 큰 도시가 이미 차지한 육각형이면 그 도시의 가장 가까운 빈 육각형에 답니다. 행정동 인구가 없는 "
    "도시는 면적의 중심에 놓입니다.",
)
MEDIAN_STEPS = 200
MEDIAN_TOLERANCE = 0.01  # map units; the search stops when a step moves the point less than this


def ring_centroid(ring: list) -> tuple[float, float, float]:
    """(x, y, signed area) of one ring of (x, y) points."""
    a = cx = cy = 0.0
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        cross = x0 * y1 - x1 * y0
        a += cross
        cx += (x0 + x1) * cross
        cy += (y0 + y1) * cross
    if a == 0:
        return sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring), 0.0
    return cx / (3 * a), cy / (3 * a), a / 2


def outline_centre(rings: list[list]) -> tuple[float, float, float]:
    """(x, y, area) of a 행정동: the area-weighted centre of its rings (holes are wound the other way and subtract)."""
    parts = [ring_centroid(r) for r in rings]
    total = sum(p[2] for p in parts)
    if total == 0:
        return parts[0][0], parts[0][1], 0.0
    return sum(p[0] * p[2] for p in parts) / total, sum(p[1] * p[2] for p in parts) / total, abs(total)


def geometric_median(points: list[tuple[float, float, float]]) -> tuple[float, float] | None:
    """The point minimising Σ weight × distance over (x, y, weight) points (Weiszfeld's iteration), or None
    when no point has weight."""
    pts = [p for p in points if p[2] > 0]
    if not pts:
        return None
    w = sum(p[2] for p in pts)
    x, y = sum(p[0] * p[2] for p in pts) / w, sum(p[1] * p[2] for p in pts) / w
    for _ in range(MEDIAN_STEPS):
        num_x = num_y = den = 0.0
        for px, py, pw in pts:
            d = math.hypot(px - x, py - y)
            if d < 1e-9:
                continue  # standing on a point: its pull is undefined, the others decide
            num_x += pw * px / d
            num_y += pw * py / d
            den += pw / d
        if den == 0:
            break
        nx, ny = num_x / den, num_y / den
        moved = math.hypot(nx - x, ny - y)
        x, y = nx, ny
        if moved < MEDIAN_TOLERANCE:
            break
    return x, y


def city_positions(cities: list[City], bounds: dict, dong_pop: dict[str, int], proj: MapProjection):
    """City id → (x, y, how), `how` being "residents" or "area" (no 행정동 population: centre of the area)."""
    by_county: dict[str, list] = {}
    for d in bounds["dongs"]:
        x, y, area = outline_centre([[proj(lon, lat) for lon, lat in r] for r in d["rings"]])
        by_county.setdefault(d["county"], []).append((x, y, area, dong_pop.get(d["code"], 0)))
    out = {}
    for c in cities:
        dongs = [d for g in c.counties for d in by_county.get(g, [])]
        at = geometric_median([(x, y, pop) for x, y, _, pop in dongs])
        how = "residents"
        if at is None:
            total = sum(d[2] for d in dongs) or 1.0
            at = sum(d[0] * d[2] for d in dongs) / total, sum(d[1] * d[2] for d in dongs) / total
            how = "area"
        out[c.id] = (at[0], at[1], how)
    return out


def ring_search(grid: HexGrid, start: int, max_rings: int):
    """Yield (ring, cell) for every cell within `max_rings` steps of `start`, nearest rings first."""
    seen = {start}
    frontier = [start]
    yield 0, start
    for ring in range(1, max_rings + 1):
        nxt = []
        for c in frontier:
            for n in grid.neighbours(c):
                if n not in seen:
                    seen.add(n)
                    nxt.append(n)
                    yield ring, n
        frontier = nxt


def nearest_land(grid: HexGrid, owner: list[int], cell: int, x: float, y: float, state: int, max_rings=8):
    """Nearest South Korean land cell to (x, y), preferring `state`: the first ring with land, plus one more."""
    found_ring = None
    best = None
    for ring, c in ring_search(grid, cell, max_rings):
        if found_ring is not None and ring > found_ring + 1:
            break
        if owner[c] < 0:
            continue
        found_ring = ring if found_ring is None else found_ring
        cx, cy = grid.center(*grid.col_row(c))
        score = (owner[c] != state, math.hypot(cx - x, cy - y))
        if best is None or score < best[0]:
            best = (score, c)
    return best[1] if best else -1


def nearest_of(grid: HexGrid, cells, x: float, y: float) -> int | None:
    """The cell of `cells` whose centre is nearest to (x, y), or None when there are none."""
    best = None
    for c in cells:
        cx, cy = grid.center(*grid.col_row(c))
        score = (math.hypot(cx - x, cy - y), c)
        if best is None or score < best:
            best = score
    return best[1] if best else None


FOOTPRINT_MAJORITY = 4  # of a cell's 7 county samples
PEERS = 5
RANK_KEYS = ["population", "gdp", "gdp_per_capita", "growth"] + [y["key"] for y in YIELDS]


def footprints(world: dict, members: dict[str, list[str]]) -> dict[str, set[int]]:
    """City id → land cells where at least FOOTPRINT_MAJORITY of the 7 county samples are member counties.
    A county that is the main county of no hex (nine small 구) still votes through the samples."""
    city_of = {g: code for code, geoids in members.items() for g in geoids}
    by_index = [city_of.get(g) for g in world["counties"]]
    out: dict[str, set[int]] = {}
    for cell, s in enumerate(world["county_samples"]):
        if not s or world["owner"][cell] < 0:
            continue
        votes: dict[str, int] = {}
        for k in s:
            code = by_index[k] if k >= 0 else None
            if code:
                votes[code] = votes.get(code, 0) + 1
        for code, n in votes.items():
            if n >= FOOTPRINT_MAJORITY:
                out.setdefault(code, set()).add(cell)
    return out


def home_cells(world: dict, model: list[City], feet: dict[str, set[int]]) -> dict[str, set[int]]:
    """City id → the footprint hexes whose own 시군구 (world.json `county`) is a member too, so a banner never
    stands on a hex the map files under a neighbour. A city with no such hex keeps its whole footprint."""
    index = {g: k for k, g in enumerate(world["counties"])}
    out = {}
    for c in model:
        mine = {index[g] for g in c.counties if g in index}
        cells = feet.get(c.id, set())
        out[c.id] = {cell for cell in cells if world["county"][cell] in mine} or cells
    return out


def banner_cells(cities: list[dict], grid: HexGrid, owner: list[int], feet: dict[str, set[int]],
                 state_index: dict[str, int]) -> dict[str, list[str]]:
    """Set each city's `cell` (cities in population order, so bigger cities choose first). Returns the names of
    the cities that needed each kind of help, for the build log."""
    taken: set[int] = set()
    notes: dict[str, list[str]] = {"off": [], "moved": [], "no_hex": [], "shared": []}
    for c in cities:
        own = feet.get(c["id"], set())
        state = state_index[c["state_fips"]]
        cell = grid.cell_at(c["x"], c["y"])
        if own and cell not in own:
            cell = nearest_of(grid, own, c["x"], c["y"])
            notes["off"].append(c["name"])
        elif not own:
            # Smaller than a hex everywhere: the nearest land hex, in its own 시도 if one is as near.
            if cell < 0 or owner[cell] < 0:
                cell = nearest_land(grid, owner, max(cell, 0), c["x"], c["y"], state)
            notes["no_hex"].append(c["name"])
        if cell in taken:
            free = nearest_of(grid, own - taken, c["x"], c["y"])
            if free is None:
                free = nearest_of(
                    grid, [n for _, n in ring_search(grid, cell, 2) if owner[n] == state and n not in taken], c["x"], c["y"]
                )
            if free is None:
                notes["shared"].append(c["name"])
            else:
                cell = free
                notes["moved"].append(c["name"])
        taken.add(cell)
        c["cell"] = cell
    return notes


def add_ranks(cities: list[dict]) -> None:
    """ranks: 1 = highest among all cities, null where the value is null (cities are sorted by population,
    so ties keep population order). peers: the PEERS cities closest in population (by ratio)."""
    def value(c, key):
        if key == "gdp_per_capita":
            return c["gdp"] / c["population"] if c.get("gdp") is not None and c.get("population") else None
        if key in ("population", "gdp", "growth"):
            return c.get(key)
        return c["yields"].get(key)

    for c in cities:
        c["ranks"] = {}
    for key in RANK_KEYS:
        have = [c for c in cities if value(c, key) is not None]
        have.sort(key=lambda c: -value(c, key))  # stable: ties stay in population order
        for r, c in enumerate(have, 1):
            c["ranks"][key] = r
        for c in cities:
            c["ranks"].setdefault(key, None)
    for i, c in enumerate(cities):
        lp = math.log(c["population"])
        near = sorted((abs(math.log(o["population"]) - lp), j) for j, o in enumerate(cities) if j != i)
        c["peers"] = [cities[j]["id"] for _, j in near[:PEERS]]


def city_record(c: City, state_abbr: str, population: dict, grdp: dict, jobs: dict, farm: dict, growth: Growth) -> dict:
    """One cities.json row, without its position, cell, footprint, ranks and peers."""
    pops = [population["counties"][g]["total"] for g in c.counties if g in population["counties"]]
    gdp_parts = [grdp["counties"][g] for g in c.counties if g in grdp["counties"]]
    farm_parts = [farm["counties"][g] for g in c.counties if g in farm["counties"]]
    complete = lambda parts: len(parts) == len(c.counties)  # noqa: E731
    table = jobs["states"].get(c.state_fips) if c.whole_sido else jobs["counties"].get(c.id)
    return {
        "id": c.id,
        "name": c.name,
        "name_en": unit_name_en(c.full) if c.whole_sido else place_name_en(c.name),
        "full": c.full,
        "states": [state_abbr],
        "state_fips": c.state_fips,
        "metro": c.metro,
        "capital": c.capital,
        **economy(
            sum(pops) if complete(pops) else None,
            table,
            sum_farm(farm_parts) if complete(farm_parts) else None,
            sum_gdp(gdp_parts) if complete(gdp_parts) else None,
        ),
        "growth": growth.of(c.counties),
        "growth_years": growth.years,
        "counties": list(c.counties),
        "pop_series": growth.series(c.counties),
    }


def build() -> None:
    world = load_interim("_world")
    bounds = load_interim("kr_boundaries")
    pop_payload = load_interim_payload("mois_population")
    population = pop_payload["data"]
    grdp_payload = load_interim_payload("kosis_grdp")
    grdp = grdp_payload["data"]
    jobs_payload = load_interim_payload("kosis_economic_census")
    jobs = jobs_payload["data"]
    farm_payload = load_interim_payload("kosis_farm")
    farm = farm_payload["data"]
    proj = MapProjection(**world["projection"])
    grid = HexGrid(**world["grid"])
    owner = world["owner"]
    state_index = {fips: i for i, fips in enumerate(world["states"])}
    abbr = {s["fips"]: s["abbr"] for s in bounds["states"]}
    growth = Growth(population, population["year"])

    model = cities_of(bounds)
    where = city_positions(model, bounds, population["dongs"], proj)
    cities = []
    for c in model:
        x, y, _ = where[c.id]
        rec = city_record(c, abbr[c.state_fips], population, grdp, jobs, farm, growth)
        cities.append({**rec, "x": round(x, 1), "y": round(y, 1)})
    no_pop = [c["full"] for c in cities if not c["population"]]
    if no_pop:
        raise RuntimeError(f"cities without a population (cannot be sorted or ranked): {', '.join(no_pop)}")
    cities.sort(key=lambda c: -c["population"])

    feet = footprints(world, {c.id: list(c.counties) for c in model})
    notes = banner_cells(cities, grid, owner, home_cells(world, model, feet), state_index)
    hex_residents = load_interim("_residents")["residents"]
    for c in cities:
        c["footprint"] = sorted(feet.get(c["id"], set()) | {c["cell"]})
        c["footprint_residents"] = [hex_residents[cell] for cell in c["footprint"]]
        del c["state_fips"]
    add_ranks(cities)
    # The name of what each city does most unlike the rest of the country, so a caller need not load districts.json.
    from . import districts  # here, not at the top: districts imports world, and world imports this module

    rows = districts.city_rows(model, cities, world, jobs, farm)
    for c in cities:
        named = districts.speciality(rows[c["id"]])
        if named:
            c["speciality"] = named

    # Stations, lines and riders a day, so a panel knows whether to show a subway section without transit.json.
    subway = load_interim("_transit")["cities"]
    for c in cities:
        if c["id"] in subway:
            c["subway"] = subway[c["id"]]

    by_area = [c.full for c in model if where[c.id][2] == "area"]
    print(f"    {len(cities)} cities: {sum(c.whole_sido for c in model)} whole 시도, "
          f"{sum(c.metro and not c.whole_sido for c in model)} 시, {sum(not c.metro for c in model)} 군")
    for label, items in (
        ("placed at the centre of their area (no 행정동 population)", by_area),
        ("banner moved off sea or another city's hex onto their own nearest hex", notes["off"]),
        ("smaller than a hex (banner on the hex under the city)", notes["no_hex"]),
        ("moved to a free hex because a bigger city holds theirs", notes["moved"]),
        ("still sharing a hex", notes["shared"]),
        ("without workers by industry", [c["name"] for c in cities if c["jobs"] is None]),
        ("without farm workers", [c["name"] for c in cities if c["farm"] is None]),
        *((f"without {y['key']}", [c["name"] for c in cities if c["yields"][y["key"]] is None]) for y in YIELDS),
        ("with an industry the GRDP table leaves blank, taken as what the total leaves",
         [c["name"] for c in cities if c["gdp_undisclosed"] is not None]),
        ("without growth", [c["name"] for c in cities if c["growth"] is None]),
    ):
        if items:
            print(f"    {len(items)} {label}: {', '.join(items[:10])}{' …' if len(items) > 10 else ''}")

    nation = economy(population["nation"], jobs["nation"], farm["nation"], grdp["nation"])
    nation["growth"] = growth.nation()
    nation["growth_years"] = growth.years
    write_web("cities.json", cities)
    write_web(
        "nation.json",
        {
            "vintage": pop_payload["vintage"],
            "year": population["year"],
            "gdp_vintage": grdp_payload["vintage"],
            "jobs_vintage": jobs_payload["vintage"],
            "farm_vintage": farm_payload["vintage"],
            "nation": nation,
            "yields": YIELDS,
            "yield_parts": {"note": PARTS_NOTE, "unassigned": list(UNASSIGNED)},
            "industries": JOB_SECTIONS,
            "gdp_industries": GDP_INDUSTRIES,
            "rules": {"cities": CITY_RULE, "position": POSITION_RULE},
        },
    )
