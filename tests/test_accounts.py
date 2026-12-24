"""Keys and translations that the Deck keeps after a restart."""

import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

from translate_game.accounts import load_accounts, save_account

from main import Plugin

KEY = {"token": "fake-private-key", "base": ""}
SERVER = {"token": "", "base": "http://192.168.1.20:11434/v1"}
AI: dict[str, Any] = {
    "translation": {"provider": "openai", "model": "small", **KEY},
    "analysis": {"provider": "off", "model": ""},
    "display": "replace",
    "consent": True,
}
CONFIG = {
    "source": "en",
    "target": "it",
    "model": "hy-mt3",
    "band": "whole",
    "position": "top",
    "delay": 0,
}


class AccountsTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "accounts.json"
        env = patch.dict(os.environ, DECKY_PLUGIN_SETTINGS_DIR=temp.name)
        env.start()
        self.addCleanup(env.stop)

    async def plugin(self) -> Plugin:
        plugin = Plugin()
        await plugin._main()
        self.addAsyncCleanup(plugin.stop)
        return plugin

    async def test_keys_survive_a_restart_in_a_private_file(self) -> None:
        plugin = await self.plugin()
        self.assertEqual(await plugin.accounts(), {})
        self.assertTrue(await plugin.save_account("openai", KEY["token"], ""))
        self.assertTrue(await plugin.save_account("compatible", "", SERVER["base"]))
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        plugin = await self.plugin()
        self.assertEqual(await plugin.accounts(), {"openai": KEY, "compatible": SERVER})
        self.assertTrue(await plugin.save_account("openai", "", ""))
        self.assertEqual(await plugin.accounts(), {"compatible": SERVER})
        self.assertTrue(await plugin.save_account("compatible", "", ""))
        self.assertFalse(self.path.exists())

    async def test_wrong_or_damaged_accounts_are_refused(self) -> None:
        plugin = await self.plugin()
        for wrong in (
            ("codex", "x", ""),
            ("openai", "x", "http://x/v1"),
            ("openai", "x" * 5000, ""),
        ):
            self.assertFalse(await plugin.save_account(*wrong))
        self.assertFalse(await plugin.save_account("openai", None, ""))  # type: ignore[arg-type]
        for damaged in ("{", "[]", json.dumps({"openai": "x", "codex": KEY})):
            self.path.write_text(damaged)
            self.assertEqual(load_accounts(self.path), {})

    async def test_a_failed_write_keeps_the_previous_keys(self) -> None:
        save_account(self.path, "openai", KEY)
        plugin = await self.plugin()
        with patch.object(Path, "replace", side_effect=OSError):
            self.assertFalse(await plugin.save_account("gemini", "other", ""))
        self.assertEqual(await plugin.accounts(), {"openai": KEY})

    async def test_a_session_uses_the_translations_kept_for_its_game(self) -> None:
        plugin = await self.plugin()
        config = {**CONFIG, "ai": AI}
        self.assertEqual(await plugin.cache(620), {"cacheLimit": 0, "cacheCount": 0})
        self.assertTrue((await plugin.start(620, True, config))["active"])
        assert plugin.running
        self.assertIsNone(plugin.running.scene.blocks.memory)
        self.assertEqual(await plugin.cache(620, 500), {})
        self.assertEqual((await plugin.cache(620))["cacheLimit"], 0)
        await plugin.stop()
        self.assertEqual((await plugin.cache(620, 500))["cacheLimit"], 500)
        self.assertEqual(await plugin.cache(620, 3), {})
        self.assertTrue((await plugin.start(620, True, config))["active"])
        memory = plugin.running.scene.blocks.memory
        assert memory
        memory.save({"Open": "Apri"})
        await plugin.stop()

        plugin = await self.plugin()
        self.assertTrue((await plugin.start(620, True, config))["active"])
        assert plugin.running
        memory = plugin.running.scene.blocks.memory
        assert memory
        self.assertEqual(memory.read({"Open"}), {"Open": "Apri"})
        await plugin.stop()
        # Another game, or no profile, never sees them.
        self.assertEqual((await plugin.cache(400))["cacheCount"], 0)
        self.assertTrue((await plugin.start(620, True, {**config, "glossary": 0}))["active"])
        self.assertIsNone(plugin.running.scene.blocks.memory)
        await plugin.stop()
        self.assertEqual((await plugin.cache(620, 500, True))["cacheCount"], 0)
        saved = b"".join(p.read_bytes() for p in self.root.rglob("*") if p.is_file())
        self.assertNotIn(KEY["token"].encode(), saved)
