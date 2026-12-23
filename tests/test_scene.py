import unittest
from unittest.mock import patch

from translate_game.roles import Roles
from translate_game.scene import Scene


class SceneTest(unittest.IsolatedAsyncioTestCase):
    async def test_shortcut_ocr_quote_noise_is_cached_but_a_different_key_is_not(self) -> None:
        roles = Roles(None, "hy-mt3", "Italian", {})
        with patch.object(roles, "translate", side_effect=["Premi L", "Premi K"]) as run:
            scene = Scene(roles, None, None)
            self.addAsyncCleanup(scene.close)
            for source, expected in [
                ("""TAP'L" TO SWITCH""", "Premi L"),
                ('TAP"L" TO SWITCH', "Premi L"),
                ('TAP"K" TO SWITCH', "Premi K"),
            ]:
                scene.page(
                    [{"text": source, "box": [0, 0, 1, 1]}],
                    [0, 0, 1, 1],
                    lambda: b"",
                    snapshot=True,
                )
                await scene.blocks.wait_for_labels()
                self.assertEqual(scene.info()["blocks"][0]["text"], expected)
                scene.pause()
            self.assertEqual(run.await_count, 2)

    async def scene(self, **answers: str) -> Scene:
        roles = Roles(None, "hy-mt3", "Italian", {})

        async def translate(text: str, *_: object, **__: object) -> str:
            return answers.get(text, f"it:{text}")

        roles.translate = translate  # type: ignore[method-assign]
        scene = Scene(roles, None, None)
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
        ]:
            scene = await self.scene()
            row = {"text": first, "box": [0.1, 0.1, 0.8, 0.04]}
            scene.page([row], area, lambda: b"", snapshot=True)
            updated = [{**row, "text": second}]
            self.assertFalse(scene.unchanged(updated, area, exact=True), second)
            scene.page(updated, area, lambda: b"", snapshot=True)
            self.assertEqual(scene.texts, [second])

    async def test_context_labels_stay_on_the_matching_menu(self) -> None:
        scene = await self.scene()

        async def page(*labels: str) -> list[str]:
            lines = [
                {"text": t, "box": [0.1, 0.1 + 0.12 * i, 0.2, 0.04]} for i, t in enumerate(labels)
            ]
            scene.page(lines, [0, 0, 1, 1], lambda: b"", snapshot=True)
            await scene.blocks.wait_for_labels()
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
        scene.page(lines, [0, 0, 1, 1], lambda: b"", snapshot=True)
        await scene.blocks.wait_for_labels()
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
        scene.page(lines, area, lambda: b"", snapshot=True)
        self.assertTrue(scene.unchanged(lines, area, exact=True))
        self.assertTrue(scene.unchanged(lines[:1], area))
        self.assertFalse(scene.unchanged(lines[:1], area, exact=True))

    async def test_a_suspended_scene_shows_nothing_and_starts_again(self) -> None:
        scene = await self.scene()
        lines = [{"text": "Open the gate", "box": [0.1, 0.1, 0.3, 0.04]}]
        scene.page(lines, [0, 0, 1, 1], lambda: b"", snapshot=True)
        await scene.blocks.wait_for_labels()
        scene.suspend()
        self.assertNotIn("blocks", scene.info())
        scene.page(lines, [0, 0, 1, 1], lambda: b"", snapshot=True)
        self.assertEqual([b["text"] for b in scene.info()["blocks"]], ["it:Open the gate"])

    async def test_a_still_page_keeps_its_text_when_the_ocr_reads_it_differently(self) -> None:
        scene = await self.scene()

        def read(text: str) -> str:
            line = {"text": text, "box": [0.1, 0.1, 0.8, 0.04]}
            scene.page([line], [0, 0, 1, 1], lambda: b"")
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
        scene.page(lines, area, lambda: b"")
        for _ in range(3):
            scene.page(lines[:3], area, lambda: b"")
            self.assertEqual(scene.texts, rows)
        scene.page(lines[:3], area, lambda: b"")
        self.assertEqual(scene.texts, rows[:3])
        # Another page replaces everything at once.
        scene.page([{"text": "The boat", "box": [0.5, 0.5, 0.2, 0.04]}], area, lambda: b"")
        self.assertEqual(scene.texts, ["The boat"])
