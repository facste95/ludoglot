import asyncio
import json
import struct
import sys
import time
import unittest
from asyncio.subprocess import PIPE, Process
from unittest import mock

from translate_game.capture import FRAME_BYTES, Capture, gamescope_serial

TIMEOUT = 3
# A 30 fps source. Every frame is filled with the monotonic time at which it was produced.
SOURCE = f"""
import struct, sys, time
while True:
    stamp = struct.pack("d", time.monotonic())
    sys.stdout.buffer.write(stamp * ({FRAME_BYTES} // len(stamp)))
    sys.stdout.buffer.flush()
    time.sleep(1 / 30)
"""
# Hold the second frame exactly halfway through, regardless of the test machine's speed.
SLOW_SOURCE = f"""
import itertools, struct, sys, time
for frame in itertools.count():
    half = struct.pack("d", time.monotonic()) * ({FRAME_BYTES} // 16)
    sys.stdout.buffer.write(half)
    sys.stdout.buffer.flush()
    if frame == 1:
        print("half", file=sys.stderr, flush=True)
        sys.stdin.buffer.read(1)
    sys.stdout.buffer.write(half)
    sys.stdout.buffer.flush()
    time.sleep(1 / 30)
"""


class CaptureTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.children: list[Process] = []
        self.source = SOURCE

        async def open_source(_: Capture) -> Process:
            child = await asyncio.create_subprocess_exec(
                sys.executable,
                "-c",
                self.source,
                stdin=PIPE,
                stdout=PIPE,
                stderr=PIPE,
                limit=FRAME_BYTES,
            )
            self.children.append(child)
            return child

        patcher = mock.patch.object(Capture, "_open", open_source)
        patcher.start()
        self.addCleanup(patcher.stop)

    async def asyncTearDown(self) -> None:
        for child in self.children:
            if child.returncode is None:
                child.kill()
            await child.communicate()

    async def test_resume_returns_a_fresh_frame_from_the_same_30_fps_source(self) -> None:
        capture = Capture("bottom")
        try:
            await asyncio.wait_for(capture.read(), TIMEOUT)
            await asyncio.sleep(0.2)  # Let unread frames queue up.
            await capture.pause()
            await asyncio.sleep(0.2)
            resumed_at = time.monotonic()
            try:
                frame = await asyncio.wait_for(capture.read(), TIMEOUT)
            except TimeoutError:
                self.fail(f"read() returned no frame within {TIMEOUT} s after the pause")
        finally:
            await asyncio.wait_for(capture.close(), TIMEOUT)
        pixels = frame[-FRAME_BYTES:]
        stamp = pixels[:8]
        self.assertEqual(pixels.count(stamp), FRAME_BYTES // len(stamp), "misaligned frame")
        self.assertGreaterEqual(struct.unpack("d", stamp)[0], resumed_at, "stale frame")
        self.assertEqual(len(self.children), 1)

    async def test_close_while_paused_leaves_no_child_process(self) -> None:
        capture = Capture("bottom")
        await asyncio.wait_for(capture.read(), TIMEOUT)
        await capture.pause()
        await asyncio.wait_for(capture.close(), TIMEOUT)
        self.assertIsNotNone(self.children[0].returncode)

    async def test_resume_discards_a_frame_half_written_before_the_pause(self) -> None:
        self.source = SLOW_SOURCE
        capture = Capture("bottom")
        try:
            await asyncio.wait_for(capture.read(), TIMEOUT)
            child = self.children[0]
            assert child.stderr and child.stdin
            self.assertEqual(await asyncio.wait_for(child.stderr.readline(), TIMEOUT), b"half\n")
            await capture.pause()
            resumed_at = time.monotonic()
            child.stdin.write(b"1")
            frame = await asyncio.wait_for(capture.read(), TIMEOUT)
        finally:
            await asyncio.wait_for(capture.close(), TIMEOUT)
        stamps = struct.unpack(f"{FRAME_BYTES // 8}d", frame[-FRAME_BYTES:])
        self.assertGreaterEqual(min(stamps), resumed_at, "stale frame")

    async def test_every_read_fails_when_the_source_died_during_the_pause(self) -> None:
        capture = Capture("bottom")
        try:
            await asyncio.wait_for(capture.read(), TIMEOUT)
            await capture.pause()
            self.children[0].kill()
            await asyncio.wait_for(self.children[0].wait(), TIMEOUT)
            for attempt in ("first", "second"):
                try:
                    with self.assertRaises(RuntimeError):
                        await asyncio.wait_for(capture.read(), TIMEOUT)
                except TimeoutError:
                    self.fail(f"{attempt} read() after the source died hung for {TIMEOUT} s")
        finally:
            await asyncio.wait_for(capture.close(), TIMEOUT)

    async def test_a_cancelled_close_still_ends_the_child_process(self) -> None:
        capture = Capture("bottom")
        await asyncio.wait_for(capture.read(), TIMEOUT)
        closing = asyncio.create_task(capture.close())
        await asyncio.sleep(0)  # Let close() start.
        closing.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await asyncio.wait_for(closing, TIMEOUT)
        self.assertIsNotNone(self.children[0].returncode)


class MalformedDumpTest(unittest.TestCase):
    def test_refuses_a_dump_entry_that_is_not_an_object(self) -> None:
        with self.assertRaises(RuntimeError):
            gamescope_serial(json.loads("[null]"))
