import asyncio
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from translate_game.assets import Paths
from translate_game.roles import Roles
from translate_game.scene import Scene


class SceneTest(unittest.IsolatedAsyncioTestCase):
    async def test_paused_local_analysis_resumes_on_an_all_cached_snapshot(self) -> None:
        choice = {"provider": "local", "model": "gemma4-e2b"}
        ai = {
            "translation": choice,
            "graphics": choice,
            "analysis": {"provider": "joint", "model": ""},
            "consent": False,
            "visual": ["auto", "types", "areas"],
            "display": "replace",
            "timing": {"translation": [1500, 5], "graphics": [0, 5]},
        }
        roles = Roles(ai, "", "Italian", {})
        self.addAsyncCleanup(roles.close)
        with patch("translate_game.roles.LocalRuntime") as runtime:
            runtime.return_value.start = AsyncMock()
            runtime.return_value.close = AsyncMock()
            runtime.return_value.generate = AsyncMock(
                side_effect=[
                    '{"translation":"Uno"}',
                    '{"regions":[{"kind":"name","box":[0,0,1,1],"confidence":1}]}',
                ]
            )
            await roles.start(
                Paths(Path("server"), Path("model"), Path(), Path(), projector=Path("projection"))
            )
        scene = Scene(roles, None, None)
        self.addAsyncCleanup(scene.close)
        labels = [
            {"text": t, "box": [0.1, 0.1 + j * 0.35, 0.7, 0.1]}
            for j, t in enumerate(("One", "Two"))
        ]
        scene.page(labels, [0, 0, 1, 1], lambda: b"test", snapshot=True)
        for _ in range(20):
            await asyncio.sleep(0)
        self.assertEqual(len(scene.info()["blocks"]), 1)
        scene.pause()
        for _ in range(5):
            await asyncio.sleep(0)
        scene.page(labels[:1], [0, 0, 1, 1], lambda: b"test", snapshot=True)
        for _ in range(20):
            await asyncio.sleep(0)
        self.assertEqual(len(scene.info()["regions"]), 1)
        self.assertEqual(len(scene.info()["blocks"]), 1)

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
