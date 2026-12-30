import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest.mock import patch

from translate_game.preferences import base_style, recall, remember

from main import Plugin

GAME, OTHER_GAME, POE2 = 620, 400, 2694490
CONFIG = {
    "source": "en",
    "target": "it",
    "model": "hy-mt3",
    "band": "whole",
    "position": "top",
    "delay": 0,
}


class PreferencesTest(unittest.TestCase):
    def test_free_google_is_restored_only_for_translation_and_without_consent(self) -> None:
        with TemporaryDirectory() as folder:
            path = Path(folder) / "test.json"
            free = {"provider": "google-free", "model": "nmt", "effort": ""}
            remember(path, {"translation": free, "consent": True})
            self.assertEqual(recall(path).get("translation"), free)
            self.assertNotIn("consent", recall(path))
            path.write_text(json.dumps({"translation": free, "analysis": free}))
            restored = recall(path)
            self.assertEqual(restored.get("translation"), free)
            self.assertNotIn("analysis", restored)

    def test_strips_secret_and_consent(self) -> None:
        with TemporaryDirectory() as folder:
            path = Path(folder) / "test.json"
            ai = {
                "translation": {
                    "provider": "codex",
                    "model": "test",
                    "effort": "high",
                    "token": "fake",
                    "base": "https://fake",
                    "other": "fake",
                },
                "consent": True,
                "imageConsent": True,
                "deep": True,
                "screens": False,
                "story": ["review", "characters", "suggest", "setting", "autoAdd"],
                "visual": ["save"],
                "display": "replace",
                "graphics": {"provider": "claude-code", "model": "sonnet", "token": "fake"},
                "timing": {"graphics": [30000, 90], "layout": [0, 90], "ocr": [350, 8]},
            }
            remember(path, ai)
            result = recall(path)
            self.assertEqual(
                result["translation"], {"provider": "codex", "model": "test", "effort": "high"}
            )
            # Choices of older versions stay valid without the analyses of the screen.
            self.assertEqual(result["timing"], {"ocr": [350, 8]})
            self.assertEqual(result["story"], ["context", "suggest", "autoAdd"])
            for gone in ("visual", "graphics", "layout", "deep", "screens"):
                self.assertNotIn(gone, result)
            self.assertNotIn("fake", path.read_text())
            self.assertNotIn("consent", json.dumps(result).lower())
            self.assertEqual(recall(None), {})
            remember(None, ai)
            path.write_text('{"consent":true,"translation":{"token":"fake"}}')
            self.assertEqual(recall(path), {})

    def test_a_larger_text_and_the_legible_font_are_saved_and_bad_values_are_ignored(self) -> None:
        with TemporaryDirectory() as folder:
            path = Path(folder) / "test.json"
            for style in (
                {"font": "legible", "scale": 150},
                {"scale": 101},
                {"scale": 200},
                {"font": "serif", "size": 24},  # A fixed size of an older version.
            ):
                with self.subTest(style=style):
                    remember(path, {"baseStyle": style})
                    self.assertEqual(recall(path), {"baseStyle": style})
        for bad in (99, 100, 201, -150, 150.5, True, "150", None, [150]):
            with self.subTest(scale=bad):
                self.assertEqual(base_style({"scale": bad, "opacity": 50}), {"opacity": 50})
        self.assertEqual(base_style({"font": "unknown", "scale": 125}), {"scale": 125})


class OfflineConfirmationTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        names = ("DECKY_PLUGIN_SETTINGS_DIR", "DECKY_PLUGIN_RUNTIME_DIR")
        environment = patch.dict(os.environ, dict.fromkeys(names, folder.name))
        environment.start()
        self.addCleanup(environment.stop)

    async def plugin(self) -> Plugin:
        """The plugin as it is after a restart of Steam."""
        plugin = Plugin()
        await plugin._main()
        self.addAsyncCleanup(plugin._unload)
        return plugin

    async def confirmed(self, game: int = GAME) -> bool:
        profile: dict[str, Any] = await (await self.plugin()).profile(game, "")
        return profile["settings"].get("offline") is True

    async def test_it_is_remembered_only_for_its_game_until_it_is_turned_off(self) -> None:
        plugin = await self.plugin()
        self.assertTrue(await plugin.save_profile(GAME, CONFIG))
        self.assertFalse(await self.confirmed(), "an old profile does not have it")
        self.assertTrue(await plugin.save_profile(GAME, {**CONFIG, "offline": True}))
        self.assertTrue(await self.confirmed())
        self.assertFalse(await self.confirmed(OTHER_GAME))
        # Start saves the settings again.
        with patch("main.Running", side_effect=ValueError):
            await plugin.start(GAME, True, {**CONFIG, "target": "fr", "offline": True})
        self.assertTrue(await self.confirmed())
        self.assertTrue(await plugin.save_profile(GAME, {**CONFIG, "offline": False}))
        self.assertFalse(await self.confirmed())
        # Only a real confirmation counts, also in a file changed by hand.
        (self.folder / f"{GAME}.json").write_text(json.dumps({**CONFIG, "offline": "no"}))
        self.assertFalse(await self.confirmed())

    async def test_a_saved_confirmation_does_not_start_a_session_by_itself(self) -> None:
        plugin = await self.plugin()
        config = {**CONFIG, "offline": True}
        self.assertTrue(await plugin.save_profile(GAME, config))
        self.assertTrue(await self.confirmed())
        self.assertFalse(await plugin.save_profile(POE2, config))
        with patch("main.Running") as running:
            for game, offline in ((GAME, False), (POE2, True)):
                with self.subTest(game=game, offline=offline):
                    self.assertFalse((await plugin.start(game, offline, config))["active"])
            running.assert_not_called()
