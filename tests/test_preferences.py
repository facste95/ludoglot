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
                "story": ["suggest", "autoAdd"],
                "visual": ["save"],
                "display": "replace",
                "timing": {"graphics": [30000, 90]},
            }
            remember(path, ai)
            result = recall(path)
            self.assertEqual(
                result["translation"], {"provider": "codex", "model": "test", "effort": "high"}
            )
            self.assertEqual(result["timing"], ai["timing"])
            self.assertNotIn("fake", path.read_text())
            self.assertNotIn("consent", json.dumps(result).lower())
            self.assertEqual(recall(None), {})
            remember(None, ai)
            path.write_text('{"consent":true,"translation":{"token":"fake"}}')
            self.assertEqual(recall(path), {})
