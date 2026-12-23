import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from macos.bridge import Bridge


class PageTest(unittest.IsolatedAsyncioTestCase):
    async def test_missing_cli_stops_before_reading_any_text(self) -> None:
        with tempfile.TemporaryDirectory() as name, patch("translate_game.cli.FOLDERS", ()):
            bridge = Bridge(Path(name), Path("unused"))
            self.addAsyncCleanup(bridge.close)
            for provider in ("codex", "claude-code"):
                ai = {
                    "translation": {"provider": provider, "model": "sample"},
                    "analysis": {"provider": "off", "model": ""},
                    "consent": True,
                }
                result = await bridge.handle(
                    {
                        "cmd": "start",
                        "offline": True,
                        "ai": ai,
                        "model": "hy-mt3",
                        "profile": "",
                        "target": "it",
                    }
                )
                self.assertFalse(result["ok"])
                self.assertIn("was not found", result["message"])
                self.assertFalse((await bridge.handle({"cmd": "status"}))["active"])

    async def test_positioned_translation_without_graphics(self) -> None:
        with tempfile.TemporaryDirectory() as name:
            bridge = Bridge(Path(name), Path("unused"))
            self.addAsyncCleanup(bridge.close)
            ai = {
                "translation": {"provider": "claude", "token": "fake", "model": "sample"},
                "analysis": {"provider": "off", "model": ""},
                "consent": True,
                "display": "replace",
            }
            start = await bridge.handle(
                {
                    "cmd": "start",
                    "offline": True,
                    "ai": ai,
                    "model": "hy-mt3",
                    "profile": "",
                    "target": "it",
                }
            )
            self.assertTrue(start["ok"])
            lines = [
                {"text": "The door is open", "box": [0.1, 0.1, 0.6, 0.05]},
                {"text": "and the gate is shut.", "box": [0.1, 0.16, 0.65, 0.05]},
                {"text": "Leave", "box": [0.1, 0.8, 0.3, 0.05]},
            ]
            feed = {"cmd": "feed", "blocks": lines, "area": [0.5, 0, 0.5, 1]}
            with patch("translate_game.providers.Remote.generate", return_value="Tradotto") as run:
                for _ in range(2):
                    await bridge.handle(feed)
                for _ in range(20):
                    await asyncio.sleep(0)
                reply = await bridge.handle({"cmd": "status"})
                self.assertEqual(len(reply.get("blocks", [])), 2, reply)
                self.assertEqual(run.await_count, 2)
                for item in reply["blocks"]:
                    self.assertAlmostEqual(item["box"][0], 0.55)
                    self.assertEqual(item["text"], "Tradotto")
                self.assertFalse((await bridge.handle({"cmd": "pause"})).get("blocks"))
                # One explicit read immediately reuses unchanged labels at their new position.
                moved = {"text": "Leave", "box": [0.4, 0.8, 0.3, 0.05]}
                other = {"text": "Speak", "box": [0.1, 0.3, 0.3, 0.05]}
                shot = {**feed, "snapshot": True, "blocks": [moved, other]}
                again = await bridge.handle(shot)
                self.assertEqual(len(again["blocks"]), 1)
                self.assertAlmostEqual(again["blocks"][0]["box"][0], 0.7)
                for _ in range(20):
                    await asyncio.sleep(0)
                self.assertEqual(len((await bridge.handle({"cmd": "status"}))["blocks"]), 2)
                self.assertEqual(run.await_count, 3)
                await bridge.handle({"cmd": "pause"})
                self.assertEqual(len((await bridge.handle(shot))["blocks"]), 2)
                self.assertEqual(run.await_count, 3)
                invalid = await bridge.handle({**feed, "area": [0.8, 0.8, 0.8, 0.8]})
                self.assertFalse(invalid["ok"])
                self.assertEqual(run.await_count, 3)
