"""Drive the two AI roles with models that answer from memory, never a network or a process."""

import asyncio
import json
import unittest
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any
from unittest import mock

from support import Awake
from translate_game.assets import Paths
from translate_game.providers import Remote
from translate_game.roles import Roles

TIMEOUT = 2  # Only bounds a failing test. No assertion depends on elapsed time.
SETTLE_STEPS = 10
PATHS = Paths(Path("/llama-server"), Path("/model.gguf"), Path("/tesseract"), Path("/eng"))
KEYS = "Take two keys."
DOOR = "Open the door."
SUMMARY = "Mira leads the thieves."

Choice = dict[str, str]


def choice(provider: str, model: str = "", token: str = "", base: str = "") -> Choice:
    return {"provider": provider, "model": model, "token": token, "base": base}


OFF = choice("off")
HY, QWEN, GEMMA = (choice("local", model) for model in ("hy-mt3", "qwen3", "gemma4-e2b"))
CLAUDE = choice("claude", "claude-model", "claude-key")
GEMINI = choice("gemini", "gemini-model", "gemini-key")
OLLAMA = choice("compatible", "org/model:4b", "", "http://127.0.0.1:11434/v1")


def ai(translation: Choice, analysis: Choice = OFF, consent: object = True) -> dict[str, Any]:
    return {"translation": translation, "analysis": analysis, "consent": consent}


class Model:
    """Answers every request with the same text, unless it is held or broken."""

    def __init__(self, answer: str) -> None:
        self.answer = answer
        self.error: Exception | None = None
        self.requests: list[str] = []
        self.access: set[tuple[str, str]] = set()
        self.running = 0
        self.release = asyncio.Event()
        self.release.set()

    async def reply(self, request: str) -> str:
        self.requests.append(request)
        self.running += 1
        try:
            await self.release.wait()
            if self.error:
                raise self.error
            return self.answer
        finally:
            self.running -= 1


def notes(summary: str) -> str:
    return json.dumps({"summary": summary})


class FakeRemote(Remote):
    """Keeps the real validation of provider, key and address."""

    def __init__(self, models: dict[str, Model], provider: str, token: str, base: str = "") -> None:
        super().__init__(provider, token, base)
        self._models = models
        self._access = (provider, token)

    async def generate(self, model: str, prompt: str) -> str:
        provider, token = self._access
        self._models[provider].access.add((model, token))
        return await self._models[provider].reply(prompt)


class FakeRuntime(Awake):
    def __init__(self, reply: Model, server: Path, model: Path, model_id: str) -> None:
        self.loaded = (server, model, model_id)
        self.starts = 0
        self.closed = False
        self._reply = reply

    async def start(self) -> None:
        self.starts += 1

    async def translate(self, *details: object, **options: object) -> str:
        if not self.starts or self.closed:
            raise RuntimeError("Model not started")
        return await self._reply.reply(f"{details} {options}")

    generate = translate

    async def close(self) -> None:
        self.closed = True


class RolesTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.local = Model("locale")
        self.claude = Model("da Claude")
        self.gemini = Model(notes(SUMMARY))
        self.runtimes: list[FakeRuntime] = []
        remote = partial(FakeRemote, {"claude": self.claude, "gemini": self.gemini})
        for patch in (
            mock.patch("translate_game.roles.Remote", remote),
            mock.patch("translate_game.roles.LocalRuntime", self.runtime),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def runtime(self, server: Path, model: Path, model_id: str) -> FakeRuntime:
        self.runtimes.append(FakeRuntime(self.local, server, model, model_id))
        return self.runtimes[-1]

    def roles(self, config: dict[str, Any] | None, rules: dict[str, str] | None = None) -> Roles:
        return Roles(config, "hy-mt3", "Italian", rules or {})

    async def started(
        self, config: dict[str, Any] | None, rules: dict[str, str] | None = None
    ) -> Roles:
        roles = self.roles(config, rules)
        self.addAsyncCleanup(roles.close)
        await roles.start(PATHS)
        return roles

    async def play(self, roles: Roles, done: Callable[[], bool], goal: str) -> None:
        """Translate a line again and again, leaving room for the analysis in between."""
        try:
            async with asyncio.timeout(TIMEOUT):
                while not done():
                    await roles.translate(KEYS)
                    await asyncio.sleep(0)
        except TimeoutError:
            self.fail(f"{goal} never happened")

    async def analysis_held(self, roles: Roles) -> None:
        await self.play(roles, lambda: self.gemini.running > 0, "start of the analysis")

    async def summary_used(self, roles: Roles) -> None:
        await self.play(
            roles,
            lambda: any(SUMMARY in request for request in self.claude.requests),
            "translation with the summary",
        )

    def test_managed_model_is_the_one_that_the_roles_need(self) -> None:
        for config, managed in (
            (None, "hy-mt3"),
            (ai(QWEN, consent=False), "qwen3"),
            (ai(QWEN, QWEN, consent=False), "qwen3"),
            (ai(HY, GEMINI), "hy-mt3"),
            (ai(CLAUDE, GEMMA), "gemma4-e2b"),
            (ai(CLAUDE), "ocr-only"),
            (ai(OLLAMA, GEMINI), "ocr-only"),
        ):
            with self.subTest(config=config):
                self.assertEqual(self.roles(config).managed, managed)

    def test_text_leaves_the_plugin_only_with_explicit_consent(self) -> None:
        for translation, analysis in ((CLAUDE, OFF), (HY, GEMINI), (OLLAMA, OFF)):
            for consent in (False, None, 1, "true"):
                config = ai(translation, analysis, consent)
                with self.subTest(config=config), self.assertRaises(ValueError):
                    self.roles(config)
        with self.assertRaises(ValueError):
            self.roles({"translation": CLAUDE, "analysis": OFF})

    def test_invalid_configuration_is_refused(self) -> None:
        for name, config in {
            "no roles": {"consent": True},
            "unknown provider": ai(choice("other", "model", "key")),
            "no translation": ai(OFF),
            "unknown local model": ai(choice("local", "other")),
            "unknown analysis model": ai(CLAUDE, choice("local", "other")),
            "missing remote model": ai({**CLAUDE, "model": ""}),
            "missing key": ai(HY, {**GEMINI, "token": ""}),
            "key sent to another address": ai({**CLAUDE, "base": "https://other.invalid/v1"}),
            "analysis on the translation-only model": ai(HY, HY),
        }.items():
            with self.subTest(name), self.assertRaises(ValueError):
                self.roles(config)
        with self.assertRaises(ValueError):
            Roles(None, "other", "Italian", {})

    async def test_default_configuration_uses_only_the_local_model(self) -> None:
        roles = await self.started(None)
        self.assertEqual(await roles.translate(KEYS), "locale")
        (runtime,) = self.runtimes
        self.assertEqual(runtime.loaded, (PATHS.server, PATHS.model, "hy-mt3"))
        self.assertEqual(self.claude.requests + self.gemini.requests, [])

    async def test_remote_translation_without_analysis_sends_each_line_once(self) -> None:
        roles = await self.started(ai(CLAUDE))
        for line in (KEYS, DOOR):
            self.assertEqual(await roles.translate(line), "da Claude")
            self.assertIn(line, self.claude.requests[-1])
            self.assertIn("Italian", self.claude.requests[-1])
        for _ in range(SETTLE_STEPS):
            await asyncio.sleep(0)
        self.assertEqual(len(self.claude.requests), 2)
        self.assertEqual((self.gemini.requests, self.runtimes), ([], []))

    async def test_each_role_uses_its_own_provider_and_the_summary_reaches_later_lines(
        self,
    ) -> None:
        roles = await self.started(ai(CLAUDE, GEMINI))
        self.assertEqual(await roles.translate(KEYS), "da Claude")
        self.assertNotIn(SUMMARY, self.claude.requests[0])
        await self.summary_used(roles)
        self.assertIn(KEYS, self.gemini.requests[0])
        self.assertEqual(self.claude.access, {("claude-model", "claude-key")})
        self.assertEqual(self.gemini.access, {("gemini-model", "gemini-key")})

    async def test_slow_analysis_does_not_delay_translations(self) -> None:
        self.gemini.release.clear()
        roles = await self.started(ai(CLAUDE, GEMINI))
        await self.analysis_held(roles)
        translated = await asyncio.wait_for(roles.translate(DOOR), TIMEOUT)
        self.assertEqual(translated, "da Claude")
        self.assertTrue(self.gemini.running)

    async def test_failed_analysis_leaves_the_translation_working(self) -> None:
        self.gemini.error = RuntimeError("Provider unreachable")
        roles = await self.started(ai(CLAUDE, GEMINI))
        await self.play(roles, lambda: bool(self.gemini.requests), "request for the analysis")
        for _ in range(SETTLE_STEPS):
            await asyncio.sleep(0)
        self.assertEqual(await roles.translate(DOOR), "da Claude")

    async def test_failed_translation_is_not_sent_to_the_other_model(self) -> None:
        self.claude.error = RuntimeError("Provider unreachable")
        roles = await self.started(ai(CLAUDE, QWEN))
        with self.assertRaises(RuntimeError):
            await roles.translate(KEYS)

    async def test_two_local_roles_share_one_loaded_model(self) -> None:
        roles = await self.started(ai(QWEN, QWEN))
        with mock.patch.object(roles, "translate", wraps=roles.translate) as lines:
            await self.play(
                roles,
                lambda: len(self.local.requests) > lines.call_count,
                "request for the analysis",
            )
        (runtime,) = self.runtimes
        self.assertEqual((runtime.loaded[2], runtime.starts), ("qwen3", 1))

    async def test_glossary_prevails_over_the_summary(self) -> None:
        self.gemini.answer = notes(f"{SUMMARY} Guild means Corporazione.")
        self.claude.answer = "La gilda dorme."
        roles = await self.started(ai(CLAUDE, GEMINI), {"Guild": "Gilda"})
        await self.summary_used(roles)
        self.assertIn("Gilda", await roles.translate("The Guild is asleep."))

    async def test_close_ends_the_analysis_and_the_local_model(self) -> None:
        self.gemini.release.clear()
        roles = await self.started(ai(QWEN, GEMINI))
        await self.analysis_held(roles)
        await asyncio.wait_for(roles.close(), TIMEOUT)
        self.assertEqual(self.gemini.running, 0)
        self.assertTrue(self.runtimes[0].closed)

    async def test_late_reply_cannot_schedule_analysis_after_pause(self) -> None:
        roles = await self.started(ai(CLAUDE, GEMINI))
        self.claude.release.clear()
        work = asyncio.create_task(roles.translate(KEYS))
        await asyncio.sleep(0)
        roles.pause()
        self.claude.release.set()
        await work
        await asyncio.sleep(0)
        self.assertEqual(self.gemini.requests, [])

    async def test_limit_summary_before_sharing_with_translator(self) -> None:
        self.gemini.answer = notes("x" * 410)
        roles = await self.started(ai(CLAUDE, GEMINI))
        await roles.translate(KEYS)
        await asyncio.sleep(0)
        await roles.translate(DOOR)
        self.assertIn("x" * 400, self.claude.requests[-1])
        self.assertNotIn("x" * 401, self.claude.requests[-1])

    async def test_shared_local_analysis_yields_to_the_next_subtitle(self) -> None:
        roles = await self.started(ai(QWEN, QWEN))
        await roles.translate(KEYS)
        self.local.release.clear()
        await asyncio.sleep(0)
        self.assertEqual(self.local.running, 1)
        next_line = asyncio.create_task(roles.translate(DOOR))
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        self.assertEqual(len(self.local.requests), 3)
        self.assertEqual(self.local.running, 1)
        self.local.release.set()
        self.assertEqual(await next_line, "locale")

    async def test_analysis_timeout_does_not_stop_translation(self) -> None:
        roles = await self.started(ai(CLAUDE, GEMINI))
        self.gemini.release.clear()
        with mock.patch("translate_game.roles.REPLY_TIMEOUT", 0):
            await roles.translate(KEYS)
            for _ in range(SETTLE_STEPS):
                await asyncio.sleep(0)
        self.assertTrue(self.gemini.requests)
        self.assertEqual(self.gemini.running, 0)
        self.assertEqual(await roles.translate(DOOR), "da Claude")

    async def test_analysis_failure_warns_and_does_not_repeat_requests(self) -> None:
        self.gemini.error = RuntimeError("private")
        roles = await self.started(ai(CLAUDE, GEMINI))
        await roles.translate(KEYS)
        await asyncio.sleep(0)
        self.assertIn("Analysis", roles.warning)
        self.assertNotIn("private", roles.warning)
        await roles.translate(DOOR)
        await asyncio.sleep(0)
        self.assertEqual(len(self.gemini.requests), 1)
