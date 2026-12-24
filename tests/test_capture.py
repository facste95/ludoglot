import asyncio
import json
import sys
import unittest
from asyncio.subprocess import PIPE, Process
from unittest import mock

from translate_game.capture import (
    HEADER,
    SCREEN_BYTES,
    Capture,
    Screen,
    gamescope_serial,
)
from translate_game.ocr_image import png
from translate_game.screen_reader import HEIGHT, WIDTH

TIMEOUT = 5
# Answers like screen_reader.py: every frame is filled with its number, counted from 1.
SOURCE = f"""
import sys
count = 0
while len(request := sys.stdin.buffer.read(4)) == 4:
    count += 1
    if len(sys.argv) > 1:
        sys.stderr.write("asked\\n")
        sys.stderr.flush()
        if count == int(sys.argv[1]):
            sys.stdin.buffer.read()
            break
    sys.stdout.buffer.write(request + bytes([count]) * {SCREEN_BYTES})
    sys.stdout.buffer.flush()
"""


class CaptureTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.children: list[Process] = []
        self.stuck: tuple[str, ...] = ()  # The number of the request that never gets an answer.

        async def launch(_: Screen) -> Process:
            child = await asyncio.create_subprocess_exec(
                sys.executable,
                "-c",
                SOURCE,
                *self.stuck,
                stdin=PIPE,
                stdout=PIPE,
                stderr=PIPE,
                limit=SCREEN_BYTES,
            )
            self.children.append(child)
            return child

        patcher = mock.patch.object(Screen, "_launch", launch)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.screen = Screen()
        self.addAsyncCleanup(self.screen.close)

    async def read(self, capture: Capture) -> bytes:
        return await asyncio.wait_for(capture.read(), TIMEOUT)

    async def test_sessions_share_one_reader_until_the_plugin_is_unloaded(self) -> None:
        for count in (1, 2):
            capture = Capture("bottom", screen=self.screen)
            self.assertEqual(await self.read(capture), HEADER + bytes([count]) * WIDTH * 240)
            await capture.pause()
            await capture.close()
        self.assertEqual(len(self.children), 1)
        self.assertIsNone(self.children[0].returncode)
        await asyncio.wait_for(self.screen.close(), TIMEOUT)
        self.assertEqual(self.children[0].returncode, 0, "it must leave by itself")

    async def test_a_pause_interrupts_a_reading_and_the_next_one_is_not_its_late_frame(
        self,
    ) -> None:
        capture = Capture("whole", screen=self.screen, color=True)
        await self.read(capture)
        self.assertTrue(capture.rgb)
        reading = asyncio.create_task(capture.read())
        while capture._waiting is None or capture._waiting.done():
            await asyncio.sleep(0)
        await capture.pause()
        self.assertEqual(capture.rgb, b"")
        with self.assertRaises(RuntimeError):
            await asyncio.wait_for(reading, TIMEOUT)
        self.assertEqual((await self.read(capture))[-1], 3)

    async def test_a_pause_also_ends_a_reading_that_gets_no_answer(self) -> None:
        self.stuck = ("1",)
        capture = Capture("whole", screen=self.screen)
        reading = asyncio.create_task(capture.read())
        while not self.children:
            await asyncio.sleep(0.01)
        stream = self.children[0].stderr
        assert stream
        await asyncio.wait_for(stream.readline(), TIMEOUT)
        await capture.pause()
        with self.assertRaises(RuntimeError):
            await asyncio.wait_for(reading, TIMEOUT)

    async def test_a_cancelled_reading_leaves_the_reader_usable(self) -> None:
        capture = Capture("whole", screen=self.screen)
        reading = asyncio.create_task(capture.read())
        await asyncio.sleep(0)
        reading.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await reading
        await self.read(capture)
        self.assertEqual(len(self.children), 1)

    async def test_a_dead_reader_fails_the_reading_and_the_next_one_opens_another(self) -> None:
        self.stuck = ("2",)
        capture = Capture("whole", screen=self.screen)
        await self.read(capture)
        reading = asyncio.create_task(capture.read())
        while capture._waiting is None or capture._waiting.done():
            await asyncio.sleep(0)
        self.children[0].kill()
        with self.assertRaises(RuntimeError):
            await asyncio.wait_for(reading, TIMEOUT)
        await self.read(capture)
        self.assertEqual(len(self.children), 2)

    async def test_a_cancelled_close_still_ends_the_child_process(self) -> None:
        await self.read(Capture("whole", screen=self.screen))
        closing = asyncio.create_task(self.screen.close())
        await asyncio.sleep(0)  # Let close() start.
        closing.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await asyncio.wait_for(closing, TIMEOUT)
        self.assertIsNotNone(self.children[0].returncode)


class CropTest(unittest.IsolatedAsyncioTestCase):
    async def test_an_area_keeps_its_own_pixels_in_color_and_gray(self) -> None:
        # Red counts the rows by eight, green the columns by eight.
        pixels = b"".join(
            bytes(n for x in range(WIDTH) for n in (y // 8, x // 8, 255)) for y in range(HEIGHT)
        )
        screen = mock.Mock()

        async def request() -> asyncio.Future[bytes]:
            answer: asyncio.Future[bytes] = asyncio.get_running_loop().create_future()
            answer.set_result(pixels)
            return answer

        screen.request = request
        capture = Capture("custom", screen=screen, area=[0.25, 0.5, 0.5, 0.1], color=True)
        frame = await capture.read()
        self.assertEqual(capture.size, (640, 80))
        self.assertEqual(len(capture.rgb), 640 * 80 * 3)
        self.assertEqual(capture.rgb[:3], bytes((50, 40, 255)))
        self.assertEqual(capture.rgb[-3:], bytes((59, 119, 255)))
        self.assertTrue(frame.startswith(b"P5\n640 80\n255\n"))
        self.assertEqual((frame[-640 * 80], frame[-1]), (45, 89))


class PictureTest(unittest.TestCase):
    def test_png_holds_the_same_pixels(self) -> None:
        import struct
        from zlib import crc32, decompress

        pixels = bytes(range(18))
        data = png(pixels, 3, 2)
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        chunks, at = {}, 8
        while at < len(data):
            (size,) = struct.unpack_from(">I", data, at)
            body = data[at + 4 : at + 8 + size]
            self.assertEqual(struct.unpack_from(">I", data, at + 8 + size)[0], crc32(body))
            chunks[body[:4]] = body[4:]
            at += 12 + size
        self.assertEqual(struct.unpack(">IIBBBBB", chunks[b"IHDR"]), (3, 2, 8, 2, 0, 0, 0))
        self.assertEqual(decompress(chunks[b"IDAT"]), b"\0" + pixels[:9] + b"\0" + pixels[9:])


class MalformedDumpTest(unittest.TestCase):
    def test_refuses_a_dump_entry_that_is_not_an_object(self) -> None:
        with self.assertRaises(RuntimeError):
            gamescope_serial(json.loads("[null]"))
