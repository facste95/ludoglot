"""Public interfaces, fully synthetic frames, model calls intercepted in memory."""

import asyncio
import base64
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from translate_game.providers import Remote

from macos.bridge import Bridge
from main import Plugin


class AdapterTest(unittest.IsolatedAsyncioTestCase):
    async def test_visual_options_consent_and_no_files_without_profile(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            bridge = Bridge(root, Path("/unused"))
            self.addAsyncCleanup(bridge.close)
            cfg = {"provider": "openai", "model": "test", "token": "fake-key"}
            ai = {
                "translation": cfg,
                "analysis": {"provider": "off", "model": ""},
                "graphics": cfg,
                "consent": True,
                "imageConsent": False,
                "visual": ["areas", "color", "save"],
                "display": "adaptive",
            }
            start = {
                "cmd": "start",
                "profile": "",
                "target": "it",
                "model": "hy-mt3",
                "offline": True,
                "ai": ai,
            }
            self.assertFalse((await bridge.handle(start))["ok"])
            ai["imageConsent"] = True
            image = base64.b64encode(b"synthetic").decode()
            reply = '{"regions":[{"box":[0,0,1,1],"confidence":1,"color":"#ffffff"}]}'
            with patch.object(Remote, "generate", return_value=reply) as generate:
                self.assertTrue((await bridge.handle(start))["active"])
                self.assertTrue((await bridge.handle({"cmd": "analyze"}))["ok"])
                await bridge.handle(
                    {
                        "cmd": "feed",
                        "image": image,
                        "text": "",
                        "band": "whole",
                        "box": [0, 0, 1, 1],
                    }
                )
                for _ in range(4):
                    await asyncio.sleep(0)
                status = await bridge.handle({"cmd": "status"})
                self.assertEqual(status["style"]["color"], "#ffffff")
                self.assertEqual(generate.await_count, 1)
                self.assertTrue(
                    (
                        await bridge.handle(
                            {"cmd": "correct", "regions": [], "layout": status["layout"]}
                        )
                    )["ok"]
                )
                self.assertNotIn("style", await bridge.handle({"cmd": "status"}))
                await bridge.handle({"cmd": "stop"})
                self.assertFalse(any(f.is_file() for f in root.rglob("*")))

    async def test_alternate_or_disabled_glossary(self) -> None:
        with (
            TemporaryDirectory() as folder,
            patch.dict(
                os.environ,
                {"DECKY_PLUGIN_SETTINGS_DIR": folder, "DECKY_PLUGIN_RUNTIME_DIR": folder},
            ),
        ):
            plugin = Plugin()
            await plugin._main()
            await plugin.save_rules(17, "it", {"Guild": "Gilda"})
            self.assertEqual((await plugin.profile(23, "it", 17))["rules"], {"Guild": "Gilda"})
            self.assertEqual((await plugin.profile(17, "it", 0))["rules"], {})
            self.assertFalse(await plugin.profile(17, "it", -1))
            self.assertIn(17, (await plugin.catalog())["profiles"])
            await plugin._unload()
