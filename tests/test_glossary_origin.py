"""Terms added by the model stay distinct from the user's rules, through both public adapters."""

import asyncio
import hashlib
import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from typing import Any
from unittest import mock

from desktop.bridge import Bridge
from main import Plugin

GAME, OTHER_GAME, NO_PROFILE = 620, 400, 0
TIMEOUT = 5  # Only bounds a failing test.
CLAUDE = {"provider": "claude", "model": "sample", "token": "synthetic", "base": ""}
AI = {
    "translation": CLAUDE,
    "analysis": {"provider": "joint", "model": ""},
    "consent": True,
    "story": ["suggest", "autoAdd"],
}
SETTINGS = {"source": "en", "target": "it", "model": "hy-mt3", "band": "bottom"}
Rules = dict[str, str]


class Shared:
    """Keeps the common cases from being collected without an adapter."""

    class OriginTest(unittest.IsolatedAsyncioTestCase):
        flat: Path  # The dictionary of GAME that older versions read and write.

        async def asyncSetUp(self) -> None:
            temp = TemporaryDirectory()
            self.addCleanup(temp.cleanup)
            self.root = Path(temp.name)
            generate = mock.patch("translate_game.providers.Remote.generate")
            self.generate = generate.start()
            self.addCleanup(generate.stop)
            await self.open()

        async def open(self) -> None:
            """Open the adapter on the same folder, as after a restart."""
            raise NotImplementedError

        async def session(self, line: str, shown: str, app: int) -> dict[str, Any]:
            """Translate one line, then stop and return the reply to the stop."""
            raise NotImplementedError

        async def profile(self, app: int = GAME, target: str = "it") -> dict[str, Any]:
            raise NotImplementedError

        async def save(self, rules: Rules, **automatic: Any) -> bool:
            raise NotImplementedError

        async def learn(self, terms: Rules, app: int = GAME) -> dict[str, Any]:
            """The line contains only the given terms. The model also suggests an absent one."""
            shown = " e ".join(terms.values())
            answer = {"translation": shown, "suggestions": {**terms, "Moon": "Luna"}}
            self.generate.return_value = json.dumps(answer)
            return await self.session(f"Go to {' and '.join(terms)}.", shown, app)

        async def assert_profile(self, rules: Rules, automatic: list[str]) -> None:
            profile = await self.profile()
            self.assertEqual(profile["rules"], rules)
            self.assertCountEqual(profile.get("automatic", []), automatic)

        def files(self) -> dict[Path, str]:
            return {path: path.read_text() for path in self.root.rglob("*") if path.is_file()}

        async def test_model_terms_keep_their_origin_in_their_profile_and_language(self) -> None:
            await self.save({"Guild": "Gilda"})
            await self.learn({"Vale": "Valle"})
            await self.open()
            await self.assert_profile({"Guild": "Gilda", "Vale": "Valle"}, ["Vale"])
            for app, target in ((OTHER_GAME, "it"), (GAME, "fr")):
                other = await self.profile(app, target)
                self.assertEqual((other["rules"], other.get("automatic", [])), ({}, []))

        async def test_new_model_terms_leave_the_other_origins_unchanged(self) -> None:
            await self.learn({"Vale": "Valle", "Keep": "Rocca"})
            rules = {"Vale": "Valle", "Keep": "Rocca"}
            self.assertTrue(await self.save(rules, automatic=["Vale"]))
            await self.learn({"Crypt": "Cripta"})
            await self.assert_profile({**rules, "Crypt": "Cripta"}, ["Vale", "Crypt"])

        async def test_only_untouched_model_terms_can_stay_automatic(self) -> None:
            await self.learn({"Vale": "Valle", "Keep": "Rocca", "Crypt": "Cripta"})
            # Edited translation, renamed term, untouched term, new term of the user.
            rules = {"Vale": "Conca", "Old Keep": "Rocca", "Crypt": "Cripta", "Sword": "Spada"}
            self.assertTrue(await self.save(rules, automatic=["Keep", *rules]))
            await self.open()
            await self.assert_profile(rules, ["Crypt"])

        async def test_a_confirmed_or_plainly_saved_term_stays_a_user_rule(self) -> None:
            rules = {"Vale": "Valle", "Crypt": "Cripta"}
            await self.learn(rules)
            self.assertTrue(await self.save(rules, automatic=["Crypt"]))
            self.assertTrue(await self.save(rules, automatic=["Vale", "Crypt"]))
            await self.assert_profile(rules, ["Crypt"])
            self.assertTrue(await self.save(rules))  # Clients that do not know the origin.
            self.assertTrue(await self.save(rules, automatic=["Vale", "Crypt"]))
            await self.assert_profile(rules, [])

        async def test_malformed_origin_is_refused_without_changes(self) -> None:
            rules = {"Vale": "Valle"}
            await self.learn(rules)
            for automatic in ("Vale", {"Vale": True}, [1], [["Vale"]], True):
                with self.subTest(automatic=automatic):
                    self.assertFalse(await self.save({"Vale": "Conca"}, automatic=automatic))
                    await self.assert_profile(rules, ["Vale"])

        async def test_user_change_before_a_model_reply_takes_priority(self) -> None:
            await self.save({})
            user = {"Vale": "Conca"}

            def edit(*args: object, **kwargs: object) -> str:
                self.flat.write_text(json.dumps(user))
                return str(self.generate.return_value)

            self.generate.side_effect = edit
            reply = await self.learn({"Vale": "Valle"})
            await self.assert_profile(user, [])
            if reply:  # Decky stop has no payload.
                self.assertEqual(reply["rules"], user)
                self.assertFalse(reply.get("automatic"))

        async def test_reinserting_a_deleted_term_does_not_restore_model_ownership(self) -> None:
            rules = {"Vale": "Valle"}
            await self.learn(rules)
            self.assertTrue(await self.save({}, automatic=[]))
            self.assertTrue(await self.save(rules, automatic=["Vale"]))
            await self.assert_profile(rules, [])

        async def test_failed_edit_preserves_the_previous_rules_and_origin(self) -> None:
            rules = {"Vale": "Valle"}
            await self.learn(rules)
            replace = Path.replace

            def fail_write(path: Path, destination: Path) -> Path:
                if destination == self.flat:
                    raise OSError("Unwritable dictionary")
                return replace(path, destination)

            with mock.patch.object(Path, "replace", fail_write):
                self.assertFalse(await self.save({"Vale": "Conca"}, automatic=[]))
            await self.open()
            await self.assert_profile(rules, ["Vale"])

        async def test_user_can_replace_unreadable_rules_without_reviving_old_origins(self) -> None:
            rules = {"Vale": "Valle"}
            await self.learn(rules)
            self.flat.write_text("[")
            self.assertTrue(await self.save(rules, automatic=["Vale"]))
            await self.assert_profile(rules, [])

        async def test_unverifiable_origin_protects_the_rules_as_user_rules(self) -> None:
            rules = {"Vale": "Valle", "Crypt": "Cripta"}
            await self.learn(rules)
            await self.assert_profile(rules, ["Vale", "Crypt"])
            saved = self.files()
            original = saved.pop(self.flat)
            self.assertEqual(json.loads(original), rules)
            changed = {**rules, "Vale": "Conca"}
            self.flat.write_text(json.dumps(changed))
            await self.assert_profile(changed, ["Crypt"])
            self.flat.write_text(original)
            for damaged in ("", "[", "null", "3", '{"Vale": 1}'):
                with self.subTest(damaged=damaged):
                    for path in saved:
                        path.write_text(damaged)
                    before = self.files()
                    await self.assert_profile(rules, [])
                    self.assertEqual(self.files(), before)


class MacOriginTest(Shared.OriginTest):
    async def open(self) -> None:
        folder = hashlib.sha256(f"Game {GAME}".encode()).hexdigest()
        self.flat = self.root / "profiles" / folder / "1-it.json"
        self.bridge = Bridge(self.root, self.root / "missing-server")
        self.addAsyncCleanup(self.bridge.close)

    async def send(self, cmd: str, app: int = GAME, **details: Any) -> dict[str, Any]:
        name = f"Game {app}" if app else ""
        return await self.bridge.handle({"cmd": cmd, "profile": name, "target": "it", **details})

    async def session(self, line: str, shown: str, app: int) -> dict[str, Any]:
        reply = await self.send("start", app, offline=True, model="hy-mt3", ai=AI)
        self.assertTrue(reply["ok"], reply)
        async with asyncio.timeout(TIMEOUT):
            while reply.get("text") != shown:
                await asyncio.sleep(0)
                reply = await self.send("feed", text=line)
        return await self.send("stop")

    async def profile(self, app: int = GAME, target: str = "it") -> dict[str, Any]:
        return await self.send("profile", app, target=target)

    async def save(self, rules: Rules, **automatic: Any) -> bool:
        return (await self.send("save", rules=rules, **automatic))["ok"] is True

    async def sample(self, term: str) -> str:
        self.generate.return_value = json.dumps({"translation": term, "suggestions": {term: term}})
        async with asyncio.timeout(TIMEOUT):
            while True:
                reply = await self.send("feed", text=f"Find {term}.")
                self.assertTrue(reply["ok"], reply)
                if reply.get("text") == term:
                    return str(reply["message"])
                await asyncio.sleep(0)

    async def test_stop_sees_edits_after_the_last_addition(self) -> None:
        await self.send("start", offline=True, model="hy-mt3", ai=AI)
        await self.sample("Vale")
        self.flat.write_text('{"Vale":"Conca"}')
        reply = await self.send("stop")
        self.assertEqual(reply["rules"], {"Vale": "Conca"})
        self.assertFalse(reply.get("automatic"))

    async def test_a_later_addition_does_not_restore_deleted_terms(self) -> None:
        await self.send("start", offline=True, model="hy-mt3", ai=AI)
        await self.sample("Vale")
        self.flat.write_text("{}")
        await self.sample("Crypt")
        await self.assert_profile({"Crypt": "Crypt"}, ["Crypt"])

    async def test_a_new_term_does_not_repeat_the_translations_on_screen(self) -> None:
        await self.send("start", offline=True, model="hy-mt3", ai=AI)
        await self.sample("Vale")
        await self.sample("Crypt")
        requests = self.generate.call_count
        await self.sample("Vale")
        self.assertEqual(self.generate.call_count, requests)

    async def test_damaged_glossary_does_not_end_the_session(self) -> None:
        await self.save({})
        await self.send("start", offline=True, model="hy-mt3", ai=AI)
        self.flat.write_text("[" * 200_000)
        self.assertIn("only in memory", await self.sample("Vale"))

    async def test_successful_retry_clears_the_temporary_glossary_warning(self) -> None:
        await self.send("start", offline=True, model="hy-mt3", ai=AI)
        with mock.patch("translate_game.glossary.save_private", side_effect=OSError):
            self.assertIn("only in memory", await self.sample("Vale"))
        self.assertNotIn("only in memory", await self.sample("Crypt"))
        await self.send("stop")
        await self.assert_profile({"Vale": "Vale", "Crypt": "Crypt"}, ["Vale", "Crypt"])

    async def test_stop_never_returns_a_duplicate_of_a_user_rule_with_a_ligature(self) -> None:
        await self.save({"Fire": "Fuoco"})
        reply = await self.learn({"ﬁre": "Incendio"})
        self.assertNotIn("ﬁre", reply.get("rules", {}))
        await self.assert_profile({"Fire": "Fuoco"}, [])

    async def test_stop_tells_the_origin_even_without_a_profile_to_save(self) -> None:
        for app in (GAME, NO_PROFILE):
            with self.subTest(app=app):
                before = self.files()
                reply = await self.learn({"Vale": "Valle"}, app)
                self.assertEqual(reply["rules"], {"Vale": "Valle"})
                self.assertEqual(reply.get("automatic"), ["Vale"])
                self.assertEqual(self.files() == before, app == NO_PROFILE)


class DeckyOriginTest(Shared.OriginTest):
    glossary: int | None = None

    async def open(self) -> None:
        self.line = ""
        self.flat = self.root / "glossary" / f"{GAME}-it.json"
        paths = SimpleNamespace(server=None, model=None, ocr=Path("/ocr"), data=Path("/eng"))
        for patch in (
            mock.patch.dict(os.environ, DECKY_PLUGIN_SETTINGS_DIR=str(self.root)),
            mock.patch("main.Assets.prepare", return_value=paths),
            mock.patch("translate_game.supervisor.Capture", return_value=mock.AsyncMock()),
            mock.patch("translate_game.supervisor.recognize", self.recognize),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.plugin = Plugin()
        await self.plugin._main()
        self.addAsyncCleanup(self.plugin._unload)

    async def recognize(self, *_: object, **__: object) -> str:
        await asyncio.sleep(0.001)
        return self.line

    async def session(self, line: str, shown: str, app: int) -> dict[str, Any]:
        self.line = line
        config = {**SETTINGS, "position": "top", "delay": 0, "ai": AI}
        if self.glossary is not None:
            config["glossary"] = self.glossary
        status = await self.plugin.start(app, True, config)
        async with asyncio.timeout(TIMEOUT):
            while status["text"] != shown:
                self.assertTrue(status["active"], status)
                await asyncio.sleep(0.005)
                status = await self.plugin.heartbeat(app, False)
        await self.plugin.stop()
        return {}

    async def profile(self, app: int = GAME, target: str = "it") -> dict[str, Any]:
        return dict(await self.plugin.profile(app, target, self.glossary))

    async def save(self, rules: Rules, **automatic: Any) -> bool:
        return await self.plugin.save_rules(GAME, "it", rules, **automatic)

    async def test_origin_follows_the_glossary_chosen_from_another_game(self) -> None:
        self.glossary = OTHER_GAME
        await self.learn({"Vale": "Valle"})
        await self.assert_profile({"Vale": "Valle"}, ["Vale"])
        self.glossary = None
        await self.assert_profile({"Vale": "Valle"}, ["Vale"])  # The choice stays.
        self.glossary = GAME
        await self.assert_profile({}, [])
