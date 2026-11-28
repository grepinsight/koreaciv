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
from ..core.text import Bi, bi, join, same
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
# KHNP's own English names of the sites. 새울 is placed by WRI's Shin-Kori row but is not called that.
NUCLEAR_SITE_EN = {"고리": "Kori", "새울": "Saeul", "월성": "Wolsong", "한빛": "Hanbit", "한울": "Hanul"}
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
# WRI plants (tidied name) whose nearest OpenStreetMap plant is a different plant: they keep WRI's name.
# Saemangeum Ocise is the OCI SE cogeneration plant; the rule matched it to 한화에너지 군산공장 next door.
NO_KOREAN_NAME = {"Saemangeum Ocise"}

# What a tooltip says about where a site's number comes from: [every other type, nuclear].
SOURCE_NOTE = (bi("WRI Global Power Plant Database: the fleet of about 2019.",
                  "WRI Global Power Plant Database: 2019년 무렵의 발전소 현황입니다."),
               bi("원자력안전위원회 unit list (current units); placed at the plant's point in the WRI database.",
                  "원자력안전위원회 호기 목록(현재 호기)이며 위치는 WRI 데이터베이스의 발전소 좌표입니다."))
LEFT_OUT = bi("Mines, steel mills, semiconductor fabs and shipyards are not shown: no key-free public source gives "
              "them as points with a size. Batteries and rooftop solar are not in the plant database.",
              "광산, 제철소, 반도체 공장, 조선소는 표시하지 않습니다. 인증키 없이 받을 수 있는 공개 자료 가운데 규모가 "
              "딸린 좌표를 주는 것이 없기 때문입니다. 배터리 저장장치와 지붕 태양광은 발전소 데이터베이스에 없습니다.")


def _t(id, name, emoji, color, rule, source):
    return {"id": id, "name": name, "category": "energy", "emoji": emoji, "icon": f"r-{id}", "color": color,
            "unit": "MW", "description": rule, "source": source}


def _floor(type_id: str) -> Bi:
    mw = MIN_MW[type_id]
    if not mw:
        return bi("Every site is shown.", "모든 발전소를 표시합니다.")
    return bi(f"Shown where one hex totals at least {mw:,} MW.", f"육각형 한 칸의 합계가 {mw:,} MW 이상인 곳만 표시합니다.")


# `{year}` is filled in by build() with the WRI data year.
ABOUT_WRI = bi("Capacity and position from the WRI Global Power Plant Database, which describes the fleet of about {year}.",
               "용량과 위치는 {year}년 무렵의 현황을 담은 WRI Global Power Plant Database에서 가져왔습니다.")


def _wri(type_id: str, what: Bi, extra: Bi | None = None) -> Bi:
    return join([what, _floor(type_id), ABOUT_WRI, extra])


TYPES = [
    _t("nuclear", bi("Nuclear plant", "원자력발전소"), "☢️", "#e8d44d", bi(
        "Every nuclear site with a reactor in operation. Value is the capacity (MWe) of its operating units in the "
        "regulator's unit list; shut-down units (Kori 1, Wolsong 1) and units under construction are named in the detail "
        "and not counted. Placed at the plant's point in the WRI database.",
        "운영 중인 원자로가 있는 모든 원전 부지입니다. 값은 원자력안전위원회 호기 목록에서 운영 중인 호기의 용량(MWe)을 "
        "koreaciv가 합산한 것입니다. 영구정지 호기(고리 1, 월성 1)와 건설 중인 호기는 상세 설명에만 적고 값에 넣지 "
        "않습니다. 위치는 WRI 데이터베이스의 발전소 좌표입니다."), NSSC),
    _t("coal_plant", bi("Coal power plant", "석탄화력발전소"), "🏭", "#5a5a5a",
       _wri("coal_plant", bi("Coal-fired plants.", "석탄을 때는 발전소입니다.")), WRI),
    _t("gas_plant", bi("Gas power plant", "가스발전소"), "⚡", "#f08a24",
       _wri("gas_plant", bi("Gas-fired plants, mostly LNG combined cycle and district heating.",
                            "가스를 때는 발전소이며 대부분 LNG 복합화력과 지역난방 열병합입니다.")), WRI),
    _t("oil_plant", bi("Oil power plant", "유류발전소"), "🛢️", "#7a5a3a",
       _wri("oil_plant", bi("Oil-fired plants.", "유류를 때는 발전소입니다.")), WRI),
    _t("pumped_storage", bi("Pumped-storage hydro", "양수발전소"), "🔄", "#2f7fb8",
       _wri("pumped_storage",
            bi("The seven pumped-storage plants: two reservoirs that store electricity as lifted water.",
               "양수발전소 일곱 곳입니다. 저수지 두 개 사이로 물을 끌어올려 전기를 저장합니다."),
            bi("The database files them as hydro; they are told apart here by name.",
               "데이터베이스에는 수력으로 실려 있어서 여기서는 이름으로 구분했습니다.")), WRI),
    _t("hydro", bi("Hydroelectric dam", "수력발전소"), "💧", "#3fa7d6",
       _wri("hydro", bi("Conventional hydro plants.", "일반 수력발전소입니다.")), WRI),
    _t("tidal", bi("Tidal power plant", "조력발전소"), "🌊", "#2a9d8f",
       _wri("tidal", bi("Tidal barrages (Sihwa Lake).", "조력발전소입니다(시화호).")), WRI),
    _t("wind", bi("Wind farms", "풍력발전단지"), "🌬️", "#9fd8cb",
       _wri("wind", bi("Wind farms, on land and offshore (drawn on the nearest land hex).",
                       "육상과 해상의 풍력발전단지입니다(해상은 가장 가까운 육지 육각형에 그립니다)."),
            bi("Most wind farms built since are missing.", "그 뒤에 지은 풍력발전단지는 대부분 빠져 있습니다.")), WRI),
    _t("solar", bi("Solar farms", "태양광발전소"), "☀️", "#ffc93c",
       _wri("solar", bi("Utility-scale solar farms.", "사업용 대규모 태양광발전소입니다."),
            bi("The database holds only a few early farms: Korea's solar capacity is many times what is mapped.",
               "데이터베이스에는 초기 발전소 몇 곳만 있어서 실제 태양광 용량은 지도에 표시된 것의 여러 배입니다.")), WRI),
    _t("biomass", bi("Biomass power plant", "바이오매스발전소"), "🌿", "#6a994e",
       _wri("biomass", bi("Biomass-fired plants.", "바이오매스를 때는 발전소입니다.")), WRI),
    _t("waste", bi("Waste-to-energy plant", "폐기물발전소"), "♻️", "#8d99ae",
       _wri("waste", bi("Plants burning landfill gas or waste.", "매립가스나 폐기물을 태우는 발전소입니다.")), WRI),
]
RANK = {t["id"]: i for i, t in enumerate(TYPES)}


def _dated(text: Bi, year: int) -> Bi:
    return bi(text.en.format(year=year), text.ko.format(year=year))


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
        parts = [bi(f"{len(running)} reactors in operation ({min(years)} to {max(years)})",
                    f"운영 중 {len(running)}기({min(years)}~{max(years)}년)")]
        for status, en, ko in (("building", "under construction", "건설 중"), ("shut_down", "shut down for good", "영구정지")):
            n = sum(1 for u in members if u["status"] == status)
            if n:
                parts.append(bi(f"{n} {en}", f"{ko} {n}기"))
        plants.append({"name": bi(NUCLEAR_SITE_EN.get(site, site), site), "mw": sum(u["mw"] for u in running),
                       "lon": at["lon"], "lat": at["lat"],
                       "detail": join(parts, ", ") + bi("; 한국수력원자력 (KHNP)", ", 한국수력원자력")})
    return plants, missing


def korean_names(wri: list[dict], osm: list[dict]) -> dict[str, str]:
    """WRI plant id → Korean name, for the plants an OpenStreetMap plant can name.

    The name comes from the nearest OSM plant within NAME_MATCH_KM that burns the same fuel and, where OSM
    tags a capacity, agrees in size within a factor of NAME_MATCH_SIZE. An OSM plant without a capacity tag
    has to stand within UNSIZED_MATCH_KM. A plant with no such neighbour, or one listed in NO_KOREAN_NAME,
    keeps WRI's name.
    """
    out = {}
    for p in wri:
        if tidy(p["name"]) in NO_KOREAN_NAME:
            continue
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
    """type → plants ({name, mw, lon, lat, detail}). A plant's name is WRI's romanised one in English and the
    `korean` one (WRI id → name) in Korean; a plant without a Korean name shows WRI's in both."""
    korean = korean or {}
    out: dict[str, list[dict]] = defaultdict(list)
    for p in wri:
        t = plant_type(p)
        if t is None:
            continue
        bits = [same(p["owner"]) if p["owner"] else None,
                bi(f"online {p['commissioned']}", f"{p['commissioned']}년 가동") if p["commissioned"] else None]
        english = tidy(p["name"])
        out[t].append({"name": bi(english, korean.get(p["id"]) or english), "mw": p["mw"], "lon": p["lon"],
                       "lat": p["lat"], "detail": join(bits, "; ", ", ") if any(bits) else None})
    return out


def _site_name(names: list[str]) -> str:
    if len(names) <= 2:
        return " + ".join(dict.fromkeys(names))
    return f"{names[0]} (+{len(names) - 1})"


def site_name(names: list[Bi]) -> Bi:
    """Name of a hex's site from its plants' names, largest first: 'A', 'A + B', 'A (+2)'."""
    names = [Bi(en, ko) for en, ko in dict.fromkeys((n.en, n.ko) for n in names)]  # one entry per plant name
    return bi(_site_name([n.en for n in names]), _site_name([n.ko for n in names]))


def _listed(p: dict, lang: str) -> str:
    return f"{p['name'][lang]} {p['mw']:,.0f} MW" + (f" ({p['detail'][lang]})" if p["detail"] else "")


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
            detail = bi(f"{len(group)} plants in this hex: " + "; ".join(_listed(p, "en") for p, _ in group),
                        f"이 육각형의 발전소 {len(group)}곳: " + "; ".join(_listed(p, "ko") for p, _ in group))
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
        "note": join([bi(
            "Totals of the mapped sites only, added up by koreaciv: each type has a size floor (see its description) "
            "and the plant database stops at about 2019, so these are not a 시도's or the nation's full capacity. "
            "The published figure is the nation's installed capacity at the end of the year.",
            "지도에 표시한 발전소만 koreaciv가 합산한 값입니다. 유형마다 최소 규모가 있고(유형 설명 참조) 발전소 "
            "데이터베이스가 2019년 무렵에서 멈춰 있으므로 시도나 전국의 전체 용량이 아닙니다. 공표 수치는 연말 기준 "
            "전국 발전설비 용량입니다."), LEFT_OUT]),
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
    items.sort(key=lambda it: (RANK[it["type"]], -it["value"], it["name"]["ko"]))
    untagged = [it["name"]["ko"] for it in items if not (it["county"] and it["cbsa"] and it["state"])]

    present = {it["type"] for it in items}
    types = [dict(t, description=_dated(t["description"], year)) for t in TYPES if t["id"] in present]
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
    drawn = [n for it in items if it["type"] != "nuclear" for n in re.split(r" \+ | \(\+", it["name"]["ko"])[:2]]
    print(f"    Korean names from OpenStreetMap: {sum(1 for p in others if p['id'] in korean)} of {len(others)} "
          f"non-nuclear plants ({sum(p['mw'] for p in others if p['id'] in korean) / sum(p['mw'] for p in others):.0%} of "
          f"their MW); {sum(1 for n in drawn if re.search('[가-힣]', n))} of {len(drawn)} names on drawn sites")
    if missing:
        print(f"    ! nuclear sites without a WRI point (not drawn): {', '.join(missing)}")
