import asyncio
import struct
import sys
import unittest
import zlib
from asyncio.subprocess import Process
from typing import Any
from unittest import mock

from translate_game.capture import BAND_HEIGHT, FRAME_BYTES, HEADER, WIDTH, Capture
from translate_game.region import geometry, picture
from translate_game.styles import corrected

TIMEOUT = 3
RGB_PIXEL = b"\x0a\x80\xf0"
GRAY_PIXEL = b"\x55"
# Stands in for GStreamer: it writes the pixel format that the pipeline asks for.
SOURCE = f"""
import sys, time
rgb = any("format=RGB," in argument for argument in sys.argv)
while True:
    sys.stdout.buffer.write(({RGB_PIXEL!r} if rgb else {GRAY_PIXEL!r}) * {FRAME_BYTES})
    sys.stdout.buffer.flush()
    time.sleep(1 / 30)
"""
STROKE, GLYPH, TEXT_HEIGHT, LINE_HEIGHT = 3, 9, 16, 28


def draw_text(band: bytearray, left: int, top: int, width: int, lines: int) -> None:
    """Draw vertical strokes with the size and spacing of small white text."""
    glyph = b"\xff" * STROKE + bytes(GLYPH - STROKE)
    ink = glyph * (width // GLYPH)
    for line in range(lines):
        for row in range(TEXT_HEIGHT):
            start = (top + line * LINE_HEIGHT + row) * WIDTH + left
            band[start : start + len(ink)] = ink


class ColorCaptureTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        launch = asyncio.create_subprocess_exec

        async def fake_launch(*command: str, **options: Any) -> Process:
            return await launch(sys.executable, "-c", SOURCE, *command, **options)

        for target, replacement in (
            ("translate_game.capture._source", mock.AsyncMock(return_value="42")),
            ("translate_game.capture.asyncio.create_subprocess_exec", fake_launch),
        ):
            patcher = mock.patch(target, replacement)
            patcher.start()
            self.addCleanup(patcher.stop)

    def open(self, *, color: bool) -> Capture:
        capture = Capture("middle", color=color)
        self.addAsyncCleanup(capture.close)
        return capture

    async def test_color_frame_comes_with_its_grayscale_for_ocr(self) -> None:
        capture = self.open(color=True)
        self.assertEqual(capture.rgb, b"")
        for _ in range(2):  # The second frame shows that frames stay aligned.
            frame = await asyncio.wait_for(capture.read(), TIMEOUT)
            self.assertEqual(frame, HEADER + RGB_PIXEL[1:2] * FRAME_BYTES)
            self.assertEqual(capture.rgb, RGB_PIXEL * FRAME_BYTES)

    async def test_pause_and_close_drop_the_color_frame(self) -> None:
        capture = self.open(color=True)
        for end in (capture.pause, capture.close):
            with self.subTest(end=end.__name__):
                await asyncio.wait_for(capture.read(), TIMEOUT)
                self.assertTrue(capture.rgb)
                await asyncio.wait_for(end(), TIMEOUT)
                self.assertEqual(capture.rgb, b"")

    async def test_grayscale_capture_keeps_no_color(self) -> None:
        capture = self.open(color=False)
        frame = await asyncio.wait_for(capture.read(), TIMEOUT)
        self.assertEqual(frame, HEADER + GRAY_PIXEL * FRAME_BYTES)
        self.assertEqual(capture.rgb, b"")


class PictureTest(unittest.TestCase):
    def test_png_decodes_to_the_same_pixels(self) -> None:
        pixels = b"".join(
            bytes((x % 256, y, (x + y) % 256)) for y in range(BAND_HEIGHT) for x in range(WIDTH)
        )
        data = picture(pixels)[8:]
        chunks = {}
        while data:
            (size,), kind = struct.unpack(">I", data[:4]), data[4:8]
            body, (checksum,) = data[8 : 8 + size], struct.unpack(">I", data[8 + size : 12 + size])
            self.assertEqual(checksum, zlib.crc32(kind + body))
            chunks[kind] = body
            data = data[12 + size :]
        self.assertEqual(list(chunks), [b"IHDR", b"IDAT", b"IEND"])
        self.assertEqual(
            struct.unpack(">IIBBBBB", chunks[b"IHDR"]), (WIDTH, BAND_HEIGHT, 8, 2, 0, 0, 0)
        )
        stride = WIDTH * 3
        rows = b"".join(
            b"\0" + pixels[start : start + stride] for start in range(0, len(pixels), stride)
        )
        self.assertEqual(zlib.decompress(chunks[b"IDAT"]), rows)


class GeometryTest(unittest.TestCase):
    def setUp(self) -> None:
        self.band = bytearray(FRAME_BYTES)

    def test_finds_the_main_text_next_to_a_small_label(self) -> None:
        draw_text(self.band, left=640, top=150, width=640, lines=3)
        draw_text(self.band, left=40, top=20, width=90, lines=1)
        box = geometry(bytes(self.band))
        for found, drawn in zip(box, (0.5, 150 / 240, 0.5, 72 / 240), strict=True):
            self.assertAlmostEqual(found, drawn, delta=0.07)
        corrected([{"box": box}])  # Styles accept it, so it stays inside the image.

    def test_two_equal_texts_are_ambiguous(self) -> None:
        draw_text(self.band, left=80, top=80, width=360, lines=2)
        draw_text(self.band, left=840, top=80, width=360, lines=2)
        self.assertEqual(geometry(bytes(self.band)), [])

    def test_contrast_everywhere_is_ambiguous(self) -> None:
        draw_text(self.band, left=0, top=0, width=WIDTH, lines=8)
        self.assertEqual(geometry(bytes(self.band)), [])

    def test_refuses_data_that_is_not_one_frame(self) -> None:
        draw_text(self.band, left=80, top=80, width=360, lines=2)
        for data in (b"", bytes(self.band[:-1]), HEADER + self.band):
            with self.subTest(size=len(data)):
                self.assertEqual(geometry(data), [])
