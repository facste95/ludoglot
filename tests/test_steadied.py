import unittest
from typing import Any

from translate_game.scene import MAX_MISSED, _missed, _steadied


def line(text: str, x: float, y: float = 0.2) -> dict[str, Any]:
    return {"text": text, "box": [x, y, len(text) * 0.01, 0.03]}


PAGE = [
    line("PSEUDOPOD", 0.6, 0.1),
    line("Cut the 'she' stuff, that's me", 0.6, 0.2),
    line("It is, and was.", 0.6, 0.3),
    line("No sense in rehashing the past.", 0.6, 0.4),
]


class SteadiedTest(unittest.TestCase):
    def read(self, *lines: dict[str, Any]) -> list[dict[str, Any]]:
        rest = [item for item in PAGE if item["box"][1] != 0.2]
        found = _steadied(PAGE, [*rest, *lines])
        return [item for item in found if item["box"][1] == 0.2]

    def test_a_line_read_in_pieces_stays_whole(self) -> None:
        found = self.read(line("Cut the", 0.6), line("she", 0.69), line("stuff, that's me", 0.74))
        self.assertEqual([item["text"] for item in found], ["Cut the 'she' stuff, that's me"])
        self.assertNotIn("missed", found[0])

    def test_a_line_without_a_word_stays_for_a_few_readings(self) -> None:
        found = self.read(line("Cut the", 0.6), line("stuff, that's me", 0.74))
        self.assertEqual(found[0]["text"], "Cut the 'she' stuff, that's me")
        self.assertEqual(found[0]["missed"], 1)
        old = [item | {"missed": MAX_MISSED} if item["box"][1] == 0.2 else item for item in PAGE]
        new = [item for item in PAGE if item["box"][1] != 0.2]
        new += [line("Cut the", 0.6), line("stuff, that's me", 0.74)]
        self.assertIn("Cut the", [item["text"] for item in _steadied(old, new)])

    def test_a_lost_character_can_be_the_one_that_forbids(self) -> None:
        old = [*PAGE, line("不允许进入此区域", 0.1, 0.9)]
        found = _steadied(old, [*PAGE, line("允许进入此区域", 0.11, 0.9)])
        self.assertEqual(found[-1]["text"], "允许进入此区域")

    def test_the_first_letter_that_was_lost_comes_back(self) -> None:
        old = [*PAGE, line("DAY 1", 0.9, 0.9)]
        found = _steadied(old, [*PAGE, line("AY 1", 0.91, 0.9)])
        self.assertEqual(found[-1]["text"], "DAY 1")

    def test_another_text_replaces_the_old_one(self) -> None:
        for text in ("Cut the 'he' stuff, it's you", "Leave", "Do not cut the stuff"):
            with self.subTest(text):
                self.assertEqual([item["text"] for item in self.read(line(text, 0.6))], [text])

    def test_a_shorter_text_does_not_leave_the_old_one_under_it(self) -> None:
        new = _steadied(PAGE, [PAGE[0], line("Leave", 0.6), *PAGE[2:]])
        self.assertEqual(_missed(PAGE, new), [])

    def test_two_halves_with_the_same_words_are_one_line(self) -> None:
        old = [*PAGE, line("Full Screen", 0.2, 0.9)]
        new = _steadied(old, [*PAGE, line("Full", 0.2, 0.9), line("Screen", 0.25, 0.9)])
        self.assertEqual([item["text"] for item in new], [item["text"] for item in old])

    def test_a_number_that_changes_is_new(self) -> None:
        old = [*PAGE, line("DAY 1", 0.9, 0.9)]
        found = _steadied(old, [*PAGE, line("DAY 2", 0.9, 0.9)])
        self.assertEqual(found[-1]["text"], "DAY 2")

    def test_a_shorter_text_on_another_page_is_new(self) -> None:
        found = _steadied(PAGE, [line("Cut the", 0.6), line("stuff, that's me", 0.74)])
        self.assertEqual([item["text"] for item in found], ["Cut the", "stuff, that's me"])


if __name__ == "__main__":
    unittest.main()
