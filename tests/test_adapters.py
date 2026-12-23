"""Public interfaces, fully synthetic frames, model calls intercepted in memory."""

import os
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch

from main import Plugin


class AdapterTest(unittest.IsolatedAsyncioTestCase):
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
