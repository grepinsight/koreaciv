"""A minimal TIFF reader (standard library only): one float32 band stored in strips.

Reads classic TIFF and BigTIFF, little-endian, uncompressed, LZW or deflate strips, predictor 1 or 2, with
the GeoTIFF pixel-scale and tie-point tags of a north-up grid in degrees. Enough for the WorldPop 1 km
country files. Not a general decoder: tiles, other sample types and big-endian files raise ValueError.
"""

from __future__ import annotations

import struct
import zlib
from array import array
from dataclasses import dataclass

_TYPES = {1: "B", 2: "c", 3: "H", 4: "I", 7: "B", 11: "f", 12: "d", 16: "Q"}  # TIFF field type → struct code
WIDTH, HEIGHT, BITS, COMPRESSION, STRIP_OFFSETS, SAMPLES, STRIP_BYTES = 256, 257, 258, 259, 273, 277, 279
PREDICTOR, TILE_OFFSETS, SAMPLE_FORMAT, PIXEL_SCALE, TIE_POINT, NODATA = 317, 324, 339, 33550, 33922, 42113
NONE, LZW, DEFLATE, DEFLATE_OLD = 1, 5, 8, 32946
CLEAR, END = 256, 257


@dataclass(frozen=True)
class Raster:
    width: int
    height: int
    west: float  # longitude of the left edge of column 0
    north: float  # latitude of the top edge of row 0
    dx: float  # pixel width in degrees
    dy: float  # pixel height in degrees
    nodata: float | None
    values: array  # float32, row by row from the north-west corner

    def at(self, lon: float, lat: float) -> float | None:
        """The value of the pixel holding (lon, lat); None outside the grid or on a nodata pixel."""
        col, row = int((lon - self.west) // self.dx), int((self.north - lat) // self.dy)
        if not (0 <= col < self.width and 0 <= row < self.height):
            return None
        v = self.values[row * self.width + col]
        return None if v != v or v == self.nodata else v


def lzw_decode(data: bytes) -> bytes:
    """TIFF LZW (MSB-first codes, 9 to 12 bits, the code width growing one entry early)."""
    out = bytearray()
    table: list[bytes] = []
    bits, pos, prev, end = 9, 0, None, len(data) * 8
    while pos + bits <= end:
        byte = pos >> 3
        chunk = int.from_bytes(data[byte : byte + 4].ljust(4, b"\0"), "big")
        code = (chunk >> (32 - bits - (pos & 7))) & ((1 << bits) - 1)
        pos += bits
        if code == CLEAR:
            table = [bytes([i]) for i in range(256)] + [b"", b""]
            bits, prev = 9, None
            continue
        if code == END:
            break
        if not table:
            raise ValueError("TIFF LZW: the strip does not start with a clear code")
        if prev is None:
            entry = table[code]
        elif code < len(table):
            entry = table[code]
            table.append(prev + entry[:1])
        elif code == len(table):
            entry = prev + prev[:1]
            table.append(entry)
        else:
            raise ValueError(f"TIFF LZW: code {code} beyond the table ({len(table)} entries)")
        out += entry
        prev = entry
        if len(table) >= (1 << bits) - 1 and bits < 12:
            bits += 1
    return bytes(out)


def _tags(data: bytes) -> dict[int, tuple]:
    if data[:2] != b"II":
        raise ValueError("not a little-endian TIFF file")
    magic = struct.unpack_from("<H", data, 2)[0]
    if magic == 43:
        (ifd,) = struct.unpack_from("<Q", data, 8)
        (count,) = struct.unpack_from("<Q", data, ifd)
        base, step, head, inline, offset_code = ifd + 8, 20, "<HHQ", 8, "<Q"
    elif magic == 42:
        (ifd,) = struct.unpack_from("<I", data, 4)
        (count,) = struct.unpack_from("<H", data, ifd)
        base, step, head, inline, offset_code = ifd + 2, 12, "<HHI", 4, "<I"
    else:
        raise ValueError(f"not a TIFF file (magic {magic})")
    tags = {}
    for i in range(count):
        entry = base + step * i
        tag, kind, n = struct.unpack_from(head, data, entry)
        if kind not in _TYPES:
            continue
        code = _TYPES[kind]
        size = struct.calcsize("<" + code) * n
        value_at = entry + struct.calcsize(head)
        at = value_at if size <= inline else struct.unpack_from(offset_code, data, value_at)[0]
        tags[tag] = (data[at : at + size],) if kind == 2 else struct.unpack_from(f"<{n}{code}", data, at)
    return tags


def read_float32(data: bytes) -> Raster:
    tags = _tags(data)
    if TILE_OFFSETS in tags or STRIP_OFFSETS not in tags:
        raise ValueError("TIFF: only strips are supported, not tiles")
    width, height = tags[WIDTH][0], tags[HEIGHT][0]
    compression, predictor = tags.get(COMPRESSION, (NONE,))[0], tags.get(PREDICTOR, (1,))[0]
    if tags.get(BITS, (0,))[0] != 32 or tags.get(SAMPLE_FORMAT, (0,))[0] != 3 or tags.get(SAMPLES, (1,))[0] != 1:
        raise ValueError("TIFF: only one band of 32-bit floats is supported")
    if compression not in (NONE, LZW, DEFLATE, DEFLATE_OLD) or predictor not in (1, 2):
        raise ValueError(f"TIFF: unsupported compression {compression} or predictor {predictor}")
    if PIXEL_SCALE not in tags or TIE_POINT not in tags:
        raise ValueError("TIFF: no GeoTIFF pixel scale and tie point")
    raw = bytearray()
    for offset, size in zip(tags[STRIP_OFFSETS], tags[STRIP_BYTES]):
        strip = data[offset : offset + size]
        raw += lzw_decode(strip) if compression == LZW else strip if compression == NONE else zlib.decompress(strip)
    if len(raw) != 4 * width * height:
        raise ValueError(f"TIFF: {len(raw)} bytes of pixel data, expected {4 * width * height}")
    if predictor == 2:  # each 32-bit word is stored as its difference from the word to its left
        words = array("I", bytes(raw))
        for row in range(height):
            start = row * width
            for i in range(start + 1, start + width):
                words[i] = (words[i] + words[i - 1]) & 0xFFFFFFFF
        raw = words.tobytes()
    tie = tags[TIE_POINT]
    nodata = float(tags[NODATA][0].rstrip(b"\0").decode()) if NODATA in tags else None
    return Raster(width, height, tie[3] - tie[0] * tags[PIXEL_SCALE][0], tie[4] + tie[1] * tags[PIXEL_SCALE][1],
                  tags[PIXEL_SCALE][0], tags[PIXEL_SCALE][1], nodata, array("f", bytes(raw)))
