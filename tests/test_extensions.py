"""Drive assistants, joint analysis and pacing with models that answer from memory."""

import asyncio
import json
import math
import time
import unittest
from functools import partial
from pathlib import Path
from typing import Any
from unittest import mock

from support import Awake
from translate_game.assets import Paths
from translate_game.cli import Cli
from translate_game.providers import REPLY_TIMEOUT, Remote
from translate_game.roles import Roles

SETTLE_STEPS = 10
PATHS = Paths(Path("/llama-server"), Path("/model.gguf"), Path("/tesseract"), Path("/eng"))
KEYS = "Take two keys."
DOOR = "Open the door."
BRIDGE = "Cross the bridge."
GUILD = "The Guild is asleep."
TRANSLATED = "Prendi due chiavi."
SUMMARY = "Mira leads the thieves."

Choice = dict[str, str]


def choice(provider: str, model: str = "", token: str = "", effort: str = "") -> Choice:
    return {"provider": provider, "model": model, "token": token, "base": "", "effort": effort}


OFF, JOINT = choice("off"), choice("joint")
HY, QWEN = choice("local", "hy-mt3"), choice("local", "qwen3")
CLAUDE = choice("claude", "claude-model", "claude-key")
GEMINI = choice("gemini", "gemini-model", "gemini-key")
CODEX = choice("codex", "gpt-6.3-astra", effort="high")
CLAUDE_CODE = choice("claude-code", "sonnet", effort="low")
TIMING: dict[str, list[Any]] = {
    "ocr": [250, 4],
    "translation": [0, 60],
    "analysis": [3000, 60],
}


def ai(translation: Choice, analysis: Choice = OFF, **options: object) -> dict[str, Any]:
    return {
        "translation": translation,
        "analysis": analysis,
        "consent": True,
        "story": ["context"],
        "display": "classic",
        "timing": TIMING,
        **options,
    }


def timing(role: str, pair: object) -> dict[str, object]:
    return {**TIMING, role: pair}


def suggested(roles: Any) -> Any:
    return roles.suggestions


class Clock:
    """Real monotonic time that a test can move forward. The event loop follows it too."""

    def __init__(self) -> None:
        self._real = time.monotonic
        self._skipped = 0.0

    def __call__(self) -> float:
        return self._real() + self._skipped

    def advance(self, seconds: float) -> None:
        self._skipped += seconds


class Model:
    """Answers every request with the same text or JSON fields, unless it is held."""

    def __init__(self, **fields: object) -> None:
        self.answer = json.dumps(fields)
        self.requests: list[str] = []
        self.running = 0
        self.release = asyncio.Event()
        self.release.set()

    async def reply(self, request: str) -> str:
        self.requests.append(request)
        self.running += 1
        try:
            await self.release.wait()
            return self.answer
        finally:
            self.running -= 1


class FakeRemote(Remote):
    """Keeps the real validation and, like the real one, gives up at its own timeout."""

    def __init__(
        self, models: dict[str, Model], provider: str, token: str, base: str = "", **options: Any
    ) -> None:
        super().__init__(provider, token, base, **options)
        self._reply = models[provider].reply
        self._limit = options.get("timeout", REPLY_TIMEOUT)

    async def generate(self, model: str, prompt: str) -> str:
        try:
            async with asyncio.timeout(self._limit):
                return await self._reply(prompt)
        except TimeoutError:
            raise RuntimeError("Provider unreachable") from None


class FakeRuntime(Awake):
    def __init__(self, reply: Model, server: Path, model: Path, model_id: str) -> None:
        self._reply = reply

    async def start(self) -> None:
        pass

    async def translate(self, *details: object, **options: object) -> str:
        return await self._reply.reply(f"{details} {options}")

    generate = translate

    async def close(self) -> None:
        pass


async def settle() -> None:
    for _ in range(SETTLE_STEPS):
        await asyncio.sleep(0)


class ExtensionsTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.clock = Clock()
        self.local = Model(translation=TRANSLATED, summary=SUMMARY)
        self.claude = Model(translation=TRANSLATED, summary=SUMMARY)
        self.gemini = Model(summary=SUMMARY)
        self.assistants = {"sonnet": Model(), "gpt-6.3-astra": Model(summary=SUMMARY)}
        self.assistants["sonnet"].answer = TRANSLATED

        async def assistant(client: Cli, model: str, prompt: str) -> str:
            return await self.assistants[model].reply(prompt)

        remote = partial(FakeRemote, {"claude": self.claude, "gemini": self.gemini})
        for patch in (
            mock.patch("time.monotonic", self.clock),
            mock.patch("translate_game.roles.Remote", remote),
            mock.patch("translate_game.roles.LocalRuntime", partial(FakeRuntime, self.local)),
            mock.patch.object(Cli, "generate", assistant),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    async def asyncSetUp(self) -> None:
        # Moving the clock looks like a slow callback, which debug mode would report.
        asyncio.get_running_loop().slow_callback_duration = float("inf")

    def roles(self, config: dict[str, Any], rules: dict[str, str] | None = None) -> Roles:
        return Roles(config, "hy-mt3", "Italian", rules or {})

    async def started(self, config: dict[str, Any], rules: dict[str, str] | None = None) -> Roles:
        roles = self.roles(config, rules)
        self.addAsyncCleanup(roles.close)
        await roles.start(PATHS)
        return roles

    def refused(self, **configs: dict[str, Any]) -> None:
        for name, config in configs.items():
            with self.subTest(name), self.assertRaises(ValueError):
                self.roles(config)

    # AC19: assistants signed in on this machine, and consent.

    async def test_signed_in_assistants_can_fill_both_roles(self) -> None:
        roles = await self.started(ai(CLAUDE_CODE, CODEX))
        self.assertEqual(roles.managed, "ocr-only")
        self.assertEqual(await roles.translate(KEYS), TRANSLATED)
        await settle()
        await roles.translate(DOOR)
        first, second = self.assistants["sonnet"].requests
        self.assertIn(KEYS, first)
        self.assertIn("Italian", first)
        self.assertIn(SUMMARY, second)
        self.assertIn(KEYS, self.assistants["gpt-6.3-astra"].requests[0])

    def test_assistant_needs_consent_and_takes_no_credentials(self) -> None:
        self.roles(ai(CODEX))
        self.refused(
            translation_without_consent=ai(CODEX, consent=False),
            analysis_without_consent=ai(HY, CODEX, consent=False),
            key=ai({**CODEX, "token": "key"}),
            address=ai({**CODEX, "base": "https://other.invalid/v1"}),
            unknown_effort=ai({**CODEX, "effort": "bad;option"}),
        )

    def test_unused_connection_fields_can_be_left_out(self) -> None:
        for given in (
            {"provider": "codex", "model": "gpt-6.3-astra"},
            {"provider": "gemini", "model": "gemini-model", "token": "gemini-key"},
        ):
            with self.subTest(given["provider"]):
                self.assertEqual(self.roles(ai(given)).managed, "ocr-only")

    # AC20: analysis in the same reply as the translation, or on its own.

    async def test_joint_analysis_takes_one_request_per_line(self) -> None:
        for translation, model, managed in (
            (CLAUDE, self.claude, "ocr-only"),
            (QWEN, self.local, "qwen3"),
        ):
            with self.subTest(managed=managed):
                roles = await self.started(ai(translation, JOINT))
                self.assertEqual(roles.managed, managed)
                self.assertEqual(await roles.translate(KEYS), TRANSLATED)
                await settle()
                self.assertEqual(await roles.translate(DOOR), TRANSLATED)
                await settle()
                first, second = model.requests
                self.assertNotIn(SUMMARY, first)
                self.assertIn(SUMMARY, second)

    def test_joint_analysis_needs_a_general_purpose_translator(self) -> None:
        self.roles(ai(QWEN, JOINT, consent=False))
        self.refused(translation_only_model=ai(HY, JOINT))

    async def test_joint_request_asks_only_for_the_enabled_fields(self) -> None:
        for flag, asked, omitted in (
            ("context", "summary", "suggestions"),
            ("suggest", "suggestions", "summary"),
        ):
            with self.subTest(flag):
                roles = await self.started(ai(CLAUDE, JOINT, story=[flag]))
                await roles.translate(KEYS)
                self.assertIn("translation", self.claude.requests[-1])
                self.assertIn(asked, self.claude.requests[-1])
                self.assertNotIn(omitted, self.claude.requests[-1])

    def test_options_of_an_older_version_are_still_read(self) -> None:
        old = ["characters", "glossary", "setting", "tone", "suggest", "review", "consistency"]
        roles = self.roles(ai(CLAUDE, JOINT, story=old))
        self.assertEqual(roles.story.options, ["context", "suggest"])
        self.refused(unknown=ai(CLAUDE, JOINT, story=["other"]))

    def test_the_dialogue_is_checked_only_for_a_translator_that_cannot_read_notes(self) -> None:
        for config, reviews in (
            (ai(HY, CODEX), True),
            (ai(HY, CODEX, story=["suggest"]), False),
            (ai(HY), False),
            (ai(QWEN, CODEX), False),
            (ai(CLAUDE, JOINT), False),
        ):
            with self.subTest(config):
                self.assertEqual(self.roles(config).reviews, reviews)

    async def test_labels_do_not_change_the_notes_of_the_story(self) -> None:
        roles = await self.started(ai(CLAUDE, JOINT))
        roles.story.summary = "Mira is at the gate."
        await roles.translate("Load Game")
        self.assertNotIn("summary", self.claude.requests[-1])
        self.assertIn("Mira is at the gate.", self.claude.requests[-1])
        self.assertEqual(roles.story.summary, "Mira is at the gate.")

    async def test_glossary_prevails_in_the_joint_reply_without_another_request(self) -> None:
        self.claude.answer = json.dumps({"translation": "La Corporazione dorme."})
        roles = await self.started(ai(CLAUDE, JOINT), {"Guild": "Gilda"})
        answer = await roles.translate(GUILD)
        self.assertIn("Gilda", answer)
        self.assertIn("dorme", answer)
        await settle()
        self.assertEqual(len(self.claude.requests), 1)

    async def test_unreadable_joint_reply_is_an_error_without_its_content(self) -> None:
        self.claude.answer = '{"translation": "Prendi due'
        roles = await self.started(ai(CLAUDE, JOINT))
        with self.assertRaises(RuntimeError) as caught:
            await roles.translate(KEYS)
        self.assertNotIn("Prendi", str(caught.exception))

    async def test_separate_analysis_returns_summary_and_suggestions(self) -> None:
        self.gemini.answer = json.dumps({"summary": SUMMARY, "suggestions": {"Vale": "Valle"}})
        self.claude.answer = TRANSLATED
        roles = await self.started(ai(CLAUDE, GEMINI, story=["context", "suggest"]))
        self.assertEqual(await roles.translate("Go to the Vale."), TRANSLATED)
        await settle()
        await roles.translate(DOOR)
        self.assertIn(SUMMARY, self.claude.requests[-1])
        self.assertNotIn("suggestions", self.claude.requests[-1])
        self.assertEqual(suggested(roles), {"Vale": "Valle"})
        self.assertEqual(roles.rules, {})

    async def test_suggestions_are_ignored_unless_requested(self) -> None:
        self.claude.answer = json.dumps(
            {"translation": TRANSLATED, "suggestions": {"Vale": "Valle"}}
        )
        roles = await self.started(ai(CLAUDE, JOINT, story=["context", "autoAdd"]))
        await roles.translate(KEYS)
        await settle()
        self.assertEqual((suggested(roles), roles.rules, roles.terms), ({}, {}, {}))

    async def test_added_suggestions_reach_later_lines_but_never_replace_a_rule(self) -> None:
        found = {"Guild": "Corporazione", "GUILD": "Corporazione", "Vale": "Valle"}
        self.claude.answer = json.dumps({"translation": TRANSLATED, "suggestions": found})
        config = ai(CLAUDE, JOINT, story=["suggest", "autoAdd"])
        roles = await self.started(config, {"Guild": "Gilda"})
        await roles.translate("Go to the Vale.")
        await settle()
        self.assertEqual((roles.rules, roles.terms), ({"Guild": "Gilda"}, {"Vale": "Valle"}))
        await roles.translate("The Vale is quiet.")
        self.assertIn("Valle", self.claude.requests[-1])

    async def test_terms_of_a_model_advise_and_never_change_a_translation(self) -> None:
        rules = {"unlock": "sbloccare", "Vale": "Valle", "TOOLS": "strumenti", "Guild": "Gilda"}
        automatic = ["unlock", "Vale", "TOOLS"]
        self.claude.answer = json.dumps({"translation": "La Conca apre alla Gilda."})
        roles = Roles(ai(CLAUDE, JOINT), "", "Italian", rules, automatic)
        self.addAsyncCleanup(roles.close)
        await roles.start(PATHS)
        # Common words added by older versions are left out, and kept on disk.
        self.assertEqual((roles.rules, roles.terms), ({"Guild": "Gilda"}, {"Vale": "Valle"}))
        answer = await roles.translate("The Vale can unlock the Guild.")
        self.assertEqual(answer, "La Conca apre alla Gilda.")
        (request,) = self.claude.requests
        self.assertIn('"known_terms":{"Vale":"Valle"}', request)
        self.assertIn('"mandatory_terms":{"Guild":"Gilda"}', request)
        self.assertNotIn("sbloccare", request)

    async def test_invalid_suggestions_never_become_rules(self) -> None:
        for term, value in (("Door", 3), ("", "Porta"), ("Door", " "), ("Door", "x" * 161)):
            with self.subTest(term=term, value=value):
                self.claude.answer = json.dumps(
                    {"translation": TRANSLATED, "suggestions": {term: value}}
                )
                roles = await self.started(ai(CLAUDE, JOINT, story=["suggest", "autoAdd"]))
                self.assertEqual(await roles.translate(KEYS), TRANSLATED)
                await settle()
                self.assertEqual((roles.rules, roles.terms), ({}, {}))

    # AC22: pacing, timeouts and obsolete results.

    def test_malformed_timing_is_refused(self) -> None:
        for role in TIMING:
            for pair in ([-1, 60], [0, -1], [0, 0], [0], ["0", 60], [True, 60], [0, math.nan], 60):
                with self.subTest(role=role, pair=pair), self.assertRaises(ValueError):
                    self.roles(ai(HY, timing=timing(role, pair)))

    async def test_analysis_waits_for_its_interval(self) -> None:
        roles = await self.started(ai(CLAUDE, GEMINI))
        for line in (KEYS, DOOR):
            await roles.translate(line)
            await settle()
        self.assertEqual(len(self.gemini.requests), 1)
        self.clock.advance(3)
        await settle()
        await roles.translate(BRIDGE)
        await settle()
        self.assertEqual(len(self.gemini.requests), 2)

    async def test_unchanged_line_is_analysed_once(self) -> None:
        roles = await self.started(ai(CLAUDE, GEMINI))
        for _ in range(2):
            await roles.translate(KEYS)
            await settle()
            self.clock.advance(60)
        self.assertEqual(len(self.gemini.requests), 1)

    async def check_analysis_limit(self, seconds: int) -> None:
        self.gemini.release.clear()
        roles = await self.started(ai(CLAUDE, GEMINI, timing=timing("analysis", [3000, seconds])))
        await roles.translate(KEYS)
        await settle()
        self.clock.advance(seconds - 1)
        await settle()
        self.assertEqual(self.gemini.running, 1, "stopped before its timeout")
        self.clock.advance(2)
        await settle()
        self.assertEqual(self.gemini.running, 0, "still running after its timeout")

    async def test_analysis_stops_at_a_short_timeout(self) -> None:
        await self.check_analysis_limit(5)

    async def test_analysis_can_outlast_the_default_timeout(self) -> None:
        await self.check_analysis_limit(120)

    async def test_joint_reply_after_a_pause_leaves_no_trace(self) -> None:
        self.claude.answer = json.dumps(
            {"translation": TRANSLATED, "summary": SUMMARY, "suggestions": {"Vale": "Valle"}}
        )
        config = ai(CLAUDE, JOINT, story=["context", "suggest", "autoAdd"])
        roles = await self.started(config)
        self.claude.release.clear()
        work = asyncio.create_task(roles.translate(KEYS))
        await settle()
        roles.pause()
        self.claude.release.set()
        await asyncio.gather(work, return_exceptions=True)
        self.assertEqual((suggested(roles), roles.rules, roles.terms), ({}, {}, {}))
        await roles.translate(DOOR)
        self.assertNotIn(SUMMARY, self.claude.requests[-1])

    async def test_wrapped_json_and_untrusted_terms(self) -> None:
        self.claude.answer = 'Ecco: {"translation":"Entra.","suggestions":{"Dragon":"Drago","the":"il","Party":"Gruppo"}}'
        roles = await self.started(ai(CLAUDE, JOINT, story=["suggest", "autoAdd"]), {"Art": "Arte"})
        await roles.translate("Enter the Party.")
        self.assertEqual((roles.rules, roles.terms), ({"Art": "Arte"}, {"Party": "Gruppo"}))
