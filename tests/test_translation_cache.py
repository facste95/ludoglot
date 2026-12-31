import asyncio
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

from support import settled
from translate_game.live import MAX_BLOCKS, Blocks
from translate_game.runtime import LocalRuntime
from translate_game.translation_cache import TranslationCache, configure

from desktop.bridge import Bridge

AI: dict[str, Any] = {
    "translation": {"provider": "openai", "model": "small", "token": "fake-private-key"},
    "analysis": {"provider": "off", "model": ""},
    "display": "replace",
    "consent": True,
}


class CacheTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_limit_lru_clear_and_scope(self) -> None:
        self.assertEqual(configure(self.root)["cacheLimit"], 0)
        self.assertFalse(list(self.root.iterdir()))
        with self.assertRaises(ValueError):
            configure(self.root, 123)
        configure(self.root, 5000)
        cache = TranslationCache(self.root, "it", AI, {})
        cache.save({f"original-{i}": f"risultato-{i}" for i in range(501)})
        cache.save(cache.read({"original-0"}))
        self.assertEqual(configure(self.root, 500)["cacheCount"], 500)
        self.assertEqual(cache.read({"original-0", "original-1"}), {"original-0": "risultato-0"})
        cache.save({"New": "Nuovo"})
        self.assertFalse(cache.read({"original-2"}))
        cache.save({"Who is there?": "Who is there?"})  # As 0.8.0 did after an empty answer.
        self.assertFalse(cache.read({"Who is there?"}))
        self.assertFalse(TranslationCache(self.root, "fr", AI, {}).read({"New"}))
        changed = {**AI, "translation": {**AI["translation"], "model": "other"}}
        self.assertFalse(TranslationCache(self.root, "it", changed, {}).read({"New"}))
        cache.glossary({"New": "Novità"})
        self.assertFalse(cache.read({"New"}))
        db = (self.root / "translations.sqlite3").read_bytes()
        self.assertNotIn(b"fake-private-key", db)
        self.assertNotIn(b"original-0", db)
        self.assertEqual(configure(self.root, clear=True), {"cacheCount": 0, "cacheLimit": 500})
        cache.save({"Other": "Altro"})
        self.assertEqual(configure(self.root, 0), {"cacheCount": 0, "cacheLimit": 0})
        cache.save({"New": "Nuovo"})
        self.assertFalse(cache.read({"New"}))

    async def test_menu_options_menu_and_relaunch(self) -> None:
        bridge = Bridge(self.root, Path("unused"))
        self.addAsyncCleanup(bridge.close)
        profile = {"profile": "steam:test", "target": "it"}
        start = {**profile, "cmd": "start", "ai": AI, "model": "hy-mt3", "offline": True}

        async def page(label: str, y: float) -> str:
            reply = await bridge.handle(
                {
                    "cmd": "feed",
                    "area": [0, 0, 1, 1],
                    "snapshot": True,
                    "blocks": [{"text": label, "box": [0.1, y, 0.5, 0.1]}],
                }
            )
            assert bridge.scene is not None
            if not reply["blocks"]:
                await settled(bridge.scene.blocks)
                reply = await bridge.handle({"cmd": "status"})
            self.assertEqual(reply["blocks"][0]["box"][1], y)
            await bridge.handle({"cmd": "pause"})
            return str(reply["blocks"][0]["text"])

        with patch(
            "translate_game.providers.Remote.generate",
            side_effect=["Continua", "Audio", "Riprendi"],
        ) as run:
            self.assertTrue((await bridge.handle({**profile, "cmd": "cache", "limit": 500}))["ok"])
            self.assertTrue((await bridge.handle(start))["ok"])
            self.assertFalse(
                (await bridge.handle({**profile, "cmd": "cache", "clear": True}))["ok"]
            )
            self.assertEqual(await page("Continue", 0.1), "Continua")
            self.assertEqual(await page("Sound", 0.2), "Audio")
            self.assertEqual(await page("Continue", 0.3), "Continua")
            await bridge.handle({"cmd": "stop"})
            self.assertEqual((await bridge.handle({**profile, "cmd": "profile"}))["cacheCount"], 2)
            self.assertTrue((await bridge.handle(start))["ok"])
            self.assertEqual(await page("Continue", 0.4), "Continua")
            self.assertEqual(run.await_count, 2)
            await bridge.handle({"cmd": "stop"})
            await bridge.handle({**profile, "cmd": "cache", "clear": True})
            self.assertTrue((await bridge.handle(start))["ok"])
            self.assertEqual(await page("Continue", 0.5), "Riprendi")
            self.assertEqual(run.await_count, 3)

    async def test_local_uppercase_menu_preserves_acronyms_and_glossary(self) -> None:
        runtime = LocalRuntime(Path("unused"), Path("unused"), "hy-mt3")
        with patch.object(runtime, "generate", return_value="Scheda personaggio") as run:
            self.assertEqual(
                await runtime.translate("CHARACTER SHEET", "Italian"), "SCHEDA PERSONAGGIO"
            )
            self.assertTrue(run.await_args_list[-1].args[0].endswith("Character sheet"))
            for source, terms in [
                ("HUD", {}),
                ("SAVE GAME", {"SAVE": "Salva"}),
                ("Press A", {}),
                ("LOAD %s", {}),
            ]:
                await runtime.translate(source, "Italian", terms)
                self.assertTrue(run.await_args_list[-1].args[0].endswith(source))

    async def test_hits_are_flushed_while_a_slow_label_keeps_the_queue_busy(self) -> None:
        configure(self.root, 500)
        cache = TranslationCache(self.root, "it", AI, {})
        cache.save({f"Label {i}": f"Voce {i}" for i in range(MAX_BLOCKS)})
        waiting = asyncio.Event()

        async def translate(text: str) -> str:
            await waiting.wait()
            return text

        blocks = Blocks(translate)
        self.addAsyncCleanup(blocks.close)
        blocks.memory = cache
        with patch.object(cache, "save", wraps=cache.save) as save:
            for i in range(MAX_BLOCKS):
                blocks.feed([{"text": "Slow"}, {"text": f"Label {i}"}], snapshot=True)
                await asyncio.sleep(0)
            save.assert_called_once()
