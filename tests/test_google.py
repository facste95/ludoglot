"""Translation-only service, exercised through the shared session with no network."""

import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

from translate_game.assets import Paths
from translate_game.catalog import TARGETS
from translate_game.preferences import recall, remember
from translate_game.providers import Remote, TranslationError
from translate_game.roles import Roles
from translate_game.runtime import LocalRuntime
from translate_game.scene import Scene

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
        scene = Scene(roles, None, None)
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
            roles = Roles(CONFIG, "", name, {})
            self.addAsyncCleanup(roles.close)
            await roles.start(PATHS)
            send = self.send
            send.return_value = reply("L'asta < 5")
            self.assertEqual(await roles.translate("Auction < 5"), "L'asta < 5")
            self.assertEqual(send.await_args_list[-1].args[2]["target"], code)

    async def test_provider_limits_and_order(self) -> None:
        client = Remote("google", "fake")
        send = self.send
        send.side_effect = [reply(*["ok"] * 128), reply("last")]
        self.assertEqual(await client.models(), ["nmt"])
        with self.assertRaises(ValueError):
            await client.generate("nmt", "Analyze", b"png")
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
        scene = Scene(roles, None, None)
        self.addAsyncCleanup(scene.close)
        send = self.send
        send.side_effect = RuntimeError("private")
        scene.page(
            [
                {"text": "Open", "box": [0, 0, 0.2, 0.04]},
                {"text": "Close", "box": [0, 0.5, 0.2, 0.04]},
            ],
            [0, 0, 1, 1],
            lambda: b"",
            snapshot=True,
        )
        await scene.blocks.wait_for_labels()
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
            {"deep": True, "imageConsent": True, "layout": GOOGLE},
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
