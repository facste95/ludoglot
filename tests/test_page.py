import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from translate_game.assets import Paths
from translate_game.roles import Roles
from translate_game.scene import Scene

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
                # The unreadable page answer costs one request, then each block has its own.
                self.assertEqual(run.await_count, 3)
                sent = " ".join(str(call.args[1]) for call in run.await_args_list)
                self.assertIn("The door is open and the gate is shut.", sent)
                for item in reply["blocks"]:
                    self.assertAlmostEqual(item["box"][0], 0.55)
                    self.assertEqual(item["text"], "Tradotto")
                self.assertFalse((await bridge.handle({"cmd": "pause"})).get("blocks"))
                # Known rows appear at once at their current positions, new ones when ready.
                moved = {"text": "Leave", "box": [0.4, 0.8, 0.3, 0.05]}
                other = {"text": "Speak", "box": [0.1, 0.3, 0.3, 0.05]}
                shot = {**feed, "snapshot": True, "blocks": [moved, other]}
                again = await bridge.handle(shot)
                self.assertEqual(len(again["blocks"]), 1)
                for _ in range(20):
                    await asyncio.sleep(0)
                ready = await bridge.handle({"cmd": "status"})
                self.assertEqual(len(ready["blocks"]), 2)
                self.assertAlmostEqual(ready["blocks"][1]["box"][0], 0.7)
                self.assertEqual(run.await_count, 4)
                await bridge.handle({"cmd": "pause"})
                self.assertEqual(len((await bridge.handle(shot))["blocks"]), 2)
                self.assertEqual(run.await_count, 4)
                invalid = await bridge.handle({**feed, "area": [0.8, 0.8, 0.8, 0.8]})
                self.assertFalse(invalid["ok"])
                self.assertEqual(run.await_count, 4)

    async def test_forty_nine_rows_in_one_request_keep_their_ids_and_backgrounds(self) -> None:
        ai = {
            "translation": {"provider": "codex", "model": "sample"},
            "analysis": {"provider": "joint", "model": ""},
            "story": ["characters", "setting", "context"],
            "consent": True,
            "display": "replace",
        }
        roles = Roles(ai, "", "Italian", {})
        await roles.start(Paths(None, None, Path(), Path()))
        self.addAsyncCleanup(roles.close)
        scene = Scene(roles, None, None)
        self.addAsyncCleanup(scene.close)
        lines = [
            {
                "text": f"Find the key for room {i}",
                "box": [0.1, i / 50, 0.7, 0.018],
                "background": "#293044",
            }
            for i in range(49)
        ]
        answer = json.dumps(
            {
                "translations": {str(i): f"Trova la chiave {i}" for i in reversed(range(49))},
                "summary": "Mira is at the gate.",
            }
        )
        area = [0.2, 0.3, 0.5, 0.5]
        with patch("translate_game.cli.Cli.generate", return_value=answer) as run:
            scene.page(lines, area, lambda: self.fail(), snapshot=True)
            await scene.blocks.wait_for_labels()
            result = scene.info()["blocks"]
            self.assertEqual(len(result), 49)
            for i, block in enumerate(result):
                self.assertEqual(block["text"], f"Trova la chiave {i}")
                self.assertEqual(block["style"]["background"], "#293044")
                for value, expected in zip(
                    block["box"], [0.25, 0.3 + i / 100, 0.35, 0.009], strict=True
                ):
                    self.assertAlmostEqual(value, expected)
            self.assertEqual(roles.story.summary, "Mira is at the gate.")
            scene.pause()
            scene.page(lines, area, lambda: self.fail(), snapshot=True)
            self.assertEqual(scene.info()["blocks"], result)
            run.assert_awaited_once()
            request = run.await_args_list[0].args[1]
            self.assertIn("Link aliases", request)
            self.assertNotIn("#293044", request)
            self.assertNotIn("suggestions", request)

    async def test_glossary_only_menu_does_not_disable_future_batches(self) -> None:
        ai = {
            "translation": {"provider": "codex", "model": "sample"},
            "analysis": {"provider": "off", "model": ""},
            "consent": True,
            "display": "replace",
        }
        rules = {"Save": "Salva", "Load": "Carica", "Quit": "Esci", "Continue": "Continua"}
        roles = Roles(ai, "", "Italian", rules)
        await roles.start(Paths(None, None, Path(), Path()))
        self.addAsyncCleanup(roles.close)
        scene = Scene(roles, None, None)
        self.addAsyncCleanup(scene.close)
        answer = json.dumps({"translations": {str(i): str(i) for i in range(4)}})
        with patch("translate_game.cli.Cli.generate", return_value=answer) as run:
            for labels in [list(rules), ["Video", "Controls", "Sound", "Voice"]]:
                scene.page(
                    [{"text": t, "box": [0, i / 8, 0.5, 0.1]} for i, t in enumerate(labels)],
                    [0, 0, 1, 1],
                    lambda: self.fail(),
                    snapshot=True,
                )
                await scene.blocks.wait_for_labels()
                self.assertEqual(len(scene.info()["blocks"]), 4)
                scene.pause()
            run.assert_awaited_once()

    async def test_incomplete_batch_falls_back_without_mixing_or_losing_glossary_rows(self) -> None:
        ai = {
            "translation": {"provider": "codex", "model": "sample"},
            "analysis": {"provider": "off", "model": ""},
            "consent": True,
            "display": "replace",
        }
        roles = Roles(ai, "", "Italian", {"Guild": "Gilda"})
        await roles.start(Paths(None, None, Path(), Path()))
        self.addAsyncCleanup(roles.close)
        scene = Scene(roles, None, None)
        self.addAsyncCleanup(scene.close)
        lines = [
            {"text": text, "box": [0, i / 8, 0.8, 0.1]}
            for i, text in enumerate(["Guild", "Play", "Save", "Quit"])
        ]
        answers = ['{"translations":{"1":"wrong"}}', "Gioca", "Salva", "Esci"]
        with patch("translate_game.cli.Cli.generate", side_effect=answers) as run:
            scene.page(lines, [0, 0, 1, 1], lambda: self.fail(), snapshot=True)
            await scene.blocks.wait_for_labels()
            self.assertEqual(
                [row["text"] for row in scene.info()["blocks"]],
                ["Gilda", "Gioca", "Salva", "Esci"],
            )
            self.assertEqual(run.await_count, 4)
            self.assertNotIn("Guild", run.await_args_list[0].args[1])
