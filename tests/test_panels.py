import unittest
from typing import Any

from translate_game.colors import contrast, distance, legible, middle
from translate_game.grouping import paragraphs, readable
from translate_game.layout import Layouts, Screen, _measured_gap, checked_screens, names, units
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
        panels = gather(found, [])
        inks(found, [])
        self.assertEqual(len(panels), 1)
        self.assertEqual(panels[0]["count"], 4)
        self.assertEqual({unit["panel"] for unit in found}, {0})
        self.assertEqual(len({unit["line"] for unit in found}), 1)
        self.assertEqual([unit["color"] for unit in found], [PALE, PALE, RED, RED])

    def test_a_menu_is_not_a_panel(self) -> None:
        found = paragraphs(MENU)
        self.assertEqual(len(found), len(MENU))
        self.assertEqual(gather(found, []), [])

    def test_a_button_with_its_own_colour_stays_out(self) -> None:
        button = line("CONTINUE", 0.36, width=0.2, background="#8f2610")
        found = paragraphs([*DIALOGUE, button])
        panels = gather(found, [])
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
        panels = gather(found, [], rows)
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

    def test_tall_panel_does_not_waste_the_space_beside_a_short_label(self) -> None:
        row = line("BACK", 0.35, x=0.56, width=0.04)
        units = paragraphs([row])
        spread(units, [{"box": [0.72, 0.1, 0.24, 0.8]}], [row], [0, 0, 1, 1])
        self.assertGreater(units[0]["sides"][1], 0.65)
        self.assertLess(units[0]["sides"][1], 0.72)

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


def zone(name: str, unit: str, box: list[float], **more: Any) -> dict[str, Any]:
    role = more.pop("role", "description" if unit == "paragraph" else "menu")
    return {
        "name": name,
        "unit": unit,
        "role": role,
        "align": "left",
        "box": box,
        "gap": None,
    } | more


CENTRE = [
    line(f"SETTING {word}", 0.2 + i * 0.05, x=0.4, width=0.1)
    for i, word in enumerate(["ALPHA", "BRAVO", "DELTA", "GAMMA"])
]
HELP = [
    line("TIME", 0.10, x=0.80, width=0.05),
    line("The day goes on while you choose what to say", 0.14, x=0.72),
    line("and it stops while you walk alone.", 0.165, x=0.72, width=0.2),
    line("TASKS", 0.21, x=0.80, width=0.05),
    line("Finish your tasks to learn something new and", 0.25, x=0.72),
    line("look for the people who know the town best", 0.275, x=0.72),
    line("before the evening comes.", 0.30, x=0.72, width=0.15),
]
PAGES = checked_screens(
    [
        {
            "name": "Pause menu",
            "zones": [
                zone("Central menu", "line", [0.4, 0.2, 0.1, 0.172], line=0.022, rows=4),
                zone("Right menu", "paragraph", [0.72, 0.1, 0.24, 0.222], line=0.022, rows=7),
            ],
        }
    ]
)


class KnownScreenTest(unittest.TestCase):
    def layouts(self, screens: list[Screen]) -> Layouts:
        layouts = Layouts(None, None)
        layouts._known = screens
        return layouts

    def test_titles_in_the_middle_of_a_column_stay_apart(self) -> None:
        found = [unit for unit in units([*CENTRE, *HELP], PAGES[0]["zones"]) if unit["zone"] == 1]
        self.assertEqual([unit["rows"] for unit in found], [1, 2, 1, 3])
        self.assertEqual([unit["align"] for unit in found], ["center", "left", "center", "left"])

    def test_a_title_between_two_paragraphs_does_not_measure_their_spacing(self) -> None:
        self.assertIsNone(_measured_gap([HELP[1:3], HELP[4:]], HELP))
        self.assertIsNotNone(_measured_gap([HELP[1:3], HELP[4:]], [*HELP[1:3], *HELP[4:]]))

    def test_recognizes_a_page_without_any_model(self) -> None:
        layouts = self.layouts(PAGES)
        self.assertIsNotNone(layouts.units([*CENTRE, *HELP]))
        self.assertEqual((layouts.name, layouts.state), ("Pause menu", "ready"))

    def test_another_page_of_the_same_menu_is_not_the_known_one(self) -> None:
        layouts = self.layouts(PAGES)
        self.assertIsNone(layouts.units(CENTRE))
        self.assertIsNone(layouts.units(DIALOGUE))

    def test_a_line_of_another_colour_does_not_belong_to_a_button(self) -> None:
        layout = checked_screens(
            [
                {
                    "zones": [
                        zone("Dialogue", "paragraph", [0.65, 0.1, 0.24, 0.1], background=DARK),
                        zone("Button", "line", [0.65, 0.2, 0.1, 0.03], background="#8f2610"),
                    ]
                }
            ]
        )[0]["zones"]
        found = units(DIALOGUE, layout)
        self.assertEqual({unit["zone"] for unit in found}, {0})

    def test_the_colours_of_the_user_win(self) -> None:
        screens = checked_screens(PAGES)
        screens[0]["zones"][1].update(background="#001020", color="#ffee00", fixed=True)
        found = units([*CENTRE, *HELP], screens[0]["zones"])
        panels = gather(found, screens[0]["zones"])
        inks(found, screens[0]["zones"])
        self.assertEqual(panels[0]["background"], "#001020")
        self.assertEqual({u["color"] for u in found if u["zone"] == 1}, {"#ffee00"})

    def test_screens_have_different_names(self) -> None:
        blank = {**PAGES[0], "name": ""}
        self.assertEqual(
            names([PAGES[0], PAGES[0], blank]), ["Pause menu", "Pause menu 2", "Screen 3"]
        )


if __name__ == "__main__":
    unittest.main()
