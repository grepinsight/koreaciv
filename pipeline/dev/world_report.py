"""Print the numbers that describe a built world: grid, hex counts, 시도 shares against real area,
시군구 without a hex, relief and cover classes, rivers.

    uv run python -m pipeline.dev.world_report

Real areas are the shoelace areas of the 행정동 polygons in the equal-area projection, so the
comparison uses the same outlines the hexes were cut from.
"""

from __future__ import annotations

import json
import math
from collections import Counter

from ..core.geo import HEX_RADIUS_KM, Albers, km
from ..core.paths import WEB_DATA
from ..core.store import load_interim

SHARE_TOLERANCE = 0.2  # a 시도 whose hex share differs from its area share by more than this is flagged
HEX_KM2 = 1.5 * math.sqrt(3) * HEX_RADIUS_KM**2


def ring_area_km2(ring: list, albers: Albers) -> float:
    pts = [albers(lon, lat) for lon, lat in ring]
    return 0.5 * sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))


def polygon_areas(bounds: dict) -> tuple[dict[str, float], dict[str, float]]:
    """(area by 시도 code, area by 시군구 geoid) in km². Holes are wound the other way, so signed areas sum."""
    albers = Albers()
    state_of = {c["geoid"]: c["state_fips"] for c in bounds["counties"]}
    by_state: Counter = Counter()
    by_county: Counter = Counter()
    for d in bounds["dongs"]:
        area = abs(sum(ring_area_km2(r, albers) for r in d["rings"]))
        by_county[d["county"]] += area
        by_state[state_of[d["county"]]] += area
    return dict(by_state), dict(by_county)


def main() -> None:
    w = json.loads((WEB_DATA / "world.json").read_text())
    bounds = load_interim("kr_boundaries")
    g, owner = w["grid"], w["owner"]
    n = g["cols"] * g["rows"]
    land = [i for i in range(n) if owner[i] >= 0]
    print(f"grid {g['cols']} x {g['rows']} = {n} hexes; map {km(w['width']):.0f} x {km(w['height']):.0f} km; hex {HEX_KM2:.1f} km²")
    print(f"land (South Korea) {len(land)}, foreign {sum(o == -2 for o in owner)}, water {sum(o == -1 for o in owner)} "
          f"(ocean {w['water'].count(1)}, coast {w['water'].count(2)}, lake {w['water'].count(3)})")

    state_area, county_area = polygon_areas(bounds)
    total_area = sum(state_area.values())
    hexes = Counter(owner[i] for i in land)
    print(f"\n시도: hexes, hex share, polygon area, area share, ratio (polygon total {total_area:,.0f} km², hex total {len(land) * HEX_KM2:,.0f} km²)")
    for k, s in enumerate(w["states"]):
        share, real = hexes[k] / len(land), state_area[s["fips"]] / total_area
        flag = "  <-- off by more than a fifth" if abs(share / real - 1) > SHARE_TOLERANCE else ""
        print(f"  {s['fips']} {s['abbr']}  {hexes[k]:5d}  {share:6.2%}  {state_area[s['fips']]:8,.0f} km²  {real:6.2%}  {share / real:5.2f}{flag}")

    with_hex = {c for c in w["county"] if c >= 0}
    missing = [c for k, c in enumerate(w["counties"]) if k not in with_hex]
    abbr = {s["fips"]: s["abbr"] for s in w["states"]}
    print(f"\n시군구 with at least one hex: {len(with_hex)} of {len(w['counties'])}; without ({len(missing)}):")
    print("  " + ", ".join(f"{abbr[c['state_fips']]} {c['name']} ({county_area[c['geoid']]:.0f} km²)" for c in missing))

    for key in ("relief", "cover"):
        names = {t["id"]: t["name"] for t in w["tables"][key]}
        counts = Counter(w[key][i] for i in land)
        print(f"\n{key} (South Korean land hexes): " + ", ".join(f"{names[k]} {v} ({v / len(land):.1%})" for k, v in sorted(counts.items())))
    foreign = Counter(w["relief"][i] for i in range(n) if owner[i] == -2)
    print("relief (foreign land hexes): " + ", ".join(f"{k}: {v}" for k, v in sorted(foreign.items())))

    rivers = load_interim("osm_rivers")["rivers"]
    print(f"\nrivers: {len(rivers)} ({len(w['rivers'])} polylines, {sum(len(r['pts']) for r in w['rivers']) // 2} vertices in world.json); by rank {dict(sorted(Counter(r['rank'] for r in rivers).items()))}")
    print("  ten longest: " + ", ".join(f"{r['name']} {r['length_km']:.0f} km" for r in rivers[:10]))


if __name__ == "__main__":
    main()
