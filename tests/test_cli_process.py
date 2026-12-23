"""Runs fake assistants from a temporary folder. The real ones are never started."""

import asyncio
import base64
import itertools
import json
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest import mock

from translate_game import cli
from translate_game.cli import Cli
from translate_game.providers import MAX_IMAGE, MAX_REPLY

PROGRAMS = {"codex": "codex", "claude-code": "claude"}
MODEL = "custom-model.1"
PROMPT = "Traduci: $(touch owned) @/etc/passwd; `id` è"
PNG = b"\x89PNG\r\n\x1a\n" + bytes(range(256))
RECORD = """
folder = os.getcwd()
args = sys.argv[1:]
picture = args[args.index("-i") + 1] if "-i" in args else None
seen = {
    "args": args,
    "stdin": sys.stdin.read(),
    "env": dict(os.environ),
    "folder": folder,
    "files": os.listdir(folder),
    "picture": picture and open(picture, "rb").read().hex(),
}
save("seen", json.dumps(seen))
"""
ANSWER = {
    "codex": 'print("  Ciao  ")',
    "claude-code": 'print(json.dumps({"type": "system"}))\n'
    'print(json.dumps({"type": "result", "subtype": "success", "is_error": False,'
    ' "result": "  Ciao  "}))',
}
REJECT_IMAGE_SETTING = """
if any(value.startswith("tools.view_image") for value in sys.argv):
    sys.exit("Error: unknown configuration field `tools.view_image`")
"""
# The child ignores the polite signal, so only killing the whole group ends it.
HANG = """
code = "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print(1, flush=True); time.sleep(60)"
child = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE)
child.stdout.readline()
save("pids", json.dumps([os.getpid(), child.pid, os.getcwd()]))
time.sleep(60)
"""


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


class TestCliProcess(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        # Fake assistants never renew credentials. Still exercise the forced group kill.
        grace = mock.patch.object(cli, "EXIT_TIMEOUT", 0.1)
        grace.start()
        self.addCleanup(grace.stop)
        patcher = mock.patch.object(cli, "FOLDERS", (self.root,))
        patcher.start()
        self.addCleanup(patcher.stop)

    def install(self, provider: str, body: str) -> None:
        program = self.root / PROGRAMS[provider]
        program.write_text(
            f"#!{sys.executable}\nimport json, os, subprocess, sys, time\n"
            "def save(name, text):\n"
            f"    target = os.path.join({str(self.root)!r}, name)\n"
            "    with open(target + '.part', 'w') as file:\n"
            "        file.write(text)\n"
            "    os.replace(target + '.part', target)\n" + body
        )
        program.chmod(0o700)

    async def saved(self, name: str) -> Any:
        async with asyncio.timeout(10):
            while not (self.root / name).exists():
                await asyncio.sleep(0.01)
        return json.loads((self.root / name).read_text())

    async def ask(self, provider: str, effort: str = "", image: bytes | None = None) -> Any:
        self.install(provider, RECORD + ANSWER[provider])
        self.assertEqual(await Cli(provider, effort).generate(MODEL, PROMPT, image), "Ciao")
        return await self.saved("seen")

    async def test_codex_receives_only_fixed_flags_and_the_prompt_on_stdin(self) -> None:
        seen = await self.ask("codex", "medium")
        args = seen["args"]
        self.assertEqual(seen["stdin"], PROMPT)
        self.assertEqual(args[0], "exec")
        self.assertEqual(args[-3:], ["-m", MODEL, "-"])
        self.assertEqual(args[args.index("--sandbox") + 1], "read-only")
        self.assertIn('model_reasoning_effort="medium"', args)
        for flag in (
            "--ephemeral",
            "--ignore-user-config",
            "--ignore-rules",
            "--no-subagents",
            "--skip-git-repo-check",
        ):
            self.assertIn(flag, args)
        self.assertEqual(args[args.index("shell_tool") - 1], "--disable")

    async def test_claude_receives_only_fixed_flags_and_the_prompt_on_stdin(self) -> None:
        seen = await self.ask("claude-code", "xhigh")
        args = seen["args"]
        self.assertEqual(
            json.loads(seen["stdin"])["message"],
            {"role": "user", "content": [{"type": "text", "text": PROMPT}]},
        )
        self.assertNotIn(PROMPT, args)
        for flag, value in (
            ("--tools", ""),
            ("--model", MODEL),
            ("--effort", "xhigh"),
            ("--input-format", "stream-json"),
        ):
            self.assertEqual(args[args.index(flag) + 1], value)
        for flag in ("-p", "--restricted", "--strict-mcp-config", "--no-session-persistence"):
            self.assertIn(flag, args)

    async def test_default_effort_is_left_to_the_assistant(self) -> None:
        for provider in PROGRAMS:
            with self.subTest(provider):
                self.assertNotIn("effort", " ".join((await self.ask(provider))["args"]))

    async def test_process_gets_an_empty_folder_and_no_inherited_secrets(self) -> None:
        for provider in PROGRAMS:
            with (
                self.subTest(provider),
                mock.patch.dict(os.environ, {"OPENAI_API_KEY": "k", "LD_LIBRARY_PATH": "/x"}),
            ):
                seen = await self.ask(provider, image=PNG)
                self.assertEqual(seen["files"], [])
                self.assertFalse(Path(seen["folder"]).exists())
                self.assertFalse({"OPENAI_API_KEY", "LD_LIBRARY_PATH"} & set(seen["env"]))

    async def test_codex_reads_the_image_from_a_file_removed_afterwards(self) -> None:
        seen = await self.ask("codex", image=PNG)
        picture = seen["args"][seen["args"].index("-i") + 1]
        self.assertEqual(bytes.fromhex(seen["picture"]), PNG)
        self.assertFalse(Path(picture).exists())
        # -i takes several files, so it must not be followed by the stdin marker.
        self.assertEqual(seen["args"][-3:], ["-m", MODEL, "-"])

    async def test_claude_receives_the_image_inline(self) -> None:
        message = json.loads((await self.ask("claude-code", image=PNG))["stdin"])["message"]
        source = message["content"][0]["source"]
        self.assertEqual((source["type"], source["media_type"]), ("base64", "image/png"))
        self.assertEqual(base64.b64decode(source["data"]), PNG)

    async def test_invalid_input_starts_nothing(self) -> None:
        self.install("codex", RECORD + ANSWER["codex"])
        client = Cli("codex")
        huge = PNG + bytes(MAX_IMAGE)
        for prompt, image in (
            ("x" * (cli.MAX_PROMPT + 1), None),
            ("Test", b"GIF89a"),
            ("Test", huge),
        ):
            with self.assertRaises(ValueError):
                await client.generate(MODEL, prompt, image)
        self.assertFalse((self.root / "seen").exists())

    async def test_codex_turns_off_the_image_tool_without_the_rejected_setting(self) -> None:
        # Codex 0.179.0 refuses to start when it finds tools.view_image in the configuration.
        self.install("codex", REJECT_IMAGE_SETTING + RECORD + ANSWER["codex"])
        self.assertEqual(await Cli("codex").generate(MODEL, PROMPT), "Ciao")
        args = (await self.saved("seen"))["args"]
        self.assertIn(("--disable", "view_image"), list(itertools.pairwise(args)))

    async def test_a_known_failure_is_explained_without_quoting_the_assistant(self) -> None:
        outdated, limited = "CLI version", "Usage limit"
        cases = (
            ("Error: unknown configuration field `PRIVATE`", outdated, limited),
            ("ERROR: rate limit reached for PRIVATE", limited, outdated),
        )
        for stderr, expected, other in cases:
            with self.subTest(stderr):
                self.install("codex", f"print({stderr!r}, file=sys.stderr)\nsys.exit(1)")
                with self.assertRaises(RuntimeError) as caught:
                    await Cli("codex").generate(MODEL, PROMPT)
                message = str(caught.exception)
                self.assertRegex(message, expected)
                self.assertNotRegex(message, other)
                self.assertNotIn("PRIVATE", message)

    async def test_errors_do_not_repeat_the_assistant_output(self) -> None:
        secret = "PRIVATE"
        failed = {"type": "result", "subtype": "success", "is_error": True, "result": secret}
        loud = f"print({secret!r}); print({secret!r}, file=sys.stderr)\n"
        cases = (
            ("codex", loud + "sys.exit(1)"),
            ("codex", "pass"),
            ("codex", f"print('x' * {MAX_REPLY + 1})"),
            ("claude-code", loud),
            ("claude-code", loud + "sys.exit(1)"),
            ("claude-code", f"print({json.dumps(failed)!r})"),
            ("claude-code", "print('[]'); print('{\"type\": \"result\"}')"),
        )
        for provider, body in cases:
            with self.subTest(provider=provider, body=body[:60]):
                self.install(provider, body)
                with self.assertRaises(RuntimeError) as caught:
                    await Cli(provider).generate(MODEL, PROMPT, PNG)
                self.assertNotIn(secret, str(caught.exception))
                self.assertNotIn("Traduci", str(caught.exception))
                self.assertTrue(
                    caught.exception.__suppress_context__ or not caught.exception.__context__
                )

    async def test_claude_error_event_and_codex_banner(self) -> None:
        event = json.dumps({"type": "result", "is_error": True, "result": "PRIVATE /login"})
        self.install("claude-code", f"print({event!r}); sys.exit(1)")
        with self.assertRaisesRegex(RuntimeError, "Sign in"):
            await Cli("claude-code").generate(MODEL, PROMPT)
        self.install(
            "codex",
            'print("model: test login 429", file=sys.stderr)\n'
            'sys.exit("ERROR: model not found 7f429b")',
        )
        with self.assertRaisesRegex(RuntimeError, "Check the model"):
            await Cli("codex").generate(MODEL, PROMPT)

    async def test_error_before_usage_help(self) -> None:
        self.install("codex", 'sys.exit("error: unexpected argument\\nUsage: ...\\nTry --help")')
        with self.assertRaisesRegex(RuntimeError, "CLI version"):
            await Cli("codex").generate(MODEL, PROMPT)

    async def test_verbose_client_does_not_block(self) -> None:
        self.install("codex", 'print("x" * 2000000, file=sys.stderr)\nprint("Ciao")')
        async with asyncio.timeout(5):
            self.assertEqual(await Cli("codex").generate(MODEL, PROMPT), "Ciao")

    async def test_missing_program_is_reported(self) -> None:
        with self.assertRaises(RuntimeError) as caught:
            await Cli("codex").generate(MODEL, PROMPT)
        self.assertNotIn(str(self.root), str(caught.exception))

    async def assert_gone(self) -> None:
        *pids, folder = await self.saved("pids")
        async with asyncio.timeout(5):
            while any(map(alive, pids)):  # The system reaps the orphan a moment later.
                await asyncio.sleep(0.01)
        self.assertFalse(Path(folder).exists())

    async def test_cancellation_ends_the_process_and_its_children(self) -> None:
        self.install("codex", HANG)
        task = asyncio.create_task(Cli("codex").generate(MODEL, PROMPT, PNG))
        await self.saved("pids")
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        await self.assert_gone()

    async def test_a_silent_assistant_times_out(self) -> None:
        self.install("codex", HANG)
        with mock.patch.object(cli, "TIMEOUT", 1), self.assertRaises(RuntimeError):
            await Cli("codex").generate(MODEL, PROMPT)
        await self.assert_gone()

    async def test_repeated_cancellation_waits_for_group_cleanup(self) -> None:
        self.install("codex", HANG)
        stopping = asyncio.Event()
        stopped = asyncio.Event()
        original = cli._stop

        async def cleanup(process: asyncio.subprocess.Process) -> None:
            stopping.set()
            try:
                await asyncio.sleep(0)
            finally:
                await original(process)
            stopped.set()

        with mock.patch.object(cli, "_stop", cleanup):
            task = asyncio.create_task(Cli("codex").generate(MODEL, PROMPT))
            await self.saved("pids")
            task.cancel()
            async with asyncio.timeout(5):
                await stopping.wait()
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertTrue(stopped.is_set())
            await self.assert_gone()
