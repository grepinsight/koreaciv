"""core.tiff on TIFF files assembled by hand: classic and BigTIFF, three compressions, the horizontal predictor."""

import struct
import unittest
import zlib
from array import array

from pipeline.core import tiff

SHORT, LONG, DOUBLE, ASCII, LONG8 = 3, 4, 12, 2, 16
CODES = {SHORT: "H", LONG: "I", DOUBLE: "d", LONG8: "Q"}


def pack_codes(codes: list[int], bits: int = 9) -> bytes:
    """LZW codes of one width, most significant bit first, padded to whole bytes."""
    word = 0
    for code in codes:
        word = (word << bits) | code
    pad = -len(codes) * bits % 8
    return (word << pad).to_bytes((len(codes) * bits + pad) // 8, "big")


def lzw_literals(data: bytes) -> bytes:
    """Valid TIFF LZW that never uses a table entry: a clear code before every 200 bytes keeps codes at 9 bits."""
    codes = []
    for start in range(0, len(data), 200):
        codes += [tiff.CLEAR, *data[start : start + 200]]
    return pack_codes(codes + [tiff.END])


def geotiff(width: int, rows: list[list[float]], *, big: bool = False, compression: int = tiff.NONE,
            predictor: int = 1, nodata: str | None = None) -> bytes:
    """A one-band float32 GeoTIFF with one strip per row, its top-left corner at 126.0 E, 38.0 N, 0.5° pixels."""
    strips = []
    for row in rows:
        words = array("I", struct.pack(f"<{width}f", *row))
        if predictor == 2:
            for i in range(width - 1, 0, -1):
                words[i] = (words[i] - words[i - 1]) & 0xFFFFFFFF
        raw = words.tobytes()
        strips.append(raw if compression == tiff.NONE else lzw_literals(raw) if compression == tiff.LZW else zlib.compress(raw))
    head = 16 if big else 8
    offsets, at = [], head
    for strip in strips:
        offsets.append(at)
        at += len(strip)
    blobs = b"".join(strips)
    entries = [
        (tiff.WIDTH, LONG, [width]), (tiff.HEIGHT, LONG, [len(rows)]), (tiff.BITS, SHORT, [32]),
        (tiff.COMPRESSION, SHORT, [compression]), (tiff.STRIP_OFFSETS, LONG8 if big else LONG, offsets),
        (tiff.SAMPLES, SHORT, [1]), (tiff.STRIP_BYTES, LONG8 if big else LONG, [len(s) for s in strips]),
        (tiff.PREDICTOR, SHORT, [predictor]), (tiff.SAMPLE_FORMAT, SHORT, [3]),
        (tiff.PIXEL_SCALE, DOUBLE, [0.5, 0.5, 0.0]), (tiff.TIE_POINT, DOUBLE, [0.0, 0.0, 0.0, 126.0, 38.0, 0.0]),
    ]
    if nodata is not None:
        entries.append((tiff.NODATA, ASCII, nodata.encode() + b"\0"))
    inline, entry_head, offset_code = (8, "<HHQ", "<Q") if big else (4, "<HHI", "<I")
    packed = []
    for tag, kind, values in entries:
        body = values if kind == ASCII else struct.pack(f"<{len(values)}{CODES[kind]}", *values)
        count = len(body) if kind == ASCII else len(values)
        if len(body) > inline:
            where = head + len(blobs)
            blobs += body
            body = struct.pack(offset_code, where)
        packed.append(struct.pack(entry_head, tag, kind, count) + body.ljust(inline, b"\0"))
    ifd = head + len(blobs)
    if big:
        return (b"II" + struct.pack("<HHHQ", 43, 8, 0, ifd) + blobs + struct.pack("<Q", len(packed)) + b"".join(packed)
                + struct.pack("<Q", 0))
    return b"II" + struct.pack("<HI", 42, ifd) + blobs + struct.pack("<H", len(packed)) + b"".join(packed) + struct.pack("<I", 0)


ROWS = [[1.5, 0.0, 24882.25], [-99999.0, 3.0, 0.125]]


class LzwTest(unittest.TestCase):
    def test_the_example_of_the_tiff_specification(self):
        # TIFF 6.0 section 13: 7 7 7 8 8 7 7 6 6 is written as the codes 256 7 258 8 8 258 6 6 257.
        self.assertEqual(tiff.lzw_decode(pack_codes([256, 7, 258, 8, 8, 258, 6, 6, 257])), bytes([7, 7, 7, 8, 8, 7, 7, 6, 6]))

    def test_a_code_one_past_the_table_repeats_the_previous_string(self):
        self.assertEqual(tiff.lzw_decode(pack_codes([256, 65, 258, 259, 257])), b"A" + b"AA" + b"AAA")

    def test_a_code_beyond_the_table_is_refused(self):
        with self.assertRaises(ValueError):
            tiff.lzw_decode(pack_codes([256, 65, 300, 257]))


class ReadFloat32Test(unittest.TestCase):
    def test_every_supported_encoding_gives_the_same_grid(self):
        for big in (False, True):
            for compression in (tiff.NONE, tiff.LZW, tiff.DEFLATE):
                for predictor in (1, 2):
                    with self.subTest(big=big, compression=compression, predictor=predictor):
                        grid = tiff.read_float32(geotiff(3, ROWS, big=big, compression=compression, predictor=predictor))
                        self.assertEqual((grid.width, grid.height), (3, 2))
                        self.assertEqual(list(grid.values), ROWS[0] + ROWS[1])

    def test_a_place_reads_the_pixel_that_holds_it(self):
        grid = tiff.read_float32(geotiff(3, ROWS, big=True, compression=tiff.LZW, predictor=2, nodata="-99999"))
        self.assertEqual((grid.west, grid.north, grid.dx, grid.dy, grid.nodata), (126.0, 38.0, 0.5, 0.5, -99999.0))
        self.assertEqual(grid.at(126.1, 37.9), 1.5)
        self.assertEqual(grid.at(127.4, 37.6), 24882.25)
        self.assertEqual(grid.at(126.6, 37.2), 3.0)
        self.assertIsNone(grid.at(126.2, 37.3))   # the nodata pixel
        self.assertIsNone(grid.at(125.9, 37.9))   # west of the grid
        self.assertIsNone(grid.at(126.2, 36.9))   # south of it

    def test_other_files_are_refused(self):
        with self.assertRaises(ValueError):
            tiff.read_float32(b"MM\x00\x2a" + bytes(20))
        with self.assertRaises(ValueError):
            tiff.read_float32(b"\x89PNG\r\n\x1a\n" + bytes(20))


if __name__ == "__main__":
    unittest.main()
