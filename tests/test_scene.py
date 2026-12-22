import asyncio
import unittest
from pathlib import Path
from unittest.mock import patch

from translate_game.assets import Paths
from translate_game.roles import Roles
from translate_game.scene import Scene


class SceneTest(unittest.IsolatedAsyncioTestCase):
    async def test_visual(self) -> None:
        calls: list[bytes] = []

        async def generate(model: str, prompt: str, image: bytes) -> str:
            calls.append(image)
            return '{"regions":[{"kind":"dialogue","box":[0,0,1,1],"confidence":0.95,"color":"#ffddcc"}]}'

        ai = {
            "translation": {"provider": "claude", "model": "test", "token": "fake"},
            "analysis": {"provider": "off", "model": ""},
            "graphics": {"provider": "gemini", "model": "vision", "token": "fake"},
            "consent": True,
            "imageConsent": True,
            "visual": ["auto", "color", "types", "position"],
            "display": "adaptive",
            "timing": {"graphics": [0, 5]},
        }
        roles = Roles(ai, "hy-mt3", "Italian", {})
        await roles.start(Paths(None, None, Path(), Path()))
        self.addAsyncCleanup(roles.close)
        scene = Scene(roles, None, None)
        self.addAsyncCleanup(scene.close)
        with patch("translate_game.providers.Remote.generate", side_effect=generate):
            for _ in range(10):
                scene.frame("bottom", [0.1, 0.2, 0.7, 0.5], lambda: b"test")
                await asyncio.sleep(0)
            self.assertEqual(calls, [b"test"])
            self.assertEqual(scene.info()["style"]["color"], "#ffddcc")
            self.assertEqual(scene.info()["style"]["kind"], "dialogue")
            scene.frame("bottom", [0.1, 0.2, 0.24, 0.5], lambda: self.fail("duplicate frame"))
            self.assertFalse(scene.info()["picture"])
            scene.styles.request()
            scene.frame("top", [], lambda: b"test")
            for _ in range(5):
                await asyncio.sleep(0)
            self.assertEqual(len(calls), 2)
            scene.styles.replace([])
            self.assertNotIn("style", scene.info())

    def test_replacement_is_conservative(self) -> None:
        from unittest.mock import Mock

        from translate_game.supervisor import Running

        session = Running.__new__(Running)
        session.scene = Mock()
        style = {"confidence": 0.95, "box": [0, 0, 0.8, 0.5]}
        session.scene.info.return_value = {"style": style}
        self.assertTrue(session._fits("Apri la porta"))
        self.assertFalse(session._fits("x" * 60))
        style["confidence"] = 0.5
        self.assertFalse(session._fits("Apri"))
