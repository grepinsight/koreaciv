"""Shops per hex and per 시군구, from the lattice counts of the `sbiz_shops` source.

A shop belongs to the hex its coordinates fall in and to the 시군구 whose outline holds them on the pipeline's
own map, whatever 시군구 code the file gives it. A hex that is mostly sea is a water hex even where a strip of it is
inhabited coast (제주 용담, 동해 천곡, small islands). residents.py counts such people on the land hexes of their
읍면동, or on the nearest land hex when it has none; a shop there goes to the nearest land hex (`moved`). That holds only for a shop inside a 시군구
outline with a land hex within NEAR_RINGS hexes. Any other shop off the land hexes (in the sea, on a far
island, a wrong coordinate) is on no hex: it is counted in `outside` and reported.
"""

from __future__ import annotations

from collections import Counter

from ..core.admin import AdminIndex
from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, load_interim_payload, save_interim
from ..sources import sbiz_shops
from .cities import nearest_land

REQUIRES = ["_world", "kr_boundaries", "sbiz_shops"]
PRODUCES = ["_shops"]
NEAR_RINGS = 2


def place(bins: list, bin_deg: float, cell_of, county_of) -> dict:
    """{hex {cell: shops}, counties {county index: shops}, moved, outside, no_county} for one kind's lattice counts
    (build() saves `counties` by geoid).

    `cell_of(lon, lat)` is (land hex or -1, True when the shop was moved there off a water hex);
    `county_of(lon, lat)` the 시군구 index or -1."""
    hexes: Counter = Counter()
    counties: Counter = Counter()
    moved = outside = no_county = 0
    for x, y, n in bins:
        lon, lat = x * bin_deg, y * bin_deg
        (cell, was_moved), county = cell_of(lon, lat), county_of(lon, lat)
        if cell >= 0:
            hexes[cell] += n
            moved += n * was_moved
        else:
            outside += n
        if county >= 0:
            counties[county] += n
        else:
            no_county += n
    return {"hex": dict(hexes), "counties": dict(counties), "moved": moved, "outside": outside, "no_county": no_county}


def build() -> None:
    world = load_interim("_world")
    payload = load_interim_payload("sbiz_shops")
    shops = payload["data"]
    grid, proj, owner = HexGrid(**world["grid"]), MapProjection(**world["projection"]), world["owner"]
    admin = AdminIndex(load_interim("kr_boundaries"), proj)
    if [c["geoid"] for c in admin.counties] != world["counties"] or [s["fips"] for s in admin.states] != world["states"]:
        raise RuntimeError("_world and kr_boundaries list the 시군구 or 시도 in different orders: rebuild world")
    where: dict[tuple[float, float], tuple[tuple[int, bool], int]] = {}

    def locate(lon: float, lat: float) -> tuple[tuple[int, bool], int]:
        at = where.get((lon, lat))
        if at is None:
            x, y = proj(lon, lat)
            cell, county = grid.cell_at(x, y), admin.county_at(x, y)
            on_land = cell >= 0 and owner[cell] >= 0
            if not on_land:
                cell = nearest_land(grid, owner, cell, x, y, admin.county_state[county], NEAR_RINGS) if cell >= 0 and county >= 0 else -1
            at = where[(lon, lat)] = ((cell, cell >= 0 and not on_land), county)
        return at

    kinds = {}
    for kind in sbiz_shops.KINDS:
        rec = shops["kinds"][kind.key]
        out = place(rec["bins"], shops["bin_deg"], lambda lon, lat: locate(lon, lat)[0], lambda lon, lat: locate(lon, lat)[1])
        binned = sum(n for _, _, n in rec["bins"])
        kinds[kind.key] = {**out, "counties": {world["counties"][k]: n for k, n in out["counties"].items()},
                           "total": rec["total"], "no_coordinates": rec["total"] - binned}
        print(f"    {kind.name.ko}: {rec['total']:,} in the file, {sum(out['hex'].values()):,} on {len(out['hex']):,} hexes "
              f"({out['moved']:,} moved off a water hex), {out['outside']:,} on no hex, {out['no_county']:,} in no 시군구 outline")
    save_interim("_shops", {"quarter": shops["quarter"], "vintage": payload["vintage"], "kinds": kinds})


def check(web_dir) -> list[tuple[str, str]]:
    """Every shop of the file is accounted for: on a hex or reported as on none, in a 시군구 or reported as in none."""
    try:
        shops, source = load_interim("_shops"), load_interim("sbiz_shops")
    except FileNotFoundError as exc:
        return [("NOTE", f"shops: {exc}")]
    out = []
    for kind in sbiz_shops.KINDS:
        rec, total = shops["kinds"][kind.key], source["kinds"][kind.key]["total"]
        in_class = sum(n for code, (_, n) in source["classes"].items() if sbiz_shops.classify(code) == kind.key)
        on_hex, in_county = sum(rec["hex"].values()), sum(rec["counties"].values())
        ok = (total == in_class and on_hex + rec["outside"] + rec["no_coordinates"] == total
              and in_county + rec["no_county"] + rec["no_coordinates"] == total)
        out.append(("PASS" if ok else "FAIL",
                    f"{kind.key}: {total:,} in the file ({shops['quarter']}), {on_hex:,} on hexes ({rec['moved']:,} moved off "
                    f"a water hex), {rec['outside']:,} on no hex, {rec['no_county']:,} in no 시군구 outline, "
                    f"{rec['no_coordinates']:,} without coordinates"))
    return out
