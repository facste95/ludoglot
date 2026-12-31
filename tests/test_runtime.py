"""Exercise the actual process boundary with a tiny loopback HTTP server."""

import asyncio
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from support import needs_unix
from translate_game.runtime import LocalRuntime

SERVER = r"""#!/usr/bin/env python3
import json, os, sys, time, socketserver
from http.server import BaseHTTPRequestHandler
from pathlib import Path

def option(name):
    return sys.argv[sys.argv.index(name) + 1]

model = Path(option("-m"))
model.with_suffix(".pid").write_text(str(os.getpid()))
model.with_suffix(".args").write_text(" ".join(sys.argv))
if model.name == "broken.gguf" or (model.name == "driver.gguf" and "--device" not in sys.argv):
    sys.exit(1)
sock = Path(option("--host"))
assert sock.suffix == ".sock" and sock.parent.stat().st_mode & 0o077 == 0
assert "--offline" in sys.argv and "--no-ui" in sys.argv
assert option("--cache-ram") == "0"
key = Path(option("--api-key-file")).read_text().strip()
assert key and key not in sys.argv

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def respond(self, obj):
        data = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type","application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        assert self.path == "/health"
        self.respond({"status": "ok"})

    def do_POST(self):
        assert self.path == "/v1/chat/completions"
        assert self.headers["Authorization"] == "Bearer " + key
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if model.name == "hy-mt3.gguf":
            assert payload["temperature"] == 0
        prompt = payload["messages"][0]
        assert prompt["role"] == "user" and "Italian" in prompt["content"]
        if "slow" in prompt["content"]:
            model.with_suffix(".busy").touch()
            time.sleep(20)
        answer = " Buonasera! " if "Good evening" in prompt["content"] else ""
        reason = "length" if "cut" in prompt["content"] else "stop"
        self.respond({"choices":[{"message":{"content":answer},"finish_reason":reason}]})

socketserver.UnixStreamServer(str(sock), Handler).serve_forever()
"""


@needs_unix
class RuntimeTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.server = self.root / "llama-server"
        self.server.write_text(SERVER)
        self.server.chmod(0o700)

    def runtime(self, name: str = "hy-mt3") -> LocalRuntime:
        model = self.root / f"{name}.gguf"
        model.touch()
        runtime = LocalRuntime(
            self.server, model, name if name not in ("broken", "driver") else "hy-mt3"
        )
        self.addAsyncCleanup(runtime.close)
        return runtime

    def assert_reaped(self, pid_file: str) -> None:
        with self.assertRaises(ProcessLookupError):
            os.kill(int((self.root / pid_file).read_text()), 0)

    async def test_an_answer_cut_at_the_limit_is_refused(self) -> None:
        runtime = self.runtime()
        await runtime.start()
        with self.assertRaisesRegex(RuntimeError, "Incomplete"):
            await runtime.translate("Good evening, cut", "Italian")

    async def test_single_process_per_session_and_real_request_for_each_model(self) -> None:
        for name in ("hy-mt3", "qwen3", "gemma4-e2b"):
            with self.subTest(model=name):
                runtime = self.runtime(name)
                await asyncio.wait_for(runtime.start(), 5)
                pid = (self.root / f"{name}.pid").read_text()
                await runtime.start()
                self.assertEqual((self.root / f"{name}.pid").read_text(), pid)
                answer = await runtime.translate("Good evening", "Italian")
                self.assertEqual(answer, "Buonasera!")
                await runtime.close()
                await runtime.close()
                self.assert_reaped(f"{name}.pid")

    def test_each_computer_runs_as_many_requests_as_it_can(self) -> None:
        runtime = self.runtime()
        # On a Mac the lines of a dialogue are spread among the slots.
        for platform, slots, context, options in (
            ("win32", 1, "2048", {"--cache-reuse"}),
            ("darwin", 4, "8192", set()),
            ("linux", 3, "4096", {"--cache-reuse", "--kv-unified"}),
        ):
            with (
                self.subTest(platform),
                patch("translate_game.runtime.HY_SLOTS", slots),
                patch("translate_game.runtime.sys.platform", platform),
            ):
                command = runtime._command(self.root / "key")
                self.assertEqual(command[command.index("-np") + 1], str(slots))
                self.assertEqual(command[command.index("-c") + 1], context)
                self.assertEqual({"--cache-reuse", "--kv-unified"} & set(command), options)

    async def test_the_processor_takes_over_when_the_graphics_driver_refuses(self) -> None:
        runtime = self.runtime("driver")
        with patch("translate_game.runtime.sys.platform", "linux-test"):
            await asyncio.wait_for(runtime.start(), 5)
        self.assertIn("--device none", (self.root / "driver.args").read_text())
        self.assertEqual(await runtime.translate("Good evening", "Italian"), "Buonasera!")

    async def test_failed_load_is_reported_and_reaped(self) -> None:
        runtime = self.runtime("broken")
        with self.assertRaises(RuntimeError):
            await asyncio.wait_for(runtime.start(), 5)
        self.assert_reaped("broken.pid")

    async def test_empty_reply_does_not_expose_input_in_error(self) -> None:
        runtime = self.runtime()
        await asyncio.wait_for(runtime.start(), 5)
        with self.assertRaises(RuntimeError) as error:
            await runtime.translate("private game text", "Italian")
        self.assertNotIn("private game text", str(error.exception))

    async def test_stop_does_not_wait_for_a_slow_translation(self) -> None:
        runtime = self.runtime()
        await asyncio.wait_for(runtime.start(), 5)
        pending = asyncio.create_task(runtime.translate("slow", "Italian"))
        try:
            async with asyncio.timeout(3):
                while not (self.root / "hy-mt3.busy").exists():
                    await asyncio.sleep(0.01)
            await asyncio.wait_for(runtime.close(), 3)
            self.assert_reaped("hy-mt3.pid")
        finally:
            pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)
