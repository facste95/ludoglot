"""The visual styles of a profile, listed, corrected and reused through both public adapters."""

import asyncio
import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest import mock

from test_glossary_origin import CLAUDE, GAME, NO_PROFILE, OTHER_GAME, SETTINGS

from macos.bridge import Bridge
from main import Plugin

Status = dict[str, Any]
TOP, MIDDLE, BOTTOM = ("Take two keys.", 10), ("Open the door.", 45), ("Leave the inn.", 80)
START = {**SETTINGS, "band": "whole", "position": "top", "delay": 0, "manual": True}
GEMMA, JOINT = {"provider": "local", "model": "gemma4-e2b"}, {"provider": "joint", "model": ""}
AI: Status = {"translation": CLAUDE, "graphics": CLAUDE, "analysis": {**JOINT, "provider": "off"}}
AI |= {"consent": True, "imageConsent": True, "display": "adaptive"}
AI["visual"] = ["auto", "save", "reuse", "areas", "types", "color"]
LOCAL = {**AI, "translation": GEMMA, "graphics": GEMMA, "analysis": JOINT}
AI["timing"] = {"graphics": [0, 5]}  # By default two analyses are 30 seconds apart.
UNSURE = {"kind": "dialogue", "color": "#ffddcc", "box": [0, 0, 1, 0.4], "confidence": 0.3}
CHOICE = {"kind": "choice", "color": "#00ff00", "box": [0, 0.6, 1, 0.4], "confidence": 0.9}


class Shared:
    class StyleLibraryTest(unittest.IsolatedAsyncioTestCase):
        def setUp(self) -> None:
            self.root = Path(self.enterContext(TemporaryDirectory()))
            self.images, self.gate, self.turn = 0, asyncio.Event(), asyncio.Lock()
            self.gate.set()
            self.capture = mock.AsyncMock(size=(100, 100), rgb=bytes(30_000))
            for name, fake in {
                "providers.Remote.generate": lambda _, model, *request: self.generate(*request),
                "roles.LocalRuntime": lambda *_: mock.AsyncMock(generate=self.generate),
                "assets.Assets.prepare": mock.AsyncMock(),
                "supervisor.Capture": lambda *_, **__: self.capture,
            }.items():
                self.enterContext(mock.patch(f"translate_game.{name}", fake))

        async def generate(self, _: str, image: bytes | None = None) -> str:
            async with self.turn:  # One request at a time, like a local engine.
                await asyncio.sleep(0.001)
                if image is None:
                    return '{"translation": "Tradotto"}'
                self.images += 1
                await self.gate.wait()  # Holds only the analysis of an image.
                return json.dumps({"regions": [UNSURE, {**CHOICE, "text": BOTTOM[0]}]})

        async def call(self, cmd: str, app: int = GAME, **details: Any) -> Status:
            raise NotImplementedError

        async def read(self, *lines: tuple[str, int]) -> None:
            raise NotImplementedError

        async def until(self, done: Any) -> Status:
            for _ in range(1000):
                if done(status := await self.call("status")):
                    return status
                await asyncio.sleep(0.005)
            self.fail(f"Not reached after {self.images} image requests: {status}")

        async def session(self, *lines: tuple[str, int], app: int = GAME) -> Status:
            await self.call("stop")
            await self.call("start", app, ai=AI)
            await self.read(*lines)
            return await self.until(
                lambda s: len(s.get("blocks", [])) == len(lines) and s["regions"]
            )

        async def styles(self, app: int = GAME) -> Any:
            return (await self.call("profile", app)).get("styles")

        def colors(self, status: Status) -> list[str | None]:
            return [block.get("style", {}).get("color") for block in status["blocks"]]

        async def test_styles_of_each_layout_are_listed_and_reused_only_in_their_profile(
            self,
        ) -> None:
            pages = [await self.session(TOP, BOTTOM), await self.session(TOP)]
            await self.session(TOP, app=NO_PROFILE)
            await self.asyncSetUp()  # Reopen the adapter, as after a restart.
            self.assertEqual(
                await self.styles(), {page["layout"]: page["regions"] for page in pages}
            )
            self.assertEqual(
                [await self.styles(app) for app in (OTHER_GAME, NO_PROFILE)], [None] * 2
            )
            self.assertEqual(self.colors(await self.session(TOP, BOTTOM)), [None, "#00ff00"])
            self.assertEqual(self.images, 3)  # One for each layout and one without a profile.
            self.assertFalse([p for p in self.root.rglob("*.json") if BOTTOM[0] in p.read_text()])

        async def test_correcting_an_uncertain_style_wins_over_a_running_analysis(self) -> None:
            page = await self.session(TOP, BOTTOM)
            self.gate.clear()
            await self.call("analyze")
            await self.call("pause")
            await self.read(TOP, BOTTOM)
            await self.until(lambda s: s.get("blocks") and self.turn.locked())
            edited = [{**UNSURE, "color": "#123456"}, page["regions"][1]]
            self.assertTrue(
                (await self.call("correct", layout=page["layout"], regions=edited))["ok"]
            )
            self.gate.set()
            await asyncio.sleep(0.05)
            self.assertEqual(self.colors(await self.call("status")), ["#123456", "#00ff00"])
            self.assertEqual(self.colors(await self.session(TOP, BOTTOM)), ["#123456", "#00ff00"])

        async def test_only_a_saved_layout_can_be_edited_or_removed_between_sessions(self) -> None:
            page, other = await self.session(TOP, BOTTOM), await self.session(TOP)
            saved = {status["layout"]: status["regions"] for status in (page, other)}
            self.assertEqual(await self.styles(), saved)
            edit: Status = {"layout": page["layout"], "regions": [{**UNSURE, "color": "#123456"}]}
            self.assertFalse(
                (await self.call("save_styles", **edit))["ok"]
            )  # The session is active.
            await self.call("stop")
            for bad in (
                {"layout": "new"},
                {"regions": "x"},
                {"app": NO_PROFILE},
                {"app": OTHER_GAME},
            ):
                self.assertFalse((await self.call("save_styles", **(edit | bad)))["ok"], bad)
            self.assertEqual(await self.styles(), saved)
            self.assertTrue((await self.call("save_styles", **edit))["ok"])
            self.assertEqual((await self.styles())[other["layout"]], other["regions"])
            self.assertTrue(
                (await self.call("save_styles", layout=other["layout"], regions=[]))["ok"]
            )
            self.assertEqual(list(await self.styles()), [page["layout"]])
            self.assertEqual(self.colors(await self.session(TOP, BOTTOM)), ["#123456", None])

        async def test_edits_must_match_the_active_and_saved_layout(self) -> None:
            page = await self.session(TOP, BOTTOM)
            key = page["layout"]
            edit = {"layout": key, "regions": [CHOICE]}
            for cmd in ("correct", "save_styles"):
                if cmd == "save_styles":
                    await self.call("stop")
                current = (await self.styles())[key]
                self.assertFalse((await self.call(cmd, previous=[], **edit))["ok"])
                self.assertEqual((await self.styles())[key], current)
                self.assertTrue((await self.call(cmd, previous=current, **edit))["ok"])

        async def test_shared_local_model_finishes_or_cancels_the_styles_after_labels(self) -> None:
            for reads, paused in enumerate((False, True), 1):
                self.gate.clear()
                await self.call("start", NO_PROFILE, ai=LOCAL)
                await self.read(TOP, MIDDLE, BOTTOM)
                await self.until(lambda s: len(s.get("blocks", [])) == 3 and self.turn.locked())
                await self.call("pause") if paused else self.gate.set()
                await asyncio.sleep(0.05)
                self.assertFalse(self.turn.locked())
                self.assertEqual(bool((await self.call("status"))["regions"]), not paused)
                self.assertLessEqual(self.capture.read.await_count, reads)  # Only Decky captures.
                await self.call("stop")


class MacStyleLibraryTest(Shared.StyleLibraryTest):
    async def asyncSetUp(self) -> None:
        self.bridge = Bridge(self.root, self.root / "missing-server")
        self.addAsyncCleanup(self.bridge.close)

    async def call(self, cmd: str, app: int = GAME, **details: Any) -> Status:
        details |= {**START, "offline": True} if cmd in ("start", "profile") else {}
        name = f"Game {app}" if app else ""
        return await self.bridge.handle({"cmd": cmd, "profile": name, **details})

    async def read(self, *lines: tuple[str, int]) -> None:
        await self.until(lambda status: status["active"] and not status.get("loading"))
        blocks = [{"text": text, "box": [0.1, y / 100, 0.5, 0.05]} for text, y in lines]
        await self.call("feed", blocks=blocks, area=[0, 0, 1, 1], image="AAAA", snapshot=True)


class DeckyStyleLibraryTest(Shared.StyleLibraryTest):  # Manual readings, glossary of another game.
    async def asyncSetUp(self) -> None:
        self.enterContext(mock.patch.dict(os.environ, DECKY_PLUGIN_SETTINGS_DIR=str(self.root)))
        self.plugin: Any = Plugin()
        await self.plugin._main()
        self.addAsyncCleanup(self.plugin._unload)

    async def call(self, cmd: str, app: int = GAME, **details: Any) -> Status:
        if cmd == "start":
            details["glossary"] = OTHER_GAME if app else NO_PROFILE
            reply = await self.plugin.start(GAME, True, START | details)
        elif cmd == "profile":
            reply = await self.plugin.profile(app or GAME, "it", None if app else NO_PROFILE)
        elif cmd in ("status", "pause"):
            reply = await self.plugin.heartbeat(GAME, cmd == "pause", True)
        else:
            details |= {"app": app} if cmd == "save_styles" else {}
            reply = await getattr(self.plugin, cmd)(**details)
        return reply if isinstance(reply, dict) else {"ok": reply}

    async def read(self, *lines: tuple[str, int]) -> None:
        table = "\n".join(f"5\t1\t{y}\t1\t1\t1\t10\t{y}\t50\t5\t98\t{text}" for text, y in lines)
        self.enterContext(mock.patch("translate_game.supervisor.recognize", return_value=table))
        await self.until(lambda status: status.get("canSnap"))
        await self.plugin.heartbeat(GAME, False, True, True)
