import unittest
from typing import Any

from translate_game.colors import contrast, distance, legible, middle
from translate_game.grouping import paragraphs, readable
from translate_game.panels import gather, inks, spread

DARK, PALE, RED = "#131211", "#d1d6c1", "#ef5520"


def line(text: str, y: float, x: float = 0.65, width: float = 0.24, **look: str) -> dict[str, Any]:
    return {"text": text, "box": [x, y, width, 0.022], "background": DARK, "ink": PALE} | look


# The shape of a conversation in a role-playing game, with invented text.
DIALOGUE = [
    line("ANNA MILLER - “The ferry left before dawn and", 0.10),
    line("nobody at the harbour saw who was on board", 0.125),
    line("that night.”", 0.15, width=0.08),
    line("YOU - “Tell me about the lamp that was found", 0.20),
    line("near the old pier.”", 0.225, width=0.12),
    line("1. - “I want to see the harbour log.”", 0.30, width=0.20, ink=RED),
    line("2. - “Goodbye.”", 0.33, width=0.09, ink=RED),
]
MENU = [
    line(text, 0.3 + i * 0.06, x=0.4, width=0.012 * len(text))
    for i, text in enumerate(["CONTINUE", "SAVE GAME", "LOAD GAME", "OPTIONS", "QUIT"])
]


class ColorsTest(unittest.TestCase):
    def test_measures(self) -> None:
        self.assertEqual(distance("#102030", "#112a31"), 10)
        self.assertEqual(middle(["#000000", "#101010", "#ffffff"]), "#101010")
        self.assertAlmostEqual(contrast("#000000", "#ffffff"), 21, places=1)

    def test_keeps_a_readable_colour_of_the_game_and_replaces_the_others(self) -> None:
        self.assertEqual(legible(RED, DARK), RED)
        for bg in [DARK, "#fafafa"]:
            corrected = legible("#ca3f1a", bg)
            self.assertGreaterEqual(contrast(corrected, bg), 4.5)
            self.assertNotIn(corrected, ("#000000", "#ffffff"))
        self.assertGreater(contrast(legible("#202020", DARK), DARK), 7)
        self.assertGreater(contrast(legible("#fefefe", "#ffffff"), "#ffffff"), 7)


class PanelsTest(unittest.TestCase):
    def test_a_conversation_is_one_panel_with_its_paragraphs(self) -> None:
        found = paragraphs(DIALOGUE)
        self.assertEqual([unit["rows"] for unit in found], [3, 2, 1, 1])
        panels = gather(found)
        inks(found)
        self.assertEqual(len(panels), 1)
        self.assertEqual(panels[0]["count"], 4)
        self.assertEqual({unit["panel"] for unit in found}, {0})
        self.assertEqual(len({unit["line"] for unit in found}), 1)
        self.assertEqual([unit["color"] for unit in found], [PALE, PALE, RED, RED])
        self.assertEqual(len({unit["em"] for unit in found}), 1)

    def test_a_menu_is_not_a_panel(self) -> None:
        found = paragraphs(MENU)
        self.assertEqual(len(found), len(MENU))
        self.assertEqual(gather(found), [])

    def test_a_button_with_its_own_colour_stays_out(self) -> None:
        button = line("CONTINUE", 0.36, width=0.2, background="#8f2610")
        found = paragraphs([*DIALOGUE, button])
        panels = gather(found)
        self.assertEqual(len(panels), 1)
        self.assertNotIn("panel", next(unit for unit in found if unit["text"] == "CONTINUE"))

    def test_clocks_and_codes_are_not_text(self) -> None:
        self.assertEqual(
            [readable(t) for t in ("11:00", "2940 x 1912", "Day 1")], [False, False, True]
        )


def envelope(item: dict[str, Any]) -> list[float]:
    """All the space that the overlay may fill for a block or a panel."""
    x, y, width, _ = item["box"]
    left, right = item.get("sides", (x, x + width))
    return [left, y, right, y + item["room"]]


class SpaceTest(unittest.TestCase):
    def layout(self, rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[Any]]:
        found = paragraphs(rows)
        panels = gather(found, rows)
        spread(found, panels, rows, [0, 0, 1, 1])
        return found, panels

    def assert_apart(self, items: list[dict[str, Any]]) -> None:
        for i, item in enumerate(items):
            a = envelope(item)
            x, y, width, height = item["box"]
            self.assertLessEqual(a[0], x)
            self.assertGreaterEqual(a[2], x + width - 1e-9)
            self.assertGreaterEqual(a[3], y + height - 1e-9)
            for other in items[:i]:
                b = envelope(other)
                across = min(a[2], b[2]) - max(a[0], b[0])
                down = min(a[3], b[3]) - max(a[1], b[1])
                self.assertFalse(across > 1e-9 and down > 1e-9, (item, other))

    def test_two_labels_in_a_row_divide_the_space_between_them(self) -> None:
        rows = [line("ARCHIVE", 0.9, x=0.4, width=0.06), line("CONTRACTS", 0.9, x=0.5, width=0.08)]
        found, _ = self.layout(rows)
        self.assert_apart(found)
        self.assertGreater(found[0]["sides"][1], 0.46)
        self.assertLess(found[1]["sides"][0], 0.5)

    def test_diagonal_rows_with_subpixel_overlap_share_their_gap(self) -> None:
        rows = [
            line("QWERTY", 0.3, x=0.6, width=0.05),
            line("VIBRATION", 0.3219, x=0.51, width=0.06),
        ]
        found, _ = self.layout(rows)
        self.assert_apart(found)

    def test_a_widened_label_does_not_grow_over_the_row_below(self) -> None:
        # The second one is not under the original of the first, only under its wider translation.
        rows = [line("HELP", 0.2, x=0.45, width=0.03), line("PAUSE MENU", 0.25, x=0.5, width=0.07)]
        found, _ = self.layout(rows)
        self.assertGreater(found[0]["sides"][1], found[1]["sides"][0])
        self.assertAlmostEqual(found[0]["room"], 0.05)
        self.assert_apart(found)

    def test_a_menu_with_many_columns_never_overlaps(self) -> None:
        words = ["OFF", "SAVE GAME", "MAP", "CHARACTER SHEET", "HELP", "ZOOM IN"]
        rows = [
            line(words[(i * 5 + j) % 6], 0.1 + i * 0.03, x=0.05 + j * 0.19 + i % 3 * 0.02, width=w)
            for i in range(20)
            for j, w in enumerate((0.03, 0.09, 0.06, 0.14, 0.04))
        ]
        found, panels = self.layout(rows)
        self.assertEqual((len(found), panels), (100, []))
        self.assert_apart(found)

    def test_a_price_that_is_not_translated_keeps_its_place(self) -> None:
        rows = [line("OLD LAMP", 0.3, x=0.3, width=0.1), line("1250", 0.3, x=0.42, width=0.04)]
        found, _ = self.layout(rows)
        self.assertEqual(len(found), 1)
        self.assertLess(found[0]["sides"][1], 0.42)

    def test_a_label_does_not_enter_a_panel_beside_it(self) -> None:
        rows = [*DIALOGUE, line("GOODBYE", 0.33, x=0.58, width=0.06)]
        found, panels = self.layout(rows)
        self.assertEqual(len(panels), 1)
        self.assert_apart([*panels, *(unit for unit in found if "panel" not in unit)])

    def test_a_centred_tip_below_a_blank_row_has_its_own_background(self) -> None:
        rows = [
            *DIALOGUE,
            line("The ferry sails every evening", 0.40, x=0.67, width=0.20, background="#231610"),
            line("after dark.", 0.426, x=0.73, width=0.08, background="#231610"),
        ]
        found, panels = self.layout(rows)
        self.assertEqual([panel["count"] for panel in panels], [4])
        tip = found[-1]
        self.assertNotIn("panel", tip)
        self.assertEqual((tip["rows"], tip["background"]), (2, "#231610"))
        self.assertEqual(tip["align"], "center")
        self.assertAlmostEqual(panels[0]["box"][1] + panels[0]["box"][3], 0.352)
        self.assert_apart([*panels, tip])

    def test_a_title_in_the_middle_of_its_column_stays_there(self) -> None:
        middle = 0.67 + 0.20 / 2
        rows = [
            line("Rest", 0.1, x=middle - 0.02, width=0.04),
            line("Sit on a bench to pass the time", 0.126, x=0.67, width=0.20),
            line("until the next morning.", 0.152, x=0.67, width=0.15),
        ]
        found, panels = self.layout(rows)
        self.assertEqual([unit.get("align") for unit in found], ["center", None])
        self.assertEqual(len(panels), 1)

    def test_a_subtitle_stays_whole_over_a_varied_scene(self) -> None:
        rows = [
            line("Did you really think I would let", 0.8, background="#203a60"),
            line("you walk out of here?", 0.826, background="#a08c70"),
        ]
        found, _ = self.layout(rows)
        self.assertEqual([unit["rows"] for unit in found], [2])

    def test_a_tooltip_does_not_absorb_the_menu_under_it(self) -> None:
        rows = [
            line("Wait for a friend to", 0.1, background=PALE, ink=DARK),
            line("arrive at the castle.", 0.126, background=PALE, ink=DARK),
            line("new game", 0.152, width=0.08),
            line("load game", 0.178, width=0.09),
        ]
        found, panels = self.layout(rows)
        self.assertEqual([unit["rows"] for unit in found], [2, 1, 1])
        self.assertEqual(panels, [])
        self.assert_apart(found)

    def test_a_wider_item_description_cannot_hide_the_price_beside_the_name(self) -> None:
        rows = [
            line("The Sword of Ice", 0.1, width=0.12),
            line("25", 0.1, x=0.79, width=0.02),
            line("Freezes nearby enemies.", 0.126, width=0.18),
        ]
        found, panels = self.layout(rows)
        self.assertEqual([u["text"] for u in found], [rows[0]["text"], rows[2]["text"]])
        self.assertEqual(panels, [])
        self.assertLess(found[0]["sides"][1], 0.79)
        self.assert_apart(found)

    def test_tall_panel_does_not_waste_the_space_beside_a_short_label(self) -> None:
        row = line("BACK", 0.35, x=0.56, width=0.04)
        units = paragraphs([row])
        spread(units, [{"box": [0.72, 0.1, 0.24, 0.8]}], [row], [0, 0, 1, 1])
        self.assertGreater(units[0]["sides"][1], 0.65)
        self.assertLess(units[0]["sides"][1], 0.72)

    def test_a_panel_does_not_hide_a_choice_that_was_not_read(self) -> None:
        rows = [
            line("What is an occupation in this town, then?", 0.3),
            line("I would rather not say anything to you today.", 0.37),
        ]
        self.assertEqual([panel["count"] for panel in gather(paragraphs(rows))], [2])
        rows[0]["unread"] = [0.65, 0.335, 0.2, 0.022]
        units = paragraphs(rows)
        self.assertEqual(gather(units, rows), [])
        spread(units, [], rows, [0, 0, 1, 1])
        self.assertLessEqual(units[0]["box"][1] + units[0]["room"], 0.335)

    def test_a_panel_does_not_hide_a_text_beside_its_title(self) -> None:
        rows = [
            line("WORK COMPLETE", 0.55, x=0.33, width=0.13),
            line("TITLE / FREE", 0.55, x=0.54, width=0.1),
            line("Your first house", 0.58, x=0.33, width=0.2),
            line("Your title is secure. Keep on building here or", 0.62, x=0.33, width=0.3),
            line("start a colony beyond the sea.", 0.645, x=0.33, width=0.2),
        ]
        found, panels = self.layout(rows)
        self.assertEqual(len(panels), 1)
        self.assertEqual(
            [unit["text"][:10] for unit in found if "panel" in unit], ["Your first", "Your title"]
        )
        self.assert_apart([*panels, *(unit for unit in found if "panel" not in unit)])
