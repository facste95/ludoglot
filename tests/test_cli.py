import unittest

from translate_game.cli import Cli


class TestCli(unittest.IsolatedAsyncioTestCase):
    async def test_presets_and_boundary(self) -> None:
        for name in ("codex", "claude-code"):
            client = Cli(name, "medium")
            choices = await client.models()
            self.assertTrue(choices)
            self.assertTrue(all(client.accepts(model) for model in choices))
            for invalid in ("--foo", "a;rm", "", "/bin/sh", "gpt\n5"):
                self.assertFalse(client.accepts(invalid))
                with self.assertRaises(ValueError):
                    await client.generate(invalid, "Test")
            with self.assertRaises(ValueError):
                await client.generate(choices[0], "")
        for args in (("gemini", ""), ("codex", "bad;option")):
            with self.assertRaises(ValueError):
                Cli(*args)
