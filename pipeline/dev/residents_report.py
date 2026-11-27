"""Numbers behind the per-hex residents and shops, printed for a person to read.

    uv run python -m pipeline.dev.residents_report [--before OLD_lenses.json] [--lattice]

* residents per hex inside a few 시군구: how many distinct values, the smallest and the largest (with --before,
  the same for the density lens of an older lenses.json, so the change can be stated)
* the densest hexes and the busiest hexes of each shop lens, with the 읍면동 that hold most of their residents
* --lattice: the allocation run again at half and at twice the lattice density (about 10 s), and how many
  residents change hex
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

from ..build import residents as residents_builder
from ..build.lenses import land_km2
from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.paths import WEB_DATA
from ..core.store import load_interim

SHOWN = ["31", "47730", "11680", "11110", "51150"]  # 울산 (a 시도), 의성군, 강남구, 종로구, 강릉시
TOP = 20
TOP_SHOPS = 10
DONGS_NAMED = 4


def short(name: str) -> str:
    return name.split(" ", 1)[1] if " " in name else name


def hex_label(res: dict, cell: int) -> str:
    parts = res["dong_parts"][cell]
    names = ", ".join(short(res["dongs"][k]["name"]) for k, _ in parts[:DONGS_NAMED])
    return f"{names}{f' and {len(parts) - DONGS_NAMED} more' if len(parts) > DONGS_NAMED else ''}"


def cells_of(world: dict, code: str) -> list[int]:
    """Land cells whose own 시군구 (world `county`) is `code`, or lies in the 시도 `code`."""
    return [i for i, k in enumerate(world["county"]) if k >= 0 and world["owner"][i] >= 0
            and world["counties"][k].startswith(code)]


def lattice_report(world: dict, bounds: dict, population: dict, grid_pop: dict) -> None:
    grid, proj, owner = HexGrid(**world["grid"]), MapProjection(**world["projection"]), world["owner"]

    def cell_of(lon: float, lat: float) -> int:
        cell = grid.cell_at(*proj(lon, lat))
        return cell if cell >= 0 and owner[cell] >= 0 else -1

    def run(subdivide: int) -> dict[int, float]:
        shares, _ = residents_builder.allocate(bounds["dongs"], grid_pop, cell_of, lambda d, lon, lat: -1, subdivide)
        out: dict[int, float] = defaultdict(float)
        for d, share in zip(bounds["dongs"], shares):
            for cell, s in share.items():
                out[cell] += s * population["dongs"].get(d["code"], 0)
        return out

    base = residents_builder.SUBDIVIDE
    runs = {n: run(n) for n in (base // 2, base, base * 2)}
    fine = runs[base * 2]
    whole = sum(fine.values())
    for n in (base // 2, base):
        moved = sum(abs(runs[n].get(c, 0) - v) for c, v in fine.items()) / 2
        rel = sorted(abs(runs[n].get(c, 0) - v) / v for c, v in fine.items() if v >= 100)
        print(f"  {n} points per pixel side against {base * 2}: {moved:,.0f} residents ({moved / whole:.2%}) on another hex; "
              f"a hex changes by {rel[len(rel) // 2]:.2%} at the median, {rel[int(0.95 * len(rel))]:.2%} at the 95th percentile")


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--before", type=Path, help="an older lenses.json to compare the density lens with")
    p.add_argument("--lattice", action="store_true", help="also rerun the allocation at half and twice the lattice density")
    a = p.parse_args(argv)
    world, res, shops = load_interim("_world"), load_interim("_residents"), load_interim("_shops")
    bounds = load_interim("kr_boundaries")
    grid = HexGrid(**world["grid"])
    land = land_km2(world, grid)
    names = {c["geoid"]: c["name"] for c in bounds["counties"]} | {s["fips"]: s["name"] for s in bounds["states"]}
    people = res["residents"]
    before = None
    if a.before:
        lens = next(l for l in json.loads(a.before.read_text())["lenses"] if l["id"] == "density")
        before = [None if v is None else v * land[i] for i, v in enumerate(lens["values"])]

    print("residents per hex inside one 시군구 or 시도 (hexes filed under it)")
    for code in SHOWN:
        cells = cells_of(world, code)
        now = [people[i] for i in cells]
        line = f"  {names[code]}: {len(cells)} hexes, {len(set(now))} distinct values, {min(now):,} to {max(now):,}"
        if before:
            old = [round(before[i]) for i in cells if before[i] is not None]
            line += f"; before {len(set(old))} distinct values, {min(old):,} to {max(old):,}"
        print(line)

    land_cells = [i for i, o in enumerate(world["owner"]) if o >= 0]
    for label, values in (("now", [people[i] for i in land_cells]),
                          ("before", [round(before[i]) for i in land_cells if before[i] is not None] if before else None)):
        if values:
            ranked = sorted(values)
            marks = ", ".join(f"{q}%: {ranked[int(q / 100 * (len(ranked) - 1))]:,}" for q in (5, 25, 50, 75, 95, 100))
            print(f"residents per land hex, {label}: {len(set(values)):,} distinct values over {len(values):,} hexes; {marks}")

    print(f"the {TOP} densest hexes (residents per km² of land, residents, 읍면동 by residents in the hex)")
    for i in sorted(land_cells, key=lambda i: -people[i] / land[i])[:TOP]:
        print(f"  {people[i] / land[i]:>7,.0f}  {people[i]:>7,}  {hex_label(res, i)}")

    for key, rec in shops["kinds"].items():
        print(f"the {TOP_SHOPS} hexes with the most {key} (shops, residents, 읍면동)")
        for cell, n in sorted(rec["hex"].items(), key=lambda kv: -kv[1])[:TOP_SHOPS]:
            print(f"  {n:>5,}  {people[int(cell)]:>7,}  {hex_label(res, int(cell))}")

    if a.lattice:
        print(f"lattice density (the build uses {residents_builder.SUBDIVIDE} points per pixel side)")
        lattice_report(world, bounds, load_interim("mois_population"), load_interim("worldpop"))


if __name__ == "__main__":
    main()
