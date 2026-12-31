"""Rebuild paragraphs from OCR lines without joining the labels of a menu."""

import unittest
from typing import Any

from translate_game.grouping import paragraphs

HEIGHT, STEP, CHARACTER = 0.02, 0.026, 0.006


def column(*texts: str, top: float = 0.1, left: float = 0.7) -> list[dict[str, Any]]:
    return [
        {"text": text, "box": [left, top + i * STEP, len(text) * CHARACTER, HEIGHT]}
        for i, text in enumerate(texts)
    ]


def joined(*texts: str) -> list[str]:
    return [unit.get("lead", "") + unit["text"] for unit in paragraphs(column(*texts))]


class ParagraphsTest(unittest.TestCase):
    def test_a_stressed_word_does_not_open_a_list_item(self) -> None:
        self.assertEqual(
            joined("2.- This is a very strange and quite", "*very* mysterious thing to say."),
            ["2.- This is a very strange and quite *very* mysterious thing to say."],
        )
        self.assertEqual(len(joined("* Take the silver key", "* Leave it on the table")), 2)

    def test_a_dialogue_is_one_block_for_each_speaker(self) -> None:
        self.assertEqual(
            joined(
                "INNKEEPER — You were the last one to leave the",
                "bar that night. I had to carry your bag upstairs",
                "because you could not stand up on your own.",
                "Nobody else saw it.",
                "LOGIC [Medium: Success] — If she carried the bag,",
                "Ruby must know that the badge was not in it.",
            ),
            [
                (
                    "INNKEEPER — You were the last one to leave the bar that night. I had to carry "
                    "your bag upstairs because you could not stand up on your own. Nobody else "
                    "saw it."
                ),
                (
                    "LOGIC [Medium: Success] — If she carried the bag, Ruby must know that the "
                    "badge was not in it."
                ),
            ],
        )

    def test_numbered_choices_stay_apart_and_keep_their_second_line(self) -> None:
        choices = (
            "1. Tell her that you never had a badge in the first",
            "place",
            "2. Ask who else was in the bar that night.",
            "3. Leave.",
        )
        self.assertEqual(joined(*choices), [f"{choices[0]} place", *choices[2:]])
        self.assertEqual(paragraphs(column(*choices))[-1]["lead"], "3. ")
        self.assertEqual(paragraphs(column(*choices))[-1]["text"], "Leave.")

    def test_a_name_with_a_capital_does_not_split_a_quote(self) -> None:
        lines = (
            'He closes his notebook. "We should ask',
            "Ruby about the lorry before she leaves.",
        )
        self.assertEqual(joined(*lines), [" ".join(lines)])
        self.assertEqual(joined("We can still save", "Mara."), ["We can still save Mara."])

    def test_quest_titles_stay_apart_from_their_wider_descriptions(self) -> None:
        rows = (
            "A Call to Arms",
            "Find the guard in the market.",
            "The Last Ride",
            "Bring the horses to the castle.",
        )
        self.assertEqual(joined(*rows), list(rows))

    def test_a_check_stays_above_the_answer_of_a_dialogue(self) -> None:
        # Tesseract reads the small capitals of "DC" as "Dc".
        for title in ("DEXTERITY DC 8: SUCCESS", "EXTERITY Dc 8: SUCCESS"):
            rows = (title, "Dead? How can you be dead?")
            self.assertEqual(joined(*rows), list(rows))
        # A language without capitals has no names in capitals.
        rows = ("旧城墙后面的守卫们说他们会一直等到", "天亮的时候。")
        self.assertEqual(1, len(paragraphs(column(*rows), "zh-Hans")))

    def test_a_wrapped_chat_message_stops_at_the_next_sender(self) -> None:
        rows = ("Lena: I am going to", "the other side of the river", "Milo: Wait for me")
        self.assertEqual(joined(*rows), [f"{rows[0]} {rows[1]}", rows[2]])

    def test_a_short_value_in_the_next_column_is_not_a_continuation(self) -> None:
        label = column("Limit frame rate to")
        number = column("5", top=0.1 + STEP, left=0.7 + 19.5 * CHARACTER)
        self.assertEqual([u["text"] for u in paragraphs(label + number)], ["Limit frame rate to"])

    def test_menus_and_unnumbered_choices_stay_apart(self) -> None:
        for lines in (
            ("Continue", "New game", "Load game", "Options"),
            ("Show subtitles for every character", "Enable motion blur in cutscenes"),
            ("Tell him the truth about the badge.", "Leave without saying a word to him."),
            ("MASTER VOLUME", "MUSIC VOLUME", "VOICE VOLUME"),
        ):
            with self.subTest(lines[0]):
                self.assertEqual(joined(*lines), list(lines))

    def test_a_wide_space_ends_a_paragraph(self) -> None:
        above = column("The harbour is closed and the")
        below = column("lorries wait in the street.", top=0.2)
        self.assertEqual(len(paragraphs(above + below)), 2)

    def test_a_block_covers_its_lines_and_knows_their_height(self) -> None:
        (unit,) = paragraphs(column("The harbour is closed and the", "lorries wait."))
        for value, expected in zip(
            unit["box"], [0.7, 0.1, 29 * CHARACTER, STEP + HEIGHT], strict=True
        ):
            self.assertAlmostEqual(value, expected)
        self.assertEqual((unit["line"], unit["rows"]), (HEIGHT, 2))

    def test_a_block_knows_the_width_of_its_letters_and_how_far_it_hangs(self) -> None:
        rows = column("RUBY - The gate is closed and", "nobody has the key.")
        rows[1]["box"][0] += 0.01
        unit = paragraphs(rows)[0]
        self.assertAlmostEqual(unit["indent"], 0.01)
        # Letters are about half as wide as the size of their font.
        self.assertTrue(1.7 * CHARACTER < unit["em"] < 2.4 * CHARACTER, unit["em"])
        wide = paragraphs([{**rows[0], "box": [0.1, 0.1, 58 * CHARACTER, HEIGHT]}])[0]
        self.assertAlmostEqual(
            wide["em"], 2 * paragraphs([rows[0]])[0]["em"] * 29 / len(rows[0]["text"])
        )
        self.assertNotIn("indent", wide)

    def test_a_centred_paragraph_keeps_a_name_and_a_short_last_line(self) -> None:
        def centred(*texts: str) -> list[dict[str, Any]]:
            return [
                {
                    "text": text,
                    "box": [0.8 - len(text) * CHARACTER / 2, 0.1 + i * STEP, len(text) * CHARACTER]
                    + [HEIGHT],
                }
                for i, text in enumerate(texts)
            ]

        for lines in (
            (
                "Do you have a plan behind Doctor",
                "Hendrika's back? Leave the inn after",
                "midnight.",
            ),
            (
                'Vesterholt is spoken "VES-ter-holt"; the',
                "name Aukje is spoken as in the north and",
                "with no other sound; Hendrika is spoken",
                '"HEN-dree-ka"',
            ),
        ):
            with self.subTest(lines[0]):
                self.assertEqual(
                    [u["text"] for u in paragraphs(centred(*lines))], [" ".join(lines)]
                )
        title = centred(
            "The road to the old harbour is closed until", "somebody repairs the bridge.", "Tasks"
        )
        self.assertEqual([unit["text"] for unit in paragraphs(title)][-1], "Tasks")
