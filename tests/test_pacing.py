"""Request pacing, superseded requests and cache invalidation of the live loop."""

import asyncio
import sys
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path

from support import needs_unix
from translate_game.live import Live, recognize

TIMEOUT = 5  # Only bounds a failing test.
SETTLE_STEPS = 10
NEVER = 60.0  # An interval that cannot elapse during a test.
SHORT = 0.05
KEYS = "Take two keys."
DOOR = "Open the door."
GUARD = "The guard is asleep."


class PacingTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.calls: list[str] = []
        self.starts: list[float] = []
        self.cancelled: list[str] = []
        self.held: dict[str, asyncio.Event] = {}
        self.version = "old"

    async def translate(self, line: str) -> str:
        version = self.version
        self.calls.append(line)
        self.starts.append(asyncio.get_running_loop().time())
        try:
            if line in self.held:
                await self.held[line].wait()
        except asyncio.CancelledError:
            for _ in range(3):  # Cancelling a real request takes a few steps too.
                await asyncio.sleep(0)
            self.cancelled.append(line)
            raise
        return f"{version} {line}"

    def session(
        self, *, interval: float = 0.0, supersede: bool = False, timeout: float | None = None
    ) -> Live:
        live = Live(self.translate, interval=interval, supersede=supersede, timeout=timeout)
        self.addAsyncCleanup(live.close)
        return live

    def confirm(self, live: Live, line: str) -> None:
        live.feed(line)
        live.feed(line)

    async def until(self, done: Callable[[], bool]) -> None:
        async with asyncio.timeout(TIMEOUT):
            while not done():
                await asyncio.sleep(0.001)

    async def settle(self) -> None:
        for _ in range(SETTLE_STEPS):
            await asyncio.sleep(0)

    async def show(self, live: Live, line: str) -> None:
        self.confirm(live, line)
        await self.until(lambda: live.text.endswith(line))

    async def test_a_line_that_disappears_during_the_delay_is_never_sent(self) -> None:
        live = self.session(interval=SHORT)
        await self.show(live, KEYS)
        self.confirm(live, DOOR)
        await self.settle()
        live.feed(GUARD)  # Not confirmed: there is nothing to send when the delay ends.
        await asyncio.sleep(SHORT * 2)
        self.assertEqual(self.calls, [KEYS])

    async def test_the_delay_does_not_count_towards_the_timeout(self) -> None:
        live = self.session(interval=SHORT * 4, timeout=SHORT)
        await self.show(live, KEYS)
        await self.show(live, DOOR)
        self.assertEqual(self.calls, [KEYS, DOOR])

    async def test_close_during_the_delay_returns_without_sending(self) -> None:
        live = self.session(interval=NEVER)
        await self.show(live, KEYS)
        self.confirm(live, DOOR)
        await self.settle()
        await asyncio.wait_for(live.close(), TIMEOUT)
        self.assertEqual(self.calls, [KEYS])

    async def test_pause_drops_the_waiting_line_and_keeps_the_interval(self) -> None:
        live = self.session(interval=SHORT)
        await self.show(live, KEYS)
        live.pause()  # Nothing is waiting: the interval alone must hold the next line.
        self.confirm(live, DOOR)
        await self.settle()
        live.pause()
        await self.show(live, GUARD)
        self.assertEqual(self.calls, [KEYS, GUARD])
        self.assertGreaterEqual(self.starts[1] - self.starts[0], SHORT * 0.99)

    async def test_a_line_confirmed_while_a_paused_request_ends_is_sent(self) -> None:
        self.held[KEYS] = asyncio.Event()
        live = self.session()
        self.confirm(live, KEYS)
        await self.until(lambda: self.calls == [KEYS])
        live.pause()
        await self.show(live, DOOR)
        self.assertEqual(self.cancelled, [KEYS])

    async def test_a_cached_line_is_shown_during_the_delay(self) -> None:
        live = self.session(interval=NEVER)
        await self.show(live, KEYS)
        self.confirm(live, DOOR)
        await self.settle()
        self.confirm(live, KEYS)
        self.assertEqual(live.text, f"old {KEYS}")
        self.assertEqual(self.calls, [KEYS])

    async def test_superseding_cancels_the_request_and_sends_the_latest_line(self) -> None:
        self.held = {KEYS: asyncio.Event(), DOOR: asyncio.Event()}
        live = self.session(supersede=True)
        for line in (KEYS, DOOR):  # The second cancellation needs a clean state too.
            self.confirm(live, line)
            await self.until(lambda line=line: self.calls[-1:] == [line])  # type: ignore[misc]
        await self.show(live, GUARD)
        self.assertEqual(self.cancelled, [KEYS, DOOR])
        self.assertEqual(self.calls, [KEYS, DOOR, GUARD])

    async def test_by_default_an_older_request_completes_and_is_cached(self) -> None:
        self.held[KEYS] = asyncio.Event()
        live = self.session()
        self.confirm(live, KEYS)
        await self.until(lambda: self.calls == [KEYS])
        self.confirm(live, DOOR)
        await self.settle()
        self.held[KEYS].set()
        await self.until(lambda: live.text == f"old {DOOR}")
        self.confirm(live, KEYS)
        self.assertEqual(live.text, f"old {KEYS}")

    async def test_a_confirmed_blank_supersedes_the_request(self) -> None:
        self.held[KEYS] = asyncio.Event()
        live = self.session(supersede=True)
        self.confirm(live, KEYS)
        await self.until(lambda: self.calls == [KEYS])
        self.confirm(live, "")
        await self.until(lambda: self.cancelled == [KEYS])
        self.assertEqual(live.text, "")

    async def test_an_unconfirmed_change_does_not_supersede_the_request(self) -> None:
        self.held[KEYS] = asyncio.Event()
        live = self.session(supersede=True)
        self.confirm(live, KEYS)
        await self.until(lambda: self.calls == [KEYS])
        live.feed(DOOR)
        self.confirm(live, KEYS)
        await self.settle()
        self.held[KEYS].set()
        await self.until(lambda: live.text == f"old {KEYS}")
        self.assertEqual((self.calls, self.cancelled), ([KEYS], []))

    async def test_clearing_the_cache_keeps_the_text_and_translates_again_later(self) -> None:
        live = self.session()
        await self.show(live, KEYS)
        self.version = "new"
        live.clear_cache()
        self.assertEqual(live.text, f"old {KEYS}")
        await self.show(live, DOOR)
        await self.show(live, KEYS)
        self.assertEqual(live.text, f"new {KEYS}")

    async def test_an_answer_requested_before_clearing_is_not_cached(self) -> None:
        self.held[KEYS] = asyncio.Event()
        live = self.session()
        self.confirm(live, KEYS)
        await self.until(lambda: self.calls == [KEYS])
        self.version = "new"
        live.clear_cache()
        self.held[KEYS].set()
        await self.until(lambda: live.text == f"old {KEYS}")
        await self.show(live, DOOR)
        await self.show(live, KEYS)
        self.assertEqual(live.text, f"new {KEYS}")

    async def test_cancelled_line_cannot_poison_a_new_request(self) -> None:
        started = asyncio.Event()

        async def late(line: str) -> str:
            if started.is_set():
                return "new"
            started.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                raise RuntimeError("cancelled transport") from None
            raise AssertionError

        live = Live(late, supersede=True)
        self.addAsyncCleanup(live.close)
        self.confirm(live, KEYS)
        await asyncio.wait_for(started.wait(), TIMEOUT)
        self.confirm(live, DOOR)
        await self.until(lambda: live.text == "new")


@needs_unix
class RecognizeTimeoutTest(unittest.IsolatedAsyncioTestCase):
    async def test_the_session_can_shorten_the_reading_timeout(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            executable = Path(folder, "tesseract")
            executable.write_text(f"#!{sys.executable}\nimport time\ntime.sleep(20)\n")
            executable.chmod(0o700)
            data = Path(folder, "eng.traineddata")
            # The default is 4 seconds, so only the argument can end the reading this early.
            async with asyncio.timeout(3):
                with self.assertRaises(RuntimeError):
                    await recognize(executable, data, b"", timeout=0.1)
