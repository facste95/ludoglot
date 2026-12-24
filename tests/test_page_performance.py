"""Regression coverage for independent local batches and profile appearance."""

import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from support import settled
from translate_game.assets import Paths
from translate_game.preferences import recall, remember
from translate_game.providers import Remote
from translate_game.roles import Roles
from translate_game.runtime import LocalRuntime, _answer
from translate_game.scene import Scene
from translate_game.translation_cache import TranslationCache, configure


class PagePerformanceTest(unittest.IsolatedAsyncioTestCase):
    async def test_parallel_groups_keep_ids_and_positions_on_repeated_scans(self) -> None:
        config = {
            "translation": {"provider": "local", "model": "hy-mt3"},
            "analysis": {"provider": "off", "model": ""},
            "display": "replace",
            "consent": False,
        }
        roles = Roles(config, "", "Italian", {})
        self.addAsyncCleanup(roles.close)
        with patch.object(LocalRuntime, "start"):
            await roles.start(Paths(Path("unused"), Path("unused"), Path(), Path()))
        scene = Scene(roles, None)
        self.addAsyncCleanup(scene.close)
        calls = []
        all_started = asyncio.Event()
        resume = asyncio.Event()

        async def generate(prompt: str) -> str:
            lines = prompt.split("\n\n")[-1].splitlines()
            calls.append(lines)
            if len(calls) == 4:
                all_started.set()
            await resume.wait()
            return "\n".join(line.replace("Door", "Porta") for line in lines)

        inputs = [{"text": f"Door {i}", "box": [0, i / 50, 0.3, 0.017]} for i in range(49)]
        with (
            patch("translate_game.runtime.HY_SLOTS", 4),
            patch.object(roles.runtimes["hy-mt3"], "generate", side_effect=generate),
        ):
            scene.page(inputs, [0, 0, 1, 1], snapshot=True)
            await asyncio.wait_for(all_started.wait(), 2)
            scene.page(inputs, [0, 0, 1, 1], snapshot=True)
            self.assertEqual(scene.info()["blocks"], [])
            resume.set()
            await settled(scene.blocks)
            self.assertEqual(len(calls), 4)
            self.assertEqual(
                [x["text"] for x in scene.info()["blocks"]], [f"Porta {i}" for i in range(49)]
            )
            scene.pause()
            scene.page(inputs, [0, 0, 1, 1], snapshot=True)
            self.assertEqual(len(scene.info()["blocks"]), 49)
            self.assertEqual(len(calls), 4)

    async def test_cancellation_releases_all_local_groups(self) -> None:
        runtime = LocalRuntime(Path("unused"), Path("unused"), "hy-mt3")
        active = 0
        ready = asyncio.Event()

        async def block(prompt: str) -> str:
            nonlocal active
            active += 1
            if active == 4:
                ready.set()
            try:
                await asyncio.Event().wait()
            finally:
                active -= 1
            return ""

        with (
            patch("translate_game.runtime.HY_SLOTS", 4),
            patch.object(runtime, "generate", side_effect=block),
        ):
            task = asyncio.create_task(
                runtime.translate_page([f"Door {i}" for i in range(16)], "Italian")
            )
            await asyncio.wait_for(ready.wait(), 2)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertEqual(active, 0)

    async def test_malformed_group_does_not_shift_labels(self) -> None:
        runtime = LocalRuntime(Path("unused"), Path("unused"), "hy-mt3")
        for reply in ("1. Salva", "2. Esci\n1. Salva", "1. Salva\n1. Esci"):
            with patch.object(runtime, "generate", return_value=reply):
                self.assertEqual(await runtime.translate_page(["Save", "Exit"], "Italian"), {})
        with patch.object(runtime, "generate", return_value="1. Salva\n2. Livello 8"):
            self.assertEqual(
                await runtime.translate_page(["SAVE", "Level 7"], "Italian"), {"SAVE": "SALVA"}
            )
        with self.assertRaisesRegex(RuntimeError, "Incomplete"):
            _answer(b'{"choices":[{"finish_reason":"length","message":{"content":"partial"}}]}')

    async def test_custom_appearance_reuses_text_and_ignores_invalid_values(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            configure(path, 500)
            config = {
                "translation": {
                    "provider": "openai",
                    "model": "gpt-6-luna",
                    "token": "fake",
                    "effort": "none",
                },
                "analysis": {"provider": "off", "model": ""},
                "display": "replace",
                "consent": True,
            }
            TranslationCache(path, "it", config, {}).save({"Save": "Salva"})
            style = {"color": "#f2E0a3", "background": "#152535", "opacity": 68, "secret": "omit"}
            saved = path / "options.json"
            remember(saved, {**config, "baseStyle": style})
            self.assertNotIn("omit", saved.read_text())
            self.assertNotIn("fake", saved.read_text())
            self.assertEqual(recall(saved)["translation"]["effort"], "none")
            ai = {**config, "baseStyle": recall(saved)["baseStyle"]}
            roles = Roles(ai, "", "Italian", {})
            await roles.start(Paths(None, None, Path(), Path()))
            self.addAsyncCleanup(roles.close)
            scene = Scene(roles, None)
            self.addAsyncCleanup(scene.close)
            scene.blocks.memory = TranslationCache(path, "it", ai, {})
            scene.page(
                [{"text": "Save", "box": [0, 0, 1, 1], "background": "#333333"}],
                [0, 0, 1, 1],
                snapshot=True,
            )
            blocks = scene.info()["blocks"]
            self.assertGreater(blocks[0].pop("em"), 0)
            self.assertEqual(
                blocks,
                [
                    {
                        "text": "Salva",
                        "box": [0, 0, 1, 1],
                        "line": 1,
                        "rows": 1,
                        "room": 1,
                        "sides": [0, 1],
                        "style": {
                            "color": "#f2e0a3",
                            "background": "#152535",
                            "opacity": 68,
                            "customInk": True,
                        },
                    }
                ],
            )
            remember(saved, {"baseStyle": {"color": "red", "background": "#fff", "opacity": True}})
            self.assertEqual(recall(saved), {})

    async def test_reasoning_off_uses_provider_specific_fields(self) -> None:
        for provider, model in [("openai", "gpt-6-luna"), ("claude", "claude-haiku-5-5")]:
            for effort in ["", "none", "low", "medium", "high", "xhigh", "max"]:
                client = Remote(provider, "fake", effort=effort)
                _, body = client._generation(model, "test")
                self.assertNotIn("fake", json.dumps(body))
                if provider == "openai":
                    self.assertEqual(body.get("reasoning_effort"), effort or None)
                    self.assertNotIn("thinking", body)
                else:
                    self.assertEqual(
                        body.get("output_config", {}).get("effort"),
                        "low" if effort == "none" else effort or None,
                    )
                    self.assertEqual(
                        body.get("thinking"), {"type": "disabled"} if effort == "none" else None
                    )
        with self.assertRaises(ValueError):
            Remote("claude", "fake", effort="none")._generation("unverified", "test")
