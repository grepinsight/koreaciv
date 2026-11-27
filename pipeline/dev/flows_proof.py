"""Draw the arcs of web/data/flows.json over the hex map as a PNG, without the web app.

    uv run python -m pipeline.dev.flows_proof OUT.png [--top 40] [--px-per-hex 14] [--box X0,Y0,X1,Y1]

One curve per pair of cities, between their banner points (cities.json x, y). Width grows with the number
of movers in the larger direction. The curve runs red at the city that loses people in the net flow to
green at the city that gains them. A white dot marks each city an arc touches. `--box` crops to a
rectangle in map units (the 수도권 is about 1700,1100,2700,1900).
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from ..core.hexgrid import SQRT3, HexGrid
from ..core.paths import WEB_DATA
from . import proof_map

LOSES, GAINS = (235, 70, 60), (60, 220, 130)
DOT = (255, 255, 255)
DIM = 0.45        # the base map is darkened so the arcs read
BEND = 0.18       # how far a curve's middle is pushed sideways, as a share of its length
MIN_WIDTH, MAX_WIDTH = 1.5, 11.0


def stamp(img: bytearray, width: int, height: int, cx: float, cy: float, r: float, rgb) -> None:
    for y in range(max(0, int(cy - r)), min(height, int(cy + r) + 1)):
        for x in range(max(0, int(cx - r)), min(width, int(cx + r) + 1)):
            if (x - cx) ** 2 + (y - cy) ** 2 <= r * r:
                img[(y * width + x) * 3 : (y * width + x) * 3 + 3] = bytes(rgb)


def arc(img: bytearray, width: int, height: int, a, b, thick: float) -> None:
    """A quadratic curve from a to b, bulging to the left of its direction, coloured LOSES at a to GAINS at b."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy) or 1.0
    mx, my = (a[0] + b[0]) / 2 - dy * BEND, (a[1] + b[1]) / 2 + dx * BEND
    steps = max(2, round(length * 1.5))
    for s in range(steps + 1):
        t = s / steps
        x = (1 - t) ** 2 * a[0] + 2 * t * (1 - t) * mx + t * t * b[0]
        y = (1 - t) ** 2 * a[1] + 2 * t * (1 - t) * my + t * t * b[1]
        rgb = tuple(round(p + (q - p) * t) for p, q in zip(LOSES, GAINS))
        stamp(img, width, height, x, y, thick / 2, rgb)


def render(world: dict, cities: list, flows: dict, top: int, px_per_hex: float, box=None) -> tuple[int, int, bytearray]:
    width, height, img = proof_map.render(world, "owner", px_per_hex)
    img = bytearray(round(v * DIM) for v in img)
    scale = px_per_hex / (SQRT3 * HexGrid(**world["grid"]).radius)
    at = {c["id"]: (c["x"] * scale, c["y"] * scale) for c in cities}
    shown = flows["flows"][:top]
    biggest = math.sqrt(flows["flows"][0]["count"])
    for f in reversed(shown):  # the largest last, so they sit on top
        thick = MIN_WIDTH + (MAX_WIDTH - MIN_WIDTH) * math.sqrt(f["count"]) / biggest
        arc(img, width, height, at[f["from"]], at[f["to"]], thick)
    for cid in {c for f in shown for c in (f["from"], f["to"])}:
        stamp(img, width, height, *at[cid], 3.0, DOT)
    if box:
        x0, y0, x1, y1 = (round(v * scale) for v in box)
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(width, x1), min(height, y1)
        img = bytearray(b"".join(bytes(img[(y * width + x0) * 3 : (y * width + x1) * 3]) for y in range(y0, y1)))
        width, height = x1 - x0, y1 - y0
    return width, height, img


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("out", type=Path)
    p.add_argument("--top", type=int, default=40, help="how many of the ranked pairs to draw")
    p.add_argument("--px-per-hex", type=float, default=14.0)
    p.add_argument("--box", type=lambda s: [float(v) for v in s.split(",")], default=None)
    p.add_argument("--data", type=Path, default=WEB_DATA)
    a = p.parse_args(argv)
    world, cities, flows = (json.loads((a.data / n).read_text()) for n in ("world.json", "cities.json", "flows.json"))
    width, height, img = render(world, cities, flows, a.top, a.px_per_hex, a.box)
    a.out.write_bytes(proof_map.encode_png(width, height, img))
    print(f"wrote {a.out} ({width}x{height}, {min(a.top, len(flows['flows']))} of {len(flows['flows'])} pairs)")


if __name__ == "__main__":
    main()
