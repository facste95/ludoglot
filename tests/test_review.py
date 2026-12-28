"""The context model checks the dialogue of a translator that cannot read its notes."""

import asyncio
import json
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import Mock, patch

from support import settled
from translate_game import roles as roles_module
from translate_game import scene as scene_module
from translate_game.assets import Paths
from translate_game.roles import Roles
from translate_game.runtime import LocalRuntime
from translate_game.scene import Scene

PATHS = Paths(Path("/llama-server"), Path("/model.gguf"), Path("/tesseract"), Path("/eng"))
AREA = [0.0, 0.0, 1.0, 1.0]
CASE = "Would you say this is a *mysterious* case?"
GUARD = "The deceased is a security guard for a corporation."
RIGHT = "Diresti che questo è un caso *misterioso*?"


def rows(*texts: str) -> list[dict[str, Any]]:
    return [{"text": t, "box": [0.1, 0.1 + 0.2 * i, 0.7, 0.04]} for i, t in enumerate(texts)]


class ReviewTest(unittest.IsolatedAsyncioTestCase):
    async def scene(
        self,
        story: list[str] | None = None,
        rules: dict[str, str] | None = None,
        automatic: tuple[str, ...] = (),
        wait: int = 0,
    ) -> Scene:
        hy = {"provider": "local", "model": "hy-mt3"}
        gemini = {"provider": "gemini", "model": "gemini-model", "token": "key"}
        config = {
            "translation": hy,
            "analysis": gemini,
            "consent": True,
            "display": "replace",
            "story": story or ["context"],
            "timing": {"ocr": [250, 4], "translation": [0, 60], "analysis": [wait, 60]},
        }
        roles = Roles(config, "hy-mt3", "Italian", rules or {}, automatic)
        self.addAsyncCleanup(roles.close)
        with patch.object(LocalRuntime, "start"):
            await roles.start(PATHS)
        self.requests: list[dict[str, Any]] = []
        self.answers: dict[str, str] = {}
        self.error: Exception | None = None
        self.gate = asyncio.Event()
        self.gate.set()
        self.terms: dict[str, dict[str, str]] = {}

        async def translate(text: str, _: str, terms: Any, *rest: Any) -> str:
            self.terms[text] = dict(terms or {})
            return f"it:{text}"

        async def generate(_: str, instruction: str) -> str:
            data = json.loads(instruction.rpartition("\nInput: ")[2])
            self.requests.append(data)
            await self.gate.wait()
            if self.error:
                raise self.error
            better = {k: v for k, t in data["source"].items() if (v := self.answers.get(t))}
            return json.dumps({"translations": better, "summary": "Kim is here."})

        for target, name, effect in (
            (roles.runtimes["hy-mt3"], "translate", translate),
            (roles.analysis.remote, "generate", generate),
            (roles_module, "SETTLE", 0.001),
        ):
            patcher = (
                patch.object(target, name, effect)
                if name == "SETTLE"
                else patch.object(target, name, side_effect=effect)
            )
            patcher.start()
            self.addCleanup(patcher.stop)
        scene = Scene(roles, None, steady=True)
        self.addAsyncCleanup(scene.close)
        return scene

    async def read(self, scene: Scene, *texts: str) -> None:
        scene.page(rows(*texts), AREA, snapshot=True)
        await settled(scene.blocks)

    async def checked(self, scene: Scene) -> None:
        async with asyncio.timeout(2):
            while scene.roles.checking:
                await asyncio.sleep(0.001)

    def shown(self, scene: Scene) -> list[str]:
        return [block["text"] for block in scene.info()["blocks"]]

    async def test_the_page_shows_once_with_its_corrections(self) -> None:
        scene = await self.scene()
        self.answers = {CASE: RIGHT}
        self.gate.clear()
        await self.read(scene, f"YOU - {CASE}", GUARD, "Load game")
        async with asyncio.timeout(2):
            while not self.requests:
                await asyncio.sleep(0.001)
        self.assertTrue(scene.info()["review"]["active"])
        self.assertEqual(self.shown(scene), [])
        self.assertEqual(scene.info()["diag"]["phase"], "translating")
        self.gate.set()
        await self.checked(scene)
        self.assertEqual(self.shown(scene), [f"TU - {RIGHT}", f"it:{GUARD}", "it:Load game"])
        # One request for the page, with the speaker and without the labels.
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(self.requests[0]["source"], {"0": CASE, "1": GUARD})
        self.assertEqual(self.requests[0]["drafts"], {"0": f"it:{CASE}", "1": f"it:{GUARD}"})
        self.assertEqual(list(self.requests[0]["speakers"]), ["0"])
        review = {"active": False, "checked": 2, "corrected": 1}
        self.assertEqual(scene.info()["review"], review)
        # The next page brings the notes, and a text already checked is not sent again.
        await self.read(scene, f"YOU - {CASE}", "I do not think that it was an accident.")
        await self.checked(scene)
        self.assertEqual(self.requests[1]["notes"], "Kim is here.")
        self.assertEqual(len(self.requests[1]["source"]), 1)
        self.assertEqual(self.shown(scene)[0], f"TU - {RIGHT}")

    async def test_a_correction_that_loses_a_number_or_a_rule_is_not_shown(self) -> None:
        scene = await self.scene(rules={"Guild": "Gilda"})
        pay, guild = "You owe me 14 coins, my friend.", "The Guild will never forget your name."
        self.answers = {pay: "Mi devi 40 monete, amico.", guild: "La Lega non ti dimenticherà."}
        await self.read(scene, pay, guild)
        await self.checked(scene)
        self.assertEqual(
            self.shown(scene), [f"it:{pay}", "it:The Gilda it:will never forget your name."]
        )
        self.assertEqual((scene.roles.checked, scene.roles.corrected), (2, 0))

    async def test_a_failed_check_leaves_the_translation_and_says_why(self) -> None:
        scene = await self.scene()
        self.error = RuntimeError("private text")
        await self.read(scene, CASE)
        await self.checked(scene)
        self.assertEqual(self.shown(scene), [f"it:{CASE}"])
        self.assertIn("Analysis paused", scene.roles.warning)
        await self.read(scene, GUARD)
        await self.checked(scene)
        self.assertEqual(len(self.requests), 1)

    async def test_a_slow_check_does_not_keep_the_page_hidden_forever(self) -> None:
        scene = await self.scene()
        self.answers = {CASE: RIGHT}
        self.gate.clear()
        with patch.object(scene_module, "HOLD", 0.05):
            await self.read(scene, CASE)
            self.assertEqual(self.shown(scene), [])
            await asyncio.sleep(0.06)
            self.assertEqual(self.shown(scene), [f"it:{CASE}"])
        self.gate.set()
        await self.checked(scene)
        self.assertEqual(self.shown(scene), [RIGHT])

    async def test_an_automatic_page_stays_while_a_new_row_is_translated(self) -> None:
        scene = await self.scene()
        page = ["Load game", "Save game", "Options"]
        for _ in range(2):
            scene.page(rows(*page), AREA)
        await settled(scene.blocks)
        before = [f"it:{text}" for text in page]
        self.assertEqual(self.shown(scene), before)
        for _ in range(2):
            scene.page(rows(*page, "Credits"), AREA)
        self.assertEqual(self.shown(scene), before)
        await settled(scene.blocks)
        self.assertEqual(self.shown(scene), [*before, "it:Credits"])
        # Another page never keeps the translations of this one.
        for _ in range(2):
            scene.page(rows("Inventory", "Journal", "Map"), AREA)
        self.assertEqual(self.shown(scene), [])

    async def test_a_page_that_comes_back_is_checked_then(self) -> None:
        scene = await self.scene()
        self.answers = {CASE: RIGHT}
        self.gate.clear()
        await self.read(scene, CASE)
        scene.hide()
        scene.hidden = []
        self.gate.set()
        await self.read(scene, CASE)
        await self.checked(scene)
        self.assertEqual(self.shown(scene), [RIGHT])

    async def test_an_unchecked_draft_is_not_saved_for_another_day(self) -> None:
        scene = await self.scene()
        scene.blocks.memory = memory = Mock(failed=False)
        memory.read.return_value = {}
        saved: dict[str, str] = {}
        memory.save.side_effect = saved.update
        self.answers = {CASE: RIGHT}
        self.gate.clear()
        await self.read(scene, CASE, GUARD, "Load game")
        self.assertEqual(list(saved), ["Load game"])
        writes = memory.save.call_count
        self.gate.set()
        await self.checked(scene)
        self.assertEqual(saved[CASE], RIGHT)
        self.assertIn(GUARD, saved)
        self.assertEqual(memory.save.call_count, writes + 1, "the whole page at once")

    async def test_only_an_automatic_reading_waits_for_the_interval(self) -> None:
        scene = await self.scene(wait=60_000)
        await self.read(scene, CASE)
        await self.checked(scene)
        await self.read(scene, GUARD)
        await self.checked(scene)
        self.assertEqual(len(self.requests), 2)
        for _ in range(2):
            scene.page(rows("I have never seen that person before."), AREA)
        await settled(scene.blocks)
        await asyncio.sleep(0.05)
        self.assertEqual(len(self.requests), 2)
        self.assertTrue(scene.roles.checking)

    async def test_an_accepted_name_reaches_hy_mt3_only_where_it_is_a_name(self) -> None:
        rules = {"Ironkeep": "Roccaforte", "Reality": "Realtà"}
        scene = await self.scene(["suggest"], rules, automatic=tuple(rules))
        inside, start = "We must reach Ironkeep before night.", "Reality is not what it seems."
        await self.read(scene, inside, start)
        self.assertNotIn("Reality", self.terms[start])
        # The reply without the name is refused, and the text is translated again without it.
        run = scene.roles.runtimes["hy-mt3"]
        asked = [c.args[2] for c in run.translate.mock_calls if c.args[0] == inside]  # type: ignore[attr-defined]
        self.assertEqual(asked, [{"Ironkeep": "Roccaforte"}, {}])


if __name__ == "__main__":
    unittest.main()
