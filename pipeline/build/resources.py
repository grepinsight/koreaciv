"""Tile resources: the power plants of South Korea, placed on the hex map.

Like strategic resources on a Civ tile, but only sizeable sites. Plants of one type that share a hex are
one site (Korean plants are filed unit by unit and company by company: 보령 and 신보령 stand side by side),
and a site is shown when its hex total reaches the type's threshold, stated in the type's description.

Nuclear sites come from the regulator's list of reactor units (current status and capacity), placed at the
plant's point in the WRI database. Every other plant comes from the WRI Global Power Plant Database, which
describes the fleet of about 2019. WRI names plants in romanised English; a plant takes its Korean name
from the OpenStreetMap plant of the same fuel and size standing at the same place (korean_names).

Each item is tagged with its 시군구, city and 시도, and `summary` totals the mapped sites per type, nationally
and per 시도, beside the published national capacity.

`types` is listed in rank order (most significant first); the frontend uses that order when only one icon
fits a cell.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict

from ..core.geo import haversine_km
from ..core.store import load_interim, load_interim_payload, write_web
from .sites import SiteLocator

REQUIRES = ["_world", "kr_boundaries", "wri_power", "nssc_nuclear", "kpx_capacity", "osm_power"]
PRODUCES = ["resources.json"]

WRI, NSSC = "wri_power", "nssc_nuclear"
# Minimum MW a hex must total for the type to be drawn there. usaciv drew single plants of 1,000 MW and
# more and wind or solar hexes of 500 MW: on 25 km hexes, for a grid eight times the size. Korea's whole
# mapped fleet is 132 plants, so the floors sit where a plant matters to its region.
MIN_MW = {
    "nuclear": 0, "coal_plant": 300, "gas_plant": 500, "oil_plant": 250, "pumped_storage": 0, "hydro": 100,
    "tidal": 0, "wind": 20, "solar": 10, "biomass": 100, "waste": 50,
}
FUEL_TYPE = {
    "Coal": "coal_plant", "Gas": "gas_plant", "Oil": "oil_plant", "Hydro": "hydro", "Wave and Tidal": "tidal",
    "Wind": "wind", "Solar": "solar", "Biomass": "biomass", "Waste": "waste",
}
NUCLEAR_FUEL = "Nuclear"
# WRI files pumped storage as plain hydro. These are its names for the seven pumped-storage plants of
# 한국수력원자력 (양양, 예천, 산청, 청송, 무주, 삼랑진, 청평양수); typed by hand.
PUMPED_STORAGE = {"Yangyang", "Yecheon", "Sancheong", "Cheongsong", "Muju", "Samnangjin", "Cheongpyeong"}
# A nuclear site as the regulator names it → the WRI row whose point places it. WRI's Shin-Kori row covers
# units that were later renamed 새울 1 and 2. Typed by hand: the regulator's file has no coordinates.
NUCLEAR_SITE_WRI = {"고리": "Kori", "새울": "Shin-Kori", "월성": "Wolsong", "한빛": "Hanbit", "한울": "Hanul"}
NEW_UNIT_PREFIX = "신"  # 신고리, 신월성 and 신한울 units stand on the 고리, 월성 and 한울 sites
_NOISE = re.compile(r"\s*\([^)]*\)|\s+power station$", re.I)

# WRI fuel → the OpenStreetMap `plant:source` values that mean the same fuel.
FUEL_KIND = {
    "Coal": {"coal"}, "Gas": {"gas"}, "Oil": {"oil"}, "Biomass": {"biomass", "biofuel"}, "Waste": {"waste", "biogas"},
    "Hydro": {"hydro"}, "Wind": {"wind"}, "Solar": {"solar"}, "Wave and Tidal": {"tidal"},
}
NAME_MATCH_KM = 4.0  # a WRI point and the OSM plant it names are both somewhere on the same plant site
NAME_MATCH_SIZE = 2.0  # and their capacities agree within this factor (a fuel cell beside a coal plant is not it)
UNSIZED_MATCH_KM = 1.0  # an OSM plant without a capacity tag has to stand this close
_PLANT_SUFFIX = re.compile(r"\s*(발전소|발전본부)$")

# What a tooltip says about where a site's number comes from: [every other type, nuclear].
SOURCE_NOTE = ("WRI Global Power Plant Database: the fleet of about 2019.",
               "원자력안전위원회 unit list (current units); placed at the plant's point in the WRI database.")
LEFT_OUT = ("Mines, steel mills, semiconductor fabs and shipyards are not shown: no key-free public source gives "
            "them as points with a size. Batteries and rooftop solar are not in the plant database.")


def _t(id, name, emoji, color, rule, source):
    return {"id": id, "name": name, "category": "energy", "emoji": emoji, "icon": f"r-{id}", "color": color,
            "unit": "MW", "description": rule, "source": source}


def _floor(type_id: str) -> str:
    mw = MIN_MW[type_id]
    return f"Shown where one hex totals at least {mw:,} MW." if mw else "Every site is shown."


ABOUT_WRI = "Capacity and position from the WRI Global Power Plant Database, which describes the fleet of about {year}."

TYPES = [
    _t("nuclear", "Nuclear plant", "☢️", "#e8d44d",
       "Every nuclear site with a reactor in operation. Value is the capacity (MWe) of its operating units in the "
       "regulator's unit list; shut-down units (고리 1, 월성 1) and units under construction are named in the detail "
       "and not counted. Placed at the plant's point in the WRI database.", NSSC),
    _t("coal_plant", "Coal power plant", "🏭", "#5a5a5a", f"Coal-fired plants. {_floor('coal_plant')} {ABOUT_WRI}", WRI),
    _t("gas_plant", "Gas power plant", "⚡", "#f08a24",
       f"Gas-fired plants, mostly LNG combined cycle and district heating. {_floor('gas_plant')} {ABOUT_WRI}", WRI),
    _t("oil_plant", "Oil power plant", "🛢️", "#7a5a3a", f"Oil-fired plants. {_floor('oil_plant')} {ABOUT_WRI}", WRI),
    _t("pumped_storage", "Pumped-storage hydro", "🔄", "#2f7fb8",
       f"The seven pumped-storage plants: two reservoirs that store electricity as lifted water. {_floor('pumped_storage')} "
       f"{ABOUT_WRI} The database files them as hydro; they are told apart here by name.", WRI),
    _t("hydro", "Hydroelectric dam", "💧", "#3fa7d6", f"Conventional hydro plants. {_floor('hydro')} {ABOUT_WRI}", WRI),
    _t("tidal", "Tidal power plant", "🌊", "#2a9d8f",
       f"Tidal barrages (시화호). {_floor('tidal')} {ABOUT_WRI}", WRI),
    _t("wind", "Wind farms", "🌬️", "#9fd8cb",
       f"Wind farms, on land and offshore (drawn on the nearest land hex). {_floor('wind')} {ABOUT_WRI} "
       "Most wind farms built since are missing.", WRI),
    _t("solar", "Solar farms", "☀️", "#ffc93c",
       f"Utility-scale solar farms. {_floor('solar')} {ABOUT_WRI} The database holds only a few early farms: "
       "Korea's solar capacity is many times what is mapped.", WRI),
    _t("biomass", "Biomass power plant", "🌿", "#6a994e", f"Biomass-fired plants. {_floor('biomass')} {ABOUT_WRI}", WRI),
    _t("waste", "Waste-to-energy plant", "♻️", "#8d99ae",
       f"Plants burning landfill gas or waste. {_floor('waste')} {ABOUT_WRI}", WRI),
]
RANK = {t["id"]: i for i, t in enumerate(TYPES)}


def tidy(name: str) -> str:
    """WRI's plant name without its bracketed alias or 'power station': 'Boryeong (poryang)' → 'Boryeong'."""
    return _NOISE.sub("", name).strip()


def plant_type(plant: dict) -> str | None:
    """The resource type of a WRI plant; None for nuclear rows, which the regulator's list replaces."""
    if plant["fuel"] == NUCLEAR_FUEL:
        return None
    if plant["fuel"] == "Hydro" and tidy(plant["name"]) in PUMPED_STORAGE:
        return "pumped_storage"
    return FUEL_TYPE[plant["fuel"]]


def nuclear_site(plant: str) -> str:
    """The site a reactor unit stands on: 신고리 → 고리; 새울 is its own site."""
    base = plant[len(NEW_UNIT_PREFIX):] if plant.startswith(NEW_UNIT_PREFIX) else plant
    return base if base in NUCLEAR_SITE_WRI else plant


def nuclear_plants(units: list[dict], wri: list[dict]) -> tuple[list[dict], list[str]]:
    """Sites with an operating unit as plants ({name, mw, lon, lat, detail}); and sites without a WRI point."""
    point = {tidy(p["name"]): p for p in wri if p["fuel"] == NUCLEAR_FUEL}
    sites: dict[str, list[dict]] = defaultdict(list)
    for u in units:
        sites[nuclear_site(u["plant"])].append(u)
    plants, missing = [], []
    for site, members in sites.items():
        running = [u for u in members if u["status"] == "operating"]
        if not running:
            continue
        at = point.get(NUCLEAR_SITE_WRI.get(site, ""))
        if at is None:
            missing.append(site)
            continue
        years = [u["online"] for u in running if u["online"]]
        parts = [f"{len(running)} reactors in operation ({min(years)} to {max(years)})"]
        for status, label in (("building", "under construction"), ("shut_down", "shut down for good")):
            n = sum(1 for u in members if u["status"] == status)
            if n:
                parts.append(f"{n} {label}")
        plants.append({"name": site, "mw": sum(u["mw"] for u in running), "lon": at["lon"], "lat": at["lat"],
                       "detail": ", ".join(parts) + "; 한국수력원자력 (KHNP)"})
    return plants, missing


def korean_names(wri: list[dict], osm: list[dict]) -> dict[str, str]:
    """WRI plant id → Korean name, for the plants an OpenStreetMap plant can name.

    The name comes from the nearest OSM plant within NAME_MATCH_KM that burns the same fuel and, where OSM
    tags a capacity, agrees in size within a factor of NAME_MATCH_SIZE. An OSM plant without a capacity tag
    has to stand within UNSIZED_MATCH_KM. A plant with no such neighbour keeps WRI's name.
    """
    out = {}
    for p in wri:
        kind = FUEL_KIND.get(p["fuel"], set())
        best = None
        for o in osm:
            if not kind & set(o["sources"]):
                continue
            km = haversine_km((p["lon"], p["lat"]), (o["lon"], o["lat"]))
            if o["mw"] and p["mw"]:
                ok = km <= NAME_MATCH_KM and max(o["mw"], p["mw"]) / min(o["mw"], p["mw"]) <= NAME_MATCH_SIZE
            else:
                ok = km <= UNSIZED_MATCH_KM
            if ok and (best is None or km < best[0]):
                best = (km, o["name"])
        if best:
            out[p["id"]] = _PLANT_SUFFIX.sub("", best[1])
    return out


def wri_plants(wri: list[dict], year: int, korean: dict[str, str] | None = None) -> dict[str, list[dict]]:
    """type → plants ({name, mw, lon, lat, detail}); `korean` (WRI id → name) replaces WRI's romanised names."""
    korean = korean or {}
    out: dict[str, list[dict]] = defaultdict(list)
    for p in wri:
        t = plant_type(p)
        if t is None:
            continue
        bits = [b for b in (p["owner"], f"online {p['commissioned']}" if p["commissioned"] else None) if b]
        out[t].append({"name": korean.get(p["id"]) or tidy(p["name"]), "mw": p["mw"], "lon": p["lon"], "lat": p["lat"],
                       "detail": "; ".join(bits)})
    return out


def site_name(names: list[str]) -> str:
    """Name of a hex's site from its plants' names, largest first: 'A', 'A + B', 'A (+2)'."""
    names = list(dict.fromkeys(names))
    if len(names) <= 2:
        return " + ".join(names)
    return f"{names[0]} (+{len(names) - 1})"


def cluster(type_id: str, plants: list[dict], loc: SiteLocator, min_mw: float) -> tuple[list[dict], int]:
    """One item per hex whose plants of this type total at least `min_mw`; and how many plants had no land hex.

    The item stands at its largest plant's point (settled to the hex centre when that point is off the hex).
    """
    by_cell: dict[int, list[tuple[dict, dict]]] = defaultdict(list)
    lost = 0
    for p in plants:
        at = loc.place(p["lon"], p["lat"], settle=True)
        if at is None:
            lost += 1
            continue
        by_cell[at["cell"]].append((p, at))
    items = []
    for group in by_cell.values():
        total = sum(p["mw"] for p, _ in group)
        if total < min_mw:
            continue
        group.sort(key=lambda g: -g[0]["mw"])
        lead, at = group[0]
        if len(group) == 1:
            detail = lead["detail"]
        else:
            detail = f"{len(group)} plants in this hex: " + "; ".join(
                f"{p['name']} {p['mw']:,.0f} MW" + (f" ({p['detail']})" if p["detail"] else "") for p, _ in group)
        items.append({"type": type_id, "name": site_name([p["name"] for p, _ in group]), "value": round(total),
                      "detail": detail, "plants": len(group), "source_note": SOURCE_NOTE[type_id == "nuclear"], **at})
    return items, lost


def summarize(items: list[dict], types: list[dict], national: dict) -> dict:
    """Totals of the mapped items: national and per 시도 {type: {count, value, unit}}, beside the published capacity."""
    def blank(t):
        return {"count": 0, "value": 0, "unit": t["unit"]}

    by_id = {t["id"]: t for t in types}
    nation = {t["id"]: blank(t) for t in types}
    states: dict[str, dict] = {}
    for it in items:
        t = by_id[it["type"]]
        for row in (nation[t["id"]], states.setdefault(it["state"], {}).setdefault(t["id"], blank(t))):
            row["count"] += 1
            row["value"] += it["value"]
    mapped = sum(r["value"] for r in nation.values())
    newest = max(national["years"])
    return {
        "note": "Totals of the mapped sites only: each type has a size floor (see its description) and the plant "
                "database stops at about 2019, so these are not a 시도's or the nation's full capacity. "
                f"The published figure is the nation's installed capacity at the end of the year. {LEFT_OUT}",
        "mapped_mw": mapped,
        "published": {y: v["total"] for y, v in sorted(national["years"].items())},
        "published_by_source": national["years"][newest]["by_source"],
        "published_year": int(newest),
        "national": nation,
        "states": dict(sorted(states.items())),
    }


def build() -> None:
    world = load_interim("_world")
    loc = SiteLocator(world, load_interim("kr_boundaries"))
    wri_p, nssc_p = load_interim_payload(WRI), load_interim_payload(NSSC)
    wri, year = wri_p["data"]["plants"], wri_p["data"]["data_year"]
    national = load_interim("kpx_capacity")

    osm_p = load_interim_payload("osm_power")
    korean = korean_names(wri, osm_p["data"]["plants"])
    by_type = wri_plants(wri, year, korean)
    by_type["nuclear"], missing = nuclear_plants(nssc_p["data"]["units"], wri)
    items, lost, below = [], 0, Counter()
    for t in TYPES:
        plants = by_type.get(t["id"], [])
        made, n_lost = cluster(t["id"], plants, loc, MIN_MW[t["id"]])
        items += made
        lost += n_lost
        below[t["id"]] = len(plants) - n_lost - sum(it["plants"] for it in made)
    items.sort(key=lambda it: (RANK[it["type"]], -it["value"], it["name"]))
    untagged = [it["name"] for it in items if not (it["county"] and it["cbsa"] and it["state"])]

    present = {it["type"] for it in items}
    types = [dict(t, description=t["description"].format(year=year)) for t in TYPES if t["id"] in present]
    doc = {
        "version": 1,
        "vintage": {"plants": wri_p["vintage"], "nuclear": nssc_p["vintage"], "names": osm_p["vintage"]},
        "sources": [WRI, NSSC, "kpx_capacity", "osm_power"],
        "notes": LEFT_OUT,
        "types": types,
        "items": items,
        "summary": summarize(items, types, national),
    }
    write_web("resources.json", doc)
    counts = Counter(it["type"] for it in items)
    print("    " + ", ".join(f"{t['id']} {counts[t['id']]}" for t in TYPES))
    s = doc["summary"]
    print(f"    {len(items)} sites, {s['mapped_mw']:,} MW mapped; published national capacity "
          + ", ".join(f"{y}: {v:,} MW" for y, v in s["published"].items()))
    print(f"    {sum(below.values())} plants sit in hexes below their type's floor; {lost} had no land hex nearby; "
          f"{len(untagged)} sites without a 시군구 or city")
    others = [p for p in wri if plant_type(p)]
    drawn = [n for it in items if it["type"] != "nuclear" for n in re.split(r" \+ | \(\+", it["name"])[:2]]
    print(f"    Korean names from OpenStreetMap: {sum(1 for p in others if p['id'] in korean)} of {len(others)} "
          f"non-nuclear plants ({sum(p['mw'] for p in others if p['id'] in korean) / sum(p['mw'] for p in others):.0%} of "
          f"their MW); {sum(1 for n in drawn if re.search('[가-힣]', n))} of {len(drawn)} names on drawn sites")
    if missing:
        print(f"    ! nuclear sites without a WRI point (not drawn): {', '.join(missing)}")
