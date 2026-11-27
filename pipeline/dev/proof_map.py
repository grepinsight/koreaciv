"""Draw web/data/world.json as a PNG without the web app, to check the map by eye.

    uv run python -m pipeline.dev.proof_map OUT.png [--mode owner|relief|cover] [--px-per-hex 12]

owner  : each 시도 in its own colour, darker with relief (hills, mountains), peaks white; foreign land grey
relief : flat / hills / mountains / peaks only
cover  : the land-cover colours of tables.cover
Water is blue (ocean dark, coast lighter, lake cyan); rivers are drawn on top; 시도 borders are dark lines.
"""

from __future__ import annotations

import argparse
import json
import struct
import zlib
from pathlib import Path

from ..core.hexgrid import SQRT3, HexGrid
from ..core.paths import WEB_DATA

# 17 colours far enough apart to tell neighbouring 시도 from each other.
STATE_COLOURS = [
    (230, 80, 80), (240, 150, 60), (235, 200, 70), (150, 200, 80), (80, 180, 110), (70, 190, 180), (90, 150, 220),
    (130, 110, 220), (190, 100, 210), (225, 110, 160), (170, 130, 90), (200, 170, 130), (120, 160, 120),
    (160, 190, 220), (220, 140, 110), (140, 140, 200), (200, 200, 120),
]
WATER_COLOURS = {1: (27, 66, 102), 2: (45, 109, 151), 3: (90, 200, 230)}
RELIEF_SHADE = {0: 1.0, 1: 0.8, 2: 0.58}
RELIEF_COLOURS = {0: (200, 215, 170), 1: (160, 160, 110), 2: (110, 90, 70), 3: (255, 255, 255)}
FOREIGN = (150, 150, 150)
RIVER = (20, 60, 200)
BORDER = (30, 30, 30)


def encode_png(width: int, height: int, rgb: bytearray) -> bytes:
    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    stride = width * 3
    raw = b"".join(b"\x00" + bytes(rgb[y * stride : (y + 1) * stride]) for y in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def cell_colour(world: dict, mode: str, i: int, cover_rgb: dict) -> tuple[int, int, int]:
    water, owner, relief = world["water"][i], world["owner"][i], world["relief"][i]
    if water:
        return WATER_COLOURS[water]
    if mode == "relief":
        return RELIEF_COLOURS[relief]
    if mode == "cover":
        return cover_rgb.get(world["cover"][i], (255, 0, 255))
    if relief == 3:
        return (255, 255, 255)
    base = FOREIGN if owner < 0 else STATE_COLOURS[owner % len(STATE_COLOURS)]
    return tuple(round(v * RELIEF_SHADE[relief]) for v in base)


def render(world: dict, mode: str = "owner", px_per_hex: float = 12.0) -> tuple[int, int, bytearray]:
    grid = HexGrid(**world["grid"])
    scale = px_per_hex / (SQRT3 * grid.radius)  # pixels per map unit
    width, height = round(world["width"] * scale), round(world["height"] * scale)
    cover_rgb = {t["id"]: tuple(bytes.fromhex(t["color"][1:])) for t in world["tables"]["cover"] if "color" in t}
    colours = [cell_colour(world, mode, i, cover_rgb) for i in range(grid.size)]
    cells = [[grid.cell_at((x + 0.5) / scale, (y + 0.5) / scale) for x in range(width)] for y in range(height)]
    owner = world["owner"]
    img = bytearray(width * height * 3)
    for y in range(height):
        row = cells[y]
        for x in range(width):
            i = row[x]
            rgb = colours[i] if i >= 0 else (0, 0, 0)
            # 시도 border: the pixel to the right or below belongs to a hex of another owner.
            if i >= 0 and owner[i] >= 0:
                for j in (row[x + 1] if x + 1 < width else i, cells[y + 1][x] if y + 1 < height else i):
                    if j >= 0 and owner[j] != owner[i]:
                        rgb = BORDER
            img[(y * width + x) * 3 : (y * width + x) * 3 + 3] = bytes(rgb)
    for river in world["rivers"]:
        pts = river["pts"]
        thick = 2 if river["rank"] <= 4 else 1
        for k in range(0, len(pts) - 2, 2):
            x0, y0, x1, y1 = (v * scale for v in pts[k : k + 4])
            steps = max(1, round(max(abs(x1 - x0), abs(y1 - y0))))
            for s in range(steps + 1):
                px, py = round(x0 + (x1 - x0) * s / steps), round(y0 + (y1 - y0) * s / steps)
                for ox in range(thick):
                    for oy in range(thick):
                        if 0 <= px + ox < width and 0 <= py + oy < height:
                            img[((py + oy) * width + px + ox) * 3 : ((py + oy) * width + px + ox) * 3 + 3] = bytes(RIVER)
    return width, height, img


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("out", type=Path)
    p.add_argument("--mode", choices=["owner", "relief", "cover"], default="owner")
    p.add_argument("--px-per-hex", type=float, default=12.0)
    p.add_argument("--world", type=Path, default=WEB_DATA / "world.json")
    a = p.parse_args(argv)
    world = json.loads(a.world.read_text())
    width, height, img = render(world, a.mode, a.px_per_hex)
    a.out.write_bytes(encode_png(width, height, img))
    print(f"wrote {a.out} ({width}x{height}, mode {a.mode})")


if __name__ == "__main__":
    main()
