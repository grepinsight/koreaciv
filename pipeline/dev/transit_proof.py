"""Draw web/data/transit.json over the hexes as a PNG without the web app, to check the subway layer by eye.

    uv run python -m pipeline.dev.transit_proof OUT.png --region capital|busan|daegu|gwangju|daejeon [--width 1600]

Land hexes are pale with their outlines, water blue. Railway links of infrastructure.json are grey lines
between hex centres; the links transit.json lists as covered by subway track are drawn pale red (the railway
layer leaves those out while the subway layer is on). Each subway line is drawn along its path in its own
colour; a path on main-line track (`shared`) has a dark casing. A station is a white disc whose area grows
with its daily riders; a station without a figure is a small grey ring.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.paths import WEB_DATA
from .proof_map import encode_png

REGIONS = {  # west, south, east, north
    "capital": (126.3, 36.7, 127.85, 38.15),
    "seoul": (126.75, 37.4, 127.25, 37.72),
    "busan": (128.75, 34.95, 129.42, 35.62),
    "daegu": (128.2, 35.7, 128.95, 36.2),
    "gwangju": (126.7, 35.05, 127.0, 35.25),
    "daejeon": (127.25, 36.25, 127.5, 36.45),
}
LAND, FOREIGN, WATER, EDGE = (236, 232, 222), (205, 205, 205), (176, 204, 226), (214, 208, 196)
RAIL, RAIL_COVERED, CASING = (120, 120, 120), (240, 150, 150), (30, 30, 30)
RING, DISC = (110, 110, 110), (255, 255, 255)


class Canvas:
    def __init__(self, width: int, height: int):
        self.w, self.h = width, height
        self.rgb = bytearray(width * height * 3)

    def put(self, x: int, y: int, colour) -> None:
        if 0 <= x < self.w and 0 <= y < self.h:
            self.rgb[(y * self.w + x) * 3 : (y * self.w + x) * 3 + 3] = bytes(colour)

    def disc(self, cx: float, cy: float, r: float, colour) -> None:
        for y in range(math.floor(cy - r), math.ceil(cy + r) + 1):
            for x in range(math.floor(cx - r), math.ceil(cx + r) + 1):
                if (x - cx) ** 2 + (y - cy) ** 2 <= r * r:
                    self.put(x, y, colour)

    def line(self, pts: list[tuple[float, float]], width: float, colour) -> None:
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            steps = max(1, math.ceil(max(abs(x1 - x0), abs(y1 - y0))))
            for s in range(steps + 1):
                self.disc(x0 + (x1 - x0) * s / steps, y0 + (y1 - y0) * s / steps, width / 2, colour)


def render(world: dict, transit: dict, infra: dict | None, bbox, width: int) -> Canvas:
    grid, proj = HexGrid(**world["grid"]), MapProjection(**world["projection"])
    west, south, east, north = bbox
    corners = [proj(lon, lat) for lon in (west, east) for lat in (south, north)]
    x0, x1 = min(c[0] for c in corners), max(c[0] for c in corners)
    y0, y1 = min(c[1] for c in corners), max(c[1] for c in corners)
    scale = width / (x1 - x0)
    canvas = Canvas(width, round((y1 - y0) * scale))
    to_px = lambda x, y: ((x - x0) * scale, (y - y0) * scale)  # noqa: E731

    cells = [[grid.cell_at(x0 + (px + 0.5) / scale, y0 + (py + 0.5) / scale) for px in range(canvas.w)] for py in range(canvas.h)]
    for py in range(canvas.h):
        row = cells[py]
        for px in range(canvas.w):
            c = row[px]
            colour = (0, 0, 0) if c < 0 else WATER if world["water"][c] else LAND if world["owner"][c] >= 0 else FOREIGN
            if c >= 0 and not world["water"][c] and (
                    (px + 1 < canvas.w and row[px + 1] != c) or (py + 1 < canvas.h and cells[py + 1][px] != c)):
                colour = EDGE
            canvas.put(px, py, colour)

    centre = lambda cell: to_px(*grid.center(*grid.col_row(cell)))  # noqa: E731
    if infra:
        covered = {(a, b) for a, b in transit["rail_links_covered"]}
        for a, b, *_ in infra["rail"]:
            canvas.line([centre(a), centre(b)], 2, RAIL_COVERED if (a, b) in covered else RAIL)
    for casing in (True, False):
        for ln in transit["lines"]:
            colour = tuple(bytes.fromhex(ln["color"][1:]))
            for path in ln["paths"]:
                pts = [to_px(path["pts"][k], path["pts"][k + 1]) for k in range(0, len(path["pts"]), 2)]
                if casing and path["shared"]:
                    canvas.line(pts, 6, CASING)
                elif not casing:
                    canvas.line(pts, 3, colour)
    for s in sorted(transit["stations"], key=lambda s: -(s["riders"] or 0)):
        px, py = to_px(s["x"], s["y"])
        if s["riders"] is None:
            canvas.disc(px, py, 2.5, RING)
            canvas.disc(px, py, 1.2, DISC)
        else:
            r = 2 + math.sqrt(s["riders"]) / 55
            canvas.disc(px, py, r + 1, CASING)
            canvas.disc(px, py, r, DISC)
    return canvas


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("out", type=Path)
    p.add_argument("--region", choices=sorted(REGIONS), default="capital")
    p.add_argument("--width", type=int, default=1600)
    p.add_argument("--data", type=Path, default=WEB_DATA)
    a = p.parse_args(argv)
    world = json.loads((a.data / "world.json").read_text())
    transit = json.loads((a.data / "transit.json").read_text())
    infra_path = a.data / "infrastructure.json"
    infra = json.loads(infra_path.read_text()) if infra_path.exists() else None
    canvas = render(world, transit, infra, REGIONS[a.region], a.width)
    a.out.write_bytes(encode_png(canvas.w, canvas.h, canvas.rgb))
    print(f"wrote {a.out} ({canvas.w}x{canvas.h}, region {a.region})")


if __name__ == "__main__":
    main()
