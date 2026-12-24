import asyncio
import sys
import unittest
from asyncio.subprocess import Process
from typing import Any
from unittest import mock

from translate_game.capture import FRAME_BYTES, HEADER, Capture
from translate_game.panels import spread
from translate_game.region import lines
from translate_game.scene import _lines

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
            self.assertEqual(frame, HEADER + b"\x45" * FRAME_BYTES)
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


class LinesTest(unittest.TestCase):
    def test_icon_and_border_constrain_a_label_inside_a_crop(self) -> None:
        row = "5\t1\t1\t1\t1\t1\t30\t0\t40\t16\t96\tSAVE"
        icon = b"\xff" * 3
        strip = bytearray(300)
        for x in [20, 84]:
            strip[3 * x : 3 * x + 3] = icon
        rgb = bytearray(strip * 16)
        rgb[2 * 300 + 3 * 25 : 2 * 300 + 3 * 26] = icon  # one fleck is not an edge
        found = lines(row, 100, 16, bytes(rgb))
        self.assertEqual(found[0]["clearance"], [0.22, 0.82])
        area = [0.1, 0, 0.5, 1]
        placed = _lines(found, area)
        item = {**placed[0], "rows": 1}
        spread([item], [], placed, area)
        self.assertAlmostEqual(item["sides"][0], 0.21)
        self.assertAlmostEqual(item["sides"][1], 0.51)
        found[0]["clearance"] = [True, 4]
        self.assertNotIn("clearance", _lines(found, area)[0])

    def test_letters_read_in_the_scenery_are_left_out(self) -> None:
        row = "5\t1\t{}\t1\t1\t1\t64\t80\t180\t32\t{}\t{}"
        table = "\n".join((row.format(1, 96.5, "Open"), row.format(2, 12.1, "Wx~")))
        self.assertEqual([line["text"] for line in lines(table, 1280, 800)], ["Open"])

    def test_short_and_doubtful_words_and_drawn_buttons_are_not_text(self) -> None:
        def read(*words: tuple[str, float, int], enhanced: bool = True) -> list[str]:
            rows = (
                f"5\t1\t1\t1\t1\t{i}\t{left}\t80\t60\t16\t{sure}\t{text}"
                for i, (text, sure, left) in enumerate(words)
            )
            return [line["text"] for line in lines("\n".join(rows), 1280, 800, enhanced=enhanced)]

        for word, sure in (("ee", 60), ("wey", 56), ("ooo", 73), ("Ad", 87), ("I", 96), ("4)", 95)):
            with self.subTest(word=word):
                self.assertEqual(read((word, sure, 10)), [])
        for word, sure in (("OK", 95), ("MAP", 95), ("Save", 80), ("Kitsuragi", 62)):
            with self.subTest(word=word):
                self.assertEqual(read((word, sure, 10)), [word])
        # A doubtful word beside a sure one stays, but an icon does not.
        self.assertEqual(read(("©)", 95, 10), ("a", 52, 80), ("castle", 96, 150)), ["a castle"])
        self.assertEqual(read(("HELP", 96, 10), ("QUICKSAVE", 90, 200)), ["HELP", "QUICKSAVE"])

    def test_colours_follow_the_row_and_ignore_the_speaker_ink(self) -> None:
        row = "5\t1\t1\t1\t1\t1\t10\t5\t100\t20\t96\tReply"
        base = bytes.fromhex("142136")
        gold = bytes.fromhex("edc367")
        line = base * 10 + (b"\xff" * 3 + base * 2) * 13 + (gold + base * 2) * 20 + base
        rgb = bytes(110 * 5 * 3) + line * 20
        found = lines(row, 110, 25, rgb)[0]
        self.assertEqual((found["background"], found["ink"]), ("#142136", "#edc367"))
