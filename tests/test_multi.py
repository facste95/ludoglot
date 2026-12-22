import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from translate_game.assets import Assets
from translate_game.runtime import LocalRuntime


class TestMulti(unittest.IsolatedAsyncioTestCase):
    async def test_catalog(self) -> None:
        with TemporaryDirectory() as tmp:
            assets = Assets(Path(tmp), bundled_server=Path("/engine"))
            info = assets.catalog()
            self.assertEqual(info["vision"]["needed"], 3349516256 + 986833664)
            self.assertFalse(info["vision"]["installed"])
            self.assertEqual(info["models"]["gemma4-e2b"]["needed"], 3349516256)
            await assets.close()

    async def test_runtime(self) -> None:
        runtime = LocalRuntime(
            Path("/engine"), Path("/gemma"), "gemma4-e2b", projector=Path("/projector")
        )
        cmd = runtime._command(Path("/key"))
        self.assertEqual(cmd[cmd.index("--mmproj") + 1], "/projector")
        await runtime.close()
