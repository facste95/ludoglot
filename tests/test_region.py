import unittest

from translate_game.panels import spread
from translate_game.region import lines
from translate_game.scene import _lines


class LinesTest(unittest.TestCase):
    def test_icon_and_border_constrain_a_label_inside_a_crop(self) -> None:
        row = "5\t1\t1\t1\t1\t1\t30\t0\t40\t16\t96\tSAVE"
        icon = b"\xff" * 3
        strip = bytearray(300)
        for x in [20, 84]:
            strip[3 * x : 3 * x + 3] = icon
        rgb = bytearray(strip * 16)
        rgb[2 * 300 + 3 * 25 : 2 * 300 + 3 * 26] = icon  # one fleck is not an edge
        found = lines(row, 100, 16, bytes(rgb))
        self.assertEqual(found[0]["clearance"], [0.22, 0.82])
        area = [0.1, 0, 0.5, 1]
        placed = _lines(found, area)
        item = {**placed[0], "rows": 1}
        spread([item], [], placed, area)
        self.assertAlmostEqual(item["sides"][0], 0.21)
        self.assertAlmostEqual(item["sides"][1], 0.51)
        found[0]["clearance"] = [True, 4]
        self.assertNotIn("clearance", _lines(found, area)[0])

    def test_letters_read_in_the_scenery_are_left_out(self) -> None:
        row = "5\t1\t{}\t1\t1\t1\t64\t80\t180\t32\t{}\t{}"
        table = "\n".join((row.format(1, 96.5, "Open"), row.format(2, 12.1, "Wx~")))
        self.assertEqual([line["text"] for line in lines(table, 1280, 800)], ["Open"])

    def test_short_and_doubtful_words_and_drawn_buttons_are_not_text(self) -> None:
        def read(*words: tuple[str, float, int], enhanced: bool = True) -> list[str]:
            rows = (
                f"5\t1\t1\t1\t1\t{i}\t{left}\t80\t60\t16\t{sure}\t{text}"
                for i, (text, sure, left) in enumerate(words)
            )
            return [line["text"] for line in lines("\n".join(rows), 1280, 800, enhanced=enhanced)]

        for word, sure in (("ee", 60), ("wey", 56), ("ooo", 73), ("Ad", 87), ("I", 96), ("4)", 95)):
            with self.subTest(word=word):
                self.assertEqual(read((word, sure, 10)), [])
        for word, sure in (("OK", 95), ("MAP", 95), ("Save", 80), ("Kitsuragi", 62)):
            with self.subTest(word=word):
                self.assertEqual(read((word, sure, 10)), [word])
        # A doubtful word beside a sure one stays, but an icon does not.
        self.assertEqual(read(("©)", 95, 10), ("a", 52, 80), ("castle", 96, 150)), ["a castle"])
        self.assertEqual(read(("HELP", 96, 10), ("QUICKSAVE", 90, 200)), ["HELP", "QUICKSAVE"])

    def test_a_stroke_in_a_sentence_is_the_pronoun_and_a_border_is_not(self) -> None:
        def read(*words: tuple[str, int, int, int]) -> str:
            rows = (
                f"5\t1\t1\t1\t1\t{i}\t{left}\t80\t{wide}\t{high}\t93\t{text}"
                for i, (text, left, wide, high) in enumerate(words)
            )
            return str(lines("\n".join(rows), 1280, 800)[0]["text"])

        numbered = read(("1.", 10, 14, 16), ("|", 32, 3, 17), ("will", 43, 32, 17))
        self.assertEqual(numbered, "1. I will")
        self.assertEqual(
            read(("when", 10, 40, 14), ("|", 58, 3, 17), ("wake", 69, 40, 17)), "when I wake"
        )
        self.assertEqual(read(("|", 10, 3, 17), ("Continue", 21, 80, 17)), "Continue")
        self.assertEqual(read(("|", 10, 3, 40), ("continue", 21, 80, 17)), "continue")
        self.assertEqual(read(("save", 10, 40, 14), ("|", 58, 3, 17)), "save")

    def test_colours_follow_the_row_and_ignore_the_speaker_ink(self) -> None:
        row = "5\t1\t1\t1\t1\t1\t10\t5\t100\t20\t96\tReply"
        base = bytes.fromhex("142136")
        gold = bytes.fromhex("edc367")
        line = base * 10 + (b"\xff" * 3 + base * 2) * 13 + (gold + base * 2) * 20 + base
        rgb = bytes(110 * 5 * 3) + line * 20
        found = lines(row, 110, 25, rgb)[0]
        self.assertEqual((found["background"], found["ink"]), ("#142136", "#edc367"))
