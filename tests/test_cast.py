"""Names of characters and places kept through a dialogue, and the voices given to the models."""

import json
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

from translate_game.assets import Paths
from translate_game.cast import Cast, speaker
from translate_game.labels import speaker_label
from translate_game.roles import Roles
from translate_game.runtime import LocalRuntime
from translate_game.scene import Scene, _key

PATHS = Paths(Path("/llama-server"), Path("/model.gguf"), Path("/tesseract"), Path("/eng"))
INN = "There was a body behind the Whirling-in-Rags hostel."
AREA = [0.0, 0.0, 1.0, 1.0]


def cast(*lines: tuple[str, str]) -> Cast:
    result = Cast()
    result.meet(lines)
    return result


class CastTest(unittest.TestCase):
    def test_empty_utterance_cannot_identify_a_speaker(self) -> None:
        self.assertEqual(cast(("HOPE - ", "")).names("I know Hope well.", {}), {})

    def test_a_compound_with_particles_is_a_place_only_inside_a_sentence(self) -> None:
        for text, names in {
            INN: ["Whirling-in-Rags"],
            "The train to Stoke-on-Trent leaves at ten.": ["Stoke-on-Trent"],
            "Go back to Stow-on-the-Wold now.": ["Stow-on-the-Wold"],
            "Ask your Mother-in-Law about it.": [],
            "The Commander-in-Chief is waiting.": [],
            "Open the Plug-in-Manager to go on.": [],
            "Show each Point-of-Interest on the map.": [],
            "This is a hand-in-hand walk.": [],
            "Enable Whirling-in-Rags Markers": [],
            "MEET ME AT THE WHIRLING-IN-RAGS": [],
        }.items():
            with self.subTest(text):
                self.assertEqual(list(Cast().names(text, {})), names)

    def test_a_place_known_from_a_dialogue_is_kept_on_its_label(self) -> None:
        known = cast(("", INN))
        self.assertEqual(list(known.names("WHIRLING-IN-RAGS", {})), ["WHIRLING-IN-RAGS"])
        self.assertEqual(Cast().names("WHIRLING-IN-RAGS", {}), {})

    def test_speakers_are_names_only_where_a_text_calls_them(self) -> None:
        known = cast(("HOPE - ", '"Yes?"'), ("KIM KITSURAGI - ", '"What do you want?"'))
        for text, names in {
            "I think Hope knows more.": ["Hope"],
            "Give it back, Hope!": ["Hope"],
            "Hope, come here with me.": ["Hope"],
            "That is Hope's brother.": ["Hope"],
            "Hope is all that we have.": [],
            "I hope so, my friend.": [],
            "We lost. Hope is gone.": [],
            "You are my Hope and my light.": [],
            "Walk down Hope Street and wait.": [],
            "HOPE IS LOST": [],
            "New Hope": [],
            "Kim Kitsuragi is waiting outside.": ["Kim Kitsuragi"],
            "Maybe Kim can tell us.": ["Kim"],
            "Then Lieutenant Kitsuragi left.": ["Kitsuragi"],
        }.items():
            with self.subTest(text):
                self.assertEqual(list(known.names(text, {})), names)

    def test_roles_skills_headings_and_choices_are_not_names(self) -> None:
        for lead, text, sentence in [
            ("GUARD - ", '"Halt!"', "Tell me, Guard, what now?"),
            ("MOTHER - ", '"Dinner!"', "I told Mother about it."),
            ("OLD WOMAN - ", '"Yes?"', "I saw Old Woman there."),
            ("LOGIC [Easy: Success] - ", '"It fits."', "You should use Logic here."),
            ("YOU - ", '"Yes?"', "I saw You there."),
            ("1. - ", '"Yes?"', "I saw one there."),
            ("SHADOWS - ", "High", "You can turn Shadows off."),
        ]:
            with self.subTest(lead):
                self.assertEqual(cast((lead, text)).names(sentence, {}), {})
        self.assertEqual(speaker("1. - "), "")
        self.assertEqual(speaker("KIM KITSURAGI - "), "KIM KITSURAGI")

    def test_later_evidence_withdraws_a_name(self) -> None:
        known = cast(("SMOKER - ", '"Yes?"'))
        self.assertEqual(list(known.names("I met Smoker today.", {})), ["Smoker"])
        known.meet([("", "Go and ask the Smoker about it.")])
        known.meet([("SMOKER - ", '"What now?"')])
        self.assertEqual(known.names("I met Smoker today.", {}), {})

    def test_speech_without_quotes_needs_two_sentences(self) -> None:
        known = cast(("RUBY - ", "I never saw that truck."))
        self.assertEqual(known.names("Go and ask Ruby.", {}), {})
        known.meet([("RUBY - ", "I never saw that truck.")])
        self.assertEqual(known.names("Go and ask Ruby.", {}), {})
        known.meet([("RUBY - ", "You had better leave now.")])
        self.assertEqual(list(known.names("Go and ask Ruby.", {})), ["Ruby"])

    def test_rules_of_the_user_win_also_on_a_part_of_a_name(self) -> None:
        self.assertEqual(Cast().names(INN, {"rags": "Stracci"}), {})
        known = cast(("HOPE - ", '"Yes?"'), ("", INN))
        self.assertEqual(known.names("I think Hope knows.", {"hope": "Speranza"}), {})
        self.assertEqual(known.names("WHIRLING-IN-RAGS", {"Rags": "Stracci"}), {})

    def test_memory_is_bounded(self) -> None:
        known = Cast()
        for i in range(300):
            name = "".join(chr(65 + int(d)) for d in f"{i:04}")
            known.meet([(f"{name} - ", '"Yes?"')])
        self.assertLessEqual(len(known._people), 64)

    def test_only_the_player_label_is_translated(self) -> None:
        self.assertEqual(speaker_label("YOU", "Italian", {}), "TU")
        self.assertEqual(speaker_label("YOU", "Klingon", {}), "YOU")
        self.assertEqual(speaker_label("YOU", "Italian", {"You": "Harry"}), "Harry")
        self.assertEqual(speaker_label("KIM KITSURAGI", "Italian", {}), "KIM KITSURAGI")
        self.assertEqual(speaker_label("1.", "Italian", {}), "1.")

    def test_the_number_of_a_choice_is_not_a_speaker(self) -> None:
        for lead in ("1. ", "1. - ", "2) ", "(3) "):
            self.assertEqual(speaker(lead), "", lead)
        self.assertEqual(speaker("HOPE - "), "HOPE")

    def test_dashes_do_not_make_a_new_text_but_signs_do(self) -> None:
        self.assertEqual(_key("about it -- I can't"), _key("about it — I can't"))
        self.assertEqual(_key("about it - I can't"), _key("about it -- I can't"))
        self.assertNotEqual(_key("-15 HP"), _key("+15 HP"))
        self.assertNotEqual(_key("-15 HP"), _key("15 HP"))
        self.assertNotEqual(_key("Zoom -"), _key("Zoom"))


class LocalNamesTest(unittest.IsolatedAsyncioTestCase):
    async def local(
        self,
        *replies: str | Exception,
        rules: dict[str, str] | None = None,
        by_source: dict[str, str] | None = None,
    ) -> Roles:
        roles = Roles(None, "hy-mt3", "Italian", rules or {})
        self.addAsyncCleanup(roles.close)
        with patch.object(LocalRuntime, "start"):
            await roles.start(PATHS)
        self.asked: list[tuple[str, dict[str, str]]] = []
        answers = iter(replies)

        async def translate(text: str, _: str, terms: dict[str, str], *__: object) -> str:
            self.asked.append((text, terms))
            if by_source is not None:
                return by_source[text]
            answer = next(answers)
            if isinstance(answer, Exception):
                raise answer
            return answer

        patcher = patch.object(roles.runtimes["hy-mt3"], "translate", side_effect=translate)
        patcher.start()
        self.addCleanup(patcher.stop)
        return roles

    async def test_a_name_is_asked_for_in_one_request(self) -> None:
        roles = await self.local("Un corpo dietro l'ostello Whirling-in-Rags.")
        self.assertIn("Whirling-in-Rags", await roles.translate(INN))
        self.assertEqual(self.asked, [(INN, {"Whirling-in-Rags": "Whirling-in-Rags"})])

    async def test_a_lost_name_or_number_falls_back_to_the_whole_sentence(self) -> None:
        text = "Meet 3 men at the Whirling-in-Rags."
        for bad in ("Incontra 3 uomini.", "Incontra 5 uomini al Whirling-in-Rags.", RuntimeError()):
            with self.subTest(bad=bad):
                roles = await self.local(bad, "Incontra 3 uomini ai Panni.")
                self.assertEqual(await roles.translate(text), "Incontra 3 uomini ai Panni.")
                self.assertEqual([asked[0] for asked in self.asked], [text, text])
                self.assertEqual(self.asked[1][1], {})

    async def test_user_terms_stay_mandatory_beside_a_name(self) -> None:
        reply = "Un cadavere dietro l'ostello Whirling-in-Rags."
        roles = await self.local(reply, rules={"body": "cadavere"})
        self.assertEqual(await roles.translate(INN), reply)
        self.assertEqual(
            self.asked[0][1], {"Whirling-in-Rags": "Whirling-in-Rags", "body": "cadavere"}
        )

    async def test_a_known_label_needs_no_model_and_nothing_outlives_the_session(self) -> None:
        roles = await self.local()
        roles.meet([("", INN)])
        self.assertEqual(await roles.translate("WHIRLING-IN-RAGS"), "WHIRLING-IN-RAGS")
        self.assertEqual((self.asked, roles.rules, roles.story.added), ([], {}, {}))
        await roles.close()
        self.assertEqual(roles.cast.names("WHIRLING-IN-RAGS", {}), {})

    async def test_scene_shows_the_player_in_the_language_of_the_dialogue(self) -> None:
        # Multiple workers can start the longer utterance first. Both replies
        # must still appear in the original screen order, including their speakers.
        roles = await self.local(
            by_source={'"Yes?"': "«Sì?»", '"They told me to ask Hope."': "«Chiedi a Hope.»"}
        )
        scene = Scene(roles, None, None)
        self.addAsyncCleanup(scene.close)
        lines = [
            {"text": 'HOPE - "Yes?"', "box": [0.1, 0.1, 0.3, 0.03]},
            {"text": 'YOU - "They told me to ask Hope."', "box": [0.1, 0.3, 0.6, 0.03]},
        ]
        scene.page(lines, AREA, lambda: b"", snapshot=True)
        await scene.blocks.wait_for_labels()
        shown = [block["text"] for block in scene.info()["blocks"]]
        self.assertEqual(shown, ["HOPE - «Sì?»", "TU - «Chiedi a Hope.»"])
        self.assertCountEqual(
            self.asked, [('"Yes?"', {}), ('"They told me to ask Hope."', {"Hope": "Hope"})]
        )


class RemoteVoicesTest(unittest.IsolatedAsyncioTestCase):
    async def test_a_page_carries_its_voices_names_and_the_dialogue_before(self) -> None:
        config: dict[str, Any] = {
            "translation": {"provider": "claude", "model": "sample", "token": "fake"},
            "analysis": {"provider": "off", "model": ""},
            "consent": True,
            "display": "replace",
        }
        roles = Roles(config, "", "Italian", {})
        self.addAsyncCleanup(roles.close)
        await roles.start(PATHS)
        first = "What do you want to know about it?"
        roles.meet([("HOPE - ", first)])
        roles.follow([first])
        page = [("HOPE - ", INN), ("YOU - ", "Then let us go and look at it."), ("", "Yes?")]
        roles.meet(page)
        roles.follow([text for _, text in page])
        reply = json.dumps({"translations": {"0": "Uno", "1": "Due", "2": "Tre"}})
        with patch("translate_game.providers.Remote.generate", return_value=reply) as run:
            await roles.translate_page([text for _, text in page])
            data = json.loads(run.call_args.args[1].rpartition("\nInput: ")[2])
            self.assertEqual(data["speakers"], {"0": "HOPE", "1": "YOU"})
            self.assertEqual(data["proper_names"], ["Whirling-in-Rags"])
            self.assertEqual(data["previous_dialogue"], [f"HOPE: {first}"])
            # A text sent again by itself keeps the lines above it.
            await roles.translate(page[1][1])
            asked = run.call_args.args[1]
        self.assertIn(f"HOPE: {INN}", asked)
        self.assertIn("said by YOU", asked)
        self.assertEqual(asked.count(page[1][1]), 1)

    def test_a_text_of_two_speakers_has_no_voice(self) -> None:
        roles = Roles(None, "hy-mt3", "Italian", {})
        roles.meet([("HOPE - ", '"Yes?"'), ("YOU - ", '"Yes?"'), ("YOU - ", '"No."')])
        self.assertEqual(roles._speakers, {'"No."': "YOU"})


if __name__ == "__main__":
    unittest.main()
