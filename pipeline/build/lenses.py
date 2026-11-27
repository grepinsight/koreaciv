"""Lenses = per-hex map overlays built from 시군구 data (and land cover).

Each hex is sampled at 7 points (see world.py). A 시군구's residents are spread over the hexes in
proportion to how many of all its sample points fall in each hex, so everyone is counted exactly once.
A 구 too small for any sample point (부산 중구) is added in full to the hex under the centre of its
residents (`_county_points`), or to the nearest land hex of its 시도 when that point is on water.
Density = people ÷ the hex's land area in km²; every other lens is the mean of the 시군구 in the hex,
weighted by those people.

The 시군구 values, their units and their descriptions are the columns of counties.py: a lens and its
Explorer column are one number.
"""

from __future__ import annotations

import math
from collections import Counter

from ..core import geo
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, load_interim_payload, write_web
from . import counties as county_table
from .cities import nearest_land

REQUIRES = ["_world", "_county_points", "mois_population", "kosis_grdp", "nts_income", "kosis_census",
            "kosis_occupation", "kosis_births", "kosis_foreign", "nec_election"]
PRODUCES = ["lenses.json"]

GROUPS = [
    {"id": "people", "name": "People"},
    {"id": "prosperity", "name": "Prosperity"},
    {"id": "knowledge", "name": "Knowledge"},
    {"id": "life", "name": "Daily life"},
    {"id": "faith", "name": "Faith"},
    {"id": "politics", "name": "Politics"},
    {"id": "land", "name": "Land"},
]
PERCENTILES = (0.02, 0.98)
DOMAIN_NOTE = " Colours span the 2nd to 98th percentile of hexes; values beyond are drawn at the end colours."
SYMMETRIC_NOTE = " Colours are centred on zero and reach the 98th percentile of hexes on either side."
SAMPLE_NOTE = "A 20% census sample: a small 군's figure carries sampling error."
THOUSANDS_NOTE = "Published in thousands of workers: coarse in a small 군."
# Diverging ramps read from one dark end through a pale middle to the other dark end.
SHRINK_GROW = ["#7a1f2b", "#c2463d", "#e8a07a", "#efe6d2", "#8fcbb8", "#2e9c8a", "#0f5e57"]
RISK = ["#5c0f1e", "#b0362f", "#e58a5a", "#f1e3c4", "#8cc7b4", "#2f9486", "#0f5e57"]
RED_BLUE = ["#8f1d1d", "#d9443a", "#f0a79c", "#f1eee6", "#a3bdf0", "#3b6fd4", "#1b3f94"]
RELIGION_COLORS = {"buddhist": "#d9a13a", "protestant": "#4f7cc0", "catholic": "#a15bc4"}


def nice(v: float, up: bool) -> float:
    """v rounded outward (up or down) to 2 significant digits."""
    if v == 0:
        return 0
    mag = 10 ** (math.floor(math.log10(abs(v))) - 1)
    return round((math.ceil if up else math.floor)(v / mag) * mag, 10)


def percentile_domain(values: list, log: bool) -> list[float] | None:
    """[2nd, 98th] percentile of the non-null hex values, rounded outward; positive values only on a log scale."""
    vals = sorted(v for v in values if v is not None and (v > 0 or not log))
    if not vals:
        return None
    lo, hi = vals[int(PERCENTILES[0] * (len(vals) - 1))], vals[int(PERCENTILES[1] * (len(vals) - 1))]
    lo, hi = nice(lo, False), nice(hi, True)
    return [lo, hi] if hi > lo else [lo, nice(vals[-1], True)]


def symmetric_domain(values: list) -> list[float] | None:
    """[-m, m], m the 98th percentile of |value| rounded outward: zero sits in the middle of the ramp."""
    vals = sorted(abs(v) for v in values if v is not None)
    if not vals:
        return None
    m = nice(vals[int(PERCENTILES[1] * (len(vals) - 1))], True) or nice(vals[-1], True) or 1
    return [-m, m]


def _lens(key, group, name, icon, emoji, scale, ramp, *, lens_id=None, domain=None, note=None, how=""):
    """A lens over one counties.py column. `domain`: None (percentiles), "symmetric", or a fixed [lo, hi]."""
    return {"key": key, "id": lens_id or key, "group": group, "name": name, "icon": icon, "emoji": emoji,
            "scale": scale, "ramp": ramp, "domain": domain, "note": note, "how": how}


COUNTY_LENSES = [
    _lens("elderly", "people", "Aged 65+", "l-age", "🎂", "linear",
          ["#00224e", "#35456c", "#666970", "#948e77", "#c8b866", "#fee838"]),
    _lens("extinction_risk", "people", "Extinction risk", "l-extinction", "🕯️", "linear", RISK, domain=[0.0, 1.0],
          note="Under 0.5: at risk of extinction (소멸위험지역). Under 0.2: at high risk. The scale stops at 1.",
          how=" Red hexes are below the 0.5 line, green ones above it."),
    _lens("growth", "people", "Population change", "l-growth", "📈", "linear", SHRINK_GROW, domain="symmetric"),
    _lens("fertility", "people", "Fertility", "l-fertility", "👶", "linear",
          ["#2b0b1e", "#5e1742", "#93275f", "#c84f7c", "#ea8fa8", "#fbd9e1"],
          note="2.1 children per woman keeps a population level. The national rate is under 0.8."),
    _lens("foreign", "people", "Foreign residents", "l-foreign-born", "🌍", "linear",
          ["#0b0405", "#382a54", "#395d9c", "#3497a9", "#60ceac", "#def5e5"]),
    _lens("income", "prosperity", "Wage income", "l-income", "💵", "linear",
          ["#3a1c0b", "#7a4413", "#b8781f", "#e3b23c", "#f6e27f", "#fffbe0"],
          note="Average pay of employees, by where they live. Not household income."),
    _lens("gdp_per_capita", "prosperity", "GRDP per resident", "l-gdp", "🏦", "log",
          ["#0b2a2e", "#165a5c", "#2f8f83", "#7cc29a", "#d4ecb0", "#ffffe0"],
          note="Output is counted where people work, residents where they live: office and factory districts read high."),
    _lens("bachelors", "knowledge", "Degrees", "l-degrees", "🎓", "linear",
          ["#08203e", "#0f4c81", "#2a7fc1", "#5fa8e0", "#a6d1f2", "#eaf5ff"], note=SAMPLE_NOTE),
    _lens("professionals", "knowledge", "Professionals", "l-professionals", "💼", "linear",
          ["#1a0a2e", "#3f1d6b", "#6a3fa0", "#9a72c9", "#c9a9e6", "#f3e8ff"], note=THOUSANDS_NOTE),
    _lens("long_commute", "life", "Long commute", "l-commute", "🚇", "linear",
          ["#2b0b1e", "#5e1742", "#93275f", "#c84f7c", "#ea8fa8", "#fbd9e1"], note=SAMPLE_NOTE),
    _lens("transit", "life", "Public transport", "l-transit", "🚌", "linear",
          ["#05201c", "#0e4a41", "#1b7a68", "#3fae8e", "#8fd8b8", "#e2f7ea"], note=SAMPLE_NOTE),
    _lens("religious", "faith", "Religious", "l-faith", "🛕", "linear",
          ["#1a1033", "#3d2466", "#6b3d8f", "#a5649c", "#d99a8f", "#f7dca0"],
          note="What people told the census, not membership rolls. " + SAMPLE_NOTE),
    _lens("vote_margin", "politics", "Presidential vote", "l-vote", "🗳️", "linear", RED_BLUE, domain="symmetric",
          note="Blue: Lee Jae-myung led. Red: Kim Moon-soo led. Share of valid votes, 2025-06-03.",
          how=" A hex shows the lead among the people living in it, not among its land."),
    _lens("turnout", "politics", "Turnout", "l-turnout", "✅", "linear",
          ["#14161f", "#2e2a4a", "#5b3466", "#93405f", "#cf6a4a", "#f4b860"]),
]

# Land lenses from the world builder's per-hex land-cover shares (MODIS IGBP), 0..100 → 0..1.
LAND_LENSES = {
    "forest": (
        ["forest"],
        {
            "name": "Forest", "icon": "l-forest", "emoji": "🌲",
            "ramp": ["#0b1f0f", "#14401c", "#1f6b2b", "#3a9443", "#7fc07a", "#d5efcd"],
            "description": "Share of the hex's land covered by forest (the MODIS IGBP forest classes, 500 m).",
        },
    ),
    "farmland": (
        ["crop", "pasture"],
        {
            "name": "Farmland", "icon": "l-farmland", "emoji": "🚜",
            "ramp": ["#141d05", "#2f4510", "#557019", "#84a02a", "#b8cf55", "#eef7b8"],
            "description": "Share of the hex's land in cropland or pasture (MODIS IGBP, 500 m). Rice paddy is not "
            "told apart from other cropland.",
        },
    ),
    "developed": (
        ["developed"],
        {
            "name": "Built-up", "icon": "l-developed", "emoji": "🏙️",
            "ramp": ["#121218", "#2c2c3c", "#4b4b66", "#727294", "#a3a3c2", "#e2e2f0"],
            "description": "Share of the hex's land that is urban and built-up (MODIS IGBP class 13, 500 m).",
        },
    ),
}


def hex_area_km2(grid: HexGrid) -> float:
    return 1.5 * math.sqrt(3) * geo.km(grid.radius) ** 2


def spread(world: dict, grid: HexGrid, pops: list, points: dict) -> tuple[list, list, list[str], list[str]]:
    """(weights per cell [(county index, people)], unsampled county indices, names moved onto land, geoids lost).

    `pops` is each world county's residents (None = unknown: it weighs nothing)."""
    samples, owner = world["county_samples"], world["owner"]
    total_hits = Counter(k for s in samples for k in s if k >= 0)
    state_index = {fips: i for i, fips in enumerate(world["states"])}
    small_by_cell: dict[int, list[int]] = {}
    unsampled, moved, lost = [], [], []
    for k, geoid in enumerate(world["counties"]):
        if pops[k] is None or total_hits[k]:
            continue
        unsampled.append(k)
        p = points.get(geoid)
        if not p:
            lost.append(geoid)
            continue
        cell = grid.cell_at(p["x"], p["y"])
        if cell < 0 or owner[cell] < 0:
            cell = nearest_land(grid, owner, max(cell, 0), p["x"], p["y"], state_index.get(geoid[:2], -1))
            moved.append(p["name"])
        if cell < 0:
            lost.append(geoid)
            continue
        small_by_cell.setdefault(cell, []).append(k)
    weights: list[list[tuple[int, float]]] = [[] for _ in range(grid.size)]
    for i, s in enumerate(samples):
        if owner[i] < 0:
            continue
        parts = [(k, pops[k] * hits / total_hits[k]) for k, hits in Counter(x for x in s or [] if x >= 0).items()
                 if pops[k] is not None]
        parts += [(k, pops[k]) for k in small_by_cell.get(i, [])]
        weights[i] = parts
    return weights, unsampled, moved, lost


def weighted_mean(weights, cvals: list, digits: int) -> list:
    """Population-weighted mean of the county values over each hex's parts (None where no part has a value)."""
    out = [None] * len(weights)
    for i, parts in enumerate(weights):
        vals = [(cvals[k], p) for k, p in parts if cvals[k] is not None]
        wsum = sum(p for _, p in vals)
        if wsum:
            out[i] = round(sum(v * p for v, p in vals) / wsum, digits)
    return out


def digits_for(fmt: str, values: list) -> int:
    if fmt == "pct":
        return 4
    top = max((abs(v) for v in values if v is not None), default=0)
    return 0 if fmt in ("int", "krw") or top >= 1000 else 3 if top < 10 else 1


def religion_lens(weights, raws: list, pops: list) -> dict:
    """The largest of the three big religions per hex: followers summed over the hex's 시군구 parts."""
    cats = [{"id": key, "name": county_table.RELIGION_NAMES[key], "color": RELIGION_COLORS[key],
             "description": f"More {county_table.RELIGION_NAMES[key]} followers than either of the other two."}
            for key in county_table.MAJOR_RELIGIONS]
    values = []
    for parts in weights:
        tot = Counter()
        for k, p in parts:
            r = raws[k]["religion"]
            if r and pops[k]:
                for key in county_table.MAJOR_RELIGIONS:
                    tot[key] += (r.get(key) or 0) * p / pops[k]
        best = max(county_table.MAJOR_RELIGIONS, key=lambda key: tot[key]) if tot else None
        values.append(county_table.MAJOR_RELIGIONS.index(best) if best and tot[best] > 0 else None)
    f = county_table.BY_KEY["religion"]
    return {
        "id": "religion", "group": "faith", "name": "Largest religion", "icon": "l-faith-tradition", "emoji": "⛪",
        "unit": "largest of Buddhist, Protestant and Catholic", "format": "category", "scale": "linear",
        "higher_is": "neutral", "source": f.source, "categories": cats, "ramp": [c["color"] for c in cats],
        "domain": [0, len(cats) - 1],
        "note": "Largest of the three, not a majority: people without a religion outnumber all three in most places.",
        "description": f.description + " A hex adds up each religion's followers over the 시군구 in it, in proportion "
        "to how much of each 시군구 the hex holds.",
        "values": values,
    }


def build() -> None:
    world = load_interim("_world")
    points = load_interim("_county_points")["counties"]
    pop_payload = load_interim_payload("mois_population")
    units = county_table.Units()
    grid = HexGrid(**world["grid"])
    owner = world["owner"]
    samples = world["county_samples"]

    raws = [units.raw(g) for g in world["counties"]]
    pops = [r["population"] for r in raws]
    cols = [county_table.unit_values(r) for r in raws]
    weights, unsampled, moved, lost = spread(world, grid, pops, points)

    area = hex_area_km2(grid)
    density = [None] * grid.size
    for i, parts in enumerate(weights):
        if not parts:
            continue
        s = samples[i] or []
        land = sum(1 for x in s if x >= 0) or 1  # a hex whose samples all miss land still counts its centre
        density[i] = round(sum(p for _, p in parts) / (area * land / max(len(s), 1)), 2)

    total_units = sum(p for p in pops if p is not None)
    total_hexes = sum(p for parts in weights for _, p in parts)
    print(f"    residents on hexes {total_hexes:,.0f} of {total_units:,.0f} ({total_hexes / total_units:.4%})")
    names = {g: p["name"] for g, p in points.items()}
    if unsampled:
        print(f"    {len(unsampled)} 시군구 hit by no sample, placed by the centre of their residents: "
              + ", ".join(names[world["counties"][k]] for k in unsampled))
    if moved:
        print(f"    of those, moved off water onto land: {', '.join(moved)}")
    if lost:
        print(f"    ! {len(lost)} 시군구 not placed: {', '.join(lost)}")

    pop_field = county_table.BY_KEY["population"]
    lenses = [
        {
            "id": "density", "group": "people", "name": "Population", "icon": "l-people", "emoji": "👥",
            "unit": "people / km²", "format": "int", "scale": "log",
            "ramp": ["#1b1035", "#4b2377", "#9a3b8a", "#e0645e", "#f9b24a", "#fff3a8"], "higher_is": "neutral",
            "source": pop_field.source,
            "description": "Registered residents per km² of land. Each 시군구's residents are spread over its hexes in "
            f"proportion to how much of it each hex covers. {pop_field.description}",
            "values": density,
        }
    ]
    for spec in COUNTY_LENSES:
        f = county_table.BY_KEY[spec["key"]]
        cvals = [c[spec["key"]] for c in cols]
        values = weighted_mean(weights, cvals, digits_for(f.format, cvals))
        lens = {
            "id": spec["id"], "group": spec["group"], "name": spec["name"], "icon": spec["icon"], "emoji": spec["emoji"],
            "unit": f.unit, "format": f.format, "scale": spec["scale"], "ramp": spec["ramp"], "higher_is": f.higher_is,
            "source": f.source,
            "description": f.description + " A hex shows the mean of the 시군구 in it, weighted by the residents of each "
            "that the hex holds." + spec["how"],
            "values": values,
        }
        if spec["note"]:
            lens["note"] = spec["note"]
        if spec["domain"] == "symmetric":
            lens["domain"] = symmetric_domain(values)
            lens["description"] += SYMMETRIC_NOTE
        elif spec["domain"]:
            lens["domain"] = list(spec["domain"])
        lenses.append(lens)
        if spec["id"] == "religious":
            lenses.append(religion_lens(weights, raws, pops))

    pct = world.get("pct")
    if pct:
        cover = world.get("cover") or [1] * grid.size  # cover 0 = no land-cover samples: no data, not 0%
        for lid, (keys, meta) in LAND_LENSES.items():
            values = [
                round(sum(pct[k][i] for k in keys) / 100, 2) if owner[i] >= 0 and cover[i] else None
                for i in range(grid.size)
            ]
            lenses.append(
                {
                    "id": lid, "group": "land", **meta, "unit": "share of land", "format": "pct",
                    "scale": "linear", "higher_is": "neutral", "source": "modis_landcover", "values": values,
                }
            )
    else:
        print("    _world has no land-cover shares (pct) yet: land lenses skipped")

    for lens in lenses:
        if "domain" in lens:  # fixed by the lens itself (categorical, symmetric, or a named threshold)
            continue
        lens["domain"] = percentile_domain(lens["values"], lens["scale"] == "log")
        lens["description"] += DOMAIN_NOTE

    groups = [g for g in GROUPS if any(l["group"] == g["id"] for l in lenses)]
    write_web("lenses.json", {"vintage": pop_payload["vintage"], "groups": groups, "lenses": lenses})
    print(f"    {len(lenses)} lenses in {len(groups)} groups")


def check(web_dir) -> list[tuple[str, str]]:
    """The 시군구 lenses: every one present, with the caveats their sources need, and how many hexes each covers
    (pipeline.check validates the general shape)."""
    import json
    from pathlib import Path

    path = Path(web_dir) / "lenses.json"
    if not path.exists():
        return [("NOTE", "lenses.json missing (pipeline.check reports it)")]
    doc = json.loads(path.read_text())
    by_id = {l.get("id"): l for l in doc.get("lenses", []) if isinstance(l, dict)}
    out = []
    if not any(spec["id"] in by_id for spec in COUNTY_LENSES):
        return [("NOTE", "lenses.json has none of the 시군구 lenses (only density or land lenses were built)")]
    for spec in COUNTY_LENSES:
        lens = by_id.get(spec["id"])
        if lens is None:
            out.append(("FAIL", f"lens {spec['id']}: missing from lenses.json"))
            continue
        if spec["note"] and not lens.get("note"):
            out.append(("FAIL", f"lens {spec['id']}: the legend caveat (note) is required"))
        if spec["domain"] == "symmetric" and (lens.get("domain") or [0, 0])[0] != -(lens.get("domain") or [0, 1])[1]:
            out.append(("FAIL", f"lens {spec['id']}: domain must be centred on zero, got {lens.get('domain')}"))
        nums = sorted(v for v in lens.get("values") or [] if v is not None)
        if nums:
            out.append(("PASS", f"lens {spec['id']}: {len(nums)} hexes, median {nums[len(nums) // 2]}, range {nums[0]} to {nums[-1]}"))
    rel = by_id.get("religion")
    if rel:
        cats = rel.get("categories") or []
        counts = Counter(v for v in rel.get("values") or [] if v is not None)
        out.append(("PASS", "lens religion: " + ", ".join(f"{cats[i]['id']} {c} hexes" for i, c in counts.most_common() if i < len(cats))))
    else:
        out.append(("FAIL", "lens religion: missing from lenses.json"))
    return out
