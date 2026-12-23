"""Learn a screen once from a scripted model, then follow it without any request."""

import asyncio
import json
import unittest
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest.mock import patch

from translate_game.assets import Paths
from translate_game.layout import MAX_FAILURES, Layouts, checked_screens, fit, read_screens, units
from translate_game.layout import learned as learned_screen
from translate_game.providers import Remote, TranslationError
from translate_game.roles import Roles
from translate_game.scene import Scene

Line = dict[str, Any]
STEP = 0.026
WINDOW = [0.0, 0.0, 1.0, 1.0]


def lines(*texts: str, left: float = 0.7, top: float = 0.4, step: float = STEP) -> list[Line]:
    return [
        {"text": text, "box": [left, top + i * step, len(text) * 0.006, 0.02]}
        for i, text in enumerate(texts)
    ]


STATUS = lines("HEALTH POINTS", left=0.03, top=0.93)
SPEECH = lines("The harbour has been closed since the", "strike began. Nobody goes in, and the")
REPLIES = lines("Ask about the strike", "Leave the harbour", top=0.5, step=0.05)
SCREEN = [*STATUS, *SPEECH, *REPLIES]
ANSWER: dict[str, Any] = {
    "zones": [
        {"role": "hud", "unit": "ignore", "align": "left", "groups": [[0]]},
        {"role": "dialogue", "unit": "paragraph", "align": "left", "groups": [[1, 2]]},
        {"role": "choice", "unit": "paragraph", "align": "left", "groups": [[3], [4]]},
    ]
}
REPLY = "Here it is:\n```json\n" + json.dumps(ANSWER) + "\n```"
MENU = lines("Continue", "New game", "Load game", "Options", left=0.05)


def learned(reply: str, screen: list[Line]) -> list[Line]:
    zones: list[Line] = learned_screen(reply, screen)["zones"]
    return zones


def texts(found: list[Line]) -> list[str]:
    return [unit["text"] for unit in found]


class LearnedLayoutTest(unittest.TestCase):
    def test_zero_width_label_cannot_enter_a_saved_layout(self) -> None:
        zone = {"unit": "line", "role": "menu", "align": "left", "box": [0.1, 0.4, 0, 0.1]}
        with self.assertRaises(ValueError):
            checked_screens([{"zones": [zone]}])

    def test_repeated_choice_roles_have_a_fallback(self) -> None:
        zone = {
            "unit": "paragraph",
            "role": "choice",
            "align": "left",
            "box": [0, 0, 1, 1],
            "parts": [{"role": "choice"}, {"role": "choice"}],
        }
        layout = checked_screens([{"zones": [zone]}])[0]["zones"]
        self.assertEqual(units(lines("Leave"), layout)[0]["role"], "choice")

    def test_groups_the_same_screen_and_ignores_its_status(self) -> None:
        layout = learned(REPLY, SCREEN)
        self.assertEqual(
            texts(units(SCREEN, layout)),
            [
                "The harbour has been closed since the strike began. Nobody goes in, and the",
                "Ask about the strike",
                "Leave the harbour",
            ],
        )

    def test_line_numbers_written_as_text_are_understood(self) -> None:
        zones = [
            {**zone, "groups": [[str(i) for i in group] for group in zone["groups"]]}
            for zone in ANSWER["zones"]
        ]
        self.assertEqual(learned(json.dumps({"zones": zones}), SCREEN), learned(REPLY, SCREEN))

    def test_follows_a_longer_dialogue_in_the_same_column(self) -> None:
        layout = learned(REPLY, SCREEN)
        speech = lines("You could try the gate, but the", "Union never sleeps and it has", top=0.2)
        other = [*STATUS, *speech, *lines("1. Try the gate", top=0.6)]
        self.assertGreater(fit(other, layout), 0.9)
        self.assertEqual(
            texts(units(other, layout)),
            ["You could try the gate, but the Union never sleeps and it has", "Try the gate"],
        )

    def test_does_not_fit_other_screens(self) -> None:
        layout = learned(REPLY, SCREEN)
        grid = [
            {"text": f"Rusty key {i}", "box": [0.05 + i % 4 * 0.24, 0.1 + i // 4 * 0.1, 0.1, 0.02]}
            for i in range(12)
        ]
        for name, screen in {"menu": MENU, "inventory": grid, "nothing": []}.items():
            with self.subTest(name):
                self.assertLess(fit(screen, layout), 0.5)

    def test_text_outside_the_zones_is_still_translated(self) -> None:
        extra = lines("Quest updated", left=0.1, top=0.1)
        self.assertIn("Quest updated", texts(units([*SCREEN, *extra], learned(REPLY, SCREEN))))

    def test_long_translations_can_use_the_whole_column(self) -> None:
        found = units(SCREEN, learned(REPLY, SCREEN))
        edges = {round(unit["box"][0] + unit["box"][2], 6) for unit in found}
        self.assertEqual(len(edges), 1)

    def test_unusable_answers_are_refused(self) -> None:
        for name, reply in {
            "prose": "I cannot help with that.",
            "no zones": "{}",
            "only status": json.dumps({"zones": [ANSWER["zones"][0]]}),
            "unknown lines": '{"zones":[{"unit":"line","groups":[[90,"x",true]]}]}',
            "most text missing": '{"zones":[{"unit":"line","groups":[[3]]}]}',
        }.items():
            with self.subTest(name), self.assertRaises(ValueError):
                learned(reply, SCREEN)


class LayoutsTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "profile" / "layout.json"
        self.requests: list[tuple[str, bytes]] = []
        self.reply = REPLY

    async def ask(self, instruction: str, image: bytes) -> str:
        self.requests.append((instruction, image))
        return self.reply

    def layouts(self) -> Layouts:
        layouts = Layouts(self.ask, self.path)
        self.addAsyncCleanup(layouts.close)
        return layouts

    async def learn(self, layouts: Layouts, screen: list[Line]) -> None:
        layouts.units(screen)
        layouts.learn(screen, b"image", lambda: None)
        while layouts.state == "learning":
            await asyncio.sleep(0)

    async def test_cancelled_layout_cannot_be_saved_by_a_late_answer(self) -> None:
        started = asyncio.Event()
        applied = asyncio.Event()

        async def late(_: str, image: bytes) -> str:
            started.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                return REPLY
            raise AssertionError

        layouts = Layouts(late, self.path)
        layouts.learn(SCREEN, b"picture", applied.set)
        await asyncio.wait_for(started.wait(), 5)
        await layouts.close()
        self.assertFalse(applied.is_set())
        self.assertFalse(self.path.exists())

    async def test_a_learned_screen_needs_no_other_request_even_in_a_new_session(self) -> None:
        layouts = self.layouts()
        self.assertIsNone(layouts.units(SCREEN))
        self.assertTrue(layouts.wanted)
        await self.learn(layouts, SCREEN)
        self.assertEqual((layouts.state, layouts.count), ("ready", 1))
        saved = self.path.read_text()
        self.assertNotIn("harbour", saved)
        self.assertNotIn("HEALTH", saved)
        again = self.layouts()
        self.assertEqual(again.units(SCREEN), layouts.units(SCREEN))
        self.assertFalse(again.wanted)
        self.assertEqual(len(self.requests), 1)

    async def test_a_new_kind_of_screen_is_added_and_a_repeated_request_replaces(self) -> None:
        layouts = self.layouts()
        await self.learn(layouts, SCREEN)
        self.reply = json.dumps(
            {"zones": [{"role": "menu", "unit": "line", "groups": [[0], [1], [2], [3]]}]}
        )
        await self.learn(layouts, MENU)
        self.assertEqual(layouts.count, 2)
        layouts.request()
        await self.learn(layouts, MENU)
        self.assertEqual((layouts.count, len(self.requests)), (2, 3))

    async def test_repeated_failures_stop_spending_requests_until_asked(self) -> None:
        self.reply = "no"
        layouts = self.layouts()
        for _ in range(MAX_FAILURES + 2):
            await self.learn(layouts, SCREEN)
        self.assertEqual((len(self.requests), layouts.state), (MAX_FAILURES, "failed"))
        self.assertTrue(layouts.warning)
        self.reply = REPLY
        layouts.request()
        await self.learn(layouts, SCREEN)
        self.assertEqual((layouts.state, layouts.warning), ("ready", ""))

    def test_a_damaged_file_is_ignored(self) -> None:
        self.path.parent.mkdir()
        for content in ("", "[]", '{"layouts":[[{"box":[0,0,2,1]}]]}', '{"layouts":3}'):
            self.path.write_text(content)
            self.assertEqual(read_screens(self.path), [])


class DeepSceneTest(unittest.IsolatedAsyncioTestCase):
    """The whole path of one command, from the lines to the overlay."""

    async def scene(self, answer: Callable[[str, bytes | None], str]) -> Scene:
        service = {"provider": "claude", "model": "test", "token": "fake"}
        config = {
            "translation": service,
            "analysis": {"provider": "off", "model": ""},
            "layout": {**service, "model": "vision"},
            "deep": True,
            "consent": True,
            "imageConsent": True,
            "display": "replace",
        }

        async def generate(_: str, instruction: str, image: bytes | None = None) -> str:
            await asyncio.sleep(0)
            return answer(instruction, image)

        patcher = patch.object(Remote, "generate", side_effect=generate)
        patcher.start()
        self.addCleanup(patcher.stop)
        roles = Roles(config, "", "Italian", {})
        await roles.start(Paths(None, None, Path(), Path()))
        self.addAsyncCleanup(roles.close)
        scene = Scene(roles, None, None, together=False)
        self.addAsyncCleanup(scene.close)
        return scene

    async def settle(self, scene: Scene) -> None:
        for _ in range(50):
            await scene.blocks.wait_for_labels()
            await asyncio.sleep(0)

    async def test_the_first_command_translates_at_once_and_regroups_when_learned(self) -> None:
        images = []

        def answer(instruction: str, image: bytes | None) -> str:
            if image:
                images.append(image)
                return REPLY
            return instruction.rsplit("\n\n", 1)[-1].upper()

        scene = await self.scene(answer)
        scene.page(SCREEN, WINDOW, lambda: b"", snapshot=True)
        self.assertTrue(scene.info()["picture"])
        await self.settle(scene)
        self.assertIn("HEALTH POINTS", texts(scene.info()["blocks"]))
        scene.learn(b"picture")
        await self.settle(scene)
        info = scene.info()
        self.assertEqual(images, [b"picture"])
        self.assertEqual(
            info["layout"], {"state": "ready", "count": 1, "screen": "Screen 1", "skip": False}
        )
        self.assertFalse(info["picture"])
        self.assertNotIn("HEALTH POINTS", texts(info["blocks"]))
        self.assertEqual(info["blocks"][0]["style"]["align"], "left")
        self.assertGreater(info["blocks"][0]["room"], info["blocks"][0]["box"][3])
        scene.pause()
        scene.page(SCREEN, WINDOW, lambda: self.fail("already learned"), snapshot=True)
        self.assertEqual(len(scene.info()["blocks"]), 3)

    async def test_regrouping_is_not_a_command_to_retry_a_refused_page(self) -> None:
        calls = 0

        def answer(instruction: str, image: bytes | None) -> str:
            nonlocal calls
            if image:
                return json.dumps({"zones": [{"unit": "line", "groups": [[0], [1], [2], [3]]}]})
            calls += 1
            raise TranslationError("Refused")

        scene = await self.scene(answer)
        scene.page(MENU, WINDOW, lambda: b"", snapshot=True)
        await self.settle(scene)
        self.assertEqual(calls, 1)
        scene.learn(b"picture")
        await self.settle(scene)
        self.assertEqual(scene.info()["layout"]["state"], "ready")
        self.assertEqual(calls, 1)

    async def test_a_model_without_vision_still_learns_from_the_lines(self) -> None:
        def answer(instruction: str, image: bytes | None) -> str:
            if image:
                raise RuntimeError("The provider rejected the request (HTTP 400)")
            return REPLY if "OCR" in instruction else "Testo"

        scene = await self.scene(answer)
        scene.page(SCREEN, WINDOW, lambda: b"picture", snapshot=True)
        await self.settle(scene)
        self.assertEqual(scene.info()["layout"]["state"], "ready")

    async def test_the_same_page_is_recognized_despite_small_reading_errors(self) -> None:
        scene = await self.scene(lambda *_: "Testo")
        scene.page(SCREEN, WINDOW, lambda: b"", snapshot=True)
        noisy = [{**row, "text": row["text"].replace("harbour", "harb0ur")} for row in SCREEN]
        self.assertTrue(scene.unchanged(noisy, WINDOW))
        self.assertTrue(scene.unchanged([], WINDOW))
        self.assertFalse(scene.unchanged([*SCREEN, *lines("Who are you?", top=0.7)], WINDOW))
        scene.layouts.request()
        self.assertFalse(scene.unchanged(SCREEN, WINDOW))

    async def test_a_service_receives_the_dialogue_that_left_the_screen(self) -> None:
        asked = []

        def answer(instruction: str, image: bytes | None) -> str:
            asked.append(instruction)
            return '{"translations":{"0":"uno","1":"due"}}'

        scene = await self.scene(answer)
        first = lines("RUBY — I drove the lorry here in March.", "KIM — And who paid you for it?")
        second = lines(
            "RUBY — The Union paid for all of it.", "KIM — Then you must have a receipt."
        )
        for screen in (first, second):
            scene.page(screen, WINDOW, lambda: b"", snapshot=True)
            await self.settle(scene)
            self.assertEqual(texts(scene.info()["blocks"]), ["RUBY — uno", "KIM — due"])
            scene.pause()
        self.assertNotIn("previous_dialogue", asked[0])
        self.assertIn("previous_dialogue", asked[1])
        self.assertIn("I drove the lorry", asked[1])
