"""core.png.decode_png on PNGs assembled by hand, one scanline filter at a time."""

import struct
import unittest
import zlib

from pipeline.core.png import decode_png


def png(width: int, height: int, colour_type: int, scanlines: list[bytes], extra_chunks=()) -> bytes:
    """A PNG file from already-filtered scanlines (each starts with its filter byte)."""

    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    out = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, colour_type, 0, 0, 0))
    for kind, body in extra_chunks:
        out += chunk(kind, body)
    data = zlib.compress(b"".join(scanlines))
    half = len(data) // 2  # two IDAT chunks: decoders must join them before inflating
    return out + chunk(b"IDAT", data[:half]) + chunk(b"IDAT", data[half:]) + chunk(b"IEND", b"")


class DecodePngTest(unittest.TestCase):
    def test_rgb_with_no_filter(self):
        rows = [bytes([0, 1, 255, 0, 2, 0, 255, 3, 0, 0]), bytes([0, 4, 0, 0, 255, 5, 6, 7, 8, 9])]
        w, h, out = decode_png(png(3, 2, 2, rows))
        self.assertEqual((w, h), (3, 2))
        self.assertEqual(out[0], bytes([1, 255, 0, 255, 2, 0, 255, 255, 3, 0, 0, 255]))
        self.assertEqual(out[1], bytes([4, 0, 0, 255, 255, 5, 6, 255, 7, 8, 9, 255]))

    def test_sub_filter_adds_the_pixel_to_the_left(self):
        # RGBA, one row: pixel 0 = (10, 20, 30, 255); pixel 1 stored as the difference (+5, -20, +1, 0).
        row = bytes([1, 10, 20, 30, 255, 5, 236, 1, 0])
        _, _, out = decode_png(png(2, 1, 6, [row]))
        self.assertEqual(out[0], bytes([10, 20, 30, 255, 15, 0, 31, 255]))

    def test_up_filter_adds_the_pixel_above(self):
        rows = [bytes([0, 100, 150, 200]), bytes([2, 1, 2, 60])]  # grey, 3 px wide; 200 + 60 wraps to 4
        _, _, out = decode_png(png(3, 2, 0, rows))
        self.assertEqual(out[1], bytes([101, 101, 101, 255, 152, 152, 152, 255, 4, 4, 4, 255]))

    def test_average_filter_uses_the_floor_of_left_plus_up(self):
        # Row 1, x0: left 0, up 100 → +50; x1: left 60, up 151 → floor(211 / 2) = 105.
        rows = [bytes([0, 100, 151]), bytes([3, 10, 7])]
        _, _, out = decode_png(png(2, 2, 0, rows))
        self.assertEqual([out[1][0], out[1][4]], [60, 112])

    def test_paeth_filter_picks_the_nearest_of_left_up_and_upper_left(self):
        # Row 1, x0: a=0, b=50, c=0 → p=50 → predictor b (50). x1: a=53, b=200, c=50 → p=203,
        # distances 150 (a), 3 (b), 153 (c) → predictor b (200).
        rows = [bytes([0, 50, 200]), bytes([4, 3, 1])]
        _, _, out = decode_png(png(2, 2, 0, rows))
        self.assertEqual([out[1][0], out[1][4]], [53, 201])

    def test_palette_with_transparency(self):
        plte = bytes([255, 0, 0, 0, 255, 0, 0, 0, 255])
        rows = [bytes([0, 0, 1, 2])]
        _, _, out = decode_png(png(3, 1, 3, rows, extra_chunks=[(b"PLTE", plte), (b"tRNS", bytes([0, 128]))]))
        self.assertEqual(out[0], bytes([255, 0, 0, 0, 0, 255, 0, 128, 0, 0, 255, 255]))

    def test_grey_alpha(self):
        _, _, out = decode_png(png(1, 1, 4, [bytes([0, 9, 77])]))
        self.assertEqual(out[0], bytes([9, 9, 9, 77]))

    def test_rejects_what_it_cannot_decode(self):
        with self.assertRaisesRegex(ValueError, "signature"):
            decode_png(b"GIF89a" + bytes(20))
        sixteen_bit = png(1, 1, 2, [bytes(7)]).replace(struct.pack(">IIBB", 1, 1, 8, 2), struct.pack(">IIBB", 1, 1, 16, 2))
        with self.assertRaisesRegex(ValueError, "unsupported"):
            decode_png(sixteen_bit)
        with self.assertRaisesRegex(ValueError, "pixel data"):
            decode_png(png(2, 2, 2, [bytes(7)]))
        with self.assertRaisesRegex(ValueError, "filter 9"):
            decode_png(png(1, 1, 0, [bytes([9, 0])]))


if __name__ == "__main__":
    unittest.main()
