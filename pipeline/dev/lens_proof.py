"""Draw one lens as a PNG without the web app, to check it by eye.

    uv run python -m pipeline.dev.lens_proof OUT.png --lens density [--data web/data]
        [--window 126.6,37.2,127.5,37.8] [--domain 5,20000] [--px-per-hex 12]

The lens is drawn with its own ramp, scale and domain (--domain overrides it, so two files can be compared in the
same colours). Water is dark blue, a land hex without a value grey, a zero on a log lens a darker grey (the page
draws dimmed terrain there), 시도 borders dark lines. --window is a longitude and latitude box
(west,south,east,north).
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from ..build import lenses
from ..core.geo import MapProjection
from ..core.hexgrid import SQRT3, HexGrid
from ..core.paths import WEB_DATA
from .proof_map import BORDER, WATER_COLOURS, encode_png

NO_VALUE = (70, 70, 74)
NONE_HERE = (46, 48, 50)  # about what web/js/world.js noneRGB makes of lowland terrain
SEA = WATER_COLOURS[1]


def ramp_colour(ramp: list[str], t: float) -> tuple[int, int, int]:
    stops = [tuple(bytes.fromhex(c[1:])) for c in ramp]
    at = min(max(t, 0.0), 1.0) * (len(stops) - 1)
    k = min(int(at), len(stops) - 2)
    return tuple(round(a + (b - a) * (at - k)) for a, b in zip(stops[k], stops[k + 1]))


def lens_colours(lens: dict, world: dict, domain: list[float] | None = None) -> list[tuple[int, int, int]]:
    lo, hi = domain or lens["domain"]
    log = lens["scale"] == "log"
    span = math.log(hi / lo) if log else hi - lo
    out = []
    for i, v in enumerate(lens["values"]):
        if world["owner"][i] < 0:
            out.append(WATER_COLOURS.get(world["water"][i], SEA) if world["water"][i] else NO_VALUE)
        elif v is None:
            out.append(NO_VALUE)
        elif log and v <= 0:
            out.append(NONE_HERE)
        else:
            out.append(ramp_colour(lens["ramp"], (math.log(max(v, 1e-9) / lo) if log else v - lo) / span))
    return out


def render(world: dict, colours: list, px_per_hex: float, window: tuple[float, float, float, float] | None):
    grid = HexGrid(**world["grid"])
    scale = px_per_hex / (SQRT3 * grid.radius)
    x0, y0, x1, y1 = 0.0, 0.0, world["width"], world["height"]
    if window:
        proj = MapProjection(**world["projection"])
        west, south, east, north = window
        corners = [proj(lon, lat) for lon in (west, east) for lat in (south, north)]
        x0, x1 = min(c[0] for c in corners), max(c[0] for c in corners)
        y0, y1 = min(c[1] for c in corners), max(c[1] for c in corners)
    width, height = round((x1 - x0) * scale), round((y1 - y0) * scale)
    cells = [[grid.cell_at(x0 + (x + 0.5) / scale, y0 + (y + 0.5) / scale) for x in range(width)] for y in range(height)]
    owner = world["owner"]
    img = bytearray(width * height * 3)
    for y in range(height):
        row = cells[y]
        for x in range(width):
            i = row[x]
            rgb = colours[i] if i >= 0 else (0, 0, 0)
            if i >= 0 and owner[i] >= 0:
                for j in (row[x + 1] if x + 1 < width else i, cells[y + 1][x] if y + 1 < height else i):
                    if j >= 0 and owner[j] != owner[i]:
                        rgb = BORDER
            img[(y * width + x) * 3 : (y * width + x) * 3 + 3] = bytes(rgb)
    return width, height, img


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("out", type=Path)
    p.add_argument("--lens", required=True)
    p.add_argument("--data", type=Path, default=WEB_DATA, help="the directory holding lenses2.json and lenses/")
    p.add_argument("--world", type=Path, default=WEB_DATA / "world.json")
    p.add_argument("--window", type=lambda s: tuple(float(v) for v in s.split(",")))
    p.add_argument("--domain", type=lambda s: [float(v) for v in s.split(",")])
    p.add_argument("--px-per-hex", type=float, default=12.0)
    a = p.parse_args(argv)
    world = json.loads(a.world.read_text())
    doc, problems = lenses.load(a.data, len(world["owner"]))
    if doc is None or problems:
        raise SystemExit("\n".join(problems) or f"no {lenses.INDEX} in {a.data}")
    lens = next(l for l in doc["lenses"] if l["id"] == a.lens)
    width, height, img = render(world, lens_colours(lens, world, a.domain), a.px_per_hex, a.window)
    a.out.write_bytes(encode_png(width, height, img))
    print(f"wrote {a.out} ({width}x{height}, lens {a.lens}, domain {a.domain or lens['domain']})")


if __name__ == "__main__":
    main()
