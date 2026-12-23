import unittest
from unittest.mock import patch

from translate_game.roles import Roles
from translate_game.scene import Scene


class SceneTest(unittest.IsolatedAsyncioTestCase):
    async def test_shortcut_ocr_quote_noise_is_cached_but_a_different_key_is_not(self) -> None:
        roles = Roles(None, "hy-mt3", "Italian", {})
        with patch.object(roles, "translate", side_effect=["Premi L", "Premi K"]) as run:
            scene = Scene(roles, None, None)
            self.addAsyncCleanup(scene.close)
            for source, expected in [
                ("""TAP'L" TO SWITCH""", "Premi L"),
                ('TAP"L" TO SWITCH', "Premi L"),
                ('TAP"K" TO SWITCH', "Premi K"),
            ]:
                scene.page(
                    [{"text": source, "box": [0, 0, 1, 1]}],
                    [0, 0, 1, 1],
                    lambda: b"",
                    snapshot=True,
                )
                await scene.blocks.wait_for_labels()
                self.assertEqual(scene.info()["blocks"][0]["text"], expected)
                scene.pause()
            self.assertEqual(run.await_count, 2)
