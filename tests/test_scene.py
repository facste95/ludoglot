import unittest
from typing import Any
from unittest.mock import patch

from support import settled
from test_panels import DIALOGUE
from translate_game.colors import contrast, distance
from translate_game.preferences import base_style
from translate_game.roles import Roles
from translate_game.scene import MAX_DOUBTS, MAX_MISSED, Scene, _key


class SceneTest(unittest.IsolatedAsyncioTestCase):
    async def test_shortcut_ocr_quote_noise_is_cached_but_a_different_key_is_not(self) -> None:
        roles = Roles(None, "hy-mt3", "Italian", {})
        with patch.object(roles, "translate", side_effect=["Premi L", "Premi K"]) as run:
            scene = Scene(roles, None)
            self.addAsyncCleanup(scene.close)
            for source, expected in [
                ("""TAP'L" TO SWITCH""", "Premi L"),
                ('TAP"L" TO SWITCH', "Premi L"),
                ('TAP"K" TO SWITCH', "Premi K"),
            ]:
                scene.page(
                    [{"text": source, "box": [0, 0, 1, 1]}],
                    [0, 0, 1, 1],
                    snapshot=True,
                )
                await settled(scene.blocks)
                self.assertEqual(scene.info()["blocks"][0]["text"], expected)
                scene.pause()
            self.assertEqual(run.await_count, 2)

    async def scene(self, **answers: str) -> Scene:
        roles = Roles(None, "hy-mt3", "Italian", {})

        async def translate(text: str, *_: object, **__: object) -> str:
            return answers.get(text, f"it:{text}")

        roles.translate = translate  # type: ignore[method-assign]
        scene = Scene(roles, None)
        self.addAsyncCleanup(scene.close)
        return scene

    async def test_a_changed_button_amount_or_negation_is_a_new_page(self) -> None:
        area = [0.0, 0.0, 1.0, 1.0]
        for first, second in [
            ("Press [A] to unlock the door", "Press [B] to unlock the door"),
            ('PRESS "K" TO OPEN INVENTORY', 'PRESS "L" TO OPEN INVENTORY'),
            ("Pay 15 coins to the guard", "Pay 16 coins to the guard"),
            ("Pay 1.5 coins to the guard", "Pay 15 coins to the guard"),
            ("You can open the door now", "You can not open the door now"),
            ("Enable subtitles: ON", "Enable subtitles: OFF"),
            ("Turn left to reach the old station", "Turn right to reach the old station"),
            ("I know a man who can help you with", "I know a man who can help you with this"),
            ("I know a man who can help you with th", "I know a man who can help you with this"),
            ("They are now here", "They are nowhere"),
            ("He is here now", "He is there now"),
        ]:
            scene = await self.scene()
            row = {"text": first, "box": [0.1, 0.1, 0.8, 0.04]}
            scene.page([row], area, snapshot=True)
            updated = [{**row, "text": second}]
            self.assertFalse(scene.unchanged(updated, area, exact=True), second)
            scene.page(updated, area, snapshot=True)
            self.assertEqual(scene.texts, [second])

    async def test_a_text_that_means_the_opposite_replaces_the_old_one(self) -> None:
        for first, second, most in [
            ("Ihr habt keine Erlaubnis.", "Ihr habt eine Erlaubnis.", 1),
            ("UNLOCK THE MAIN GATE", "LOCK THE MAIN GATE", MAX_MISSED + 1),
            ("They are now here", "They are nowhere", MAX_DOUBTS + 1),
            ("Talk to Maria in the harbour", "Talk to Marie in the harbour", MAX_DOUBTS + 1),
        ]:
            scene = await self.scene()
            row = {"text": first, "box": [0.1, 0.1, 0.4, 0.04]}
            for _ in range(2):
                scene.page([row], [0, 0, 1, 1])
            times = 0
            while scene.texts == [first] and times < 10:
                scene.page([{**row, "text": second}], [0, 0, 1, 1])
                times += 1
            with self.subTest(second):
                self.assertEqual(scene.texts, [second])
                self.assertLessEqual(times, most)

    async def test_a_misreading_that_comes_and_goes_changes_nothing(self) -> None:
        scene = await self.scene()
        first = "Talk to Maria in the harbour"
        box = [0.1, 0.1, 0.4, 0.04]
        for i in range(12):
            text = first.replace("Maria", "Marla") if i % 3 else first
            scene.page([{"text": text, "box": box}], [0, 0, 1, 1])
            self.assertEqual(scene.texts, [first])

    async def test_context_labels_stay_on_the_matching_menu(self) -> None:
        scene = await self.scene()

        async def page(*labels: str) -> list[str]:
            lines = [
                {"text": t, "box": [0.1, 0.1 + 0.12 * i, 0.2, 0.04]} for i, t in enumerate(labels)
            ]
            scene.page(lines, [0, 0, 1, 1], snapshot=True)
            await settled(scene.blocks)
            return [b["text"] for b in scene.info()["blocks"]]

        menu = ("DIAMONDS", "250 DIAMONDS", "EXPANSION", "CELL GRID")
        self.assertEqual((await page(*menu))[:2], ["DIAMANTI", "250 DIAMANTI"])
        self.assertEqual(await page("DIAMONDS", "CLUBS"), ["it:DIAMONDS", "it:CLUBS"])
        self.assertEqual((await page(*menu))[0], "DIAMANTI")
        scene.roles.rules["Diamonds"] = "Gemme"
        self.assertEqual((await page(*menu))[0], "it:DIAMONDS")
        self.assertEqual((await page("CONTROLS", "MOVEMENT", "HIGHLIGHT"))[-1], "EVIDENZIA")

        # The same action must keep its wording in the pause menu and settings.
        saves = ("SAVE GAME", "LOAD GAME", "QUICK SAVE")
        self.assertEqual((await page(*saves))[-1], "SALVATAGGIO RAPIDO")
        settings = ("SETTINGS", "RESOLUTION", "On", *saves)
        self.assertEqual(
            (await page(*settings))[2:],
            ["Attivo", "SALVA PARTITA", "CARICA PARTITA", "SALVATAGGIO RAPIDO"],
        )
        self.assertEqual(await page("On", "QUICK SAVE"), ["it:On", "it:QUICK SAVE"])
        scene.roles.rules["Save"] = "Salva"
        self.assertEqual((await page(*saves))[-1], "it:QUICK SAVE")

    async def test_a_label_knows_the_free_space_beside_it(self) -> None:
        scene = await self.scene()
        rows = [("OFF", 0.5, 0.05), ("SHADOWS", 0.3, 0.12), ("QUALITY", 0.8, 0.1)]
        lines = [{"text": text, "box": [x, 0.2, width, 0.04]} for text, x, width in rows]
        scene.page(lines, [0, 0, 1, 1], snapshot=True)
        await settled(scene.blocks)
        sides = {block["text"]: block["sides"] for block in scene.info()["blocks"]}
        left, right = sides["it:OFF"]
        self.assertGreater(left, 0.42)  # Not over the label on the left.
        self.assertGreater(right, 0.6)
        self.assertLess(right, 0.8)

    async def test_an_exact_reading_also_notices_text_that_left(self) -> None:
        scene = await self.scene()
        lines = [
            {"text": text, "box": [0.1, 0.1 + i * 0.3, 0.3, 0.04]}
            for i, text in enumerate(["Open the gate", "Walk away"])
        ]
        area = [0.0, 0.0, 1.0, 1.0]
        scene.page(lines, area, snapshot=True)
        self.assertTrue(scene.unchanged(lines, area, exact=True))
        self.assertTrue(scene.unchanged(lines[:1], area))
        self.assertFalse(scene.unchanged(lines[:1], area, exact=True))

    async def test_one_word_that_changes_is_a_new_page_when_it_stays(self) -> None:
        area = [0.0, 0.0, 1.0, 1.0]
        north, south, noisy = (
            [{"text": text, "box": [0.1, 0.1, 0.8, 0.04]}]
            for text in (
                "You must attack the north gate now.",
                "You must attack the south gate now.",
                "You must attack the nortb gate now.",
            )
        )
        scene = await self.scene()
        scene.page(north, area, snapshot=True)
        for reading in (noisy, north, noisy, north):  # The noise of the OCR comes and goes.
            self.assertTrue(scene.unchanged(reading, area, exact=True))
            self.assertEqual(scene.doubtful, reading is noisy)
        self.assertTrue(scene.unchanged(south, area, exact=True))
        self.assertFalse(scene.unchanged(south, area, exact=True))
        scene.page(south, area, snapshot=True)
        await settled(scene.blocks)
        self.assertEqual(
            scene.info()["blocks"][0]["text"], "it:You must attack the south gate now."
        )

    async def test_an_amount_that_appears_under_a_panel_is_a_change(self) -> None:
        area = [0.0, 0.0, 1.0, 1.0]
        lines: list[dict[str, Any]] = [
            {"text": "Follow the river to the village.", "box": [0.1, 0.1, 0.24, 0.03]},
            {
                "text": "Leave the tower before the sun comes up.",
                "box": [0.1, 0.17, 0.35, 0.03],
            },
        ]
        amount: dict[str, Any] = {"text": "42", "box": [0.38, 0.1, 0.02, 0.03], "amount": True}
        beside = {**lines[0], "clearance": [0, 0.36], "things": [None, 0.36]}
        for exact in (True, False):
            scene = await self.scene()
            scene.page(lines, area, snapshot=True)
            self.assertEqual(len(scene.panels), 1)
            self.assertTrue(scene.unchanged(lines, area, exact=exact))
            self.assertFalse(scene.unchanged([*lines, amount], area, exact=exact))
            wider = {**amount, "text": "100,042", "box": [0.35, 0.1, 0.05, 0.03]}
            scene.panels, kept = [*scene.panels], scene._kept
            scene._kept = [amount["box"]]
            self.assertTrue(scene.unchanged([*lines, amount], area, exact=exact))
            self.assertFalse(scene.unchanged([*lines, wider], area, exact=exact), "it grew")
            scene._kept = kept
            elsewhere = {**amount, "box": [0.8, 0.8, 0.02, 0.03]}
            self.assertTrue(scene.unchanged([*lines, elsewhere], area, exact=exact))
            # What is seen only in the pixels must not stop a command that hides the page.
            self.assertEqual(scene.unchanged([beside, lines[1]], area, exact=exact), not exact)
            scene.page([*lines, amount], area, snapshot=True)
            self.assertEqual(scene.panels, [])
            self.assertEqual(scene.raw, 2)
            self.assertTrue(scene.unchanged([*lines, amount], area, exact=exact))

    async def test_a_hidden_page_returns_only_with_new_text(self) -> None:
        for snapshot in (True, False):
            with self.subTest(snapshot=snapshot):
                scene = await self.scene()
                lines = [
                    {"text": text, "box": [0.1, 0.1 + i * 0.3, 0.3, 0.04]}
                    for i, text in enumerate(["Open the gate", "Walk away"])
                ]
                area = [0.0, 0.0, 1.0, 1.0]
                scene.page(lines, area, snapshot=snapshot)
                scene.hide()
                for reading in (lines, lines[:1], lines):
                    scene.page(reading, area, snapshot=snapshot)
                    # Losing the focus of the game does not bring the translations back.
                    scene.pause()
                    self.assertEqual(scene.info(), {"hidden": True})
                scene.hide()
                self.assertTrue(scene.info()["hidden"], "a second press changes nothing")
                scene.page([*lines[:1], {**lines[1], "text": "Pay the guard"}], area, snapshot=True)
                await settled(scene.blocks)
                self.assertEqual(len(scene.info()["blocks"]), 2)
                self.assertNotIn("hidden", scene.info())

    async def test_text_in_another_place_is_a_change(self) -> None:
        scene = await self.scene()

        def page(*texts: str, top: float = 0.1) -> list[dict[str, Any]]:
            return [
                {"text": text, "box": [0.1, top + i * 0.3, 0.3, 0.04]}
                for i, text in enumerate(texts)
            ]

        area = [0.0, 0.0, 1.0, 1.0]
        scene.page(page("Save", "Load"), area, snapshot=True)
        self.assertTrue(scene.unchanged(page("Save", "Load", top=0.11), area, exact=True))
        self.assertFalse(scene.unchanged(page("Load", "Save"), area, exact=True))
        self.assertFalse(scene.unchanged(page("Save", "Load", top=0.2), area, exact=True))
        # Rows as close as one line.
        rows = [
            [{"text": t, "box": [0.1, 0.1 + i * 0.04, 0.3, 0.04]} for i, t in enumerate(texts)]
            for texts in (("Save", "Load"), ("Load", "Save"))
        ]
        scene.page(rows[0], area, snapshot=True)
        self.assertTrue(scene.unchanged(rows[0], area, exact=True))
        self.assertFalse(scene.unchanged(rows[1], area, exact=True))

    async def test_a_stray_letter_does_not_prevent_hiding_a_page(self) -> None:
        scene = await self.scene()
        area = [0.0, 0.0, 1.0, 1.0]
        first, noisy = (
            [
                {
                    "text": f"I know a man who can help you with this.{end}",
                    "box": [0.1, 0.1, 0.8, 0.04],
                }
            ]
            for end in ("", " l")
        )
        scene.page(first, area, snapshot=True)
        self.assertTrue(scene.unchanged(noisy, area))
        # A sentence being written also grows by one letter.
        self.assertFalse(scene.unchanged(noisy, area, exact=True))

    async def test_a_space_between_words_makes_another_text(self) -> None:
        scene = await self.scene()
        for text in ("They are now here", "They are nowhere"):
            row = {"text": text, "box": [0.1, 0.1, 0.8, 0.04]}
            scene.page([row], [0, 0, 1, 1], snapshot=True)
            self.assertEqual(scene.texts, [text])
            scene.pause()
        self.assertEqual(_key("what you * do* know?"), _key("what you *do* know?"))

    async def test_polish_does_not_reuse_a_sentence_with_another_number(self) -> None:
        for language, calls in (("Italian", 1), ("Polish", 2)):
            roles = Roles(None, "hy-mt3", language, {})
            with patch.object(
                roles, "translate", side_effect=["Zostały 2 dni", "Zostało 5 dni"]
            ) as run:
                scene = Scene(roles, None)
                self.addAsyncCleanup(scene.close)
                for text in ("2 days left", "5 days left"):
                    row = {"text": text, "box": [0.1, 0.1, 0.8, 0.04]}
                    scene.page([row], [0, 0, 1, 1], snapshot=True)
                    await settled(scene.blocks)
                self.assertEqual(run.await_count, calls)

    async def test_a_paused_scene_shows_nothing_and_starts_again(self) -> None:
        scene = await self.scene()
        lines = [{"text": "Open the gate", "box": [0.1, 0.1, 0.3, 0.04]}]
        scene.page(lines, [0, 0, 1, 1], snapshot=True)
        await settled(scene.blocks)
        scene.pause()
        self.assertNotIn("blocks", scene.info())
        scene.page(lines, [0, 0, 1, 1], snapshot=True)
        self.assertEqual([b["text"] for b in scene.info()["blocks"]], ["it:Open the gate"])

    async def test_a_still_page_keeps_its_text_when_the_ocr_reads_it_differently(self) -> None:
        scene = await self.scene()

        def read(text: str) -> str:
            line = {"text": text, "box": [0.1, 0.1, 0.8, 0.04]}
            scene.page([line], [0, 0, 1, 1])
            return scene.texts[0]

        first = read("The people of the town wait for 14 boats")
        self.assertEqual(read("The neople of the town wait for 14 boats"), first)
        for other in (
            "The people of the town wait for 15 boats",
            "The people of the town wait for 14 boats now",
            "Nobody in the town waits for the other boats",
        ):
            self.assertEqual(read(other), other)

    async def test_a_line_lost_for_a_moment_stays_but_one_that_left_does_not(self) -> None:
        scene = await self.scene()
        rows = ["Open the gate", "Walk away", "Ask for the key", "Wait for the guard"]
        lines = [
            {"text": text, "box": [0.1, 0.1 + i * 0.2, 0.4, 0.04]} for i, text in enumerate(rows)
        ]
        area = [0.0, 0.0, 1.0, 1.0]
        scene.page(lines, area)
        for _ in range(3):
            scene.page(lines[:3], area)
            self.assertEqual(scene.texts, rows)
        scene.page(lines[:3], area)
        self.assertEqual(scene.texts, rows[:3])
        # Another page replaces everything at once.
        scene.page([{"text": "The boat", "box": [0.5, 0.5, 0.2, 0.04]}], area)
        self.assertEqual(scene.texts, ["The boat"])

    async def test_one_shot_reading_does_not_restore_a_removed_choice(self) -> None:
        scene = await self.scene()
        rows = [
            {"text": text, "box": [0.1, 0.1 + i * 0.2, 0.4, 0.04]}
            for i, text in enumerate(("Save", "Load", "Quit"))
        ]
        area = [0.0, 0.0, 1.0, 1.0]
        scene.page(rows, area, snapshot=True)
        await settled(scene.blocks)
        self.assertFalse(scene.unchanged(rows[:2], area, exact=True))
        scene.page(rows[:2], area, snapshot=True)
        self.assertEqual(scene.texts, ["Save", "Load"])

    async def test_only_unreadable_shades_move_towards_the_background(self) -> None:
        scene = await self.scene()
        for background, ink, readable, faint in (
            ("#101010", "#202020", "#657f99", "#eeeecc"),
            ("#ededed", "#dddddd", "#805340", "#222244"),
        ):
            with self.subTest(background=background):
                row = {
                    "text": "Open the gate",
                    "box": [0.1, 0.1, 0.3, 0.04],
                    "background": background,
                    "ink": ink,
                    "shades": [readable, faint] * 6,
                }
                scene.page([row], [0, 0, 1, 1], snapshot=True)
                await settled(scene.blocks)
                style = scene.info()["blocks"][0]["style"]
                self.assertNotEqual(style["color"], ink)
                self.assertIn("shades", style)
                self.assertEqual(len(style["shades"]), 12)
                self.assertEqual(style["shades"][::2], [readable] * 6)
                for shade in style["shades"][1::2]:
                    self.assertLess(distance(shade, background), distance(faint, background))
                for shade in style["shades"]:
                    self.assertGreaterEqual(contrast(style["color"], shade), 3)
                scene.pause()

    async def test_only_loose_automatic_labels_use_the_grid(self) -> None:
        scene = await self.scene()
        grid = ["#224466", "#441100"] * 6
        button = {
            "text": "Continue",
            "box": [0.1, 0.6, 0.2, 0.04],
            "background": "#111111",
            "ink": "#ffffff",
            "shades": grid,
        }
        rows = [{**line, "shades": grid} for line in DIALOGUE]
        scene.page([*rows, button], [0, 0, 1, 1], snapshot=True)
        await settled(scene.blocks)
        for choice in ({"color": "#dddddd"}, {"background": "#333333"}, {"opacity": 99}):
            scene.roles.base_style = base_style(choice)
            for item in scene.info()["blocks"]:
                self.assertNotIn("shades", item["style"], choice)
        scene.roles.base_style = base_style({"font": "mono", "opacity": 100, "shades": ["bad"]})
        page = scene.info()
        self.assertEqual(len(page["panels"]), 1)
        # The panel draws them once for all its paragraphs, which have no background.
        self.assertEqual(len(page["panels"][0]["style"]["shades"]), 12)
        for item in page["blocks"]:
            if "panel" in item:
                self.assertNotIn("shades", item["style"])
        (loose,) = [item for item in page["blocks"] if "panel" not in item]
        self.assertEqual(loose["style"].get("shades"), grid)
