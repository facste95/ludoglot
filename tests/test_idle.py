"""A sleeping local model releases its process without ending the game session."""

import asyncio
import json
import os
import signal
import sys
import tempfile
import time
import unittest
from collections.abc import Callable
from pathlib import Path
from unittest.mock import patch

from support import needs_unix, settled
from test_service import ENGLISH, GAME, OCR, PAGE, Clock, Deck, FakeCapture
from translate_game import runtime
from translate_game.assets import Assets, Paths
from translate_game.capture import Screen
from translate_game.roles import Roles
from translate_game.runtime import LocalRuntime
from translate_game.scene import Scene
from translate_game.session import Session
from translate_game.supervisor import Running

from desktop.bridge import Bridge

SERVER = r"""import json, os, socketserver, sys, time
from http.server import BaseHTTPRequestHandler
from pathlib import Path

def option(name):
    return sys.argv[sys.argv.index(name) + 1]

root = Path(option("-m")).parent

def record(name, line):
    with (root / name).open("a") as log:
        print(line, file=log)

def wait(name):
    while (root / name).exists():
        time.sleep(0.005)

record("starts", os.getpid())
wait("loading")
if (root / "broken").exists():
    sys.exit(1)

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response_only(200)
        self.end_headers()

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        prompt = body["messages"][-1]["content"]
        record("requests", json.dumps(prompt))
        wait("busy")
        self.do_GET()
        rows = [line for line in prompt.splitlines() if line[:1].isdigit()]
        answer = {"First": "Prima", "Second": "Seconda"}.get(prompt, "Buonasera!")
        answer = "\n".join(line.replace(". ", ". Il ") for line in rows) or answer
        self.wfile.write(json.dumps({"choices":[{"message":{"content":answer}}]}).encode())

socketserver.UnixStreamServer(option("--host"), Handler).serve_forever()
"""

LINE = {"text": "Good evening", "box": [0.1, 0.1, 0.5, 0.05]}
AREA = [0.0, 0.0, 1.0, 1.0]
TIMEOUT = 30


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


async def until(done: Callable[[], bool]) -> None:
    async with asyncio.timeout(TIMEOUT):
        while not done():
            await asyncio.sleep(0.005)


@needs_unix
class IdleTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.server = self.root / "llama-server"
        self.server.write_text(f"#!{sys.executable}\n{SERVER}")
        self.server.chmod(0o700)
        self.model = self.root / "hy-mt3.gguf"
        self.model.touch()
        self.paths = Paths(self.server, self.model, OCR, ENGLISH)
        self.loading = self.root / "loading"
        self.busy = self.root / "busy"
        self.clock = Clock()
        self.enterContext(patch("time.monotonic", self.clock))
        self.enterContext(patch.object(runtime, "HEALTH_INTERVAL", 0.01))

    async def asyncSetUp(self) -> None:
        asyncio.get_running_loop().slow_callback_duration = float("inf")

    @property
    def starts(self) -> list[int]:
        return [int(line) for line in (self.root / "starts").read_text().splitlines()]

    @property
    def requests(self) -> list[str]:
        log = self.root / "requests"
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

    async def start(self) -> LocalRuntime:
        engine = LocalRuntime(self.server, self.model, "hy-mt3")
        self.addAsyncCleanup(engine.close)
        await asyncio.wait_for(engine.start(), TIMEOUT)
        return engine

    async def test_ten_minutes_are_counted_from_the_last_reading(self) -> None:
        self.assertEqual(runtime.IDLE, 600)
        engine = await self.start()
        pid = self.starts[0]
        self.clock.advance(590)
        await asyncio.sleep(0)
        engine.touch()
        await asyncio.sleep(0)
        self.clock.advance(590)
        await asyncio.sleep(0.01)
        self.assertTrue(alive(pid))
        self.clock.advance(11)
        await until(lambda: not alive(pid))
        self.assertEqual(await engine.generate("Good evening"), "Buonasera!")
        self.assertEqual(len(self.starts), 2)

    async def test_neither_sleep_nor_the_timer_interrupts_a_request(self) -> None:
        self.enterContext(patch.object(runtime, "IDLE", 30, create=True))
        engine = await self.start()
        self.busy.touch()
        async with asyncio.TaskGroup() as tasks:
            reply = tasks.create_task(engine.generate("Good evening"))
            await until(lambda: bool(self.requests))
            self.clock.advance(31)
            await asyncio.sleep(0.01)
            await asyncio.wait_for(engine.rest(), TIMEOUT)
            self.assertTrue(alive(self.starts[0]))
            self.busy.unlink()
        self.assertEqual(reply.result(), "Buonasera!")
        self.assertEqual(len(self.starts), 1)

    async def test_two_requests_after_rest_share_one_load(self) -> None:
        engine = await self.start()
        await engine.rest()
        self.loading.touch()
        async with asyncio.timeout(TIMEOUT), asyncio.TaskGroup() as tasks:
            first = tasks.create_task(engine.generate("First"))
            second = tasks.create_task(engine.generate("Second"))
            await until(lambda: len(self.starts) >= 2)
            self.assertTrue(engine.waking)
            self.assertFalse(first.done() or second.done())
            self.loading.unlink()
        self.assertFalse(engine.waking)
        self.assertEqual([first.result(), second.result()], ["Prima", "Seconda"])
        self.assertCountEqual(self.requests, ["First", "Second"])
        self.assertEqual(len(self.starts), 2)

    async def stopping(self, engine: LocalRuntime) -> tuple[asyncio.Task[None], asyncio.Event]:
        """Keep the process exit notification pending until the next command arrives."""
        stopped, release = asyncio.Event(), asyncio.Event()
        wait = asyncio.subprocess.Process.wait

        async def delayed(process: asyncio.subprocess.Process) -> int:
            code = await wait(process)
            stopped.set()
            await release.wait()
            return code

        self.enterContext(patch.object(asyncio.subprocess.Process, "wait", delayed))
        task = asyncio.create_task(engine.rest())
        self.addCleanup(release.set)
        await asyncio.wait_for(stopped.wait(), TIMEOUT)
        return task, release

    async def test_the_last_command_wins_while_the_server_stops(self) -> None:
        for wanted in (False, True):
            with self.subTest(wanted=wanted):
                engine = await self.start()
                first, release = await self.stopping(engine)
                engine.touch()
                await asyncio.sleep(0)
                last = asyncio.create_task(engine.rest())
                await asyncio.sleep(0)
                if wanted:
                    engine.touch()
                release.set()
                await asyncio.wait_for(asyncio.gather(first, last), TIMEOUT)
                await until(lambda engine=engine: not engine.waking)  # type: ignore[misc]
                self.assertEqual(any(map(alive, self.starts)), wanted)
                await engine.close()

    async def test_a_request_during_shutdown_runs_on_the_new_server(self) -> None:
        engine = await self.start()
        stopping, release = await self.stopping(engine)
        reply = asyncio.create_task(engine.generate("Good evening"))
        await asyncio.sleep(0)
        release.set()
        await asyncio.wait_for(stopping, TIMEOUT)
        self.assertEqual(await asyncio.wait_for(reply, TIMEOUT), "Buonasera!")
        self.assertEqual(self.requests, ["Good evening"])
        self.assertEqual(len(self.starts), 2)

    async def test_close_during_rest_prevents_a_late_restart(self) -> None:
        engine = await self.start()
        stopping, release = await self.stopping(engine)
        closing = asyncio.create_task(engine.close())
        await asyncio.sleep(0)
        release.set()
        await asyncio.wait_for(asyncio.gather(closing, stopping), TIMEOUT)
        engine.touch()
        with self.assertRaises(RuntimeError):
            await engine.generate("Too late")
        await asyncio.sleep(0)
        self.assertFalse(engine.waking)
        self.assertFalse(alive(self.starts[0]))
        self.assertEqual(len(self.starts), 1)

    async def test_close_interrupts_a_background_reload(self) -> None:
        engine = await self.start()
        await engine.rest()
        self.loading.touch()
        engine.touch()
        await until(lambda: len(self.starts) >= 2)
        await asyncio.wait_for(engine.close(), TIMEOUT)
        self.loading.unlink()
        self.assertFalse(any(map(alive, self.starts)))
        self.assertFalse(engine.waking)
        with self.assertRaises(RuntimeError):
            await engine.generate("Too late")
        self.assertEqual(len(self.starts), 2)

    async def test_a_crash_after_waking_is_not_another_rest(self) -> None:
        engine = await self.start()
        await engine.rest()
        await engine.generate("Good evening")
        pid = self.starts[-1]
        os.kill(pid, signal.SIGKILL)
        await until(lambda: not alive(pid))
        # The socket can close a moment before asyncio hears of the exit.
        with self.assertRaisesRegex(RuntimeError, "Model (not started|unreachable)"):
            await engine.generate("Again")
        self.assertEqual(len(self.starts), 2)

    async def test_a_failed_reload_reaches_the_caller_and_the_next_reading_retries(self) -> None:
        engine = await self.start()
        await engine.rest()
        broken = self.root / "broken"
        broken.touch()
        engine.touch()
        with self.assertRaisesRegex(RuntimeError, "Model loading interrupted"):
            await asyncio.wait_for(engine.generate("First"), TIMEOUT)
        self.assertFalse(any(map(alive, self.starts)))
        broken.unlink()
        engine.touch()
        await until(lambda: len(self.starts) >= 3)
        self.assertEqual(await engine.generate("Second"), "Seconda")
        self.assertEqual(self.requests, ["Second"])
        # Outside macOS a failed start is tried again on the processor.
        self.assertEqual(len(self.starts), 3 if sys.platform == "darwin" else 4)

    async def test_a_rest_interrupts_a_load_nobody_waits_for(self) -> None:
        engine = await self.start()
        await engine.rest()
        self.loading.touch()
        engine.touch()
        await until(lambda: len(self.starts) >= 2)
        await asyncio.wait_for(engine.rest(), TIMEOUT)
        self.assertFalse(any(map(alive, self.starts)))
        self.assertFalse(engine.waking)
        self.loading.unlink()
        self.assertEqual(await engine.generate("First"), "Prima")
        self.assertEqual(len(self.starts), 3)

    async def test_a_reading_soon_after_a_rest_wins(self) -> None:
        engine = await self.start()
        await engine.rest()
        self.loading.touch()
        engine.touch()
        await until(lambda: len(self.starts) >= 2)
        resting = asyncio.create_task(engine.rest())
        await asyncio.sleep(0)
        self.loading.unlink()
        reply = asyncio.create_task(engine.generate("Second"))
        await asyncio.wait_for(resting, TIMEOUT)
        self.assertEqual(await asyncio.wait_for(reply, TIMEOUT), "Seconda")

    async def deck(
        self, roles: Roles, paths: Paths, *, ready: bool = True, **kind: bool
    ) -> Running:
        session = Session()
        session.start(GAME, True, 0, time.monotonic())
        assets = Assets(self.root / "models")
        self.addAsyncCleanup(assets.close)
        self.enterContext(patch.object(assets, "prepare", return_value=paths))
        self.enterContext(
            patch("translate_game.supervisor.Capture", return_value=FakeCapture(Deck(), "whole"))
        )
        running = Running(
            assets,
            session,
            {**PAGE, **(kind or {"manual": True})},
            roles,
            Scene(roles, None),
            Screen(),
        )

        async def finish() -> None:
            await running.finish("Stopped")

        self.addAsyncCleanup(finish)
        if ready:
            await until(lambda: running.ready)
        return running

    async def test_deck_sleep_during_the_first_load(self) -> None:
        config = {
            "translation": {"provider": "local", "model": "hy-mt3"},
            "analysis": {"provider": "local", "model": "qwen3"},
            "consent": False,
        }
        extra = self.root / "qwen3.gguf"
        extra.touch()
        self.loading.touch()
        roles = Roles(config, "hy-mt3", "Italian", {})
        running = await self.deck(roles, self.paths._replace(extra={"qwen3": extra}), ready=False)
        await until(lambda: (self.root / "starts").exists() and len(self.starts) == 1)
        await asyncio.wait_for(running.sleep(), TIMEOUT)
        await until(lambda: running.ready)
        self.assertFalse(any(map(alive, self.starts)))
        self.assertEqual(len(self.starts), 1)
        self.assertTrue(running.session.active)
        self.loading.unlink()
        roles.touch()
        await until(lambda: len(self.starts) == 3 and not roles.waking)
        self.assertEqual(await roles.translate("Good evening"), "Buonasera!")

    async def test_every_mode_shows_loading_after_the_capture(self) -> None:
        for on_input in (True, False):
            with self.subTest(on_input=on_input):
                await self.shows_loading(on_input=on_input)

    async def shows_loading(self, *, on_input: bool) -> None:
        roles = Roles(None, "hy-mt3", "Italian", {})
        running = await self.deck(roles, self.paths, manual=False, onInput=on_input)
        await roles.rest()
        self.loading.touch()

        async def recognize(*args: object, **kwargs: object) -> str:
            return "5\t1\t1\t1\t1\t1\t64\t80\t180\t32\t98\tGood evening!"

        with patch("translate_game.supervisor.recognize", recognize):
            await running.beat(GAME, False, clear=True)
            for _ in range(200):
                self.clock.advance(0.2)
                await running.beat(GAME, False, clear=True)
                await asyncio.sleep(0.005)
                if running.scanned:
                    break
            self.assertTrue(running.scanned)
            for _ in range(3):  # The notice stays as long as the loading.
                await running.beat(GAME, False, clear=True)
                self.assertEqual(running.stage, "loading")
                await running.beat(GAME, False, clear=False)
                self.assertEqual(running.stage, "loading")
            self.assertFalse(running.enabled.is_set())
            self.assertEqual(running.message, "Loading the model…")
            self.loading.unlink()
            await until(lambda: not roles.waking)
            self.assertEqual(running.stage, "")
            if not on_input:  # Then the screen is read again, and the page appears.
                for _ in range(200):
                    self.clock.advance(0.2)
                    await running.beat(GAME, False, clear=True)
                    await asyncio.sleep(0.005)
                    if running.replace_until:
                        break
                self.assertTrue(running.replace_until)
            self.assertEqual(await roles.translate("Good evening!"), "Buonasera!")
        await running.finish("Stopped")

    async def test_deck_sleep_reaps_both_models_immediately(self) -> None:
        config = {
            "translation": {"provider": "local", "model": "hy-mt3"},
            "analysis": {"provider": "local", "model": "qwen3"},
            "consent": False,
        }
        extra = self.root / "qwen3.gguf"
        extra.touch()
        running = await self.deck(
            Roles(config, "hy-mt3", "Italian", {}), self.paths._replace(extra={"qwen3": extra})
        )
        self.assertEqual(len(self.starts), 2)
        await running.sleep()
        self.assertFalse(any(map(alive, self.starts)))
        self.assertTrue(running.session.active)

    async def test_deck_shows_loading_before_ocr_finishes(self) -> None:
        running = await self.deck(Roles(None, "hy-mt3", "Italian", {}), self.paths)
        await running.roles.rest()
        self.loading.touch()
        reading, finish = asyncio.Event(), asyncio.Event()

        async def recognize(*args: object, **kwargs: object) -> str:
            reading.set()
            await finish.wait()
            return "5\t1\t1\t1\t1\t1\t64\t80\t180\t32\t98\tGood evening"

        with patch("translate_game.supervisor.recognize", recognize):
            await running.beat(GAME, False, clear=True, snapshot=True)
            await asyncio.wait_for(reading.wait(), TIMEOUT)
            await until(lambda: len(self.starts) >= 2)
            self.assertEqual(running.stage, "loading")
            finish.set()
            await until(lambda: running.scanned)
            self.assertEqual(running.stage, "loading")
            self.loading.unlink()
            await until(lambda: running.stage == "done")
        self.assertEqual(len(self.requests), 1)

    async def test_desktop_reports_loading_even_for_an_unchanged_page(self) -> None:
        bridge = Bridge(self.root, self.server)
        self.addAsyncCleanup(bridge.close)
        with patch.object(bridge.assets, "prepare", return_value=self.paths):
            start = {
                "cmd": "start",
                "offline": True,
                "model": "hy-mt3",
                "profile": "",
                "target": "it",
            }
            self.assertTrue((await bridge.handle(start))["ok"])
            assert bridge.load and bridge.roles and bridge.scene
            await asyncio.wait_for(bridge.load, TIMEOUT)
        roles = bridge.roles
        status = {"cmd": "status"}
        await bridge.handle(status)
        feed = {"cmd": "feed", "blocks": [LINE], "area": AREA, "snapshot": True}
        for again in (False, True):
            await roles.rest()
            self.loading.touch()
            response = await bridge.handle({**feed, "again": again})
            if again:
                self.assertTrue(response.get("unchanged"))
            else:
                self.assertTrue(response["waking"])
                self.assertFalse(response.get("loading"))
            self.assertTrue(roles.waking)
            pending = await bridge.handle(status)
            self.assertTrue(pending["waking"])
            self.assertEqual(pending["message"], "Loading the model…")
            self.loading.unlink()
            await until(lambda: not roles.waking)
            await asyncio.wait_for(settled(bridge.scene.blocks), TIMEOUT)
            ready = await bridge.handle(status)
            self.assertEqual(ready["blocks"][0]["text"], "Buonasera!")
            self.assertFalse(ready.get("waking"))
            self.assertNotEqual(ready["message"], "Loading the model…")
        self.assertEqual(len(self.requests), 1)

    async def test_a_page_after_a_long_load_is_sent_once(self) -> None:
        for limit in (25, 1):
            with self.subTest(limit=limit):
                (self.root / "requests").unlink(missing_ok=True)
                config = {
                    "translation": {"provider": "local", "model": "hy-mt3"},
                    "analysis": {"provider": "off", "model": ""},
                    "consent": False,
                    "display": "replace",
                    "timing": {"translation": [0, limit]},
                }
                roles = Roles(config, "hy-mt3", "Italian", {})
                self.addAsyncCleanup(roles.close)
                scene = Scene(roles, None)
                self.addAsyncCleanup(scene.close)
                await asyncio.wait_for(roles.start(self.paths), TIMEOUT)
                await roles.rest()
                (self.root / "starts").unlink()
                self.loading.touch()
                names = (
                    "Sword",
                    "Shield",
                    "Potion",
                    "Helmet",
                    "Boots",
                    "Ring",
                    "Bow",
                    "Map",
                    "Key",
                )
                rows = [
                    {"text": name, "box": [0.1, 0.05 + i * 0.09, 0.1, 0.03]}
                    for i, name in enumerate(names)
                ]
                scene.page(rows, AREA, snapshot=True)
                await until((self.root / "starts").exists)
                self.clock.advance(limit * 1.5)  # Longer than all the time of the request.
                await asyncio.sleep(0.05)
                self.loading.unlink()
                await asyncio.wait_for(settled(scene.blocks), TIMEOUT)
                # A few lists, and no name alone because its list ran out of time.
                lists = [
                    [line.partition(". ")[2] for line in request.splitlines() if line[:1].isdigit()]
                    for request in self.requests
                ]
                self.assertLess(len(lists), len(names) / 2)
                self.assertCountEqual([name for names in lists for name in names], names)
                self.assertEqual(scene.blocks.known("Sword"), "Il Sword")

    async def test_translation_keeps_its_full_time_after_loading(self) -> None:
        roles = Roles(None, "hy-mt3", "Italian", {})
        self.addAsyncCleanup(roles.close)
        scene = Scene(roles, None)
        self.addAsyncCleanup(scene.close)
        await asyncio.wait_for(roles.start(self.paths), TIMEOUT)
        await roles.rest()
        self.loading.touch()
        self.busy.touch()
        scene.page([LINE], AREA, snapshot=True)
        await until(lambda: len(self.starts) >= 2)
        # Each part takes less than the budget, but together they exceed it.
        self.clock.advance(roles.timeout * 0.7)
        self.loading.unlink()
        await until(lambda: bool(self.requests))
        self.clock.advance(roles.timeout * 0.7)
        await asyncio.sleep(0.01)
        self.busy.unlink()
        await asyncio.wait_for(settled(scene.blocks), TIMEOUT)
        self.assertEqual(scene.blocks.known("Good evening"), "Buonasera!")
        self.assertEqual(len(self.requests), 1)
