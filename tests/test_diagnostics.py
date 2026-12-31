"""Follow the outcome of the last page through the public status of both adapters."""

import asyncio
import os
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from threading import Event
from typing import Any
from unittest import mock

from test_service import BEAT, GAME, PAGE, PATIENCE, Deck, FakeCapture, FakeRuntime
from translate_game.live import MAX_BLOCKS

from desktop.bridge import Bridge
from main import Plugin

SETTLE_STEPS = 20
KEYS = "Take two keys."
DOOR = ("The door is open", "and the gate is shut.")
METERS = ("FPS 60", "12:45")

Message = dict[str, Any]


def diag(phase: str, raw: int, kept: int, shown: int) -> Message:
    return {"phase": phase, "raw": raw, "kept": kept, "shown": shown}


def page(*texts: str) -> list[Message]:
    """One line of text under the other, close enough to join the parts of a sentence."""
    return [
        {"text": text, "box": [0.1, 0.1 + row * 0.06, 0.6, 0.05]} for row, text in enumerate(texts)
    ]


class Provider:
    """Answers one request each time the test allows it."""

    def __init__(self) -> None:
        self.calls = 0
        self.answers = asyncio.Semaphore(0)

    async def generate(self, model: str, prompt: str) -> str:
        self.calls += 1
        await self.answers.acquire()
        return "Tradotto"


class MacDiagnosticsTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.provider = Provider()
        patch = mock.patch("translate_game.providers.Remote.generate", self.provider.generate)
        patch.start()
        self.addCleanup(patch.stop)
        self.bridge = Bridge(Path(folder.name), Path("unused"))
        self.addAsyncCleanup(self.bridge.close)
        await self.start()

    async def ok(self, cmd: str, **details: object) -> Message:
        reply = await self.bridge.handle({"cmd": cmd, **details})
        self.assertIs(reply["ok"], True, reply)
        return reply

    async def start(self) -> None:
        ai = {
            "translation": {"provider": "claude", "token": "fake", "model": "sample"},
            "analysis": {"provider": "off", "model": ""},
            "consent": True,
        }
        await self.ok("start", offline=True, ai=ai, model="hy-mt3", profile="", target="it")

    async def read(self, *texts: str, snapshot: bool = False) -> Message:
        blocks = page(*texts)
        return await self.ok("feed", blocks=blocks, area=[0, 0, 1, 1], snapshot=snapshot)

    async def answered(self, times: int = 1) -> Message:
        for _ in range(times):
            self.provider.answers.release()
        for _ in range(SETTLE_STEPS):
            await asyncio.sleep(0)
        return await self.ok("status")

    def assert_diag(self, reply: Message, *expected: Any) -> None:
        # The whole dictionary is compared, so any recognized text in it is a failure.
        self.assertEqual(reply.get("diag"), diag(*expected))

    async def test_an_automatic_page_goes_from_stabilizing_to_ready(self) -> None:
        texts = (*DOOR, "Leave")  # Three lines, two blocks.
        self.assert_diag(await self.read(*texts), "stabilizing", 3, 2, 0)
        self.assert_diag(await self.read(*texts), "translating", 3, 2, 0)
        self.assert_diag(await self.answered(), "ready", 3, 2, 1)
        self.assert_diag(await self.answered(), "ready", 3, 2, 2)

    async def test_a_manual_page_without_translatable_text_sends_nothing(self) -> None:
        self.assert_diag(await self.read(*METERS, snapshot=True), "filtered", 2, 0, 0)
        self.assert_diag(await self.read(snapshot=True), "empty", 0, 0, 0)
        await self.answered(0)
        self.assertEqual(self.provider.calls, 0)
        # The next command reads again at once, without waiting for a second reading.
        self.assert_diag(await self.read(KEYS, snapshot=True), "translating", 1, 1, 0)

    async def test_a_changing_neighbour_does_not_hide_the_progress_of_still_text(self) -> None:
        self.assert_diag(await self.read("Gold 20", KEYS), "stabilizing", 2, 2, 0)
        self.assert_diag(await self.read("Gold 21", KEYS), "translating", 2, 2, 0)
        await self.answered()
        self.assert_diag(await self.read("Gold 22", KEYS), "ready", 2, 2, 1)
        self.assertEqual(self.provider.calls, 1)

    async def test_blocks_over_the_limit_are_not_counted_as_kept(self) -> None:
        extra = 4
        lines = [
            {"text": f"Item {number}", "box": [0.1, number / 200, 0.1, 0.002]}
            for number in range(MAX_BLOCKS + extra)
        ]
        reply = await self.ok("feed", blocks=lines, area=[0, 0, 1, 1])
        self.assert_diag(reply, "stabilizing", MAX_BLOCKS + extra, MAX_BLOCKS, 0)

    async def test_pause_follows_a_completed_request_before_the_next_poll(self) -> None:
        await self.read(KEYS, snapshot=True)
        self.provider.answers.release()
        for _ in range(SETTLE_STEPS):
            await asyncio.sleep(0)
        paused = await self.ok("pause")
        self.assert_diag(paused, "ready", 1, 1, 1)
        self.assertFalse(paused.get("blocks"))

    async def test_an_error_before_pause_is_not_reported_as_work_in_progress(self) -> None:
        with mock.patch("translate_game.providers.Remote.generate", side_effect=TimeoutError):
            await self.read(KEYS, snapshot=True)
            for _ in range(SETTLE_STEPS):
                await asyncio.sleep(0)
        self.assert_diag(await self.ok("pause"), "failed", 1, 1, 0)

    async def test_retry_delay_is_distinct_from_a_running_translation(self) -> None:
        with mock.patch(
            "translate_game.providers.Remote.generate", side_effect=[TimeoutError(), "Esci"]
        ):
            await self.read(KEYS, "Leave")
            await self.read(KEYS, "Leave")
            for _ in range(SETTLE_STEPS):
                await asyncio.sleep(0)
        self.assert_diag(await self.read(KEYS), "retry", 1, 1, 0)

    async def test_the_last_outcome_survives_a_pause_but_not_a_new_session(self) -> None:
        await self.read(KEYS, snapshot=True)
        await self.answered()
        for reply in (await self.ok("pause"), await self.ok("status")):
            self.assert_diag(reply, "ready", 1, 1, 1)
            self.assertFalse(reply.get("blocks"))
        await self.ok("stop")
        await self.start()
        self.assertIsNone((await self.ok("status")).get("diag"))


class DeckDiagnosticsTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.deck = Deck()

        async def recognize(*_: object, **__: object) -> str:
            return f"5\t1\t1\t1\t1\t1\t64\t80\t180\t32\t98\t{self.deck.screen}"

        async def prepare(_: object, model: str, cancel: Event, *_rest: object) -> object:
            return await self.deck.prepare(model, cancel)

        for patch in (
            mock.patch.dict(os.environ, DECKY_PLUGIN_SETTINGS_DIR=folder.name),
            mock.patch("main.Assets.prepare", prepare),
            mock.patch("translate_game.supervisor.Capture", self.open_capture),
            mock.patch("translate_game.supervisor.recognize", recognize),
            mock.patch(
                "translate_game.roles.LocalRuntime", lambda *args: FakeRuntime(self.deck, *args)
            ),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def open_capture(self, band: str, **_: object) -> FakeCapture:
        self.deck.captures.append(FakeCapture(self.deck, band))
        return self.deck.captures[-1]

    async def beat_until(self, plugin: Plugin, done: Callable[[Message], bool]) -> None:
        for _ in range(PATIENCE):
            status = dict(await plugin.heartbeat(GAME, False, True))
            self.assertTrue(status["active"], status)
            if done(status):
                return
            await asyncio.sleep(BEAT)
        self.fail(f"Still {status} after {self.deck.reads} reads")

    async def test_the_steam_menu_shows_the_outcome_of_the_last_manual_reading(self) -> None:
        plugin = Plugin()
        await plugin._main()
        self.addAsyncCleanup(plugin._unload)
        self.deck.screen = METERS[0]
        await plugin.start(GAME, True, {**PAGE, "manual": True})
        await self.beat_until(plugin, lambda status: bool(status.get("canSnap")))

        await plugin.heartbeat(GAME, False, True, True)
        # A manual reading ends by pausing the capture.
        await self.beat_until(
            plugin, lambda _: self.deck.reads == 1 and self.deck.captures[-1].paused
        )
        menu = await plugin.heartbeat(GAME, True)
        self.assertEqual(menu.get("diag"), diag("filtered", 1, 0, 0))
        self.assertNotIn("No text detected", menu["message"])
        self.assertEqual(self.deck.translated, [])

        self.deck.screen = KEYS
        await plugin.heartbeat(GAME, False, True, True)
        await self.beat_until(plugin, lambda status: bool(status.get("blocks")))
        menu = await plugin.heartbeat(GAME, True)
        self.assertEqual(menu.get("diag"), diag("ready", 1, 1, 1))
        self.assertFalse(menu.get("blocks"))
