"""Read cells and wrapped dialogue from the same kind of OCR rows."""

import unittest
from itertools import pairwise
from typing import Any

from translate_game.grouping import paragraphs
from translate_game.panels import gather, spread
from translate_game.region import lines
from translate_game.scene import _lines

WIDTH, HEIGHT = 1280, 800
BLACK = bytes(WIDTH * HEIGHT * 3)
CHARACTER, WORD_HEIGHT = 8, 16
Row = list[tuple[int, str]]
INVENTORY = (
    ("Iron", "Gold", "Wood", "Coal"),
    ("Ruby", "Wool", "Salt", "Clay"),
    ("Bone", "Hide", "Sand", "Silk"),
)


def top(row: int) -> int:
    return 100 + 24 * row


def blocks(*rows: Row, doubtful: str = "") -> list[dict[str, Any]]:
    """One TSV line per row, with ordinary spaces inside each cell."""
    tsv = []
    for row, cells in enumerate(rows):
        number = 0
        for x, text in cells:
            for word in text.split():
                number += 1
                width = CHARACTER * len(word)
                confidence = 55 if word == doubtful else 96
                tsv.append(
                    f"5\t1\t1\t1\t{row + 1}\t{number}\t{x}\t{top(row)}\t{width}\t"
                    f"{WORD_HEIGHT}\t{confidence}\t{word}"
                )
                x += width + CHARACTER
    found = lines("\n".join(tsv), WIDTH, HEIGHT, BLACK, enhanced=True)
    return paragraphs(_lines(found, [0, 0, 1, 1]))


def texts(*rows: Row, doubtful: str = "") -> list[str]:
    return [block["text"] for block in blocks(*rows, doubtful=doubtful)]


def inventory(empty: str = "") -> list[Row]:
    rows: list[Row] = []
    for row, names in enumerate(INVENTORY):
        cells: Row = []
        for column, name in enumerate(names):
            if name != empty:
                x = 100 + 120 * column
                cells.extend([(x, name), (x + 64, str(10 + 4 * row + column))])
        rows.append(cells)
    return rows


class CellsTest(unittest.TestCase):
    def test_inventory_names_leave_every_count_visible(self) -> None:
        rows = inventory()
        found = blocks(*rows)
        self.assertCountEqual(
            [block["text"] for block in found], [name for row in INVENTORY for name in row]
        )
        for block in found:
            x, y, width, height = block["box"]
            left, right = round(x * WIDTH), round((x + width) * WIDTH)
            upper, lower = round(y * HEIGHT), round((y + height) * HEIGHT)
            for row, cells in enumerate(rows):
                if lower <= top(row) or upper >= top(row) + WORD_HEIGHT:
                    continue
                for start, count in cells[1::2]:
                    self.assertTrue(
                        right <= start or left >= start + len(count) * CHARACTER,
                        f"{block['text']} overlaps {count}",
                    )

    def test_settings_and_table_blocks_start_at_their_cells(self) -> None:
        settings = [
            [(100, "Music"), (196, "On")],
            [(100, "Motion"), (196, "Off")],
            [(100, "Shadows"), (196, "High")],
        ]
        table = [
            [(100, "Item"), (180, "Cost"), (260, "Type")],
            [(100, "Spear"), (180, "20"), (260, "Rare")],
            [(100, "Axe"), (180, "8"), (260, "Epic")],
        ]
        for rows in (settings, table):
            with self.subTest(rows=rows):
                expected = [
                    (text, x, top(row))
                    for row, cells in enumerate(rows)
                    for x, text in cells
                    if not text.isdigit()
                ]
                actual = [
                    (unit["text"], round(unit["box"][0] * WIDTH), round(unit["box"][1] * HEIGHT))
                    for unit in blocks(*rows)
                ]
                self.assertCountEqual(actual, expected)

    def test_short_choices_stay_apart_but_a_sentence_wraps(self) -> None:
        for rows, expected in (
            (["Wait", "leave", "fight"], ["Wait", "leave", "fight"]),
            (
                ["We should probably wait until", "the storm is over"],
                ["We should probably wait until the storm is over"],
            ),
        ):
            with self.subTest(rows=rows):
                self.assertCountEqual(texts(*([(100, row)] for row in rows)), expected)

    def test_tooltip_text_stays_out_of_the_item_list(self) -> None:
        found = texts(
            [(100, "Sword"), (180, "Heavy blade")],
            [(100, "Bow"), (180, "Deals damage.")],
            [(100, "Axe")],
        )
        for name in ("Sword", "Bow", "Axe"):
            self.assertIn(name, found)
        self.assertCountEqual(
            " ".join(found).split(), ["Sword", "Bow", "Axe", "Heavy", "blade", "Deals", "damage."]
        )

    def test_a_speaker_name_stays_above_the_wrapped_speech(self) -> None:
        self.assertCountEqual(
            texts([(100, "MIRA")], [(100, "please wait")], [(100, "for me.")]),
            ["MIRA", "please wait for me."],
        )

    def test_a_distant_short_label_needs_its_own_confidence(self) -> None:
        for word, expected in (
            ("xx", ["Travel"]),
            ("Axe", ["Travel", "Axe"]),
            ("HP", ["Travel", "HP"]),
        ):
            with self.subTest(word=word):
                self.assertCountEqual(
                    texts([(100, "Travel"), (400, word)], doubtful="xx"), expected
                )

    def test_justified_prose_is_one_sentence(self) -> None:
        self.assertEqual(
            texts(
                [(100, "We"), (130, "should"), (192, "wait"), (238, "until"), (292, "the")],
                [(100, "last"), (146, "of"), (176, "the"), (214, "guards"), (276, "leave")],
                [(100, "before"), (167, "crossing"), (250, "over"), (300, "to")],
                [(100, "safety.")],
            ),
            ["We should wait until the last of the guards leave before crossing over to safety."],
        )

    def test_coincident_word_starts_in_prose_are_not_columns(self) -> None:
        self.assertEqual(
            texts([(100, "We must reach the gate")], [(100, "by dawn while the guards sleep.")]),
            ["We must reach the gate by dawn while the guards sleep."],
        )

    def test_an_empty_inventory_cell_preserves_its_neighbours(self) -> None:
        self.assertCountEqual(
            texts(*inventory(empty="Wool")),
            [name for row in INVENTORY for name in row if name != "Wool"],
        )

    def test_two_words_in_one_cell_stay_together(self) -> None:
        self.assertCountEqual(
            texts([(100, "Iron Ore"), (196, "Gold")], [(100, "Clay"), (196, "Wood")]),
            ["Iron Ore", "Gold", "Clay", "Wood"],
        )

    def test_distant_rows_do_not_define_columns_for_each_other(self) -> None:
        self.assertCountEqual(
            texts([(100, "Open"), (164, "gate")], [], [], [], [], [(100, "Take"), (164, "key")]),
            ["Open gate", "Take key"],
        )

    def test_a_single_gap_of_two_row_heights_keeps_a_row_whole(self) -> None:
        self.assertEqual(texts([(100, "Save"), (164, "game")]), ["Save game"])


def words(text: str, *lefts: int) -> Row:
    return list(zip(lefts, text.split(), strict=True))


class ReviewTest(unittest.TestCase):
    """Screens that broke the first version."""

    def test_wide_spaces_of_justified_prose_are_not_columns(self) -> None:
        found = texts(
            words("We must reach the gate", 100, 142, 200, 266, 316),
            words("by dawn when the guards", 100, 140, 196, 252, 300),
            [(100, "change shifts.")],
        )
        self.assertEqual(found, ["We must reach the gate by dawn when the guards change shifts."])

    def test_a_heading_does_not_undo_the_list_below(self) -> None:
        rows = ([(100, text)] for text in ("Choose an action", "Wait", "leave", "fight"))
        self.assertEqual(texts(*rows), ["Choose an action", "Wait", "leave", "fight"])

    def test_a_name_can_look_like_a_small_word(self) -> None:
        found = texts([(100, "AN")], [(100, "please wait")], [(100, "for me.")])
        self.assertEqual(found, ["AN", "please wait for me."])

    def test_a_sure_word_does_not_need_more_confidence_beside_a_doubtful_one(self) -> None:
        tsv = "\n".join(
            f"5\t1\t1\t1\t1\t{i}\t{x}\t100\t{wide}\t16\t{sure}\t{text}"
            for i, (text, x, wide, sure) in enumerate(
                (("Kitsuragi", 10, 72, 62), ("xx", 400, 16, 55))
            )
        )
        found = lines(tsv, WIDTH, HEIGHT, BLACK, enhanced=True)
        self.assertEqual([line["text"] for line in found], ["Kitsuragi"])

    def test_far_scenery_needs_the_same_confidence_as_a_row_of_its_own(self) -> None:
        for noise, sure in (("ooo", 73), ("Ad", 87), ("I", 96)):
            with self.subTest(noise=noise):
                tsv = "\n".join(
                    f"5\t1\t1\t1\t1\t{i}\t{x}\t100\t48\t16\t{confidence}\t{text}"
                    for i, (text, x, confidence) in enumerate(
                        (("Travel", 100, 96), (noise, 400, sure))
                    )
                )
                found = lines(tsv, WIDTH, HEIGHT, BLACK, enhanced=True)
                self.assertEqual([line["text"] for line in found], ["Travel"])

    def test_words_without_tall_letters_do_not_make_a_space_look_wider(self) -> None:
        rows = (
            (
                ("We", 100, 16, 16),
                ("are", 130, 24, 10),
                ("over", 173, 28, 10),
                ("here", 220, 32, 16),
            ),
            (
                ("You", 100, 11, 16),
                ("can", 130, 24, 10),
                ("open", 173, 28, 10),
                ("it.", 220, 24, 16),
            ),
        )
        tsv = "\n".join(
            f"5\t1\t1\t1\t{row}\t{i}\t{x}\t{top(row) + 16 - tall}\t{wide}\t{tall}\t96\t{text}"
            for row, found in enumerate(rows)
            for i, (text, x, wide, tall) in enumerate(found)
        )
        read = _lines(lines(tsv, WIDTH, HEIGHT, BLACK, enhanced=True), [0, 0, 1, 1])
        self.assertEqual(
            [unit["text"] for unit in paragraphs(read)], ["We are over here You can open it."]
        )

    def test_columns_can_share_their_right_side(self) -> None:
        settings = (("Music", 224, "On"), ("Shadows", 200, "Ultra"), ("Motion", 216, "Off"))
        self.assertEqual(
            texts(*([(100, name), (x, value)] for name, x, value in settings)),
            [text for name, _, value in settings for text in (name, value)],
        )

    def test_a_longer_text_does_not_join_the_last_entry_of_a_list(self) -> None:
        rows = [[(100, text)] for text in ("Wait", "leave", "Fight")]
        self.assertEqual(texts(*rows, [(112, "press A")]), ["Wait", "leave", "Fight", "press A"])
        self.assertEqual(texts(*rows, [(100, "Run away")])[-1], "Run away")

    def test_a_sentence_with_one_word_for_each_row_stays_whole(self) -> None:
        rows = ([(100, text)] for text in ("Wait", "until", "dawn", "arrives."))
        self.assertEqual(texts(*rows), ["Wait until dawn arrives."])

    def test_the_lines_of_a_tooltip_stay_together_beside_a_list(self) -> None:
        found = texts(
            [(100, "Iron Sword"), (400, "A heavy blade that")],
            [(100, "Steel Axe"), (400, "breaks the shields.")],
            [(100, "Old Bow")],
        )
        self.assertIn("A heavy blade that breaks the shields.", found)
        self.assertEqual(len(found), 4)

    def test_justified_rows_that_end_in_line_are_not_columns(self) -> None:
        found = texts(
            words("We should leave", 100, 140, 212),
            words("and keep out", 100, 160, 228),
            [(100, "of sight.")],
        )
        self.assertEqual(found, ["We should leave and keep out of sight."])

    def test_a_sentence_in_a_very_narrow_box_stays_whole(self) -> None:
        rows = [[(100, text)] for text in ("Please", "wait", "until", "the", "storm", "ends.")]
        self.assertEqual(texts(*rows), ["Please wait until the storm ends."])

    def test_pronouns_in_line_stay_in_their_sentence(self) -> None:
        found = texts(words("If | wait", 100, 122, 134), words("do | die?", 100, 122, 134))
        self.assertEqual(found, ["If I wait do I die?"])

    def test_short_names_of_the_first_column_stay(self) -> None:
        for order in (("HP", "Health", "MP", "Magic"), ("Health", "HP", "Magic", "MP")):
            with self.subTest(order=order):
                tsv = "\n".join(
                    f"5\t1\t1\t1\t{i // 2 + 1}\t{i % 2}\t{100 + 120 * (i % 2)}\t{top(i // 2)}\t"
                    f"{8 * len(text)}\t16\t{85 if len(text) == 2 else 96}\t{text}"
                    for i, text in enumerate(order)
                )
                found = lines(tsv, WIDTH, HEIGHT, BLACK, enhanced=True)
                self.assertCountEqual([line["text"] for line in found], order)

    def test_a_border_is_neither_a_word_nor_a_proof(self) -> None:
        self.assertEqual(
            texts([(100, "Travel"), (400, "|"), (416, "xx")], doubtful="xx"), ["Travel"]
        )
        separated = texts(words("Save | load", 100, 140, 156), words("Play | exit", 100, 140, 156))
        self.assertNotIn("I", " ".join(separated).split())

    def test_replies_that_begin_alike_keep_their_pronoun(self) -> None:
        found = texts(
            words("1. | will go", 100, 124, 140, 180), words("2. | will stay", 100, 124, 140, 180)
        )
        self.assertEqual(found, ["I will go", "I will stay"])

    def test_a_longer_translation_cannot_reach_the_count_beside_it(self) -> None:
        rows = inventory()
        tsv = "\n".join(
            f"5\t1\t1\t1\t{row}\t{i}\t{x}\t{top(row)}\t{8 * len(text)}\t16\t96\t{text}"
            for row, cells in enumerate(rows)
            for i, (x, text) in enumerate(cells)
        )
        read = _lines(lines(tsv, WIDTH, HEIGHT, BLACK, enhanced=True), [0, 0, 1, 1])
        units = paragraphs(read)
        spread(units, gather(units, read), read, [0, 0, 1, 1])
        counts = {
            (row, name): x
            for row, cells in enumerate(rows)
            for (_, name), (x, _) in zip(cells[::2], cells[1::2], strict=True)
        }
        for unit in units:
            row = next(
                i for i, cells in enumerate(rows) if unit["text"] in [text for _, text in cells]
            )
            if "sides" in unit:
                self.assertLessEqual(unit["sides"][1] * WIDTH, counts[row, unit["text"]])

    def test_a_tip_under_a_table_does_not_cover_its_amounts(self) -> None:
        # Tesseract gives an amount far from its name a line of its own, and can miss one digit.
        names = ("Lantern oil", "Healing herbs", "Silver key")
        tips = (
            "A thick cloak that keeps out the rain and the cold wind.",
            "Nobody leaves without.",
        )
        frame = bytearray(BLACK)
        rows: list[tuple[int, int, str, bool]] = []
        for i, name in enumerate(names):
            rows += [(100, 100 + 40 * i, name, True), (300, 100 + 40 * i, "2", False)]
            rows.append((500, 100 + 40 * i, str(15 * (i + 1)), True))
        rows += [(100, 230 + 24 * i, tip, True) for i, tip in enumerate(tips)]
        tsv = []
        for number, (left, y, text, read) in enumerate(rows):
            x = left
            for word in text.split():
                across = CHARACTER * len(word)
                for line in range(y, y + WORD_HEIGHT):
                    start = (line * WIDTH + x) * 3
                    frame[start : start + 3 * across] = (b"\xff" * 9 + b"\0" * 3) * (across // 4)
                if read:
                    tsv.append(
                        f"5\t1\t{number}\t1\t1\t1\t{x}\t{y}\t{across}\t{WORD_HEIGHT}\t96\t{word}"
                    )
                x += across + CHARACTER
        for frames in (bytes(frame), b""):
            found = _lines(lines("\n".join(tsv), WIDTH, HEIGHT, frames), [0, 0, 1, 1])
            units = paragraphs(found)
            self.assertCountEqual([unit["text"] for unit in units if "text" in unit][:3], names)
            for panel in gather(units, found):
                x, y, across, down = panel["box"]
                for left, top_, text, read in rows:
                    # Without the pixels nothing can tell where the missed digit is.
                    if text[0].isdigit() and (read or frames):
                        inside = x * WIDTH < left + 4 < (x + across) * WIDTH
                        self.assertFalse(
                            inside and y * HEIGHT < top_ + 8 < (y + down) * HEIGHT, text
                        )

    def test_the_height_of_a_row_does_not_depend_on_its_letters(self) -> None:
        # The same font: "d" begins 6 pixels above "x" and "p" ends 6 pixels below it.
        tops = {"Lantern": (100, 121), "Rope": (100, 127), "Sun": (100, 121), "p.xx": (106, 127)}
        for word, (first, last) in tops.items():
            row = f"5\t1\t1\t1\t1\t1\t50\t{first}\t80\t{last - first}\t96\t{word}"
            (line,) = lines(row, WIDTH, HEIGHT)
            self.assertAlmostEqual(line["box"][1] * HEIGHT, 100, delta=1)
            self.assertAlmostEqual(line["box"][3] * HEIGHT, 27, delta=1)

    def test_two_letters_alone_are_text_only_if_they_are_a_word(self) -> None:
        for word, kept in (("il", False), ("on", True), ("OK", True), ("HP", True), ("ee", False)):
            row = f"5\t1\t1\t1\t1\t1\t50\t100\t20\t20\t96\t{word}"
            self.assertEqual(bool(lines(row, WIDTH, HEIGHT)), kept, word)

    def test_an_amount_alone_is_never_a_text(self) -> None:
        for amount in ("x2", "42", "€15"):
            tsv = "\n".join(
                f"5\t1\t{i}\t1\t1\t1\t100\t{100 + 22 * i}\t{8 * len(text)}\t20\t96\t{text}"
                for i, text in enumerate(("Reward", amount))
            )
            found = lines(tsv, WIDTH, HEIGHT)
            self.assertEqual([row.get("amount") for row in found], [None, True])
            units = paragraphs(_lines(found, [0, 0, 1, 1]))
            self.assertEqual([unit["text"] for unit in units], ["Reward"])
            self.assertEqual(paragraphs(_lines(found[1:], [0, 0, 1, 1])), [])

    def test_a_count_with_a_letter_beside_a_name_is_not_a_text(self) -> None:
        for count in ("x{}", "{}x"):
            rows = [
                [(x, count.format(text) if text.isdigit() else text) for x, text in row]
                for row in inventory()
            ]
            self.assertCountEqual(texts(*rows), [name for row in INVENTORY for name in row])

    def test_the_rows_of_a_tight_list_never_overlap(self) -> None:
        for pitch in (21, 22, 24, 30):
            for names in (("Save", "Load", "Exit"), ("Load", "Map", "Quit", "are")):
                tsv = "\n".join(
                    f"5\t1\t{i}\t1\t1\t1\t100\t{100 + pitch * i}\t60\t20\t96\t{name}"
                    for i, name in enumerate(names)
                )
                boxes = [line["box"] for line in lines(tsv, WIDTH, HEIGHT)]
                self.assertEqual(len(boxes), len(names))
                for above, below in pairwise(boxes):
                    self.assertLessEqual(above[1] + above[3], below[1] + 1e-9, (pitch, names))
                if names[0] == "Save":
                    heights = [round(box[3] * HEIGHT) for box in boxes]
                    self.assertLessEqual(max(heights) - min(heights), 1, pitch)

    def test_a_panel_leaves_an_icon_in_view_but_not_a_shade_of_the_game(self) -> None:
        shorter = "Follow the river to the village."
        rows = ((100, 308, shorter), (155, 445, "Leave the tower before the sun comes up."))
        for name, panels in (("icon", 0), ("shade", 1), ("outline", 1), ("shade and icon", 0)):
            for away in (12, 40):
                frame = bytearray()
                for y in range(HEIGHT):
                    row = bytearray(bytes((33, 49, 65)) * WIDTH)
                    if name.startswith("shade") and 50 <= y < 240:
                        for x in range(110):
                            more = round(45 * min(1, x / 40, (110 - x) / 40))
                            at = 3 * (408 + away + x)
                            row[at : at + 3] = bytes((33 + more, 49 + more, 65 + more))
                    if name.endswith("icon") and 102 <= y < 120:
                        # Over a shade, the icon stands where the colour changed already.
                        at = 408 + away + (56 if name.startswith("shade") else 0)
                        row[3 * at : 3 * (at + 18)] = b"\xff\xff\0" * 18
                    for top_, width, _ in rows:
                        if name == "outline" and top_ - 2 <= y < top_ + 24:
                            row[3 * 98 : 3 * (102 + width)] = bytes(3 * (width + 4))
                        if top_ <= y < top_ + 22:
                            row[300 : 300 + 3 * width] = (b"\xff" * 9 + row[:9]) * (
                                width // 6
                            ) + row[: 3 * (width % 6)]
                    frame += row
                tsv = "\n".join(
                    f"5\t1\t{i}\t1\t1\t1\t100\t{y}\t{width}\t22\t96\t{text}"
                    for i, (y, width, text) in enumerate(rows)
                )
                found = _lines(lines(tsv, WIDTH, HEIGHT, bytes(frame)), [0, 0, 1, 1])
                self.assertEqual(len(gather(paragraphs(found), found)), panels, (name, away))
