"""Drive the Mac bridge through its commands, with a provider that answers from memory."""

import asyncio
import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any
from unittest import mock

from macos.bridge import Bridge

TIMEOUT = 5  # Only bounds a failing test. No assertion depends on elapsed time.
SETTLE_STEPS = 10
TOKEN = "synthetic-secret-key"
GAME = "Vespro"
RULES = {"Guild": "Gilda"}
KEYS = "Take two keys."
DOOR = "Open the door."
GUILD = "The Guild is asleep."
ANSWERS = {KEYS: "Prendi due chiavi.", DOOR: "Apri la porta.", GUILD: "La Guild dorme."}
PRIVATE = (TOKEN, *ANSWERS, *ANSWERS.values())

Message = dict[str, Any]


def ai(consent: object = True) -> dict[str, Any]:
    return {
        "translation": {
            "provider": "claude",
            "model": "claude-model",
            "token": TOKEN,
            "base": "",
        },
        "analysis": {"provider": "off", "model": "", "token": "", "base": ""},
        "consent": consent,
    }


class Provider:
    """Follows the glossary only when the prompt carries it. A held provider never answers."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.running = 0
        self.held = False
        self.error: Exception | None = None

    async def generate(self, model: str, prompt: str) -> str:
        line = next(line for line in ANSWERS if line in prompt)
        self.calls.append(line)
        self.running += 1
        try:
            if self.held:
                await asyncio.Event().wait()
            if self.error:
                raise self.error
            answer = ANSWERS[line]
            return answer.replace("Guild", "Gilda") if "Gilda" in prompt else answer
        finally:
            self.running -= 1


class BridgeTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.root = self.folder / "data"
        self.root.mkdir()
        self.provider = Provider()
        patch = mock.patch("translate_game.providers.Remote.generate", self.provider.generate)
        patch.start()
        self.addCleanup(patch.stop)
        self.bridge = self.open()

    def open(self) -> Bridge:
        bridge = Bridge(self.root, self.folder / "missing-server")
        self.addAsyncCleanup(bridge.close)
        return bridge

    async def ok(self, cmd: str, **details: object) -> Message:
        reply = await self.bridge.handle({"cmd": cmd, **details})
        self.assertIs(reply["ok"], True, reply)
        return reply

    def assert_refused(self, reply: Message) -> None:
        self.assertIs(reply["ok"], False, reply)
        self.assertTrue(reply["message"])
        for private in PRIVATE:
            self.assertNotIn(private, str(reply))

    async def start(self, profile: str = "") -> None:
        await self.ok("start", offline=True, profile=profile, target="it", model="hy-mt3", ai=ai())

    async def confirm(self, line: str) -> None:
        for _ in range(2):
            await self.ok("feed", text=line)

    async def settle(self) -> None:
        for _ in range(SETTLE_STEPS):
            await asyncio.sleep(0)

    async def shown(self, text: str) -> None:
        reply: Message = {}
        try:
            async with asyncio.timeout(TIMEOUT):
                while reply.get("text") != text:
                    await asyncio.sleep(0)
                    reply = await self.ok("status")
        except TimeoutError:
            self.fail(f"{text!r} never shown, last status: {reply}")
        self.assertIs(reply["active"], True)

    def files(self) -> list[Path]:
        return [path for path in self.folder.rglob("*") if path.is_file()]

    async def test_profiles_persist_and_stay_separate_whatever_their_name(self) -> None:
        names = (
            GAME,
            GAME.lower(),
            f"{GAME}-it",
            f"{GAME}/it",
            f"../{GAME}",
            str(self.folder / GAME),
        )
        saved = {
            (name, target): {"Guild": f"{index} {target}"}
            for index, name in enumerate(names)
            for target in ("it", "es")
        }
        for (name, target), rules in saved.items():
            await self.ok("save", profile=name, target=target, rules=rules)
        self.bridge = self.open()
        for (name, target), rules in saved.items():
            with self.subTest(name=name, target=target):
                reply = await self.ok("profile", profile=name, target=target)
                self.assertEqual(reply["rules"], rules)
        self.assertEqual([path for path in self.files() if self.root not in path.parents], [])

    async def test_blank_profile_translates_without_rules_or_files(self) -> None:
        for blank in ("", "  "):
            with self.subTest(profile=blank):
                self.assert_refused(
                    await self.bridge.handle(
                        {"cmd": "save", "profile": blank, "target": "it", "rules": RULES}
                    )
                )
                self.assertEqual(
                    (await self.ok("profile", profile=blank, target="it"))["rules"], {}
                )
        await self.start()
        await self.confirm(GUILD)
        await self.shown("La Guild dorme.")
        await self.ok("stop")
        self.assertEqual(self.files(), [])

        await self.ok("save", profile=GAME, target="it", rules=RULES)
        for profile, translation in ((GAME, "La Gilda dorme."), ("", "La Guild dorme.")):
            await self.start(profile)
            await self.confirm(GUILD)
            await self.shown(translation)
            await self.ok("stop")

    async def test_start_needs_the_offline_confirmation_and_consent_to_send_text(self) -> None:
        for offline, consent in ((None, True), (False, True), (1, True), (True, False), (True, 1)):
            with self.subTest(offline=offline, consent=consent):
                message: Message = {
                    "cmd": "start",
                    "profile": "",
                    "target": "it",
                    "model": "hy-mt3",
                }
                message |= {"offline": offline, "ai": ai(consent)}
                self.assert_refused(await self.bridge.handle(message))
                self.assertIs((await self.ok("status"))["active"], False)
                for _ in range(2):
                    await self.bridge.handle({"cmd": "feed", "text": KEYS})
                await self.settle()
        self.assertEqual(self.provider.calls, [])

    async def test_a_stable_line_is_translated_once_even_across_a_pause(self) -> None:
        await self.start()
        await self.ok("feed", text=KEYS)
        await self.settle()
        self.assertEqual(self.provider.calls, [])
        await self.ok("feed", text=KEYS)
        await self.shown(ANSWERS[KEYS])
        await self.confirm(KEYS)
        await self.ok("pause")
        self.assertEqual((await self.ok("status"))["text"], "")
        await self.confirm(KEYS)
        await self.shown(ANSWERS[KEYS])
        self.assertEqual(self.provider.calls, [KEYS])

    async def test_stop_cancels_the_request_and_forgets_the_session(self) -> None:
        await self.start()
        await self.confirm(KEYS)
        await self.shown(ANSWERS[KEYS])
        self.provider.held = True
        await self.confirm(DOOR)
        await self.settle()
        self.assertEqual(self.provider.running, 1)
        await asyncio.wait_for(self.ok("stop"), TIMEOUT)
        self.assertEqual(self.provider.running, 0)
        status = await self.ok("status")
        self.assertEqual((status["active"], status["text"]), (False, ""))

        self.provider.held = False
        await self.start()
        await self.confirm(KEYS)
        await self.shown(ANSWERS[KEYS])
        self.assertEqual(self.provider.calls, [KEYS, DOOR, KEYS])

    async def test_failed_session_leaks_nothing_to_replies_output_or_disk(self) -> None:
        await self.ok("save", profile=GAME, target="it", rules=RULES)
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            await self.start(GAME)
            await self.confirm(KEYS)
            await self.shown(ANSWERS[KEYS])
            self.provider.error = RuntimeError(f"{TOKEN} {DOOR}")
            await self.confirm(DOOR)
            await self.settle()
            self.assertEqual(self.provider.calls, [KEYS, DOOR])
            self.assert_refused(await self.bridge.handle({"cmd": "status"}))
            await self.bridge.close()
        written = output.getvalue() + "".join(
            f"{path} {path.read_bytes().decode(errors='replace')}" for path in self.files()
        )
        for private in PRIVATE:
            self.assertNotIn(private, written)

    async def test_corrupt_local_file_repair_and_local_shutdown(self) -> None:
        from hashlib import sha256

        from translate_game.catalog import MODELS, Artifact

        blob = b"test model"
        model = Artifact(
            "test.gguf", "https://example.invalid", len(blob), sha256(blob).hexdigest()
        )
        start = {"cmd": "start", "profile": "", "target": "it", "model": "hy-mt3", "offline": True}
        folder = self.root / "models"
        folder.mkdir(exist_ok=True)
        (folder / model.name).write_bytes(b"x" * model.size)
        with (
            mock.patch.dict(MODELS, {"hy-mt3": model}),
            mock.patch("translate_game.install.urlopen", return_value=io.BytesIO(blob)),
            mock.patch("translate_game.roles.LocalRuntime", autospec=True) as runtime,
        ):

            async def ready() -> Message:
                async with asyncio.timeout(TIMEOUT):
                    while True:
                        status = await self.bridge.handle({"cmd": "status"})
                        if not status.get("loading"):
                            return status
                        await asyncio.sleep(0.01)

            await self.bridge.handle(start)
            self.assert_refused(await ready())
            runtime.assert_not_called()
            self.assertFalse((await self.ok("catalog"))["models"][0]["installed"])
            await self.ok("install", model="hy-mt3")
            async with asyncio.timeout(TIMEOUT):
                while (await self.ok("catalog"))["busy"]:
                    await asyncio.sleep(0.01)
            await self.bridge.handle(start)
            self.assertTrue((await ready())["active"])
            self.assert_refused(await self.bridge.handle(start))
            self.assertTrue((await ready())["active"])
            await self.ok("stop")
            runtime.return_value.close.assert_awaited_once()

    async def test_real_pipe_correlates_replies_and_exits_on_eof_or_signal(self) -> None:
        import json
        import os
        import sys

        for send_signal in (False, True):
            process = await asyncio.create_subprocess_exec(
                sys.executable,
                "macos/bridge.py",
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                env={**os.environ, "HOME": str(self.folder), "PYTHONPATH": "py_modules"},
            )
            try:
                assert process.stdin and process.stdout
                process.stdin.write(b'bad json\n{"cmd":"status","id":43}\n')
                async with asyncio.timeout(TIMEOUT):
                    reply = json.loads(await process.stdout.readline())
                    self.assertEqual((reply["id"], reply["active"]), (43, False))
                    if send_signal:
                        process.terminate()
                    else:
                        process.stdin.close()
                    self.assertEqual(await process.wait(), 0)
            finally:
                if process.returncode is None:
                    process.kill()
                    await process.wait()

    async def test_a_message_over_the_limit_ends_the_engine(self) -> None:
        import os
        import sys

        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "macos/bridge.py",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            env={**os.environ, "HOME": str(self.folder), "PYTHONPATH": "py_modules"},
        )
        async with asyncio.timeout(TIMEOUT):
            reply, _ = await process.communicate(
                b" " * (13 * 1024 * 1024) + b'\n{"cmd":"status","id":1}\n'
            )
        self.assertEqual((reply, process.returncode), (b"", 0))

    async def test_a_learned_page_and_a_repeated_command(self) -> None:
        line = {"text": KEYS, "box": [0.7, 0.4, 0.2, 0.02]}
        page = {"blocks": [line], "area": [0, 0, 1, 1], "snapshot": True}
        answer = '{"zones":[{"role":"dialogue","unit":"line","align":"left","groups":[[0]]}]}'
        images: list[bytes] = []

        async def generate(model: str, prompt: str, image: bytes | None = None) -> str:
            if image:
                images.append(image)
                return answer
            return await self.provider.generate(model, prompt)

        config = {**ai(), "display": "replace", "deep": True, "imageConsent": True}
        config["layout"] = config["translation"]
        with mock.patch("translate_game.providers.Remote.generate", side_effect=generate):
            await self.ok(
                "start", offline=True, profile=GAME, target="it", model="hy-mt3", ai=config
            )
            reply = await self.ok("feed", **page)
            self.assertIs(reply["picture"], True)
            await self.ok("picture", image="aW1hZ2U=")
            while (reply := await self.ok("status"))["layout"]["state"] != "ready":
                await asyncio.sleep(0)
            self.assertEqual(images, [b"image"])
            self.assertIs(reply["picture"], False)
            again = await self.ok("feed", **page, again=True)
            self.assertIs(again["unchanged"], True)
            await self.ok("learn")
            self.assertIs((await self.ok("feed", **page, again=True))["picture"], True)
            await self.ok("stop")
        saved = await self.ok("profile", profile=GAME, target="it")
        self.assertEqual((saved["layouts"], saved["options"]["deep"]), (1, True))
        # With the screens off, the saved one is neither used nor lost, and no picture is asked for.
        await self.ok(
            "start",
            offline=True,
            profile=GAME,
            target="it",
            model="hy-mt3",
            ai={**config, "screens": False},
        )
        reply = await self.ok("feed", **page)
        self.assertNotIn("layout", reply)
        self.assertIsNot(reply.get("picture"), True)
        await self.ok("stop")
        saved = await self.ok("profile", profile=GAME, target="it")
        self.assertEqual((saved["layouts"], saved["options"]["screens"]), (1, False))
        self.assertNotIn(TOKEN, str(saved))
