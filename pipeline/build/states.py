"""시도 (the map's `states`): the same economic profile as a city, ranks, and a label anchor.

Population is the sum of the 시도's 시군구 (registered residents); GRDP is Statistics Korea's 시도 figure put on
the 2025-12-31 map (kosis_grdp), and the five yields are its total and the value added by groups of its
industries; workers by industry are the 시도 row of the economic census; farm workers are the 시도 row of the
farm census.

Also land-cover shares over the 시도's hexes and, once resources.json is built, the MW of the power plants
mapped there (only the sites above each type's threshold, so not the 시도's total capacity).

Ranks are among the 17 시도 (1 = largest). The label anchor is the 시도's "pole of inaccessibility" on the hex
map (the hex farthest from the border, by hex steps, or one nearly as deep that fits a bigger name), turned
along the 시도's long axis when that helps, and sized to fit the run of its own hexes through the anchor.
`size` assumes EM_PER_CHAR em per character; for a small 시도 the minimum can exceed its width, so the
frontend should still clamp or hide those labels.
"""

from __future__ import annotations

import json
import math
from collections import deque

from ..core.hexgrid import HexGrid
from ..core.paths import WEB_DATA
from ..core.store import load_interim, write_web
from ..core.romanize import unit_name_en
from ..core.text import bi
from .growth import Growth
from .yields import YIELDS, economy

REQUIRES = ["_world", "kr_boundaries", "mois_population", "kosis_grdp", "kosis_economic_census", "kosis_farm",
            "_transit"]
PRODUCES = ["states.json"]

MIN_LABEL_KM, MAX_LABEL_KM = 14.0, 110.0  # suggested font height range, in map units (a hex radius is 25)
EM_PER_CHAR = 1.0  # a Hangul syllable is a full em wide (Latin letters in the original took 0.6)


def label_anchor(grid: HexGrid, owner: list[int], s: int, name: str) -> dict | None:
    """{x, y, angle, size} for state index `s`, or None if it owns no hex.

    angle: degrees, clockwise on screen (y down), in (-90, 90]. size: suggested font height in map km.
    """
    cells = [i for i, o in enumerate(owner) if o == s]
    if not cells:
        return None
    # Multi-source BFS from the border hexes inward.
    dist = {}
    queue = deque()
    for c in cells:
        nb = grid.neighbours(c)
        if len(nb) < 6 or any(owner[n] != s for n in nb):
            dist[c] = 0
            queue.append(c)
    while queue:
        c = queue.popleft()
        for n in grid.neighbours(c):
            if owner[n] == s and n not in dist:
                dist[n] = dist[c] + 1
                queue.append(n)
    pts = {c: grid.center(*grid.col_row(c)) for c in cells}
    mx = sum(p[0] for p in pts.values()) / len(cells)
    my = sum(p[1] for p in pts.values()) / len(cells)

    # Principal axis of the hex centres. Labels stay horizontal unless tilting them
    # along a clearly elongated state (at most 45°) allows a much bigger name.
    sxx = sum((p[0] - mx) ** 2 for p in pts.values())
    syy = sum((p[1] - my) ** 2 for p in pts.values())
    sxy = sum((p[0] - mx) * (p[1] - my) for p in pts.values())
    theta = 0.5 * math.atan2(2 * sxy, sxx - syy)  # (-90°, 90°], clockwise on screen
    angles = [0.0] + ([theta] if 1 <= abs(math.degrees(theta)) <= 45 else [])
    step = grid.radius / 4

    def reach(x: float, y: float, ux: float, uy: float) -> float:
        """Distance (km) from (x, y) along (ux, uy) before leaving the state's hexes."""
        t = 0.0
        while True:
            c = grid.cell_at(x + (t + step) * ux, y + (t + step) * uy)
            if c < 0 or owner[c] != s:
                return t + step / 2
            t += step

    def fit(c: int, t: float) -> float:
        """Font height (km) for a label centred on hex c at angle t: EM_PER_CHAR em per character
        over 90% of the local run through c, and no taller than 80% of the local breadth.
        The run is then re-measured along the label's top and bottom edges (twice), so the
        whole box, not just its centre line, stays inside the state."""
        (x, y), ux, uy = pts[c], math.cos(t), math.sin(t)
        across = 2 * min(reach(x, y, -uy, ux), reach(x, y, uy, -ux))
        h, offsets = 0.8 * across, [0.0]
        for _ in range(3):
            along = min(
                2 * min(reach(x - o * uy, y + o * ux, ux, uy), reach(x - o * uy, y + o * ux, -ux, -uy))
                for o in offsets
            )
            h = min(h, 0.9 * along / (EM_PER_CHAR * max(len(name), 2)))
            offsets = [0.0, h / 2, -h / 2]
        return h

    # Candidates: the pole of inaccessibility and hexes nearly as deep; pick the one (and angle)
    # that fits the biggest label, a tilted label only if it is 25% bigger than a flat one.
    far = max(dist.values())
    best = None
    for c in cells:
        if dist[c] < far - 1:
            continue
        for t in angles:
            size = fit(c, t) / (1.25 if t else 1.0)
            score = (round(size), -math.hypot(pts[c][0] - mx, pts[c][1] - my))
            if best is None or score > best[0]:
                best = (score, c, t, size * (1.25 if t else 1.0))
    _, pole, angle, size = best
    px, py = pts[pole]
    return {
        "x": round(px, 1),
        "y": round(py, 1),
        "angle": round(math.degrees(angle), 1),
        "size": round(max(MIN_LABEL_KM, min(MAX_LABEL_KM, size)), 1),
    }


PCT_KEYS = ["forest", "crop", "pasture", "grass", "shrub", "wetland", "developed"]
ENERGY_NOTE = bi(
    "Only the power plants mapped as resources, each above its type's size threshold, are counted: this "
    "is not the 시도's total generating capacity.",
    "지도에 자원으로 표시한 발전소만 더한 값입니다. 유형별 최소 규모에 못 미치는 발전소는 빠져 있으므로 "
    "시도 전체 발전설비 용량이 아닙니다.")


def land_shares(world: dict, s: int) -> dict | None:
    """Mean world `pct` (0..100) over the state's cells with land-cover samples, as 0..1 fractions."""
    pct, cover, owner = world.get("pct"), world.get("cover"), world["owner"]
    if not pct or not cover:
        return None
    cells = [i for i, o in enumerate(owner) if o == s and cover[i]]
    if not cells:
        return None
    return {k: round(sum(pct[k][i] for i in cells) / len(cells) / 100, 3) for k in PCT_KEYS}


def energy_by_state() -> dict[str, dict] | None:
    """abbr → {unit, total, by_type, sites, note} summed from resources.json items of every MW type
    (states without a mapped site get zeros under "", the default row); None if resources.json is not built."""
    path = WEB_DATA / "resources.json"
    if not path.exists():
        return None
    res = json.loads(path.read_text())
    mw_types = [t["id"] for t in res["types"] if t["unit"] == "MW"]
    mw: dict[str, dict] = {}
    sites: dict[str, dict] = {}
    for it in res["items"]:
        if it["type"] in mw_types and it.get("state"):
            mw.setdefault(it["state"], dict.fromkeys(mw_types, 0))[it["type"]] += it["value"] or 0
            sites.setdefault(it["state"], dict.fromkeys(mw_types, 0))[it["type"]] += 1
    out = {}
    for abbr in ["", *mw]:
        by_type = {k: round(v) for k, v in mw.get(abbr, dict.fromkeys(mw_types, 0)).items()}
        out[abbr] = {"unit": "MW", "total": sum(by_type.values()), "by_type": by_type,
                     "sites": sites.get(abbr, dict.fromkeys(mw_types, 0)), "note": ENERGY_NOTE}
    return out


def build() -> None:
    world = load_interim("_world")
    bounds = load_interim("kr_boundaries")
    population = load_interim("mois_population")
    grdp = load_interim("kosis_grdp")
    jobs = load_interim("kosis_economic_census")
    farm = load_interim("kosis_farm")
    growth = Growth(population, population["year"])
    grid = HexGrid(**world["grid"])
    owner = world["owner"]
    names = {s["fips"]: s for s in bounds["states"]}
    members: dict[str, list[str]] = {}
    for c in bounds["counties"]:
        members.setdefault(c["state_fips"], []).append(c["geoid"])

    subway = load_interim("_transit")["states"]
    energy = energy_by_state()
    if energy is None:
        print("    resources.json not built yet: energy left null")
    states = []
    for i, fips in enumerate(world["states"]):
        meta = names[fips]
        units = members.get(fips, [])
        residents = sum(population["counties"][g]["total"] for g in units)
        econ = economy(residents, jobs["states"].get(fips), farm["states"].get(fips), grdp["states"].get(fips))
        states.append(
            {
                "fips": fips,
                "abbr": meta["abbr"],
                "name": meta["name"],
                "name_en": unit_name_en(meta["name"]),
                **econ,
                "growth": growth.of(units),
                "growth_years": growth.years,
                "ranks": {},
                "label": label_anchor(grid, owner, i, meta["name"]),
                "land": land_shares(world, i),
                "energy": dict(energy.get(meta["abbr"]) or energy[""]) if energy is not None else None,
            }
        )
        if meta["abbr"] in subway:
            states[-1]["subway"] = subway[meta["abbr"]]
    for y in YIELDS:
        key = y["key"]
        ranked = sorted((s for s in states if s["yields"][key] is not None), key=lambda s: -s["yields"][key])
        for r, s in enumerate(ranked, 1):
            s["ranks"][key] = r
        for s in states:
            s["ranks"].setdefault(key, None)
    write_web("states.json", states)
    no_label = [s["abbr"] for s in states if not s["label"]]
    print(f"    {len(states)} 시도" + (f"; no hexes (no label anchor): {', '.join(no_label)}" if no_label else ""))
