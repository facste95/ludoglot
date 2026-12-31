"""Translation-only service, exercised through the shared session with no network."""

import asyncio
import io
import logging
import tempfile
import unittest
from email.message import Message
from functools import partial
from pathlib import Path
from string import ascii_lowercase
from typing import Any
from unittest.mock import AsyncMock, patch
from urllib.error import HTTPError
from urllib.parse import parse_qsl

from support import settled
from test_extensions import Clock
from translate_game.assets import Paths
from translate_game.catalog import TARGETS
from translate_game.preferences import recall, remember
from translate_game.providers import Remote, TranslationError, _request
from translate_game.roles import Roles
from translate_game.runtime import LocalRuntime
from translate_game.scene import Scene

from desktop.bridge import Bridge

GOOGLE = {"provider": "google", "token": "synthetic-key", "model": "nmt"}
OFF = {"provider": "off", "model": ""}
CONFIG: dict[str, Any] = {
    "translation": GOOGLE,
    "analysis": OFF,
    "consent": True,
    "display": "replace",
}
PATHS = Paths(None, None, Path(), Path())


def reply(*texts: str) -> dict[str, Any]:
    return {"data": {"translations": [{"translatedText": text} for text in texts]}}


class TranslateTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        # Remote captures its transport at construction, before starting the session.
        self.send = self.enterContext(patch("translate_game.providers._request"))
        self.enterContext(patch("translate_game.providers.FREE_RETRY", 0))

    async def test_plain_text_batch_and_locked_words(self) -> None:
        roles = Roles(CONFIG, "", "Italian", {"Lake": "Lago", "Lake City": "Città del lago"})
        self.addAsyncCleanup(roles.close)
        await roles.start(PATHS)
        self.assertEqual(roles.managed, "ocr-only")
        roles.follow(["Do not send this old line"])
        send = self.send
        send.return_value = reply("Premi", "Apri")
        self.assertEqual(await roles.translate("Lake City!"), "Città del lago!")
        send.assert_not_awaited()
        result = await roles.translate_page(["Press [A]", "Press [B]", "Open {door}", "Lake"])
        self.assertEqual(
            result,
            {
                "Press [A]": "Premi [A]",
                "Press [B]": "Premi [B]",
                "Open {door}": "Apri {door}",
                "Lake": "Lago",
            },
        )
        send.assert_awaited_once()
        self.assertEqual(
            send.await_args_list[-1].args,
            (
                "https://translation.googleapis.com/language/translate/v2",
                {"x-goog-api-key": "synthetic-key"},
                {
                    "q": ["Press", "Open"],
                    "source": "en",
                    "target": "it",
                    "format": "text",
                    "model": "nmt",
                },
            ),
        )

    async def test_limit_counts_unique_fragments_and_blocks_the_whole_next_page(self) -> None:
        roles = Roles(CONFIG | {"googleLimit": 1000}, "", "Italian", {})
        self.addAsyncCleanup(roles.close)
        await roles.start(PATHS)
        scene = Scene(roles, None)
        self.addAsyncCleanup(scene.close)
        self.send.return_value = reply("Apri")
        await roles.translate_page(["Open [A]", "Open [B]"])
        self.assertEqual(
            scene.info()["googleUsage"], {"limit": 1000, "characters": 4, "blocked": False}
        )
        with self.assertRaisesRegex(TranslationError, "session limit"):
            await roles.translate_page(["Start", "a" * 992])
        self.send.assert_awaited_once()
        self.assertTrue(scene.info()["googleUsage"]["blocked"])
        self.assertEqual(scene.info()["googleUsage"]["characters"], 4)

    async def test_unicode_and_failed_attempts_still_count(self) -> None:
        client = Remote("google", "fake")
        client.character_limit = 3
        self.send.side_effect = RuntimeError()
        with self.assertRaises(TranslationError):
            await client.translate_texts(["東 🎮"], "it")
        self.assertEqual(client.characters, 3)
        with self.assertRaisesRegex(TranslationError, "session limit"):
            await client.translate_texts(["a"], "it")
        self.send.assert_awaited_once()
        self.assertEqual(Remote("google", "fake").characters, 0)

    async def test_targets_and_single_line(self) -> None:
        for code, name in TARGETS.items():
            origin = "en" if code != "en" else "ja"
            roles = Roles(CONFIG, "", name, {}, source=origin)
            self.addAsyncCleanup(roles.close)
            await roles.start(PATHS)
            send = self.send
            send.return_value = reply("L'asta < 5")
            self.assertEqual(await roles.translate("Auction < 5"), "L'asta < 5")
            body = send.await_args_list[-1].args[2]
            chinese = {"zh-Hans": "zh-CN", "zh-Hant": "zh-TW"}
            self.assertEqual(body["target"], chinese.get(code, code))
            self.assertEqual(body["source"], origin)

    async def test_provider_limits_and_order(self) -> None:
        client = Remote("google", "fake")
        send = self.send
        send.side_effect = [reply(*["ok"] * 128), reply("last")]
        self.assertEqual(await client.models(), ["nmt"])
        with self.assertRaises(ValueError):
            await client.generate("nmt", "Analyze")
        values = await client.translate_texts([str(i) for i in range(129)], "it")
        self.assertEqual(values, ["ok"] * 128 + ["last"])
        self.assertEqual([len(c.args[2]["q"]) for c in send.await_args_list], [128, 1])

    async def test_no_partial_results_or_private_errors(self) -> None:
        remote = Remote("google", "fake")
        for bad in [
            reply("private"),
            reply("a", "  "),
            {"error": "private"},
            None,
            RuntimeError("private"),
        ]:
            self.send.side_effect = [bad]
            with self.assertRaises(TranslationError) as err:
                await remote.translate_texts(["A", "B"], "it")
            self.assertNotIn("private", str(err.exception))

    async def test_bad_key_does_not_fan_out_to_single_charges(self) -> None:
        roles = Roles(CONFIG, "", "Italian", {})
        self.addAsyncCleanup(roles.close)
        await roles.start(PATHS)
        scene = Scene(roles, None)
        self.addAsyncCleanup(scene.close)
        send = self.send
        send.side_effect = RuntimeError("private")
        scene.page(
            [
                {"text": "Open", "box": [0, 0, 0.2, 0.04]},
                {"text": "Close", "box": [0, 0.5, 0.2, 0.04]},
            ],
            [0, 0, 1, 1],
            snapshot=True,
        )
        await settled(scene.blocks)
        send.assert_awaited_once()
        self.assertIn("Google Translate", scene.blocks.problem)

    def test_isolation_and_consent(self) -> None:
        invalid: list[dict[str, Any]] = [
            {"consent": False},
            {"googleLimit": True},
            {"googleLimit": -1},
            {"googleLimit": "1000"},
            {"translation": {**GOOGLE, "token": ""}},
            {"translation": {**GOOGLE, "base": "https://other.invalid/v1"}},
            {"translation": {**GOOGLE, "model": "other"}},
            {"analysis": GOOGLE},
            {"analysis": {"provider": "joint", "model": ""}},
        ]
        for changed in invalid:
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                Roles(CONFIG | changed, "", "Italian", {})
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "prefs.json"
            remember(path, CONFIG | {"googleLimit": 50000})
            self.assertEqual(recall(path)["googleLimit"], 50000)
            self.assertEqual(
                recall(path)["translation"], {"provider": "google", "model": "nmt", "effort": ""}
            )
            self.assertNotIn("synthetic-key", path.read_text())
            self.assertNotIn("consent", recall(path))

    async def test_offline_hy_preserves_buttons_and_placeholders(self) -> None:
        roles = Roles(None, "hy-mt3", "Italian", {})
        self.addAsyncCleanup(roles.close)
        with (
            patch.object(LocalRuntime, "start"),
            patch.object(
                LocalRuntime, "translate", side_effect=["Premi", "per aprire"]
            ) as translate,
        ):
            await roles.start(Paths(Path("unused"), Path("unused"), Path(), Path()))
            self.assertEqual(
                await roles.translate("Press [A] to open {door}."), "Premi [A] per aprire {door}."
            )
            self.assertEqual(
                [call.args[0] for call in translate.await_args_list], ["Press", "to open"]
            )


FREE = {"provider": "google-free", "model": "nmt"}
FREE_CONFIG = CONFIG | {"translation": FREE}
URL = "https://translate.googleapis.com/translate_a/t?client=gtx&sl=en&tl=it&format=text"


def form(body: bytes) -> list[tuple[str, str]]:
    return parse_qsl(body.decode("ascii"), keep_blank_values=True, strict_parsing=True)


class FreeGoogleTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.send: AsyncMock = self.enterContext(patch("translate_game.providers._request"))
        self.enterContext(patch("translate_game.providers.FREE_RETRY", 0))

    def client(self) -> Remote:
        return Remote("google-free", "", request=self.send)

    async def scene(self, **options: Any) -> Scene:
        roles = Roles(FREE_CONFIG | options, "", "Italian", {})
        self.addAsyncCleanup(roles.close)
        await roles.start(PATHS)
        scene = Scene(roles, None)
        self.addAsyncCleanup(scene.close)
        return scene

    @staticmethod
    def page(scene: Scene, text: str) -> None:
        scene.page([{"text": text, "box": [0.1, 0.1, 0.7, 0.04]}], [0, 0, 1, 1], snapshot=True)

    async def test_only_translation_with_consent_and_no_credentials(self) -> None:
        client = self.client()
        self.assertEqual(await client.models(), ["nmt"])
        with self.assertRaises(ValueError):
            await client.generate("nmt", "Analyze")
        self.assertEqual(Roles(FREE_CONFIG, "", "Italian", {}).managed, "ocr-only")
        for change in (
            {"consent": False},
            {"translation": FREE | {"model": "other"}},
            {"translation": FREE | {"base": "https://other.invalid/v1"}},
            {"translation": FREE | {"token": "synthetic-key"}},
            {"analysis": FREE},
            {"analysis": {"provider": "joint", "model": ""}},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                Roles(FREE_CONFIG | change, "", "Italian", {})
        self.send.assert_not_awaited()

    async def test_form_has_one_field_per_text_and_no_credentials(self) -> None:
        texts = ["Save + quit & exit?", "Café = 3 🎮"]
        self.send.return_value = ["Salva ed esci?", "Caffè = 3 🎮"]
        result = await self.client().translate_texts(texts, "it")
        self.assertEqual(result, ["Salva ed esci?", "Caffè = 3 🎮"])
        self.send.assert_awaited_once()
        url, headers, body = self.send.await_args_list[0].args
        self.assertEqual(url, URL)
        self.assertEqual(
            {k.lower(): v for k, v in headers.items()},
            {"content-type": "application/x-www-form-urlencoded"},
        )
        self.assertEqual(form(body), [("q", text) for text in texts])

    async def test_page_batches_unique_fragments_and_preserves_game_terms(self) -> None:
        roles = Roles(FREE_CONFIG, "", "Italian", {"Lake": "Lago"})
        self.addAsyncCleanup(roles.close)
        await roles.start(PATHS)
        self.send.return_value = ["Premi", "Apri", "Oro 25"]
        page = ["Press [A]", "Press [B]", "Open {door}", "Lake", "Gold 25"]
        self.assertEqual(
            await roles.translate_page(page),
            {
                "Press [A]": "Premi [A]",
                "Press [B]": "Premi [B]",
                "Open {door}": "Apri {door}",
                "Lake": "Lago",
                "Gold 25": "Oro 25",
            },
        )
        self.send.assert_awaited_once()
        self.assertEqual(
            form(self.send.await_args_list[0].args[2]),
            [("q", "Press"), ("q", "Open"), ("q", "Gold 25")],
        )

    async def test_batch_boundaries_count_characters_and_keep_oversized_lines_intact(self) -> None:
        client = self.client()
        self.assertEqual(await client.translate_texts([], "it"), [])
        self.send.assert_not_awaited()
        groups = [
            [str(i) for i in range(100)],
            ["next", "🎮" * 3996],
            ["after"],
            ["x" * 4001],
            ["end"],
        ]
        texts = [text for group in groups for text in group]
        self.send.side_effect = [[f"it:{t}" for t in group] for group in groups]
        result = await client.translate_texts(texts, "it")
        self.assertEqual(result, [f"it:{t}" for t in texts])
        self.assertEqual(
            [form(call.args[2]) for call in self.send.await_args_list],
            [[("q", t) for t in group] for group in groups],
        )

    async def test_concurrent_pages_send_only_one_request_at_a_time(self) -> None:
        client = self.client()
        active = peak = 0

        async def answer(*args: object, **kwargs: object) -> list[str]:
            nonlocal active, peak
            active += 1
            peak = max(active, peak)
            await asyncio.sleep(0)
            active -= 1
            return ["ok"]

        self.send.side_effect = answer
        result = await asyncio.gather(
            client.translate_texts(["First"], "it"), client.translate_texts(["Second"], "it")
        )
        self.assertEqual(result, [["ok"], ["ok"]])
        self.assertEqual(peak, 1)

    async def test_a_new_page_aborts_the_old_request_without_starting_a_pause(self) -> None:
        scene = await self.scene()
        started = asyncio.Event()
        cancelled = asyncio.Event()

        async def pending(*args: object, **kwargs: object) -> None:
            started.set()
            try:
                await asyncio.Future()
            except asyncio.CancelledError:
                cancelled.set()
                raise

        self.send.side_effect = pending
        async with asyncio.timeout(2):
            self.page(scene, "Continue")
            await started.wait()
            self.send.side_effect = None
            self.send.return_value = ["Nuova partita"]
            self.page(scene, "New game")
            await cancelled.wait()
            await settled(scene.blocks)
        self.assertEqual(self.send.await_count, 2)
        self.assertEqual(scene.info()["blocks"][0]["text"], "Nuova partita")

    async def test_refusals_double_to_an_hour_then_success_resets_the_pause(self) -> None:
        client = self.client()
        clock = Clock()
        with patch("time.monotonic", clock):
            for attempt, minutes in enumerate((1, 2, 4, 8, 16, 32, 60, 60, None, 1)):
                if minutes is None:
                    self.send.side_effect = None
                    self.send.return_value = ["Apri"]
                    self.assertEqual(await client.translate_texts(["Open"], "it"), ["Apri"])
                    continue
                status = (429, 403)[attempt % 2]
                self.send.side_effect = HTTPError(URL, status, "private", Message(), None)
                before = self.send.await_count
                for advance, remaining in ((0, minutes), (minutes * 60 - 1, 1)):
                    clock.advance(advance)
                    with self.assertRaises(TranslationError) as error:
                        await client.translate_texts(["Open"], "it")
                    self.assertEqual(
                        str(error.exception),
                        f"Google is refusing requests for now. Trying again in {remaining} min.",
                    )
                    self.assertEqual(self.send.await_count, before + 1)
                clock.advance(1)
        for call in self.send.await_args_list:
            self.assertEqual(call.args, self.send.await_args_list[0].args)

    async def test_invalid_answers_are_rejected_without_exposing_text(self) -> None:
        client = self.client()
        log = io.StringIO()
        logger = logging.getLogger("translate_game")
        handler = logging.StreamHandler(log)
        logger.addHandler(handler)
        self.addCleanup(logger.removeHandler, handler)
        broken = (RuntimeError("The provider response is too large"),)
        shapes = (None, "ab", {"error": "private"}, ["a"], ["a", "b", "c"], ["a", 3])
        for bad in (*shapes, *broken):
            self.send.side_effect = [bad, bad]
            with self.subTest(bad=bad):
                with self.assertRaises(TranslationError) as error:
                    await client.translate_texts(["private", "Open"], "it")
                self.assertEqual(
                    str(error.exception),
                    "Google Translate (free) gave an unexpected answer. It may have changed.",
                )
        self.assertNotIn("private", log.getvalue())

    async def test_one_odd_answer_is_asked_again_once(self) -> None:
        self.send.side_effect = [{"error": "private"}, ["Apri"]]
        self.assertEqual(await self.client().translate_texts(["Open"], "it"), ["Apri"])
        self.assertEqual(self.send.await_count, 2)

    async def test_what_google_has_no_words_for_stays_as_it_was(self) -> None:
        self.send.side_effect = [["Apri", " ", "\ud800"]]
        self.assertEqual(
            await self.client().translate_texts(["Open", "[69", "©"], "it"), ["Apri", "[69", "©"]
        )
        self.send.assert_awaited_once()

    async def test_a_sentence_without_an_answer_is_asked_again_once(self) -> None:
        self.send.side_effect = [["Apri", " "], ["Apri", "Quando torno?"], [""], None]
        client = self.client()
        found = await client.translate_texts(["Open", "When can I return?"], "it")
        self.assertEqual(found, ["Apri", "Quando torno?"])
        self.assertEqual(await client.translate_texts(["Who is there?"], "it"), ["Who is there?"])
        self.assertEqual(self.send.await_count, 4)

    async def test_a_second_answer_keeps_what_the_first_one_had(self) -> None:
        self.send.side_effect = [["Apri", ""], ["", "Quando torno?"], [""], ["Non aprire."]]
        client = self.client()
        found = await client.translate_texts(["Open", "When can I return?"], "it")
        self.assertEqual(found, ["Apri", "Quando torno?"])
        # A sentence without spaces is a sentence too.
        self.assertEqual(
            await client.translate_texts(["请不要打开门。"], "it", "zh-Hans"), ["Non aprire."]
        )

    async def test_an_answer_that_is_not_json_is_not_a_lost_connection(self) -> None:
        self.send.side_effect = partial(_request, timeout=5)
        for raw in (b"<html>", b"", b"[1", b"\xff\xfe", b"[" * 200_000, b"[" + b"1" * 5000 + b"]"):
            with (
                self.subTest(raw=raw[:9]),
                patch("translate_game.providers._Exchange.send", return_value=raw),
                self.assertRaises(TranslationError) as error,
            ):
                await self.client().translate_texts(["private"], "it")
            self.assertIn("unexpected answer", str(error.exception))

    async def test_connection_loss_does_not_start_a_pause_or_retry(self) -> None:
        client = self.client()
        self.send.side_effect = [ConnectionResetError("private"), ["Apri"]]
        with self.assertRaises(TranslationError) as error:
            await client.translate_texts(["private"], "it")
        self.assertNotIn("private", str(error.exception))
        self.assertNotIn("refusing", str(error.exception))
        self.send.assert_awaited_once()
        self.assertEqual(await client.translate_texts(["Open"], "it"), ["Apri"])

    async def test_automatic_reading_goes_on_after_a_refusal(self) -> None:
        asyncio.get_running_loop().slow_callback_duration = float("inf")  # The clock jumps.
        clock = Clock()
        self.enterContext(patch("time.monotonic", clock))
        scene = await self.scene()
        line = {"text": "New game", "box": [0.1, 0.1, 0.7, 0.04]}
        self.send.side_effect = HTTPError(URL, 429, "private", Message(), None)

        async def read() -> None:
            scene.page([line], [0, 0, 1, 1])
            await settled(scene.blocks)

        await read()
        await read()
        self.assertEqual(self.send.await_count, 1)
        self.assertEqual(scene.info()["blocks"], [])
        self.assertIn("Trying again in 1 min.", scene.message("Translation active"))
        clock.advance(16)
        await read()
        self.assertEqual(self.send.await_count, 1)
        self.send.side_effect = [["Nuova partita"]]
        clock.advance(60)
        await read()
        self.assertEqual(self.send.await_count, 2)
        self.assertEqual(scene.info()["blocks"][0]["text"], "Nuova partita")
        self.assertNotIn("refusing", scene.message("Translation active"))

    async def test_an_unexpected_answer_is_not_asked_again_line_by_line(self) -> None:
        scene = await self.scene()
        self.send.side_effect = RuntimeError("The provider response is too large")
        boxes = ([0.1, 0.1, 0.7, 0.04], [0.1, 0.4, 0.7, 0.04])
        rows = [
            {"text": text, "box": box}
            for text, box in zip(("New game", "Load game"), boxes, strict=True)
        ]
        scene.page(rows, [0, 0, 1, 1], snapshot=True)
        await settled(scene.blocks)
        self.assertEqual(self.send.await_count, 2)
        self.assertIn("unexpected answer", scene.message(""))

    async def test_long_paragraphs_of_a_page_travel_together(self) -> None:
        scene = await self.scene()
        words = [f"{first}{last}" for first in ("mo", "ra", "ti") for last in ascii_lowercase * 3]
        texts = [f"{name} {' '.join(words)}." for name in ("First", "Second", "Third", "Fourth")]
        # More than the limit of the Cloud API and less than the one of this service.
        self.assertTrue(3200 < sum(map(len, texts)) <= 4000, sum(map(len, texts)))

        def answer(url: str, headers: dict[str, str], body: bytes, *, timeout: float) -> list[str]:
            return [f"it {text}" for _, text in form(body)]

        self.send.side_effect = answer
        rows = [
            {"text": text, "box": [0.1, 0.1 + i * 0.2, 0.8, 0.04]} for i, text in enumerate(texts)
        ]
        scene.page(rows, [0, 0, 1, 1], snapshot=True)
        await settled(scene.blocks)
        self.assertEqual(self.send.await_count, 1)
        self.assertEqual(len(scene.info()["blocks"]), 4)

    async def test_the_minutes_left_are_counted_without_a_new_request(self) -> None:
        asyncio.get_running_loop().slow_callback_duration = float("inf")
        clock = Clock()
        self.enterContext(patch("time.monotonic", clock))
        scene = await self.scene()
        self.send.side_effect = HTTPError(URL, 429, "", Message(), None)
        for minutes in (1, 2):
            self.page(scene, "New game")
            await settled(scene.blocks)
            self.assertIn(f"again in {minutes} min.", scene.message(""))
            if minutes == 1:
                clock.advance(60)
        scene.pause()  # The panel opens.
        self.assertIn("again in 2 min.", scene.message(""))
        clock.advance(61)
        self.assertIn("again in 1 min.", scene.message(""))
        clock.advance(60)
        self.assertEqual(scene.message(""), "")
        self.assertNotIn("refusal", scene.info())
        self.assertEqual(self.send.await_count, 2)

    async def test_context_model_checks_the_translated_dialogue(self) -> None:
        gemini = {"provider": "gemini", "model": "test", "token": "synthetic"}
        scene = await self.scene(analysis=gemini, story=["context"])
        self.send.return_value = ["Il cancello è aperto."]
        with patch.object(
            Remote, "generate", return_value='{"translations":{"0":"Il cancello è chiuso."}}'
        ) as check:
            self.page(scene, "The gate is closed.")
            async with asyncio.timeout(3):
                await settled(scene.blocks)
                while scene.roles.checking:
                    await asyncio.sleep(0.001)
            check.assert_awaited_once()
            self.assertEqual(scene.info()["blocks"][0]["text"], "Il cancello è chiuso.")

    async def test_cached_lines_survive_restarts_but_never_cross_google_services(self) -> None:
        folder = self.enterContext(tempfile.TemporaryDirectory())
        bridge = Bridge(Path(folder), Path("unused"))
        self.addAsyncCleanup(bridge.close)
        profile = {"profile": "steam:test", "target": "it"}
        start = {**profile, "cmd": "start", "model": "hy-mt3", "offline": True}
        self.send.side_effect = [["Continua"], reply("Riprendi")]
        await bridge.handle({**profile, "cmd": "cache", "limit": 500})
        for config, expected in (
            (FREE_CONFIG, "Continua"),
            (CONFIG, "Riprendi"),
            (FREE_CONFIG, "Continua"),
        ):
            result = await bridge.handle({**start, "ai": config})
            self.assertTrue(result["ok"], result)
            assert bridge.scene is not None
            self.page(bridge.scene, "Continue")
            await settled(bridge.scene.blocks)
            self.assertEqual(bridge.scene.info()["blocks"][0]["text"], expected)
            await bridge.handle({"cmd": "stop"})
        self.assertEqual(self.send.await_count, 2)
