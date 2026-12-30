"""What the player sees on Deck while the free translation service refuses requests."""

import asyncio
import tempfile
import unittest
from collections.abc import Callable
from email.message import Message
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from support import needs_unix
from test_extensions import Clock
from test_google import FREE_CONFIG, PATHS, URL
from test_service import GAME, PAGE, Deck, FakeCapture
from translate_game.assets import Assets
from translate_game.capture import Screen
from translate_game.roles import Roles
from translate_game.scene import Scene
from translate_game.session import Session
from translate_game.supervisor import Running


@needs_unix
class RefusalTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.send = self.enterContext(patch("translate_game.providers._request"))

    async def test_every_mode_tells_the_player_about_a_refusal(self) -> None:
        asyncio.get_running_loop().slow_callback_duration = float("inf")
        for mode in ({"manual": True}, {"manual": False, "onInput": True}, {"manual": False}):
            with self.subTest(mode=mode):
                await self.refused(mode)

    async def test_a_refusal_is_told_beside_the_known_part_of_a_page(self) -> None:
        asyncio.get_running_loop().slow_callback_duration = float("inf")
        for mode in ({"manual": True}, {"manual": False, "onInput": True}, {"manual": False}):
            with self.subTest(mode=mode):
                await self.refused(mode, known={"Good evening!": "Buonasera!"})

    async def refused(self, mode: dict[str, bool], known: dict[str, str] | None = None) -> None:
        clock = Clock()
        self.enterContext(patch("time.monotonic", clock))
        self.send.reset_mock()
        self.send.side_effect = HTTPError(URL, 429, "", Message(), None)
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        assets = Assets(folder)
        self.addAsyncCleanup(assets.close)
        self.enterContext(patch.object(assets, "prepare", return_value=PATHS))
        self.enterContext(
            patch("translate_game.supervisor.Capture", return_value=FakeCapture(Deck(), "whole"))
        )
        table = "5\t1\t1\t1\t1\t1\t64\t80\t180\t32\t98\tGood evening!"
        if known:
            table += "\n5\t1\t2\t1\t1\t1\t64\t400\t180\t32\t98\tLoad game"
        self.enterContext(patch("translate_game.supervisor.recognize", return_value=table))
        session = Session()
        session.start(GAME, True, 0, clock())
        roles = Roles(FREE_CONFIG | {"display": "replace"}, "", "Italian", {})
        running = Running(assets, session, {**PAGE, **mode}, roles, Scene(roles, None), Screen())
        manual = mode["manual"]
        if known:
            cache = Mock(failed=False)
            cache.read.return_value = known
            running.scene.blocks.memory = cache

        async def play(done: Callable[[], bool]) -> None:
            pressed = False
            for _ in range(500):
                clock.advance(0.2)
                snapshot = manual and not pressed and running.can_snap
                pressed = pressed or snapshot
                await running.beat(GAME, False, clear=True, snapshot=snapshot)
                await asyncio.sleep(0.002)
                if done():
                    return
            self.fail(f"never happened, stage {running.stage!r}")

        try:
            await play(lambda: running.stage == "refused")
            shown = [block["text"] for block in running.scene.info()["blocks"]]
            self.assertEqual(shown, list((known or {}).values()))
            self.assertEqual(
                running.scene.info()["refusal"],
                "Google is refusing requests for now. Trying again in 1 min.",
            )
            self.assertFalse(running.enabled.is_set())
            self.assertEqual(self.send.await_count, 1)
            if known:
                return
            self.send.side_effect = [["Buonasera!"]]
            end = clock() + 55
            await play(lambda: clock() >= end)
            self.assertEqual((running.stage, self.send.await_count), ("refused", 1))
            await play(lambda: running.stage != "refused")
            if mode == {"manual": False}:
                await play(lambda: bool(running.scene.blocks.items))
                self.assertEqual(self.send.await_count, 2)
        finally:
            await running.finish("Stopped")
