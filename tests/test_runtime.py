"""Exercise the actual process boundary with a tiny loopback HTTP server."""

import asyncio
import os
import tempfile
import unittest
from pathlib import Path

from translate_game.runtime import LocalRuntime

SERVER = r"""#!/usr/bin/env python3
import json, os, sys, time, socketserver
from http.server import BaseHTTPRequestHandler
from pathlib import Path

def option(name):
    return sys.argv[sys.argv.index(name) + 1]

model = Path(option("-m"))
model.with_suffix(".pid").write_text(str(os.getpid()))
if model.name == "broken.gguf":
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
        if payload.get("stream"):
            self.send_response(200)
            self.end_headers()
            for part in ({"role": "assistant"}, {"content": " Buona"}, {"content": "sera! "}):
                event = {"choices": [{"delta": part, "finish_reason": None}]}
                self.wfile.write(b"data: " + json.dumps(event).encode() + b"\n\n")
            reason = "length" if "cut" in prompt["content"] else "stop"
            event = {"choices": [{"delta": {}, "finish_reason": reason}]}
            self.wfile.write(b"data: " + json.dumps(event).encode() + b"\n\ndata: [DONE]\n\n")
            return
        answer = " Buonasera! " if "Good evening" in prompt["content"] else ""
        self.respond({"choices":[{"message":{"content":answer}}]})

socketserver.UnixStreamServer(str(sock), Handler).serve_forever()
"""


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
        runtime = LocalRuntime(self.server, model, name if name != "broken" else "hy-mt3")
        self.addAsyncCleanup(runtime.close)
        return runtime

    def assert_reaped(self, pid_file: str) -> None:
        with self.assertRaises(ProcessLookupError):
            os.kill(int((self.root / pid_file).read_text()), 0)

    async def test_a_translation_is_shown_while_it_is_written(self) -> None:
        runtime = self.runtime()
        await runtime.start()
        seen: list[str] = []
        text = await runtime.translate("Good evening", "Italian", None, seen.append)
        self.assertEqual((text, seen), ("Buonasera!", ["Buona", "Buonasera!"]))
        with self.assertRaisesRegex(RuntimeError, "Incomplete"):
            await runtime.translate("Good evening, cut", "Italian", None, seen.append)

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
