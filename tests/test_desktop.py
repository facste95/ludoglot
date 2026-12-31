"""What the bridge and the engine do differently on Windows, checked on any system."""

import asyncio
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from translate_game.cli import Cli, CliError
from translate_game.runtime import LocalRuntime, _free_port, _server_env
from translate_game.storage import BUSY_WAITS, save_private

from desktop.bridge import places, pump

SECRET = "synthetic-secret-key"


class PlacesTest(unittest.TestCase):
    def test_each_system_has_its_own_data_folder(self) -> None:
        with patch.dict(os.environ, {"LOCALAPPDATA": "local"}):
            data, engine = places("win32")
        self.assertEqual((data, engine.name), (Path("local/Ludoglot"), "llama-server.exe"))
        data, engine = places("darwin")
        self.assertEqual((data.name, engine.name), ("TranslateGame", "llama-server"))


class BusyFileTest(unittest.TestCase):
    """An antivirus can hold a new file for a moment."""

    def save(self, system: str, failures: int) -> tuple[str, int]:
        real, calls = Path.replace, 0

        def replace(partial: Path, path: Path) -> Path:
            nonlocal calls
            calls += 1
            if calls <= failures:
                raise PermissionError
            return real(partial, path)

        with (
            tempfile.TemporaryDirectory() as folder,
            patch("translate_game.storage.sys.platform", system),
            patch("translate_game.storage.time.sleep"),
            patch.object(Path, "replace", replace),
        ):
            path = Path(folder) / "glossary.json"
            path.write_text("old")
            try:
                save_private(path, "new")
            except PermissionError:
                self.assertEqual([item.name for item in Path(folder).iterdir()], [path.name])
            return path.read_text(), calls

    def test_windows_tries_again_and_then_gives_up(self) -> None:
        self.assertEqual(self.save("win32", 2), ("new", 3))
        tries = len(BUSY_WAITS) + 1
        self.assertEqual(self.save("win32", tries), ("old", tries))

    def test_the_other_systems_report_the_error_at_once(self) -> None:
        self.assertEqual(self.save("linux", 1), ("old", 1))


class PumpTest(unittest.IsolatedAsyncioTestCase):
    async def test_the_commands_arrive_whole_and_then_the_end(self) -> None:
        output, source = os.pipe()
        self.addCleanup(os.close, output)
        reader = asyncio.StreamReader()
        reading = asyncio.create_task(
            asyncio.to_thread(pump, output, reader, asyncio.get_running_loop())
        )
        os.write(source, b'{"id":1}\n{"id"')
        self.assertEqual(await asyncio.wait_for(reader.readline(), 5), b'{"id":1}\n')
        os.write(source, b":2}\n")
        self.assertEqual(await asyncio.wait_for(reader.readline(), 5), b'{"id":2}\n')
        os.close(source)
        self.assertEqual(await asyncio.wait_for(reader.read(), 5), b"")
        await asyncio.wait_for(reading, 5)


class WindowsEngineTest(unittest.TestCase):
    def test_the_server_only_listens_on_this_computer_and_its_key_stays_out_of_sight(self) -> None:
        with patch("translate_game.runtime.WINDOWS", True):
            runtime = LocalRuntime(Path("llama-server.exe"), Path("model.gguf"), "hy-mt3")
            runtime._port = _free_port()
            command = runtime._command(Path("key"))
        host = command.index("--host")
        self.assertEqual(command[host + 1 : host + 4], ["127.0.0.1", "--port", str(runtime._port)])
        self.assertGreater(runtime._port, 1023)
        self.assertIn("--api-key-file", command)
        self.assertNotIn(runtime._key, command)

    def test_the_server_inherits_no_secret_and_no_llama_option(self) -> None:
        inherited = {"SYSTEMROOT": "C:\\Windows", "LLAMA_ARG_HOST": "0.0.0.0", "API_KEY": SECRET}
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.dict(os.environ, inherited),
            patch("translate_game.runtime.WINDOWS", True),
        ):
            env = _server_env(Path(folder))
        self.assertEqual(env["SYSTEMROOT"], "C:\\Windows")
        self.assertEqual({env["APPDATA"], env["LOCALAPPDATA"], env["USERPROFILE"]}, {folder})
        self.assertFalse({"LLAMA_ARG_HOST", "API_KEY"} & env.keys())

    def test_the_assistants_are_refused_with_a_reason(self) -> None:
        with (
            patch("translate_game.cli.sys.platform", "win32"),
            self.assertRaisesRegex(CliError, "not available on Windows yet"),
        ):
            Cli("codex").check_installed()
