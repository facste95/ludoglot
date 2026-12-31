"""The local model reads the last lines of a dialogue, with the translations already made."""

import asyncio
import json
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import Mock, patch

from support import settled
from translate_game.assets import Paths
from translate_game.cli import CliError
from translate_game.live import Blocks
from translate_game.roles import TURNS, TURNS_TEXT, Roles
from translate_game.runtime import LocalRuntime
from translate_game.scene import Scene

PATHS = Paths(Path("/llama-server"), Path("/model.gguf"), Path("/tesseract"), Path("/eng"))
AREA = [0.0, 0.0, 1.0, 1.0]
Turns = list[tuple[str, str]]


def rows(*texts: str) -> list[dict[str, Any]]:
    return [{"text": t, "box": [0.1, 0.1 + 0.2 * i, 0.7, 0.04]} for i, t in enumerate(texts)]


class DialogueTest(unittest.IsolatedAsyncioTestCase):
    async def scene(self, rules: dict[str, str] | None = None) -> Scene:
        roles = Roles(None, "hy-mt3", "Italian", rules or {})
        self.addAsyncCleanup(roles.close)
        with patch.object(LocalRuntime, "start"):
            await roles.start(PATHS)
        self.asked: dict[str, Turns] = {}

        async def translate(text: str, language: str, terms: object, before: Turns) -> str:
            self.asked[text] = before
            return f"it:{text}"

        patcher = patch.object(roles.runtimes["hy-mt3"], "translate", side_effect=translate)
        patcher.start()
        self.addCleanup(patcher.stop)
        scene = Scene(roles, None)
        self.addAsyncCleanup(scene.close)
        return scene

    async def read(self, scene: Scene, *texts: str, snapshot: bool = True) -> None:
        for _ in range(1 if snapshot else 2):
            scene.page(rows(*texts), AREA, snapshot=snapshot)
        await settled(scene.blocks)

    async def test_a_line_follows_the_one_that_left_the_screen_in_every_mode(self) -> None:
        for snapshot in (True, False):
            with self.subTest(snapshot=snapshot):
                scene = await self.scene()
                await self.read(scene, "The sheriff says you stole it.", snapshot=snapshot)
                await self.read(scene, "What is the charge?", snapshot=snapshot)
                first = "The sheriff says you stole it."
                self.assertEqual(self.asked[first], [])
                self.assertEqual(self.asked["What is the charge?"], [(first, f"it:{first}")])

    async def test_a_label_receives_no_dialogue_and_leaves_none(self) -> None:
        scene = await self.scene()
        await self.read(scene, "Where are you going?")
        await self.read(scene, "Load game")
        await self.read(scene, "Far away from here.")
        self.assertEqual(self.asked["Load game"], [])
        self.assertEqual(
            [line for line, _ in self.asked["Far away from here."]], ["Where are you going?"]
        )

    async def test_the_lines_above_on_the_same_page_come_first(self) -> None:
        scene = await self.scene()
        page = ["Did you find the key?", "I left it on the table.", "Then go and get it."]
        for end in range(1, 4):
            await self.read(scene, *page[:end])
        self.assertEqual([line for line, _ in self.asked[page[2]]], page[:2])

    async def test_a_reply_on_the_same_page_waits_for_the_question_and_not_for_other_replies(
        self,
    ) -> None:
        scene = await self.scene()
        scene.blocks._workers = 4  # As on Mac.
        question = "Do you want me to tell you everything about the case of the stolen ring?"
        gate = asyncio.Event()
        run = scene.roles.runtimes["hy-mt3"]
        answer = run.translate

        async def slow(text: str, *rest: Any) -> str:
            if text == question:
                await gate.wait()
            return await answer(text, *rest)

        with patch.object(run, "translate", side_effect=slow):
            page = rows(question, "1. Yes, that sounds good.", "2. No, not at all.")
            scene.page(page, AREA, snapshot=True)
            await asyncio.sleep(0.01)
            self.assertEqual(self.asked, {})
            gate.set()
            await settled(scene.blocks)
        said = [(question, f"it:{question}")]
        self.assertEqual(self.asked["Yes, that sounds good."], said)
        self.assertEqual(self.asked["No, not at all."], said)
        # The replies that were not chosen are not part of the dialogue.
        await self.read(scene, "Very well then.")
        self.assertEqual(self.asked["Very well then."], said)

    async def test_waiting_for_the_question_does_not_consume_the_time_of_a_reply(self) -> None:
        scene = await self.scene()
        scene.blocks._workers = 4
        scene.blocks._timeout = 0.3
        run = scene.roles.runtimes["hy-mt3"]

        async def slow(text: str, *_: Any) -> str:
            await asyncio.sleep(0.2)
            return f"it:{text}"

        with patch.object(run, "translate", side_effect=slow):
            await self.read(scene, "Do you want me to tell you everything about it?", "Yes.")
        self.assertEqual(scene.blocks.problem, "")
        self.assertEqual(len(scene.blocks.items), 2)

    async def test_a_beginning_seen_beside_another_sentence_is_forgotten(self) -> None:
        scene = await self.scene()
        still = "The rain has not stopped since yesterday."
        for line in ("I think that you", "I think that you should", "I think that you should go."):
            await self.read(scene, still, line, snapshot=False)
        self.assertEqual(scene.roles._previous, [])
        await self.read(scene, "Why?", snapshot=False)
        self.assertEqual(
            [line for line, _ in self.asked["Why?"]], [still, "I think that you should go."]
        )

    async def test_the_same_words_can_change_speaker(self) -> None:
        roles = (await self.scene()).roles
        for name in ("AVERY", "MORGAN"):
            roles.meet([(f"{name} - ", "I do not know that.")])
            roles.follow(["I do not know that."])
            self.assertIn(name.title(), roles._voiced["I do not know that."].title())

    async def test_a_short_reply_is_not_kept_for_another_day(self) -> None:
        saved: dict[str, str] = {}
        memory = Mock(read=Mock(return_value={}), save=saved.update)
        scene = await self.scene()
        scene.blocks.memory = memory
        story = "The sheriff says that you stole the ring from the old house."
        await self.read(scene, story, "What is the charge?", "Load game")
        scene.pause()
        self.assertEqual(saved.keys(), {story, "Load game"})
        memory.read.assert_called_once_with({story, "Load game"})

    async def test_words_left_as_they_were_never_reach_the_disk(self) -> None:
        saved: dict[str, str] = {}
        scene = await self.scene()
        scene.blocks.memory = Mock(read=Mock(return_value={}), save=saved.update)
        line = "The sheriff says that you stole the ring from the old house."
        with patch.object(scene.blocks, "_translate", side_effect=lambda text, *_: text):
            await self.read(scene, line)
        scene.pause()
        self.assertEqual(saved, {})

    async def test_a_sentence_still_being_written_is_not_a_line_of_its_own(self) -> None:
        scene = await self.scene()
        await self.read(scene, "I think that you should", snapshot=False)
        await self.read(scene, "I think that you should leave.", snapshot=False)
        await self.read(scene, "Why?", snapshot=False)
        self.assertEqual(
            [line for line, _ in self.asked["Why?"]], ["I think that you should leave."]
        )

    async def test_the_dialogue_sent_is_short_and_recent(self) -> None:
        scene = await self.scene()
        for i in range(6):
            await self.read(scene, f"This is the line number {i} of the talk.")
        await self.read(scene, "And then?")
        self.assertEqual(len(self.asked["And then?"]), TURNS)
        self.assertIn("number 5", self.asked["And then?"][-1][0])
        await self.read(scene, "long " * (TURNS_TEXT // 5) + "story.")
        await self.read(scene, "Is it over?")
        self.assertEqual(self.asked["Is it over?"], [])

    async def test_a_term_does_not_hide_a_wrong_number(self) -> None:
        scene = await self.scene({"gold": "oro", "Chapter 2": "Capitolo II"})
        run = scene.roles.runtimes["hy-mt3"]
        answers = {
            "Pay 15 gold": "Paga 50 oro",
            "Pay 15": "Paga 15",
            "Loot x15 gold": "Bottino x50 oro",
            "Loot x15": "Bottino x15",
            "Read Chapter 2": "Leggi il Capitolo II",
        }
        with patch.object(run, "translate", side_effect=lambda text, *_: answers[text]):
            self.assertEqual(await scene.roles.translate("Pay 15 gold"), "Paga 15 oro")
            self.assertEqual(await scene.roles.translate("Loot x15 gold"), "Bottino x15 oro")
            self.assertEqual(await scene.roles.translate("Read Chapter 2"), "Leggi il Capitolo II")

    async def test_an_earlier_answer_given_again_is_asked_without_the_dialogue(self) -> None:
        runtime = LocalRuntime(Path("/server"), Path("/model"), "hy-mt3")
        before = [('"Why not?"', '"Perché no?"')]
        with patch.object(
            runtime, "generate", side_effect=['"Perché no?"', "Il defunto è una guardia."]
        ) as generate:
            reply = await runtime.translate("The deceased is a guard.", "Italian", None, before)
            self.assertEqual(reply, "Il defunto è una guardia.")
            self.assertEqual(generate.call_count, 2)
            self.assertNotIn("turns", generate.call_args.kwargs)
        # The same question can have the same answer.
        with patch.object(runtime, "generate", return_value="Perché no?") as generate:
            await runtime.translate("Why not?", "Italian", None, before)
            generate.assert_awaited_once()

    async def test_the_model_receives_the_lines_as_a_conversation(self) -> None:
        runtime = LocalRuntime(Path("/server"), Path("/model"), "hy-mt3")
        reply = json.dumps({"choices": [{"message": {"content": "Qual è l'accusa?"}}]}).encode()
        with (
            patch.object(runtime, "_running", return_value=True),
            patch.object(runtime, "_request", return_value=reply) as request,
        ):
            before = [("You stole it.", "L'hai rubato.")]
            await runtime.translate("What is the charge?", "Italian", None, before)
        messages = json.loads(request.call_args.args[2])["messages"]
        self.assertEqual([m["role"] for m in messages], ["user", "assistant", "user"])
        self.assertTrue(messages[0]["content"].endswith("You stole it."))
        self.assertEqual(messages[1]["content"], "L'hai rubato.")
        self.assertTrue(messages[2]["content"].endswith("What is the charge?"))


class ObsoleteRequestsTest(unittest.IsolatedAsyncioTestCase):
    async def test_a_line_gone_from_two_readings_leaves_its_place_to_the_new_one(self) -> None:
        started, cancelled = [], []

        async def translate(text: str) -> str:
            started.append(text)
            try:
                await asyncio.sleep(10 if text == "old" else 0)
            except asyncio.CancelledError:
                cancelled.append(text)
                raise
            return text

        blocks = Blocks(translate)
        self.addAsyncCleanup(blocks.close)
        for text in ("old", "old", "misread", "old"):
            blocks.feed([{"text": text}])
            await asyncio.sleep(0)
        self.assertEqual(cancelled, [])  # One wrong reading does not lose the work.
        for _ in range(2):
            blocks.feed([{"text": "new"}])
        await asyncio.sleep(0.01)
        self.assertEqual((started, cancelled), (["old", "new"], ["old"]))
        self.assertEqual([row["text"] for row in blocks.items], ["new"])

    async def test_the_error_of_a_line_that_left_does_not_end_the_session(self) -> None:
        for error in (RuntimeError(), CliError("Empty assistant response")):
            for together in (False, True):
                with self.subTest(error=error, together=together):
                    await self.leave(error, together)

    async def leave(self, error: Exception, together: bool) -> None:
        gate = asyncio.Event()

        async def translate(text: str) -> str:
            if text == "old":
                await gate.wait()
                raise error
            return text

        async def page(texts: list[str]) -> dict[str, str]:
            return {text: await translate(text) for text in texts}

        blocks = Blocks(translate, translate_page=page if together else None, page_from=1)
        self.addAsyncCleanup(blocks.close)
        for _ in range(2):
            blocks.feed([{"text": "old"}])
        await asyncio.sleep(0)
        blocks.feed([])
        gate.set()
        await asyncio.sleep(0.01)
        for _ in range(2):
            blocks.feed([{"text": "new"}])
        await asyncio.sleep(0.01)
        self.assertEqual([row["text"] for row in blocks.items], ["new"])


if __name__ == "__main__":
    unittest.main()
