import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from translate_game.preferences import recall, remember


class PreferencesTest(unittest.TestCase):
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
