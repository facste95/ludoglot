"""Rows that Tesseract gives in pieces, and words that only their place makes sure."""

import unittest
from typing import Any

from translate_game.grouping import paragraphs, readable
from translate_game.region import lines

Word = tuple[str, int, int, int]  # Text, left side, top, confidence.


def read(*rows: tuple[Word, ...]) -> list[str]:
    """Read rows of words 10 pixels wide a letter and 16 pixels high."""
    table = [
        f"5\t1\t{number}\t1\t1\t{i}\t{left}\t{top}\t{len(text) * 10}\t16\t{sure}\t{text}"
        for number, row in enumerate(rows)
        for i, (text, left, top, sure) in enumerate(row)
    ]
    return [line["text"] for line in lines("\n".join(table), 1280, 800, enhanced=True)]


class RowsTest(unittest.TestCase):
    def test_the_parts_of_one_row_are_one_text(self) -> None:
        self.assertEqual(read((("Full", 10, 80, 95),), (("Screen", 62, 80, 95),)), ["Full Screen"])
        # Two buttons, and an amount beside a name.
        self.assertEqual(read((("Save", 10, 80, 95),), (("Load", 80, 80, 95),)), ["Save", "Load"])
        self.assertEqual(len(read((("Gold", 10, 80, 95),), (("250", 62, 80, 95),))), 2)

    def test_a_quote_that_was_not_read_does_not_split_the_row(self) -> None:
        found = read(
            (("Cut", 10, 80, 95), ("the", 48, 80, 95)),
            (("she", 104, 80, 95),),
            (("stuff", 160, 80, 95),),
        )
        self.assertEqual(found, ["Cut the she stuff"])

    def test_a_wide_space_inside_a_paragraph_does_not_split_the_row(self) -> None:
        def paragraph(second: int) -> list[str]:
            return read(
                (("Portofiro", 10, 80, 95), ("whole", 108, 80, 95), ("again", 166, 80, 95)),
                (("Crew", 10, 104, 95),),
                (("Disaster", 90, 104, 95), ("untold", 178, 104, 95)),
                (("black", 10, second, 95), ("page", 68, second, 95), ("there", 116, second, 95)),
            )

        self.assertIn("Crew Disaster untold", paragraph(128))
        self.assertIn("Crew", paragraph(400))

    def test_a_dim_word_beside_a_sure_one_comes_back(self) -> None:
        row = (("“My", 10, 80, 45), ("greatest", 48, 80, 40), ("failure", 136, 80, 96))
        self.assertEqual(read(row), ["My greatest failure"])
        self.assertEqual(read((("shape", 10, 80, 45), ("failure", 300, 80, 96))), ["failure"])

    def test_a_dim_word_with_an_apostrophe_does_not_break_its_sentence(self) -> None:
        row = (("thinking,", 10, 80, 97), ("aren't", 100, 80, 46), ("you?", 160, 80, 97))
        self.assertEqual(read(row), ["thinking, aren't you?"])

    def test_a_word_hard_to_read_inside_a_sentence_does_not_split_it(self) -> None:
        row = (("What's", 10, 80, 96), ("'occupation'", 72, 80, 19), ("context", 196, 80, 96))
        self.assertEqual(read(row), ["What's 'occupation' context"])
        # Before a sure word but after nothing, it can be scenery.
        self.assertEqual(read((("shape", 60, 80, 25), ("context", 120, 80, 96))), ["context"])

    def test_a_dim_word_ends_a_sentence_but_scenery_does_not(self) -> None:
        row = (("You", 10, 80, 96), ("are", 48, 80, 96), ("called", 86, 80, 96))
        self.assertEqual(read((*row, ("'Cleric'.", 150, 80, 40))), ["You are called 'Cleric'."])
        for noise, left in (("ty", 150), ("Yy.", 150), ("shape", 300)):
            self.assertEqual(read((*row, (noise, left, 80, 45))), ["You are called"])
        self.assertEqual(read((("Continue", 10, 80, 96), ("shape", 100, 80, 45))), ["Continue"])

    def test_a_choice_too_dark_to_read_stays_in_view(self) -> None:
        width, height = 400, 200
        rows = {20: "Look around the old harbour", 100: "What is an occupation in this town"}

        def found(dark: range) -> list[dict[str, Any]]:
            pixels = [bytearray(bytes((2, 14, 22)) * width) for _ in range(height)]
            for top, levels in ((20, 240), (100, 240), *((y, 45) for y in dark)):
                for y in range(top, top + (1 if levels == 45 else 20)):
                    for x in range(20, 320, 6):
                        pixels[y][3 * x : 3 * x + 6] = bytes((levels, 14, 22)) * 2
            words = [
                (word, 20 + 50 * i, top, 96)
                for top, text in rows.items()
                for i, word in enumerate(text.split())
            ]
            table = "\n".join(
                f"5\t1\t{top}\t1\t1\t{i}\t{left}\t{top}\t45\t20\t{sure}\t{word}"
                for i, (word, left, top, sure) in enumerate(words)
            )
            return lines(table, width, height, b"".join(pixels), enhanced=True)

        unread = found(range(60, 76))[0]["unread"]
        self.assertEqual(
            [round(n * s) for n, s in zip(unread, (400, 200) * 2, strict=True)][1::2], [60, 16]
        )
        # An underline is not a text.
        self.assertNotIn("unread", found(range(60, 63))[0])

    def test_a_grey_entry_needs_a_menu_around_it(self) -> None:
        grey = (("Continue", 10, 104, 55),)
        menu = (("Settings", 10, 80, 95),), (("Credits", 10, 128, 95),)
        self.assertIn("Continue", read(grey, *menu))
        self.assertEqual(read(grey), [])

    def test_the_same_label_twice_is_as_sure_as_the_first(self) -> None:
        self.assertEqual(read((("Off", 10, 80, 95),), (("Off", 10, 400, 62),)), ["Off", "Off"])
        self.assertEqual(read((("Off", 10, 80, 95),), (("Oft", 10, 400, 62),)), ["Off"])

    def test_the_word_that_a_narrow_box_cuts_stays(self) -> None:
        row = (("Windowed", 10, 80, 95), ("Full", 98, 80, 95), ("Scr…", 146, 80, 25))
        self.assertEqual(read(row), ["Windowed Full Scr…"])

    def test_a_drawn_line_and_a_bullet_are_not_words(self) -> None:
        self.assertEqual(read((("--", 10, 80, 95), ("Chapter", 38, 80, 95))), ["Chapter"])
        self.assertEqual(read((("o", 10, 80, 95), ("Search", 38, 80, 95))), ["Search"])
        row = (("O", 10, 80, 95), ("traveller", 28, 80, 95))
        self.assertEqual(read(row), ["O traveller"])

    def test_a_drawn_button_is_left_to_the_game(self) -> None:
        def with_button(text: str, height: int) -> str:
            table = (
                f"5\t1\t1\t1\t1\t1\t10\t80\t60\t16\t95\tSELECT\n"
                f"5\t1\t1\t1\t1\t2\t90\t70\t40\t{height}\t80\t{text}"
            )
            return str(lines(table, 1280, 800, enhanced=True)[0]["text"])

        self.assertEqual(with_button("(a)", 40), "SELECT")
        for misread in ("B)", "&)", "69)", "(AD", "[69", "(k;"):
            self.assertEqual(with_button(misread, 40), "SELECT", misread)
        self.assertEqual(with_button("(A)", 18), "SELECT (A)")
        self.assertEqual(with_button("[He", 40), "SELECT [He")

    def test_the_letters_of_a_key_are_not_part_of_its_action(self) -> None:
        self.assertEqual(read((("ra)", 10, 80, 90), ("ACTION", 48, 80, 95))), ["ACTION"])
        self.assertEqual(read((("rt", 10, 80, 92), ("ZOOM", 38, 80, 95))), ["ZOOM"])
        self.assertEqual(read((("to", 10, 80, 92), ("Zoom", 38, 80, 95))), ["to Zoom"])

    def test_a_tall_slash_does_not_make_the_row_taller(self) -> None:
        def height(slash: int) -> float:
            words = ("DIAL", 10, 80, 40, 16), ("/", 56, 74, 6, slash), ("MENU", 68, 80, 40, 16)
            table = "\n".join(
                f"5\t1\t1\t1\t1\t{i}\t{left}\t{top}\t{wide}\t{high}\t95\t{text}"
                for i, (text, left, top, wide, high) in enumerate(words)
            )
            return float(lines(table, 1280, 800)[0]["box"][3])

        self.assertEqual(height(26), height(12))

    def test_the_framed_values_of_a_game_are_left_alone(self) -> None:
        def amounts(text: str) -> bool:
            table = f"5\t1\t1\t1\t1\t1\t10\t80\t60\t16\t95\t{text}"
            return any(line.get("amount") for line in lines(table, 1280, 800, enhanced=True))

        for text in ("|DEL| 0", "FTG| 0", "rx) DEL 0"):
            with self.subTest(text):
                self.assertTrue(amounts(text))
        for text in ("DAY 1", "A) Yes", "10) Run", "Yes | Not", "OK", "HP"):
            with self.subTest(text):
                self.assertFalse(amounts(text))

    def test_a_reply_is_apart_from_the_one_above_when_its_number_is_not_read(self) -> None:
        def replies(second: float) -> list[str]:
            rows = (
                ("We were set-up. Dark forces", 0.40),
                ("conspiring.", 0.43),
                ("I broke it, in other words.", 0.50),
                ("Actually, that's enough about", second),
                ("that.", second + 0.03),
            )
            return [
                unit["text"]
                for unit in paragraphs(
                    [{"text": text, "box": [0.6, y, len(text) * 0.01, 0.02]} for text, y in rows]
                )
            ]

        self.assertIn("Actually, that's enough about that.", replies(0.545))
        self.assertEqual(len(replies(0.545)), 3)
        self.assertEqual(len(replies(0.53)), 2)

    def test_half_of_a_word_is_not_translated(self) -> None:
        self.assertFalse(readable("DOPPELG-"))
        self.assertTrue(readable("Well-known"))
        self.assertTrue(readable("Wait- who is there?"))

    def test_the_name_of_a_key_stays_as_it_is_on_the_keyboard(self) -> None:
        for text in ("Tab", "SHIFT", "Ctrl + Tab", "[Esc]", "LMB"):
            self.assertFalse(readable(text), text)
        for text in ("Shift gears", "Hold Tab", "Night shift", "Map"):
            self.assertTrue(readable(text), text)


if __name__ == "__main__":
    unittest.main()
