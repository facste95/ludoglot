"""Drive the live loop through scripted readings, and OCR through a synthetic executable."""

import asyncio
import os
import sys
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from unittest import mock

from support import needs_unix
from translate_game.live import OCR_TIMEOUT, Live, recognize

TIMEOUT = 5  # Only bounds a failing test. No assertion depends on elapsed time.
SETTLE_STEPS = 10
KEYS = "Take two keys."
DOOR = "Open the door."
GUARD = "The guard is asleep."


def translated(text: str) -> str:
    return f"[{text}]"


class Translator:
    """Answers at once, except for held lines, which wait for their event."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.running = 0
        self.peak = 0
        self._held: dict[str, asyncio.Event] = {}

    def hold(self, text: str) -> asyncio.Event:
        return self._held.setdefault(text, asyncio.Event())

    async def __call__(self, text: str) -> str:
        self.calls.append(text)
        self.running += 1
        self.peak = max(self.peak, self.running)
        try:
            if text in self._held:
                await self._held[text].wait()
            return translated(text)
        except asyncio.CancelledError:
            for _ in range(3):  # Cancelling a real request takes a few steps too.
                await asyncio.sleep(0)
            raise
        finally:
            self.running -= 1


class LiveTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.translator = Translator()
        self.live = Live(self.translator)
        self.addAsyncCleanup(self.live.close)
        self.seen: list[str] = []

    def confirm(self, text: str) -> None:
        self.live.feed(text)
        self.live.feed(text)

    async def watch(self, done: Callable[[], bool], goal: str) -> None:
        """Record the visible text at every step of the event loop until done."""
        try:
            async with asyncio.timeout(TIMEOUT):
                while True:
                    self.seen.append(self.live.text)
                    if done():
                        return
                    await asyncio.sleep(0)
        except TimeoutError:
            self.fail(f"{goal} never happened, calls: {self.translator.calls}")

    async def requested(self, text: str) -> None:
        await self.watch(lambda: text in self.translator.calls, f"request for {text!r}")

    async def shown(self, text: str) -> None:
        expected = translated(text)
        await self.watch(lambda: self.live.text == expected, f"display of {expected!r}")

    async def settled(self) -> None:
        await self.watch(lambda: self.translator.running == 0, "end of the request")
        for _ in range(SETTLE_STEPS):
            await asyncio.sleep(0)
            self.seen.append(self.live.text)

    async def test_text_that_is_still_changing_is_not_translated(self) -> None:
        for reading in ("Take", "Take two", KEYS):
            self.live.feed(reading)
            await self.settled()
        self.assertEqual(self.translator.calls, [])
        self.live.feed(KEYS)
        await self.shown(KEYS)
        self.assertEqual(self.translator.calls, [KEYS])

    async def test_a_line_that_stays_on_screen_is_translated_once(self) -> None:
        self.live.feed("  Take two\nkeys. ")
        self.live.feed("Take  two keys.\n\f")
        await self.shown(KEYS)
        for _ in range(3):
            self.live.feed(KEYS)
            await self.settled()
        self.assertEqual(self.translator.calls, [KEYS])

    async def test_a_line_that_returns_is_shown_without_a_new_request(self) -> None:
        for line in (KEYS, DOOR, KEYS):
            self.confirm(line)
            await self.shown(line)
        self.assertEqual(self.translator.calls, [KEYS, DOOR])

    async def test_only_the_last_64_translations_are_kept(self) -> None:
        lines = [f"Take {count} keys." for count in range(65)]
        for line in (*lines, lines[0]):
            self.confirm(line)
            await self.shown(line)
        self.assertEqual(self.translator.calls.count(lines[0]), 2)

    async def test_lines_differing_by_quantity_or_negation_stay_distinct(self) -> None:
        for line in ("Take 2 keys.", "Take 3 keys.", "Do open it.", "Do not open it."):
            self.confirm(line)
            await self.shown(line)

    async def test_late_answer_is_never_shown_after_a_newer_line(self) -> None:
        keys, door = self.translator.hold(KEYS), self.translator.hold(DOOR)
        self.confirm(KEYS)
        await self.requested(KEYS)
        self.confirm(DOOR)
        keys.set()
        await self.requested(DOOR)
        door.set()
        await self.shown(DOOR)
        self.assertNotIn(translated(KEYS), self.seen)

    async def test_one_request_runs_and_only_the_latest_line_waits(self) -> None:
        keys = self.translator.hold(KEYS)
        self.confirm(KEYS)
        await self.requested(KEYS)
        self.confirm(DOOR)
        self.confirm(GUARD)
        keys.set()
        await self.shown(GUARD)
        self.assertEqual(self.translator.calls, [KEYS, GUARD])
        self.assertEqual(self.translator.peak, 1)

    async def test_one_different_reading_discards_the_answer_until_confirmed_again(self) -> None:
        keys = self.translator.hold(KEYS)
        self.confirm(KEYS)
        await self.requested(KEYS)
        self.live.feed(DOOR)
        keys.set()
        await self.settled()
        self.assertNotIn(translated(KEYS), self.seen)
        self.confirm(KEYS)
        await self.shown(KEYS)

    async def test_text_is_cleared_only_when_the_blank_is_confirmed(self) -> None:
        self.confirm(KEYS)
        await self.shown(KEYS)
        self.live.feed("")
        self.assertEqual(self.live.text, translated(KEYS))
        self.live.feed(" \n\f")
        self.assertEqual(self.live.text, "")

    async def test_late_answer_is_not_shown_after_a_confirmed_blank(self) -> None:
        keys = self.translator.hold(KEYS)
        self.confirm(KEYS)
        await self.requested(KEYS)
        self.confirm("")
        keys.set()
        await self.settled()
        self.assertNotIn(translated(KEYS), self.seen)

    async def test_reset_hides_the_text_at_once_and_the_same_line_can_return(self) -> None:
        self.confirm(KEYS)
        await self.shown(KEYS)
        self.live.reset()
        self.assertEqual(self.live.text, "")
        self.confirm(KEYS)
        await self.shown(KEYS)

    async def test_late_answer_is_not_shown_after_reset(self) -> None:
        keys = self.translator.hold(KEYS)
        self.confirm(KEYS)
        await self.requested(KEYS)
        self.live.reset()
        keys.set()
        await self.settled()
        self.assertNotIn(translated(KEYS), self.seen)

    async def test_close_ends_the_running_request_before_returning(self) -> None:
        self.translator.hold(KEYS)
        self.confirm(KEYS)
        await self.requested(KEYS)
        await asyncio.wait_for(self.live.close(), TIMEOUT)
        self.assertEqual(self.translator.running, 0)
        self.assertEqual(self.live.text, "")

    async def test_moving_background_expires_old_subtitle(self) -> None:
        self.confirm(KEYS)
        await self.shown(KEYS)
        for reading in ("noise", "noise2", "noise3", "noise4"):
            self.live.feed(reading)
        self.assertEqual(self.live.text, "")

    async def test_unstable_then_confirmed_same_line_does_not_repeat_request(self) -> None:
        held = self.translator.hold(KEYS)
        self.confirm(KEYS)
        await self.requested(KEYS)
        self.live.feed(DOOR)
        self.confirm(KEYS)
        held.set()
        await self.shown(KEYS)
        await self.settled()
        self.assertEqual(self.translator.calls, [KEYS])

    async def test_timeout_keeps_only_error_type(self) -> None:
        self.translator.hold(KEYS)
        with mock.patch("translate_game.live.TRANSLATE_TIMEOUT", 0.02):
            self.confirm(KEYS)
            with self.assertRaisesRegex(RuntimeError, "TimeoutError"):
                await self.watch(lambda: False, "timeout")

    async def test_translator_failure_is_raised_when_the_text_is_read(self) -> None:
        async def expired(_: str) -> str:
            raise RuntimeError("private game text")

        self.live = Live(expired)
        self.addAsyncCleanup(self.live.close)
        self.confirm(KEYS)
        with self.assertRaises(RuntimeError) as failure:
            await self.watch(lambda: False, "failure")
        self.assertNotIn("private game text", str(failure.exception))

    async def test_512_characters_are_sent_whole_and_a_longer_line_is_refused(self) -> None:
        longest = "a" * 512
        self.confirm(longest)
        await self.shown(longest)
        with self.assertRaises(ValueError):
            self.confirm("b" * 513)
        self.assertEqual(self.live.text, "")
        self.assertEqual(self.translator.calls, [longest])


# Follows the Tesseract command line. The pixels choose what it does.
OCR = f"""#!{sys.executable}
import os, sys, time
from pathlib import Path

args = sys.argv[1:]
assert args[0] in ("-", "stdin") and args[1] in ("-", "stdout")
assert args[args.index("-l") + 1] == "eng"
if "--tessdata-dir" in args:
    folder = args[args.index("--tessdata-dir") + 1]
else:
    folder = os.environ["TESSDATA_PREFIX"]
assert Path(folder, "eng.traineddata").read_text() == "synthetic"
header, pixels = sys.stdin.buffer.read().split(b"255\\n")
assert header == b"P5\\n4 1\\n"
if pixels == b"KEYS":
    print("Take two keys.")
elif pixels == b"FAIL":
    print("private game text")
    sys.exit("private game text")
elif pixels == b"HANG":
    here = Path(__file__).parent
    (here / "pid").write_text(str(os.getpid()))
    (here / "busy").touch()
    time.sleep(20)
"""


@needs_unix
class RecognizeTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.executable = self.root / "tesseract"
        self.executable.write_text(OCR)
        self.executable.chmod(0o700)
        self.data = self.root / "tessdata" / "eng.traineddata"
        self.data.parent.mkdir()
        self.data.write_text("synthetic")

    async def recognize(self, pixels: bytes) -> str:
        return await recognize(self.executable, self.data, b"P5\n4 1\n255\n" + pixels)

    def assert_reaped(self) -> None:
        with self.assertRaises(ProcessLookupError):
            os.kill(int((self.root / "pid").read_text()), 0)

    async def test_reads_the_frame_from_memory_and_accepts_an_empty_scene(self) -> None:
        for pixels, expected in ((b"KEYS", KEYS), (b"DARK", "")):
            with self.subTest(pixels=pixels):
                text = await asyncio.wait_for(self.recognize(pixels), TIMEOUT)
                self.assertEqual(text.strip(), expected)

    async def test_failure_does_not_expose_the_screen_text(self) -> None:
        with self.assertRaises(RuntimeError) as error:
            await asyncio.wait_for(self.recognize(b"FAIL"), TIMEOUT)
        self.assertNotIn("private game text", str(error.exception))

    async def test_a_stuck_process_is_ended_and_reported(self) -> None:
        # The time runs out as soon as the child has started, also on a busy computer.
        clock = asyncio.timeout(None)
        with mock.patch("translate_game.live.asyncio.timeout", return_value=clock) as timeout:
            reading = asyncio.create_task(self.recognize(b"HANG"))
            while not (self.root / "busy").exists():
                await asyncio.sleep(0.01)
            clock.reschedule(0)
            with self.assertRaises(RuntimeError):
                await asyncio.wait_for(reading, TIMEOUT)
        timeout.assert_called_once_with(OCR_TIMEOUT)
        self.assert_reaped()

    async def test_cancelling_leaves_no_process(self) -> None:
        reading = asyncio.create_task(self.recognize(b"HANG"))
        try:
            async with asyncio.timeout(TIMEOUT):
                while not (self.root / "busy").exists():
                    await asyncio.sleep(0.01)
        finally:
            reading.cancel()
            await asyncio.gather(reading, return_exceptions=True)
        self.assertTrue(reading.cancelled())
        self.assert_reaped()

    async def test_stopping_during_ocr_cancellation_still_reaps_the_child(self) -> None:
        # A pause cancels reading. A session stop can follow before SIGTERM takes effect.
        started = asyncio.Event()
        terminating = asyncio.Event()
        release = asyncio.Event()
        reaped = asyncio.Event()

        async def communicate(frame: bytes | None = None) -> tuple[bytes, bytes]:
            if frame is not None:
                started.set()
                await asyncio.Event().wait()
            terminating.set()
            await release.wait()
            reaped.set()
            return b"", b""

        child = mock.Mock(returncode=None, communicate=communicate)
        with mock.patch("asyncio.create_subprocess_exec", return_value=child):
            async with asyncio.timeout(TIMEOUT):
                task = asyncio.create_task(self.recognize(b"HANG"))
                await started.wait()
                task.cancel()
                await terminating.wait()
                task.cancel()
                release.set()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                self.assertTrue(reaped.is_set())
