"""Drive the Decky backend through its RPC methods. Only the screen and the engine are simulated."""

import asyncio
import errno
import logging
import os
import signal
import socket
import struct
import tempfile
import time
import unittest
from collections.abc import Awaitable, Callable, Mapping
from contextlib import nullcontext, redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from typing import Any
from unittest import mock
from urllib.error import URLError

from support import Awake
from translate_game.cli import CliError
from translate_game.devices import Devices, Input
from translate_game.live import ReadingTimeout
from translate_game.still import ACROSS, DOWN, Print

from main import Plugin

GAME = 620
OTHER_GAME = 400
POE2 = 2694490
DEFAULTS = {
    "source": "en",
    "target": "it",
    "model": "hy-mt3",
    "band": "whole",
    "position": "top",
    "delay": 5,
}
PAGE = {**DEFAULTS, "delay": 0}
NEW_GAME = {**DEFAULTS, "enhancedOCR": True}  # A game without saved settings.
# Previous clients may still explicitly request a band over RPC.
CONFIG = {**PAGE, "band": "bottom"}
FIRST = "The Guild is closed"
SECOND = "Come back at 12"
SERVER, OCR, ENGLISH = Path("/engine/llama-server"), Path("/engine/ocr"), Path("/engine/eng")

STEP = 0.001
BEAT = 0.004
PATIENCE = int(5 / BEAT)
QUIET = 15  # Keep observing for the same number of simulated heartbeats.

Status = Mapping[str, Any]


def model_file(model: str) -> Path:
    return Path(f"/models/{model}.gguf")


class Clock:
    """Real monotonic time that a test can move forward. The event loop follows it too."""

    def __init__(self) -> None:
        self._real = time.monotonic
        self._skipped = 0.0

    def __call__(self) -> float:
        return self._real() + self._skipped

    def advance(self, seconds: float) -> None:
        self._skipped += seconds


class Deck:
    """What is on screen, and every local resource the plugin opened to read it."""

    def __init__(self) -> None:
        self.screen = FIRST
        self.captures: list[FakeCapture] = []
        self.runtimes: list[FakeRuntime] = []
        self.ocr_files: set[tuple[Path, Path]] = set()
        self.translated: list[str] = []
        self.reached: set[str] = set()
        self.held: set[str] = set()
        self.failing: dict[str, Exception] = {}
        self.recognized = 0
        self.tiles: list[Print] = [(0.0,)] * (ACROSS * DOWN)
        self.looks = 0
        self.moving = False  # The scenery behind the text is never the same.

    @property
    def reads(self) -> int:
        return sum(capture.reads for capture in self.captures)

    @property
    def open(self) -> list[object]:
        runtimes = [item for item in self.runtimes if item.started and not item.closed]
        return [*runtimes, *(item for item in self.captures if item.reads and not item.closed)]

    async def step(self, name: str, interrupted: Callable[[], bool]) -> None:
        self.reached.add(name)
        if name in self.failing:
            raise self.failing[name]
        await asyncio.sleep(STEP)
        while name in self.held and not interrupted():
            await asyncio.sleep(STEP)
        if interrupted():
            raise InterruptedError if name == "prepare" else RuntimeError("Interrupted")

    async def prepare(
        self, model: str, cancel: Event, _extra: tuple[str, ...] = (), _source: str = "en"
    ) -> SimpleNamespace:
        await self.step("prepare", cancel.is_set)
        return SimpleNamespace(server=SERVER, model=model_file(model), ocr=OCR, data=ENGLISH)

    async def recognize(self, executable: Path, data: Path, frame: bytes) -> str:
        self.ocr_files.add((executable, data))
        self.recognized += 1
        return frame.decode()


class FakeCapture:
    rgb = b""
    size = (1280, 800)

    def __init__(self, deck: Deck, band: str) -> None:
        self._deck = deck
        self.band = band
        self.tiles: list[Print] = []
        self.reads = 0
        self.paused = False
        self.closed = False

    async def read(self) -> bytes:
        self.paused = False
        self.reads += 1
        # Like the real one, a pause or a close interrupts the read in progress.
        await self._deck.step("read", lambda: self.paused or self.closed)
        self._see()
        return self._deck.screen.encode()

    async def look(self) -> bytes:
        self._deck.looks += 1
        self._see()
        return b""

    def _see(self) -> None:
        if self._deck.moving:
            self._deck.tiles = [(n + 100,) for (n, *_) in self._deck.tiles]
        self.tiles = list(self._deck.tiles)

    async def pause(self) -> None:
        self.paused = True

    async def close(self) -> None:
        self.closed = True


class FakeRuntime(Awake):
    def __init__(self, deck: Deck, *selection: object) -> None:
        self._deck = deck
        self.selection = selection
        self.started = False
        self.closed = False

    async def start(self) -> None:
        self.started = True
        await self._deck.step("load", lambda: self.closed)

    async def translate(
        self,
        text: str,
        language: str,
        glossary: dict[str, str] | None = None,
        before: list[tuple[str, str]] | None = None,
    ) -> str:
        self._deck.translated.append(text)
        await self._deck.step("translate", lambda: self.closed)
        for term, value in (glossary or {}).items():
            text = text.replace(term, value)
        return f"{language}: {text}"

    async def close(self) -> None:
        self.closed = True


class ServiceTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.settings = Path(directory.name)
        self.clock = Clock()
        self.deck = Deck()

        def prepare(
            _: object, model: str, cancel: Event, *_rest: object
        ) -> Awaitable[SimpleNamespace]:
            return self.deck.prepare(model, cancel)

        def recognize(
            executable: Path, data: Path, frame: bytes, **flags: object
        ) -> Awaitable[str]:
            if flags.get("tsv"):
                frame = b"5\t1\t1\t1\t1\t1\t64\t80\t180\t32\t98\t" + frame
            return self.deck.recognize(executable, data, frame)

        for patch in (
            mock.patch.dict(os.environ, DECKY_PLUGIN_SETTINGS_DIR=directory.name),
            mock.patch("time.monotonic", self.clock),
            mock.patch("translate_game.install.urlopen", side_effect=URLError("No network")),
            mock.patch("main.Assets.prepare", prepare),
            mock.patch("translate_game.supervisor.Capture", self.open_capture),
            mock.patch("translate_game.roles.LocalRuntime", self.open_runtime),
            mock.patch("translate_game.supervisor.recognize", recognize),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    async def asyncSetUp(self) -> None:
        # The debug loop would report every skipped second as a slow callback.
        asyncio.get_running_loop().slow_callback_duration = float("inf")

    def open_capture(
        self, band: str, *, screen: object, area: list[float] | None = None, color: bool = False
    ) -> FakeCapture:
        self.deck.captures.append(FakeCapture(self.deck, band))
        return self.deck.captures[-1]

    def open_runtime(self, server: Path, model: Path, model_id: str) -> FakeRuntime:
        self.deck.runtimes.append(FakeRuntime(self.deck, server, model, model_id))
        return self.deck.runtimes[-1]

    async def plugin(self) -> Plugin:
        """Load the plugin as Decky does after a restart, keeping the settings folder."""
        self.deck = Deck()
        plugin = Plugin()
        await plugin._main()
        self.addAsyncCleanup(plugin.stop)
        return plugin

    def press(self, plugin: Plugin) -> None:
        """Report one button, of no shortcut, at the next heartbeat."""
        assert plugin.running
        devices = plugin.running.devices
        poll = devices.poll

        def once(*_: object, **__: object) -> Input:
            devices.poll = poll  # type: ignore[method-assign]
            return Input(presses=1)

        devices.poll = once  # type: ignore[method-assign]

    async def beat(
        self, plugin: Plugin, times: int = QUIET, hidden: bool = False, clear: bool = True
    ) -> set[str]:
        """Send heartbeats for a while and return every subtitle they carried."""
        shown = set()
        for _ in range(times):
            shown.add((await plugin.heartbeat(GAME, hidden, clear))["text"])
            await asyncio.sleep(BEAT)
        return shown

    async def beat_until(self, plugin: Plugin, done: Callable[[Status], bool]) -> set[str]:
        shown = set()
        for _ in range(PATIENCE):
            status = await plugin.heartbeat(GAME, False, True)
            shown.add(status["text"])
            if done(status):
                return shown
            self.assertTrue(status["active"], f"Session ended: {status}")
            await asyncio.sleep(BEAT)
        self.fail(f"Still {status} after {self.deck.reads} reads")

    async def beat_until_shown(self, plugin: Plugin, text: str) -> set[str]:
        return await self.beat_until(plugin, lambda status: status["text"] == text)

    async def beat_until_read(self, plugin: Plugin, times: int) -> None:
        await self.beat_until(plugin, lambda _: self.deck.reads == times)

    async def beat_until_reached(self, plugin: Plugin, stage: str) -> None:
        await self.beat_until(plugin, lambda _: stage in self.deck.reached)

    async def assert_released(self) -> None:
        for _ in range(PATIENCE):
            if not self.deck.open:
                return
            await asyncio.sleep(BEAT)
        self.fail(f"Still open: {self.deck.open}")

    async def assert_closed(self, plugin: Plugin) -> None:
        """Wait for the shutdown itself, including any late cleanup of held work."""
        assert plugin.running is not None
        async with asyncio.timeout(5):
            while not plugin.running.closing:
                await asyncio.sleep(0)
            await asyncio.shield(plugin.running.closing)

    async def test_manual_reads_exactly_once_per_request_and_reuses_the_result(self) -> None:
        plugin = await self.plugin()
        await plugin.start(GAME, True, {**PAGE, "manual": True})
        await self.beat(plugin, times=5)
        self.assertEqual(self.deck.reads, 0)
        await plugin.heartbeat(GAME, False, True, True)
        await self.beat_until(plugin, lambda status: bool(status.get("blocks")))
        for _ in range(5):
            self.clock.advance(1)
            self.assertTrue((await plugin.heartbeat(GAME, False)).get("blocks"))
        self.assertEqual((self.deck.reads, self.deck.translated), (1, [FIRST]))
        # The labels must leave the screen before it is read again.
        self.assertFalse((await plugin.heartbeat(GAME, False, False, True)).get("blocks"))
        await self.beat(plugin, times=3, clear=False)
        self.assertEqual(self.deck.reads, 1)
        # The same page stays hidden, and returns from memory with one more command.
        for reads in (2, 3):
            await plugin.heartbeat(GAME, False, True, reads == 3)
            await self.beat_until_read(plugin, reads)
            await self.beat(plugin, times=3)
            status = await plugin.heartbeat(GAME, False)
            self.assertEqual(bool(status.get("blocks")), reads == 3)
            self.assertEqual(self.deck.recognized, reads - 1, "the comparison needs no OCR")
        self.assertEqual(self.deck.translated, [FIRST])
        # A new dialogue replaces the old translation with a single command.
        self.deck.screen = SECOND
        self.assertFalse((await plugin.heartbeat(GAME, False, False, True)).get("blocks"))
        await plugin.heartbeat(GAME, False, True)
        await self.beat_until(plugin, lambda status: bool(status.get("blocks")))
        self.assertEqual((self.deck.reads, self.deck.translated), (4, [FIRST, SECOND]))
        self.assertFalse((await plugin.heartbeat(GAME, True)).get("blocks"))
        await self.beat(plugin, times=4)
        self.assertEqual(self.deck.reads, 4)

    async def test_in_manual_the_hide_button_only_hides_and_shows_the_page(self) -> None:
        plugin = await self.plugin()
        path = self.settings / "event1"
        os.mkfifo(path)
        writer = os.open(path, os.O_RDWR | os.O_NONBLOCK)
        self.addCleanup(os.close, writer)

        async def press(code: int, clear: bool = True) -> Status:
            for down in (1, 0):
                os.write(writer, struct.pack("@llHHi", 0, 0, 1, code, down))
            return await plugin.heartbeat(GAME, False, clear)

        keys = {"deviceKeys": {"shortcut": [30], "pauseShortcut": [31]}}
        with mock.patch("translate_game.supervisor.Devices", lambda **_: Devices(self.settings)):
            await plugin.start(GAME, True, {**PAGE, "manual": True, **keys})
        await self.beat_until(plugin, lambda s: s.get("stage") == "ready")
        status = await press(31)
        self.assertEqual((status["suspended"], status["stage"]), (False, "ready"), "nothing yet")
        await press(30)
        await self.beat_until(plugin, lambda s: bool(s.get("blocks")))
        for shown in (False, True, False):
            status = await press(31, clear=False)
            self.assertEqual(bool(status.get("blocks")), shown)
            self.assertEqual(status["stage"], "done" if shown else "hidden")
            self.assertEqual((status["suspended"], status["canSnap"]), (False, True))
        self.assertEqual(self.deck.reads, 1, "the same page returns without a reading")
        # Translate works at once, and shows also the page that was hidden.
        self.assertNotIn("stage", await press(30, clear=False))
        await plugin.heartbeat(GAME, False, True)
        await self.beat_until(plugin, lambda s: bool(s.get("blocks")))
        self.assertEqual((self.deck.reads, self.deck.translated), (2, [FIRST]))
        await press(31)
        self.deck.screen = SECOND
        await press(30)
        await self.beat_until(plugin, lambda s: bool(s.get("blocks")))
        self.assertEqual((self.deck.reads, self.deck.translated), (3, [FIRST, SECOND]))
        # A menu of Steam ends the page. The button does not bring an old one back.
        await press(31)
        await plugin.heartbeat(GAME, True)
        await self.beat_until(plugin, lambda s: s.get("stage") == "ready")
        self.assertFalse((await press(31)).get("blocks"))

    async def test_in_manual_one_command_tries_again_after_a_failure(self) -> None:
        plugin = await self.plugin()
        await plugin.start(GAME, True, {**PAGE, "manual": True})
        await self.beat_until(plugin, lambda s: s.get("stage") == "ready")
        self.deck.failing["translate"] = RuntimeError()
        await plugin.heartbeat(GAME, False, True, True)
        await self.beat_until(plugin, lambda s: s.get("stage") == "failed")
        self.deck.failing.clear()
        # The notice leaves the screen before the new reading.
        self.assertNotIn("stage", await plugin.heartbeat(GAME, False, False, True))
        await self.beat_until(plugin, lambda s: bool(s.get("blocks")))
        self.assertEqual(self.deck.reads, 2)

    async def test_in_manual_the_hide_button_cancels_a_reading(self) -> None:
        plugin = await self.plugin()
        await plugin.start(GAME, True, {**PAGE, "manual": True})
        await self.beat_until(plugin, lambda s: s.get("stage") == "ready")
        await plugin.heartbeat(GAME, False, False, True)
        assert plugin.running
        with mock.patch.object(
            plugin.running.devices, "poll", return_value=Input(actions={"pauseShortcut"})
        ):
            status = await plugin.heartbeat(GAME, False, True)
        self.assertEqual((status["suspended"], status["stage"]), (False, "ready"))
        await self.beat(plugin, times=3)
        self.assertEqual(self.deck.reads, 0)

    async def test_in_the_other_modes_the_hide_button_stops_the_reading(self) -> None:
        for mode in ({"onInput": True}, {}):
            plugin = await self.plugin()
            await plugin.start(GAME, True, {**PAGE, **mode})
            await self.beat_until_reached(plugin, "load")
            await self.beat(plugin, times=3)
            assert plugin.running
            for suspended in (True, False):
                with mock.patch.object(
                    plugin.running.devices, "poll", return_value=Input(actions={"pauseShortcut"})
                ):
                    status = await plugin.heartbeat(GAME, False, True)
                self.assertEqual(status["suspended"], suspended)
                self.assertEqual(status.get("stage") == "off", suspended)
            await plugin.stop()

    async def test_manual_recovery_ignores_automatic_interval(self) -> None:
        plugin = await self.plugin()
        ai = {
            "translation": {"provider": "local", "model": "hy-mt3"},
            "analysis": {"provider": "off", "model": ""},
            "consent": False,
            "timing": {
                "ocr": [60000, 4],
                "translation": [0, 60],
                "analysis": [3000, 60],
            },
        }
        await plugin.start(GAME, True, {**PAGE, "manual": True, "ai": ai})
        await self.beat_until(plugin, lambda s: bool(s.get("canSnap")))
        with mock.patch(
            "translate_game.supervisor.recognize",
            new_callable=mock.AsyncMock,
            side_effect=[ReadingTimeout, ""],
        ):
            for count, message in enumerate(("OCR is slow", "No text"), 1):
                await plugin.heartbeat(GAME, False, True, True)

                def warned(status: Status, expected: str = message) -> bool:
                    return expected in status["message"]

                await self.beat_until(plugin, warned)
                await self.beat(plugin, times=3)
                self.assertEqual(self.deck.reads, count)
        await plugin.heartbeat(GAME, False, True, True)
        await self.beat_until(plugin, lambda s: bool(s.get("blocks")))
        self.assertEqual(self.deck.reads, 3)
        self.assertEqual(self.deck.translated, [FIRST])

    async def test_manual_rejects_malformed_modes_and_interrupted_requests(self) -> None:
        plugin = await self.plugin()
        for value in (1, "true", None):
            self.assertFalse((await plugin.start(GAME, True, {**PAGE, "manual": value}))["active"])
        await plugin.start(GAME, True, {**PAGE, "manual": True})
        await self.beat(plugin, times=4)
        self.deck.held = {"read"}
        await plugin.heartbeat(GAME, False, True, True)
        await self.beat_until_reached(plugin, "read")
        await plugin.heartbeat(GAME, True)
        self.deck.held.clear()
        await self.beat(plugin, times=5)
        self.assertEqual(self.deck.translated, [])
        self.assertEqual(self.deck.reads, 1)

    async def test_whole_refresh_requires_clear_ack_and_reuses_stable_labels(self) -> None:
        plugin = await self.plugin()
        await plugin.start(GAME, True, {**DEFAULTS, "delay": 0})
        await self.beat_until(plugin, lambda status: bool(status.get("blocks")))
        reads = self.deck.reads
        self.assertTrue(self.deck.captures[-1].paused)
        for _ in range(3):
            self.clock.advance(1)
            status = await plugin.heartbeat(GAME, False, True)
            self.assertEqual(status["blocks"][0]["text"], f"Italian: {FIRST}")
        self.clock.advance(1)
        self.assertFalse((await plugin.heartbeat(GAME, False, True)).get("blocks"))
        await self.beat(plugin, times=4, clear=False)
        self.assertEqual(self.deck.reads, reads)
        await plugin.heartbeat(GAME, False, True)
        await self.beat_until(plugin, lambda status: bool(status.get("blocks")))
        self.assertGreater(self.deck.reads, reads)
        self.assertEqual(self.deck.translated, [FIRST])
        self.assertEqual(self.deck.recognized, 1, "the picture never changed")
        self.assertFalse((await plugin.heartbeat(GAME, True)).get("blocks"))
        self.deck.screen = SECOND
        await self.beat_until(plugin, lambda status: bool(status.get("blocks")))
        self.assertEqual((self.deck.translated, self.deck.recognized), ([FIRST, SECOND], 2))

    async def test_in_manual_a_command_reads_the_same_picture_again(self) -> None:
        plugin = await self.plugin()
        self.deck.screen = " "
        await plugin.start(GAME, True, {**PAGE, "manual": True})
        await self.beat_until(plugin, lambda s: s.get("stage") == "ready")
        for count in (1, 2):
            await plugin.heartbeat(GAME, False, True, True)
            await self.beat_until(plugin, lambda s: "No text" in s["message"])
            self.assertEqual(self.deck.recognized, count)

    async def test_in_manual_a_second_command_cancels_the_work(self) -> None:
        async def slow(*_: Any, **__: Any) -> str:
            await asyncio.sleep(60)
            return FIRST

        for stage in ("reading", "translating"):
            plugin = await self.plugin()
            await plugin.start(GAME, True, {**PAGE, "manual": True})
            await self.beat_until(plugin, lambda s: s.get("stage") == "ready")
            reads = self.deck.reads
            self.deck.held.add("translate")
            delayed = mock.patch("translate_game.supervisor.recognize", slow)
            with delayed if stage == "reading" else nullcontext():
                await plugin.heartbeat(GAME, False, True, True)

                def reached(status: Status, expected: str = stage) -> bool:
                    return status.get("stage") == expected

                await self.beat_until(plugin, reached)
                await plugin.heartbeat(GAME, False, True, True)
                self.deck.held.clear()
                await self.beat(plugin, times=4)
            status = await plugin.heartbeat(GAME, False, True)
            self.assertEqual((status.get("stage"), status.get("blocks")), ("ready", None), stage)
            self.assertEqual(self.deck.reads, reads + 1)
            assert plugin.running
            if stage == "reading":
                self.assertIsNone(plugin.running.last_page, "half a reading is not a page")
            await plugin.stop()

    async def test_a_still_screen_is_looked_at_twice_a_second(self) -> None:
        plugin = await self.plugin()
        self.deck.screen = " "
        await plugin.start(GAME, True, PAGE)
        await self.beat_until_read(plugin, 2)
        for reads in (2, 3, 4):
            await self.beat(plugin, times=4)
            self.assertEqual((self.deck.reads, self.deck.recognized), (reads, 1))
            self.clock.advance(0.5)

    async def test_in_manual_a_slow_reading_leaves_no_comparison_behind(self) -> None:
        plugin = await self.plugin()
        await plugin.start(GAME, True, {**PAGE, "manual": True})
        await self.beat_until(plugin, lambda s: s.get("stage") == "ready")
        await plugin.heartbeat(GAME, False, True, True)
        await self.beat_until(plugin, lambda s: bool(s.get("blocks")))
        self.deck.screen = SECOND
        with mock.patch("translate_game.supervisor.recognize", side_effect=ReadingTimeout):
            await plugin.heartbeat(GAME, False, True, True)
            await self.beat_until(plugin, lambda s: "OCR is slow" in s["message"])
        self.deck.screen = FIRST
        await plugin.heartbeat(GAME, False, True, True)
        await self.beat_until(plugin, lambda s: bool(s.get("blocks")))

    async def test_custom_menu_requires_a_new_ack_before_capture(self) -> None:
        plugin = await self.plugin()
        area = [0.25, 0, 0.5, 1]
        await plugin.start(GAME, True, {**PAGE, "band": "custom", "area": area})
        await self.beat_until(plugin, lambda status: bool(status.get("blocks")))
        item = (await plugin.heartbeat(GAME, False))["blocks"][0]
        self.assertAlmostEqual(item["box"][0], 0.275)
        self.assertFalse((await plugin.heartbeat(GAME, True)).get("blocks"))
        reads = self.deck.reads
        await self.beat(plugin, times=4, clear=False)
        self.assertEqual(reads, self.deck.reads)
        self.deck.screen = SECOND
        await plugin.heartbeat(GAME, False, True)
        await self.beat_until(plugin, lambda status: bool(status.get("blocks")))
        self.assertEqual(self.deck.translated, [FIRST, SECOND])
        self.assertFalse((await plugin.heartbeat(OTHER_GAME, False))["active"])
        await self.assert_released()

    async def test_page_timeouts_can_recover_or_stop_after_three(self) -> None:
        for misses in (2, 3):
            plugin = await self.plugin()
            await plugin.start(GAME, True, PAGE)
            row = "5\t1\t1\t1\t1\t1\t64\t80\t180\t32\t98\tOpen"
            with mock.patch(
                "translate_game.supervisor.recognize",
                new_callable=mock.AsyncMock,
                side_effect=[ReadingTimeout] * misses + [row] * 200,
            ):
                if misses == 2:
                    await self.beat_until(plugin, lambda status: bool(status.get("blocks")))
                    self.assertEqual(self.deck.translated, ["Open"])
                else:
                    await self.beat_until(plugin, lambda status: not status["active"])
                    self.assertIn("OCR", (await plugin.heartbeat(GAME, False))["message"])
                    self.assertEqual(self.deck.translated, [])
            await plugin.stop()

    async def test_missing_cli_stops_before_capture(self) -> None:
        plugin = await self.plugin()
        ai = {
            "translation": {"provider": "codex", "model": "test"},
            "analysis": {"provider": "off", "model": ""},
            "consent": True,
        }
        with mock.patch("translate_game.cli.FOLDERS", ()):
            status = await plugin.start(GAME, True, {**PAGE, "ai": ai})
        self.assertFalse(status["active"])
        self.assertIn("was not found", status["message"])
        self.assertEqual(self.deck.reads, 0)

    async def test_error_on_second_label_during_display_stops_with_its_reason(self) -> None:
        plugin = await self.plugin()
        release = asyncio.Event()

        async def translate(text: str) -> str:
            if text == "Open":
                return "Apri"
            await release.wait()
            raise CliError("Session expired")

        rows = "5\t1\t1\t1\t1\t1\t64\t80\t180\t32\t98\tOpen\n5\t1\t2\t1\t1\t1\t640\t80\t180\t32\t98\tLeave"
        with (
            mock.patch(
                "translate_game.supervisor.recognize",
                new_callable=mock.AsyncMock,
                return_value=rows,
            ),
            mock.patch("translate_game.roles.Roles.translate", side_effect=translate),
        ):
            await plugin.start(GAME, True, PAGE)
            await self.beat_until(plugin, lambda status: bool(status.get("blocks")))
            release.set()
            await asyncio.sleep(BEAT)
            status = await plugin.heartbeat(GAME, False)
            self.assertFalse(status["active"])
            self.assertIn("Session expired", status["message"])
            self.assertFalse(status.get("blocks"))
            await self.assert_released()

    async def test_each_new_line_is_translated_once_and_shown(self) -> None:
        plugin = await self.plugin()
        self.assertTrue(await plugin.available())
        status = await plugin.start(GAME, True, CONFIG)
        self.assertEqual(status.keys(), {"active", "message", "text", "suspended", "saved"})
        self.assertTrue(status["active"], status["message"])
        await self.beat_until_shown(plugin, f"Italian: {FIRST}")
        await self.beat(plugin)
        self.deck.screen = SECOND
        await self.beat_until_shown(plugin, f"Italian: {SECOND}")
        await self.beat(plugin)
        self.assertEqual(self.deck.translated, [FIRST, SECOND])

    async def test_a_new_session_uses_the_new_choices(self) -> None:
        plugin = await self.plugin()
        await plugin.start(GAME, True, CONFIG)
        await self.beat_until_shown(plugin, f"Italian: {FIRST}")
        await plugin.stop()
        choices = {**CONFIG, "target": "ja", "model": "qwen3", "band": "middle"}
        await plugin.start(GAME, True, choices)
        await self.beat_until_shown(plugin, f"Japanese: {FIRST}")
        self.assertEqual(self.deck.runtimes[-1].selection, (SERVER, model_file("qwen3"), "qwen3"))
        self.assertEqual(self.deck.captures[-1].band, "middle")
        self.assertEqual(self.deck.ocr_files, {(OCR, ENGLISH)})

    async def test_start_does_not_wait_for_the_model_and_reading_does(self) -> None:
        for stage in ("prepare", "load"):
            with self.subTest(stage=stage):
                plugin = await self.plugin()
                self.deck.held = {stage}
                status = await asyncio.wait_for(plugin.start(GAME, True, CONFIG), 1)
                self.assertTrue(status["active"])
                await self.beat_until_reached(plugin, stage)
                await self.beat(plugin)
                status = await plugin.heartbeat(GAME, False)
                self.assertTrue(status["active"])
                self.assertTrue(status["message"])
                self.assertEqual(self.deck.reads, 0)
                self.deck.held.clear()
                await self.beat_until_shown(plugin, f"Italian: {FIRST}")

    async def test_a_second_start_leaves_the_running_session_alone(self) -> None:
        plugin = await self.plugin()
        await plugin.start(GAME, True, CONFIG)
        await self.beat_until_shown(plugin, f"Italian: {FIRST}")
        await plugin.start(GAME, True, {**CONFIG, "target": "ja"})
        self.deck.screen = SECOND
        await self.beat_until_shown(plugin, f"Italian: {SECOND}")
        self.assertEqual(len(self.deck.runtimes), 1)

    async def test_every_way_to_end_a_session_releases_capture_and_model(self) -> None:
        await self.check_session_endings(CONFIG)
        await self.check_session_endings(PAGE)

    async def check_session_endings(self, config: dict[str, Any]) -> None:
        async def silence(_: Plugin) -> None:
            self.clock.advance(2.1)

        endings: dict[str, Callable[[Plugin], Awaitable[object]]] = {
            "stop": lambda plugin: plugin.stop(),
            "unload": lambda plugin: plugin._unload(),
            "game closed": lambda plugin: plugin.heartbeat(None, False),
            "game changed": lambda plugin: plugin.heartbeat(OTHER_GAME, False),
            "no heartbeat": silence,
        }
        for ending, end in endings.items():
            for stage in ("prepare", "load", "translate"):
                with self.subTest(ending=ending, stage=stage):
                    plugin = await self.plugin()
                    self.deck.held = {stage}
                    await plugin.start(GAME, True, config)
                    await self.beat_until_reached(plugin, stage)
                    await end(plugin)
                    await self.assert_released()
                    # What was in progress completes late and must not revive the session.
                    self.deck.held.clear()
                    reads = self.deck.reads
                    await self.assert_closed(plugin)
                    self.assertEqual((self.deck.open, self.deck.reads), ([], reads))
                    if ending != "unload":
                        status = await plugin.heartbeat(GAME, False)
                        self.assertEqual((status["active"], status["text"]), (False, ""))
                        self.assertFalse(status.get("blocks"))

    async def test_a_session_survives_the_sleep_of_the_console(self) -> None:
        plugin = await self.plugin()
        self.assertFalse(await plugin.sleep())
        await plugin.start(GAME, True, PAGE)
        await self.beat_until(plugin, lambda status: bool(status.get("blocks")))
        self.assertTrue(await plugin.sleep())
        await asyncio.sleep(BEAT)  # A reading in progress ends at once.
        reads = self.deck.reads
        self.clock.advance(100)  # Steam may take long to get ready, still awake.
        await asyncio.sleep(BEAT)
        status = await plugin.heartbeat(GAME, False)
        self.assertTrue(status["active"], status["message"])
        self.assertFalse(status.get("blocks"))
        self.clock.advance(10)  # The first answers after the wake-up can be slow.
        await plugin.heartbeat(GAME, False, True)
        await self.beat_until(plugin, lambda status: bool(status.get("blocks")))
        self.assertGreater(self.deck.reads, reads)
        self.assertEqual((len(self.deck.runtimes), self.deck.translated), (1, [FIRST]))
        # Then the usual limit is back, so a closed interface still ends the session.
        self.clock.advance(6)
        self.assertTrue((await plugin.heartbeat(GAME, False))["active"])
        self.clock.advance(2.1)
        self.assertFalse((await plugin.heartbeat(GAME, False))["active"])
        await self.assert_released()

    async def test_a_sleep_that_never_ends_closes_the_session(self) -> None:
        plugin = await self.plugin()
        await plugin.start(GAME, True, PAGE)
        await self.beat_until(plugin, lambda status: bool(status.get("blocks")))
        await plugin.sleep()
        self.clock.advance(121)
        self.assertFalse((await plugin.heartbeat(GAME, False))["active"])
        await self.assert_released()

    async def test_a_failure_ends_the_session_with_a_reason_and_allows_a_restart(self) -> None:
        failures = {
            "prepare": ValueError("Install or repair the model"),
            "load": RuntimeError("Could not start the model"),
            "read": RuntimeError("Capture interrupted"),
            "translate": RuntimeError("Model unreachable"),
        }
        for stage, error in failures.items():
            with self.subTest(stage=stage):
                plugin = await self.plugin()
                self.deck.failing = {stage: error}
                await plugin.start(GAME, True, CONFIG)
                await self.beat_until(plugin, lambda status: not status["active"])
                self.assertTrue((await plugin.heartbeat(GAME, False))["message"])
                await self.assert_released()
                # A new session is refused until the old one has finished closing.
                await self.assert_closed(plugin)
                self.deck.failing.clear()
                await plugin.start(GAME, True, CONFIG)
                await self.beat_until_shown(plugin, f"Italian: {FIRST}")

    async def test_an_unexpected_error_ends_the_session_without_writing_its_text(self) -> None:
        plugin = await self.plugin()
        self.deck.failing = {"read": KeyError(FIRST)}
        with self.assertLogs("ludoglot", "ERROR") as logs:
            await plugin.start(GAME, True, CONFIG)
            await self.beat_until(plugin, lambda status: not status["active"])
        self.assertIn("KeyError", logs.output[0])
        self.assertIn("supervisor.py", logs.output[0])
        self.assertNotIn(FIRST, logs.output[0])
        await self.assert_released()

    async def test_an_open_menu_suspends_reading_and_clears_the_subtitle(self) -> None:
        plugin = await self.plugin()
        await plugin.start(GAME, True, CONFIG)
        await self.beat(plugin, hidden=True)
        self.assertEqual(self.deck.reads, 0)
        await self.beat_until_shown(plugin, f"Italian: {FIRST}")
        self.assertEqual((await plugin.heartbeat(GAME, True))["text"], "")
        reads = self.deck.reads
        self.assertEqual(await self.beat(plugin, hidden=True), {""})
        self.assertEqual(self.deck.reads, reads)
        await self.beat_until_shown(plugin, f"Italian: {FIRST}")
        # Gamescope can crash when a client reconnects, so a pause keeps the connection.
        self.assertEqual(len(self.deck.captures), 1)

    async def test_a_reply_requested_before_the_menu_opened_is_never_shown(self) -> None:
        plugin = await self.plugin()
        self.deck.held = {"translate"}
        await plugin.start(GAME, True, CONFIG)
        await self.beat_until_reached(plugin, "translate")
        shown = await self.beat(plugin, times=1, hidden=True)
        self.deck.screen = SECOND
        self.deck.held.clear()
        shown |= await self.beat(plugin, hidden=True)
        shown |= await self.beat_until_shown(plugin, f"Italian: {SECOND}")
        self.assertEqual(shown, {"", f"Italian: {SECOND}"})

    async def test_manual_ignores_the_delay_but_keeps_it_for_automatic_reading(self) -> None:
        plugin = await self.plugin()
        clock = SimpleNamespace(monotonic=lambda: 0.0)
        with mock.patch("main.time", clock), mock.patch("translate_game.supervisor.time", clock):
            await plugin.start(GAME, True, {**DEFAULTS, "manual": True})
            await self.beat_until(
                plugin,
                lambda status: status.get("canSnap") or "Waiting before" in status["message"],
            )
            self.assertTrue((await plugin.heartbeat(GAME, False))["canSnap"])
        self.assertEqual((await plugin.profile(GAME, ""))["settings"]["delay"], 5)

    async def test_reading_waits_for_the_chosen_delay(self) -> None:
        plugin = await self.plugin()
        # Keep the five-second deadline independent of the time the event loop
        # spends waiting for the test machine. Only the plugin sees this clock.
        now = 0.0
        clock = SimpleNamespace(monotonic=lambda: now)
        with mock.patch("main.time", clock), mock.patch("translate_game.supervisor.time", clock):
            await plugin.start(GAME, True, {**CONFIG, "delay": 5})
            for _ in range(4):
                now += 1
                await self.beat(plugin, times=1)
            now = 4.999
            await self.beat(plugin)
            self.assertEqual(self.deck.reads, 0)
            now = 5.0
            await self.beat_until_shown(plugin, f"Italian: {FIRST}")

    async def test_start_refuses_an_unsafe_game_or_an_unknown_choice(self) -> None:
        without_target = {key: value for key, value in CONFIG.items() if key != "target"}
        refused: list[tuple[int, bool, Any]] = [
            (POE2, True, CONFIG),
            (GAME, False, CONFIG),
            (GAME, True, None),
            (GAME, True, without_target),
            (GAME, True, {**CONFIG, "source": "xx"}),
            (GAME, True, {**CONFIG, "target": "xx"}),
            (GAME, True, {**CONFIG, "model": "../model"}),
            (GAME, True, {**CONFIG, "band": "left"}),
            (GAME, True, {**CONFIG, "position": "middle"}),
            (GAME, True, {**CONFIG, "delay": 3}),
        ]
        for app_id, offline, config in refused:
            with self.subTest(app_id=app_id, offline=offline, config=config):
                plugin = await self.plugin()
                status = await plugin.start(app_id, offline, config)
                self.assertFalse(status["active"])
                self.assertTrue(status["message"])
                await asyncio.sleep(BEAT)
                self.assertEqual(self.deck.reached, set())
                self.assertEqual((await plugin.profile(GAME, ""))["settings"], NEW_GAME)

    async def test_choices_are_remembered_for_each_game(self) -> None:
        plugin = await self.plugin()
        choices = {**CONFIG, "target": "fr", "model": "qwen3", "band": "top", "position": "bottom"}
        rules = {"Guild": "Guilde"}
        self.assertTrue(await plugin.save_rules(GAME, "fr", rules))
        await plugin.start(GAME, True, choices)
        await plugin._unload()
        plugin = await self.plugin()
        remembered = {"settings": {**choices, "band": "whole"}, "rules": rules}
        self.assertEqual(await plugin.profile(GAME, ""), remembered)
        unknown = {"settings": NEW_GAME, "rules": {}}
        self.assertEqual(await plugin.profile(OTHER_GAME, ""), unknown)

    async def test_rules_are_kept_only_for_their_game_and_language(self) -> None:
        plugin = await self.plugin()
        rules = {"Guild": "Guild", "Guild Master": "Capogilda"}
        self.assertTrue(await plugin.save_rules(GAME, "it", rules))
        await plugin._unload()
        plugin = await self.plugin()
        self.assertEqual((await plugin.profile(GAME, "it"))["rules"], rules)
        self.assertEqual((await plugin.profile(GAME, "fr"))["rules"], {})
        self.assertEqual((await plugin.profile(OTHER_GAME, "it"))["rules"], {})

    async def test_a_changed_rule_applies_to_a_line_already_translated(self) -> None:
        plugin = await self.plugin()
        await plugin.start(GAME, True, CONFIG)
        await self.beat_until_shown(plugin, f"Italian: {FIRST}")
        await plugin.stop()
        self.assertTrue(await plugin.save_rules(GAME, "it", {"Guild": "Gilda"}))
        await plugin.start(GAME, True, CONFIG)
        await self.beat_until_shown(plugin, "Italian: The Gilda is closed")

    async def test_invalid_rules_and_changes_during_a_session_are_refused(self) -> None:
        plugin = await self.plugin()
        rules = {"Guild": "Gilda"}
        self.assertTrue(await plugin.save_rules(GAME, "it", rules))
        self.assertFalse(await plugin.save_rules(GAME, "it", {"Guild": " "}))
        self.assertFalse(await plugin.save_rules(GAME, "../it", {}))
        await plugin.start(GAME, True, CONFIG)
        self.assertFalse(await plugin.save_rules(GAME, "it", {}))
        await plugin.stop()
        self.assertEqual((await plugin.profile(GAME, "it"))["rules"], rules)

    async def test_install_refuses_an_unknown_model_or_a_running_session(self) -> None:
        plugin = await self.plugin()
        self.assertFalse(await plugin.install("../model"))
        await plugin.start(GAME, True, CONFIG)
        self.assertFalse(await plugin.install("qwen3"))
        self.assertEqual((await plugin.catalog())["busy"], "")

    async def test_game_text_reaches_neither_the_disk_nor_the_logs(self) -> None:
        output = StringIO()
        handler = logging.StreamHandler(output)
        logger = logging.getLogger()
        level = logger.level
        logger.addHandler(handler)
        logger.setLevel(logging.DEBUG)
        self.addCleanup(logger.setLevel, level)
        self.addCleanup(logger.removeHandler, handler)
        with redirect_stdout(output), redirect_stderr(output):
            plugin = await self.plugin()
            await plugin.start(GAME, True, CONFIG)
            await self.beat_until_shown(plugin, f"Italian: {FIRST}")
            self.deck.failing = {"translate": RuntimeError("Model unreachable")}
            self.deck.screen = SECOND
            await self.beat_until(plugin, lambda status: not status["active"])
            await plugin._unload()
        stored = [path.read_text("utf-8") for path in self.settings.rglob("*") if path.is_file()]
        self.assertTrue(stored)  # The choices are saved, so there is something to inspect.
        for text in (FIRST, SECOND):
            self.assertNotIn(text, output.getvalue())
            self.assertNotIn(text, "".join(stored))

    async def test_close_then_reopen_menu_in_same_turn_keeps_capture_paused(self) -> None:
        plugin = await self.plugin()
        await plugin.start(GAME, True, CONFIG)
        await self.beat_until_shown(plugin, f"Italian: {FIRST}")
        await self.beat(plugin, hidden=True)
        previous = self.deck.reads
        await asyncio.gather(plugin.heartbeat(GAME, False), plugin.heartbeat(GAME, True))
        await self.beat(plugin, hidden=True)
        self.assertEqual(self.deck.reads, previous)
        self.assertTrue(self.deck.captures[0].paused)

    async def test_long_reading_does_not_prevent_later_subtitles(self) -> None:
        plugin = await self.plugin()
        self.deck.screen = "A" * 513
        await plugin.start(GAME, True, CONFIG)
        await self.beat_until(plugin, lambda status: "Too much text" in status["message"])
        self.deck.screen = "B" * 523
        await self.beat(plugin)
        self.assertIn("Too much text", (await plugin.heartbeat(GAME, True))["message"])
        self.assertEqual(self.deck.translated, [])
        self.deck.screen = FIRST
        await self.beat_until_shown(plugin, f"Italian: {FIRST}")

        self.assertNotIn("Too much text", (await plugin.heartbeat(GAME, False))["message"])

    async def test_unload_ends_although_decky_hangs_up_at_once(self) -> None:
        turns = 0

        async def _listen_for_method_call(
            reader: asyncio.StreamReader, writer: asyncio.StreamWriter
        ) -> None:
            """The loop of Decky 4.0.0: at the end of the stream it never waits again."""
            nonlocal turns
            self.addCleanup(writer.close)
            while turns < 1000:
                try:
                    await reader.readuntil()
                except asyncio.IncompleteReadError:
                    turns += 1

        path = str(self.settings / "socket")
        server = await asyncio.start_unix_server(_listen_for_method_call, path)
        self.addCleanup(server.close)
        loop = asyncio.get_running_loop()
        asked = asyncio.Event()
        loop.add_signal_handler(signal.SIGTERM, asked.set)
        self.addCleanup(loop.remove_signal_handler, signal.SIGTERM)
        plugin = await self.plugin()
        channel = socket.socket(socket.AF_UNIX)
        self.addCleanup(channel.close)
        channel.connect(path)
        channel.sendall(b"call\n")
        await asyncio.sleep(0.05)
        # The plugin is busy, so it finds the signal and the closed channel together.
        channel.close()
        signal.raise_signal(signal.SIGTERM)
        time.sleep(0.02)  # noqa: ASYNC251
        await asyncio.wait_for(asked.wait(), 2)
        await asyncio.wait_for(plugin._unload(), 2)
        self.assertEqual(turns, 0)

    async def test_unload_stops_a_download_before_it_waits_for_the_session(self) -> None:
        plugin = await self.plugin()
        order = mock.Mock()
        with (
            mock.patch.object(plugin.assets, "cancel", order.cancel),
            mock.patch.object(plugin, "stop", new=mock.AsyncMock(side_effect=order.stop)),
        ):
            await plugin._unload()
        self.assertEqual(order.mock_calls[:2], [mock.call.cancel(), mock.call.stop()])

    async def test_unload_closes_assets_even_on_shutdown_failure(self) -> None:
        plugin = await self.plugin()
        with (
            mock.patch.object(plugin, "stop", side_effect=OSError),
            mock.patch.object(plugin.assets, "close") as close,
        ):
            with self.assertRaises(OSError):
                await plugin._unload()
            close.assert_awaited_once()

    async def test_invalid_preferences_fall_back_without_resetting_glossary(self) -> None:
        plugin = await self.plugin()
        await plugin.save_rules(GAME, "it", {"Sword": "Spada"})
        (self.settings / f"{GAME}.json").write_text("")
        self.assertEqual(
            await plugin.profile(GAME, ""),
            {"settings": DEFAULTS, "rules": {"Sword": "Spada"}},
        )

    async def test_unavailable_service_can_be_unloaded(self) -> None:
        plugin = Plugin()
        self.assertFalse(await plugin.cancel_install())
        with self.assertRaises(RuntimeError):
            await plugin.catalog()
        await plugin._unload()

    async def test_unsaved_confirmation_is_retried_on_each_start(self) -> None:
        plugin = await self.plugin()
        config = {**DEFAULTS, "offline": True}
        draft = {**config, "unsaved": True}
        with mock.patch.object(Path, "write_text", side_effect=OSError(errno.ENOSPC, "full")):
            self.assertFalse(await plugin.save_profile(GAME, config))
            started = await plugin.start(GAME, True, draft)
        self.assertEqual((started["active"], started.get("saved")), (True, False))
        await plugin.stop()
        self.assertNotIn("offline", (await plugin.profile(GAME, ""))["settings"])
        started = await plugin.start(GAME, True, draft)
        self.assertEqual((started["active"], started.get("saved")), (True, True))
        self.assertIs((await plugin.profile(GAME, ""))["settings"].get("offline"), True)

    async def test_failed_write_leaves_no_partial_file(self) -> None:
        plugin = await self.plugin()
        with mock.patch.object(Path, "write_text", side_effect=OSError(errno.ENOSPC, "full")):
            result = await plugin.start(GAME, True, CONFIG)
        self.assertFalse(result["active"])
        self.assertIn("disk space", result["message"])
        self.assertFalse(list(self.settings.glob("*.part")))

    async def test_restart_during_release_returns_immediately(self) -> None:
        plugin = await self.plugin()
        await plugin.start(GAME, True, CONFIG)
        await self.beat_until_shown(plugin, f"Italian: {FIRST}")
        await plugin.heartbeat(None, False)
        result = await plugin.start(GAME, True, CONFIG)
        self.assertFalse(result["active"])
        self.assertIn("Stopping", result["message"])
        await plugin.stop()

    async def test_no_remote_session_without_consent_or_with_bad_config(self) -> None:
        plugin = await self.plugin()
        remote = {"provider": "gemini", "model": "test", "token": "fake-key", "base": ""}
        ai = {"translation": remote, "analysis": {"provider": "off", "model": ""}, "consent": False}
        for invalid in (None, {}, ai, {**ai, "consent": 1}):
            status = await plugin.start(GAME, True, {**CONFIG, "ai": invalid})
            self.assertFalse(status["active"])
        self.assertEqual(self.deck.reads, 0)
        self.assertFalse((self.settings / f"{GAME}.json").exists())

    async def test_cloud_keys_only_reach_the_selected_role_and_are_not_saved(self) -> None:
        plugin = await self.plugin()
        remote = {"provider": "gemini", "model": "test", "token": "fake-key", "base": ""}
        ai = {"translation": remote, "analysis": {"provider": "off", "model": ""}, "consent": True}
        with (
            mock.patch("translate_game.providers.Remote.models", return_value=["test"]),
            mock.patch(
                "translate_game.providers.Remote.generate", return_value="Risposta"
            ) as generate,
        ):
            self.assertEqual(await plugin.list_models(remote), ["test"])
            await plugin.start(GAME, True, {**CONFIG, "ai": ai})
            await self.beat_until_shown(plugin, "Risposta")
            generate.assert_awaited_once()
            self.assertEqual(self.deck.runtimes, [])
            await plugin.stop()
        self.assertNotIn("ai", (await plugin.profile(GAME, ""))["settings"])
        self.assertNotIn("fake-key", (self.settings / f"{GAME}.json").read_text())

    async def test_return_from_menu_keeps_previous_translation(self) -> None:
        plugin = await self.plugin()
        await plugin.start(GAME, True, CONFIG)
        await self.beat_until_shown(plugin, f"Italian: {FIRST}")
        await self.beat(plugin, hidden=True)
        await self.beat_until_shown(plugin, f"Italian: {FIRST}")
        self.assertEqual(self.deck.translated, [FIRST])

    async def test_no_analysis_after_stop_while_ocr_cleans_up(self) -> None:
        plugin = await self.plugin()
        remote = {"provider": "gemini", "model": "translator", "token": "synthetic", "base": ""}
        ai = {"translation": remote, "analysis": {**remote, "model": "analysis"}, "consent": True}
        sent: list[str] = []
        started = asyncio.Event()
        stopped = asyncio.Event()

        async def generate(model: str, prompt: str) -> str:
            sent.append(model)
            started.set()
            await stopped.wait()
            return "Tradotto"

        async def recognize(executable: Path, data: Path, frame: bytes) -> str:
            if started.is_set():
                try:
                    await asyncio.Event().wait()
                finally:
                    stopped.set()
                    await asyncio.sleep(0.02)
            return frame.decode()

        with (
            mock.patch("translate_game.providers.Remote.generate", side_effect=generate),
            mock.patch("translate_game.supervisor.recognize", recognize),
        ):
            await plugin.start(GAME, True, {**CONFIG, "ai": ai})
            await self.beat_until(plugin, lambda _: started.is_set())
            await self.beat(plugin)
            await plugin.stop()
        self.assertTrue(stopped.is_set())
        self.assertEqual(sent, ["translator"])

    async def test_shortcut_validation_and_profile_round_trip(self) -> None:
        plugin = await self.plugin()
        for bad in (
            [34],
            {"device": "evdev", "keys": [294]},
            [46],
            [24],
            [True],
            [1, 1],
            [1, 2, 3, 4, 5],
            {"device": "evdev", "keys": [316]},
        ):
            self.assertFalse((await plugin.start(GAME, True, {**PAGE, "shortcut": bad}))["active"])
        bad_pair: dict[str, Any]
        for bad_pair in (
            {"shortcut": "upper", "pauseShortcut": [45, 44]},
            {"sessionShortcut": "upper"},
            {"deviceKeys": {"sessionShortcut": [548, 549]}},
            {"deviceKeys": {"shortcut": [29, 20], "pauseShortcut": [20, 29]}},
            {"deviceKeys": {"shortcut": []}},
            {"deviceKeys": {"other": [30]}},
            {"deviceKeys": [30]},
            {"manual": True, "onInput": True},
            {"enhancedOCR": 1},
        ):
            self.assertFalse((await plugin.start(GAME, True, {**PAGE, **bad_pair}))["active"])
        config = {
            **PAGE,
            "manual": False,
            "onInput": True,
            "enhancedOCR": True,
            "shortcut": [1, 4],
            "pauseShortcut": {"device": "evdev", "keys": [29, 36]},
            "sessionShortcut": [30, 9],
            "deviceKeys": {"shortcut": [29, 20], "sessionShortcut": [29, 31]},
        }
        self.assertTrue((await plugin.start(GAME, True, config))["active"])
        await plugin.stop()
        self.assertEqual((await plugin.profile(GAME, ""))["settings"], config)

    async def test_the_glossary_of_another_game_is_still_chosen_after_a_restart(self) -> None:
        plugin = await self.plugin()
        await plugin.save_rules(OTHER_GAME, "it", {"Sword": "Spada"})
        self.assertTrue(await plugin.save_profile(GAME, {**PAGE, "glossary": OTHER_GAME}))
        plugin = await self.plugin()
        profile = await plugin.profile(GAME, "")
        self.assertEqual(profile["settings"]["glossary"], OTHER_GAME)
        self.assertEqual(profile["rules"], {"Sword": "Spada"})
        self.assertEqual((await plugin.profile(GAME, "", GAME))["rules"], {})
        # A damaged one must not lock the game out of its own profile.
        for path in self.settings.rglob("*.json"):
            if "Spada" in path.read_text():
                path.write_text("{")
        profile = await plugin.profile(GAME, "")
        self.assertEqual((profile["settings"], profile["rules"]), (PAGE, {}))

    async def test_a_change_is_saved_without_a_session(self) -> None:
        plugin = await self.plugin()
        options = {"translation": {"provider": "openai", "model": "gpt-6-luna", "effort": "low"}}
        config = {**PAGE, "manual": True, "shortcut": [45], "options": options}
        self.assertTrue(await plugin.save_profile(GAME, config))
        saved = (await plugin.profile(GAME, ""))["settings"]
        self.assertEqual(saved, config)
        bad: Any
        for bad in (
            {**config, "shortcut": [34]},
            {**config, "options": {"timing": {"ocr": [1]}}},
            {**config, "options": 3},
            {"source": "en"},
            [],
        ):
            self.assertFalse(await plugin.save_profile(GAME, bad))
        self.assertFalse(await plugin.save_profile(0, config))
        self.assertEqual((await plugin.profile(GAME, ""))["settings"], config)

    async def looked(self, plugin: Plugin, seconds: float) -> list[bool]:
        """Whether the translations were on screen, at each simulated fifth of a second."""
        shown = []
        for _ in range(round(seconds / 0.2)):
            looks = self.deck.looks
            shown.append(bool((await plugin.heartbeat(GAME, False, True)).get("blocks")))
            self.clock.advance(0.2)
            for _ in range(5):
                await asyncio.sleep(STEP)
                if self.deck.looks > looks:
                    break
        return shown

    async def test_a_still_page_keeps_its_translations(self) -> None:
        plugin = await self.plugin()
        await plugin.start(GAME, True, PAGE)
        await self.beat_until(plugin, lambda s: bool(s.get("blocks")))
        self.assertTrue(all(await self.looked(plugin, 9)))
        self.assertFalse(all(await self.looked(plugin, 5)))  # Not forever.
        await self.beat_until(plugin, lambda s: bool(s.get("blocks")))

    async def test_a_page_that_changes_is_read_again_at_once(self) -> None:
        plugin = await self.plugin()
        await plugin.start(GAME, True, PAGE)
        await self.beat_until(plugin, lambda s: bool(s.get("blocks")))
        self.assertTrue(all(await self.looked(plugin, 2.4)))
        reads = self.deck.reads
        self.deck.screen = SECOND
        self.deck.tiles = [(100.0,)] * len(self.deck.tiles)
        self.assertFalse(all(await self.looked(plugin, 1)))
        self.assertGreater(self.deck.reads, reads)
        await self.beat_until(plugin, lambda s: SECOND in str(s.get("blocks")))

    async def test_a_page_replaced_before_its_translation_shows_does_not_stay(self) -> None:
        plugin = await self.plugin()
        await plugin.start(GAME, True, PAGE)
        await self.beat_until(plugin, lambda s: bool(s.get("blocks")))
        self.deck.tiles = [(100.0,)] * len(self.deck.tiles)
        self.assertFalse(all(await self.looked(plugin, 1.6)))

    async def test_a_new_page_does_not_show_only_the_buttons_it_shares(self) -> None:
        plugin = await self.plugin()
        self.deck.moving = True
        texts = ["Close the menu"]

        async def recognize(*args: object, **kwargs: object) -> str:
            self.deck.recognized += 1
            return "\n".join(
                f"5\t1\t{i}\t1\t1\t1\t64\t{80 * i}\t{12 * len(text)}\t32\t98\t{text}"
                for i, text in enumerate(texts, 1)
            )

        with mock.patch("translate_game.supervisor.recognize", recognize):
            await plugin.start(GAME, True, PAGE)
            await self.beat_until(plugin, lambda s: len(s.get("blocks") or []) == 1)
            texts += ["Quick save", "Load the last save", "Zoom in"]
            self.deck.screen = SECOND
            waited = 0.0
            for _ in range(400):
                state = await plugin.heartbeat(GAME, False, True)
                if len(state.get("blocks") or []) == 4:
                    break
                self.clock.advance(0.2)
                waited += 0.2 * (self.deck.recognized == 2)
                await asyncio.sleep(STEP)
        self.assertEqual(len(state.get("blocks") or []), 4)
        self.assertLess(waited, 2.5)

    async def test_the_page_comes_back_while_it_is_read_again(self) -> None:
        plugin = await self.plugin()
        self.deck.moving = True
        await plugin.start(GAME, True, PAGE)
        await self.beat_until(plugin, lambda s: bool(s.get("blocks")))
        self.assertTrue(plugin.running)
        reads = self.deck.reads
        reading, finish = asyncio.Event(), asyncio.Event()

        async def recognize(*args: object, **kwargs: object) -> str:
            reading.set()
            await finish.wait()
            return f"5\t1\t1\t1\t1\t1\t64\t80\t180\t32\t98\t{FIRST}"

        self.deck.screen += " "  # Another picture of the same text.
        with mock.patch("translate_game.supervisor.recognize", recognize):
            for _ in range(200):
                self.clock.advance(0.2)
                await plugin.heartbeat(GAME, False, True)
                await asyncio.sleep(STEP)
                if reading.is_set():
                    break
            self.assertGreater(self.deck.reads, reads)
            for _ in range(3):
                self.assertTrue((await plugin.heartbeat(GAME, False, True)).get("blocks"))
            self.assertEqual(self.deck.reads, reads + 1)  # They are on screen: no other picture.
            finish.set()
            await asyncio.sleep(STEP * 3)
            self.assertTrue((await plugin.heartbeat(GAME, False, True)).get("blocks"))

    async def test_on_input_waits_for_quiet_and_does_not_translate_fragments(self) -> None:
        plugin = await self.plugin()
        self.deck.screen = "Hel"
        await plugin.start(GAME, True, {**PAGE, "onInput": True})
        await self.beat_until_reached(plugin, "load")
        for _ in range(5):
            self.press(plugin)
            await plugin.heartbeat(GAME, False, True)
            await asyncio.sleep(BEAT)
            self.clock.advance(0.2)
        self.assertEqual(self.deck.reads, 0)
        self.clock.advance(0.2)
        await plugin.heartbeat(GAME, False, True)
        await self.beat_until_read(plugin, 1)
        self.deck.screen = "Hello there!"
        await self.beat_until(plugin, lambda s: bool(s.get("blocks")))
        self.assertEqual((self.deck.reads, self.deck.translated), (2, ["Hello there!"]))
        self.press(plugin)
        self.assertFalse((await plugin.heartbeat(GAME, False)).get("blocks"))
        self.clock.advance(0.4)
        await self.beat(plugin, times=3, clear=False)
        self.assertEqual(self.deck.reads, 2)
        await plugin.heartbeat(GAME, False, True)
        await self.beat_until(plugin, lambda s: bool(s.get("blocks")))
        self.assertEqual((self.deck.reads, self.deck.translated), (3, ["Hello there!"]))

    async def test_on_input_one_press_is_enough_for_one_other_word(self) -> None:
        plugin = await self.plugin()
        north, south = (f"You must attack the {side} gate now." for side in ("north", "south"))
        self.deck.screen = north
        await plugin.start(GAME, True, {**PAGE, "onInput": True})
        await self.beat_until(plugin, lambda s: bool(s.get("blocks")))
        self.deck.screen = south
        self.press(plugin)
        await self.beat_until(plugin, lambda _: south in self.deck.translated)
        self.assertEqual(self.deck.translated, [north, south])

    async def test_on_input_stops_reading_a_word_that_never_settles(self) -> None:
        plugin = await self.plugin()
        self.deck.screen = "You must attack the north gate now."
        await plugin.start(GAME, True, {**PAGE, "onInput": True})
        await self.beat_until(plugin, lambda s: bool(s.get("blocks")))
        self.press(plugin)
        reads = self.deck.reads
        for turn in range(12):
            self.deck.screen = f"You must attack the nort{'bn'[turn % 2]} gate now."
            self.clock.advance(0.6)
            await self.beat(plugin, times=4)
        self.assertIn(self.deck.reads - reads, range(3, 6))
        await self.beat_until(plugin, lambda s: bool(s.get("blocks")))
        self.assertEqual(len(self.deck.translated), 1)

    async def test_suspend_across_menu_keeps_one_model_and_manual_waits(self) -> None:
        for mode in ({"manual": True}, {"onInput": True}, {}):
            plugin = await self.plugin()
            await plugin.start(GAME, True, {**PAGE, **mode})
            await self.beat(plugin, times=3)
            await plugin.heartbeat(GAME, False, True, True)
            await self.beat_until(plugin, lambda s: bool(s.get("blocks")))
            self.assertTrue(await plugin.suspend(True))
            reads = self.deck.reads
            for hidden in (True, False):
                status = await plugin.heartbeat(GAME, hidden, True, True)
                self.assertTrue(status["suspended"])
                self.assertFalse(status.get("blocks"))
            self.assertTrue(await plugin.suspend(False))
            await plugin.heartbeat(GAME, False, True)
            await self.beat(plugin, times=3)
            if mode.get("manual"):
                self.assertEqual(self.deck.reads, reads)
                await plugin.heartbeat(GAME, False, True, True)
            await self.beat_until(plugin, lambda s: bool(s.get("blocks")))
            self.assertEqual(len(self.deck.runtimes), 1)
            await plugin.stop()

    async def test_suspending_cancels_ocr_and_ignores_its_late_result(self) -> None:
        plugin = await self.plugin()
        started = asyncio.Event()
        cancelled = asyncio.Event()

        async def late(*args: object, **kwargs: object) -> str:
            started.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                cancelled.set()
            return "5\t1\t1\t1\t1\t1\t64\t80\t180\t32\t98\tSecret"

        with mock.patch("translate_game.supervisor.recognize", late):
            await plugin.start(GAME, True, PAGE)
            await self.beat_until(plugin, lambda _: started.is_set())
            await plugin.suspend(True)
            await asyncio.wait_for(cancelled.wait(), 1)
            await self.beat(plugin, times=3)
            self.assertEqual(self.deck.translated, [])
        await plugin.suspend(False)
        await plugin.heartbeat(GAME, False, True)
        await self.beat_until(plugin, lambda s: bool(s.get("blocks")))
        self.assertEqual(self.deck.translated, [FIRST])

    async def test_on_input_stops_after_four_different_readings(self) -> None:
        plugin = await self.plugin()
        await plugin.start(GAME, True, {**PAGE, "onInput": True})
        await self.beat(plugin, times=3)
        await plugin.heartbeat(GAME, False, True)
        for i in range(1, 5):
            await self.beat_until_read(plugin, i)
            await self.beat(plugin, times=2)
            self.deck.screen += " more"
            self.clock.advance(0.55)
        await self.beat_until(plugin, lambda s: bool(s.get("blocks")))
        self.assertEqual(self.deck.translated, [FIRST + " more" * 3])
        self.assertEqual(self.deck.reads, 4)
        await plugin.heartbeat(GAME, True)
        self.deck.screen = "A fresh page."
        await plugin.heartbeat(GAME, False, True)
        await self.beat_until(plugin, lambda s: bool(s.get("blocks")))
        self.assertEqual(self.deck.translated[-1], self.deck.screen)

    async def test_device_shortcuts_continue_only_for_resume_and_never_report_keys(self) -> None:
        plugin = await self.plugin()
        path = self.settings / "event1"
        os.mkfifo(path)
        writer = os.open(path, os.O_RDWR | os.O_NONBLOCK)
        self.addCleanup(os.close, writer)

        def press(code: int) -> None:
            for down in (1, 0):
                os.write(writer, struct.pack("@llHHi", 0, 0, 1, code, down))

        settings = {
            **PAGE,
            "manual": True,
            "shortcut": {"device": "evdev", "keys": [30]},
            "pauseShortcut": {"device": "evdev", "keys": [31]},
            "deviceKeys": {"pauseShortcut": [32], "sessionShortcut": [33]},
        }
        with mock.patch("translate_game.supervisor.Devices", lambda **_: Devices(self.settings)):
            await plugin.start(GAME, True, settings)
        await self.beat_until(plugin, lambda s: bool(s.get("canSnap")))
        press(30)
        await plugin.heartbeat(GAME, False, True)
        await self.beat_until(plugin, lambda s: bool(s.get("blocks")))
        await plugin.suspend(True)
        await plugin.heartbeat(GAME, False, True)
        press(30)
        press(48)
        status = await plugin.heartbeat(GAME, False, True)
        self.assertTrue(status["suspended"])
        self.assertNotIn("48", str(status))
        press(32)
        self.assertFalse((await plugin.heartbeat(GAME, False, True))["suspended"])
        await self.beat(plugin, times=3)
        self.assertEqual(self.deck.reads, 1)
        press(33)
        status = await plugin.heartbeat(GAME, False, True)
        self.assertEqual((status["active"], status["message"]), (False, "Translation stopped"))
        await plugin.stop()
        self.assertNotIn("48", (self.settings / f"{GAME}.json").read_text())

    async def test_the_buttons_of_the_deck_work_while_a_game_is_in_front(self) -> None:
        plugin = await self.plugin()
        path = self.settings / "hidraw3"
        os.mkfifo(path)
        writer = os.open(path, os.O_RDWR | os.O_NONBLOCK)
        self.addCleanup(os.close, writer)

        def hold(*bits: int) -> None:
            pressed = sum(1 << bit for bit in bits)
            os.write(writer, struct.pack("<HBBIQ", 1, 9, 60, 0, pressed).ljust(64, b"\0"))

        settings = {**PAGE, "manual": True, "shortcut": [45], "pauseShortcut": [44]}
        with mock.patch(
            "translate_game.supervisor.Devices",
            lambda **_: Devices(self.settings / "none", lambda: [path]),
        ):
            await plugin.start(GAME, True, settings)
        self.assertEqual((await plugin.heartbeat(GAME, False, True))["stage"], "loading")
        await self.beat_until(plugin, lambda s: s.get("stage") == "ready")
        hold()
        hold(42)
        hold()
        status = await plugin.heartbeat(GAME, False)
        self.assertNotIn("stage", status, "the notice must leave before the screen is read")
        self.assertEqual(self.deck.reads, 0)
        stages = set()

        def done(status: Status) -> bool:
            stages.add(status.get("stage"))
            return bool(status.get("blocks"))

        await self.beat_until(plugin, done)
        self.assertEqual((self.deck.reads, status["active"]), (1, True))
        self.assertLessEqual(stages, {None, "reading", "translating", "done"})
        hold(41)
        status = await plugin.heartbeat(GAME, False, True)
        self.assertEqual((status["suspended"], status["stage"]), (False, "hidden"))
        self.assertNotIn("blocks", status)
        self.assertNotIn("stage", await plugin.heartbeat(GAME, True))

    async def test_a_shortcut_waits_for_the_panel_and_a_session_replaces_it(self) -> None:
        plugin = await self.plugin()
        path = self.settings / "event1"
        os.mkfifo(path)
        writer = os.open(path, os.O_RDWR | os.O_NONBLOCK)
        self.addCleanup(os.close, writer)
        with mock.patch("main.Devices", lambda **_: Devices(self.settings)):
            self.assertFalse(await plugin.opening([30, 9], [29, 20]))
            for keys in ((310, 314), (29, 20)):
                for key in keys:
                    os.write(writer, struct.pack("@llHHi", 0, 0, 1, key, 1))
                self.assertTrue(await plugin.opening([30, 9], [29, 20]))
                self.assertFalse(await plugin.opening([30, 9], [29, 20]))
            self.assertFalse(await plugin.opening("other"))
            # What is pressed in a menu, while nobody asks, does not open the panel later.
            for key in (310, 314):
                os.write(writer, struct.pack("@llHHi", 0, 0, 1, key, 0))
                os.write(writer, struct.pack("@llHHi", 0, 0, 1, key, 1))
            self.clock.advance(1)
            await asyncio.sleep(0.01)
            self.assertIsNone(plugin.waiting)
        await plugin.start(GAME, True, PAGE)
        self.assertIsNone(plugin.waiting)
        self.assertFalse(await plugin.opening([30, 9]))

    async def test_a_picture_of_the_game_only_without_a_session(self) -> None:
        plugin = await self.plugin()

        def request() -> asyncio.Future[bytes]:
            answer: asyncio.Future[bytes] = asyncio.get_running_loop().create_future()
            answer.set_result(bytes(1280 * 800 * 3))
            return answer

        plugin.screen.open = mock.AsyncMock()  # type: ignore[method-assign]
        with mock.patch.object(plugin.screen, "request", request):
            self.assertTrue((await plugin.picture(GAME)).startswith("data:image/png;base64,iVBOR"))
            self.assertEqual(await plugin.picture(0), "")
            await plugin.start(GAME, True, PAGE)
            self.assertEqual(await plugin.picture(GAME), "")
        await plugin.stop()
        failing = mock.AsyncMock(side_effect=RuntimeError("Capture interrupted"))
        with mock.patch.object(plugin.screen, "open", failing):
            self.assertEqual(await plugin.picture(GAME), "")

    async def test_deeply_nested_settings_fall_back_to_defaults(self) -> None:
        plugin = await self.plugin()
        (self.settings / f"{GAME}.json").write_text("[" * 10000 + "]" * 10000)
        self.assertEqual((await plugin.profile(GAME, ""))["settings"], DEFAULTS)

    async def test_catalog_ignores_non_decimal_profile_filenames(self) -> None:
        plugin = await self.plugin()
        await plugin.save_rules(GAME, "it", {"Sword": "Spada"})
        (self.settings / "glossary" / "²-it.json").write_text("{}")
        self.assertEqual((await plugin.catalog())["profiles"], [GAME])
