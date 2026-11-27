"""A minimal PNG reader (standard library only): 8-bit, non-interlaced, any colour type.

Enough for the flat-colour class maps that WMS servers return. Not a general decoder: 16-bit
samples, bit depths under 8 and Adam7 interlacing raise ValueError.
"""

from __future__ import annotations

import struct
import zlib

SIGNATURE = b"\x89PNG\r\n\x1a\n"
CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}  # colour type → samples per pixel


def _unfilter(kind: int, line: bytearray, prev: bytes, bpp: int) -> None:
    """Undo one scanline filter in place (PNG spec section 9; `prev` is the row above, already unfiltered)."""
    n = len(line)
    if kind == 0:
        return
    if kind == 1:  # Sub
        for x in range(bpp, n):
            line[x] = (line[x] + line[x - bpp]) & 255
    elif kind == 2:  # Up
        for x in range(n):
            line[x] = (line[x] + prev[x]) & 255
    elif kind == 3:  # Average
        for x in range(n):
            left = line[x - bpp] if x >= bpp else 0
            line[x] = (line[x] + ((left + prev[x]) >> 1)) & 255
    elif kind == 4:  # Paeth
        for x in range(n):
            a = line[x - bpp] if x >= bpp else 0
            b = prev[x]
            c = prev[x - bpp] if x >= bpp else 0
            pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
            line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
    else:
        raise ValueError(f"PNG: unknown scanline filter {kind}")


def decode_png(data: bytes) -> tuple[int, int, list[bytes]]:
    """(width, height, rows) with each row as RGBA bytes (4 per pixel), top row first."""
    if data[:8] != SIGNATURE:
        raise ValueError("not a PNG file (bad signature)")
    pos, idat, header, palette, alpha = 8, [], None, b"", b""
    while pos < len(data):
        length, kind = struct.unpack(">I4s", data[pos : pos + 8])
        body = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", body)
        elif kind == b"PLTE":
            palette = body
        elif kind == b"tRNS":
            alpha = body
        elif kind == b"IDAT":
            idat.append(body)
        elif kind == b"IEND":
            break
    if header is None:
        raise ValueError("PNG: no IHDR chunk")
    width, height, depth, ctype, _, _, interlace = header
    if depth != 8 or interlace or ctype not in CHANNELS:
        raise ValueError(f"PNG: unsupported format (bit depth {depth}, colour type {ctype}, interlace {interlace})")
    bpp = CHANNELS[ctype]
    stride = width * bpp
    raw = zlib.decompress(b"".join(idat))
    if len(raw) != height * (stride + 1):
        raise ValueError(f"PNG: {len(raw)} bytes of pixel data, expected {height * (stride + 1)}")
    if ctype == 3:
        lut = [palette[3 * k : 3 * k + 3] + bytes([alpha[k] if k < len(alpha) else 255]) for k in range(len(palette) // 3)]
    rows, prev = [], bytes(stride)
    for y in range(height):
        start = y * (stride + 1)
        line = bytearray(raw[start + 1 : start + 1 + stride])
        _unfilter(raw[start], line, prev, bpp)
        prev = bytes(line)
        if ctype == 6:
            rows.append(prev)
        elif ctype == 2:
            rows.append(b"".join(prev[x : x + 3] + b"\xff" for x in range(0, stride, 3)))
        elif ctype == 3:
            rows.append(b"".join(lut[v] for v in prev))
        elif ctype == 0:
            rows.append(b"".join(bytes((v, v, v, 255)) for v in prev))
        else:  # 4: grey + alpha
            rows.append(b"".join(bytes((prev[x], prev[x], prev[x], prev[x + 1])) for x in range(0, stride, 2)))
    return width, height, rows
