import random
import unittest

from translate_game.screen_reader import HEIGHT, WIDTH
from translate_game.still import ACROSS, DOWN, TILE, Still, prints

SCREEN = [0.0, 0.0, 1.0, 1.0]
TEXT = [0.4, 0.4, 0.2, 0.05]


def tile(x: float, y: float) -> int:
    return int(y * DOWN) * ACROSS + int(x * ACROSS)


class StillTest(unittest.TestCase):
    def setUp(self) -> None:
        self.still = Still(SCREEN)
        self.screen = [(0.0,)] * (ACROSS * DOWN)

    def cover(self, text: str = "Text") -> None:
        self.still.cover([text], [TEXT], [TEXT])

    def look(self, times: int = 1) -> list[bool]:
        return [self.still.changed(list(self.screen)) for _ in range(times)]

    def change(self, *tiles: int) -> None:
        for i in tiles:
            self.screen[i] = (self.screen[i][0] + 100,)

    def test_a_letter_changes_only_its_own_tile(self) -> None:
        picture = bytearray(WIDTH * HEIGHT * 3)
        self.still.read(prints(bytes(picture)))
        for y in range(TILE * 2 + 6, TILE * 2 + 18):
            start = (y * WIDTH + TILE * 3 + 4) * 3
            picture[start : start + 6] = b"\xc8" * 6
        after = prints(bytes(picture))
        self.assertEqual(len(after), ACROSS * DOWN)
        self.still.read(after)
        assert self.still._fixed is not None
        self.assertEqual(set(range(ACROSS * DOWN)) - self.still._fixed, {2 * ACROSS + 3})

    def test_the_noise_of_a_dark_background_is_not_a_change(self) -> None:
        noise = random.Random(1)
        pictures = [bytes(noise.choices((9, 10, 11), k=WIDTH * HEIGHT * 3)) for _ in range(2)]
        self.cover()
        for picture in pictures * 2:
            self.assertFalse(self.still.changed(prints(picture)))
        self.assertTrue(self.still.quiet)

    def test_a_still_screen_is_calm_after_three_looks(self) -> None:
        self.cover()
        self.assertEqual((self.look(2), self.still.calm), ([False, False], False))
        self.look()
        self.assertTrue(self.still.calm)

    def test_a_new_text_is_noticed_and_a_clock_is_not(self) -> None:
        self.cover()
        self.look(3)
        self.change(5)
        self.assertEqual(self.look(), [False])
        self.change(100, 101, 102)
        self.assertEqual(self.look(), [True])

    def test_a_new_page_is_noticed_before_the_old_one_was_still(self) -> None:
        for looks in range(3):
            still = Still(SCREEN)
            screen = [(0.0,)] * (ACROSS * DOWN)
            still.read(screen)
            still.read(screen)
            still.cover(["Text"], [TEXT], [TEXT])
            for _ in range(looks):
                self.assertFalse(still.changed(screen))
            self.assertTrue(still.changed([(100.0,)] * len(screen)), looks)

    def test_a_still_label_beside_a_moving_scene_is_not_a_quiet_page(self) -> None:
        self.cover()
        self.look(3)
        self.assertTrue(self.still.quiet)
        for _ in range(3):
            self.change(*range(ACROSS * 7))
            self.look()
        self.assertEqual((self.still.calm, self.still.quiet), (True, False))

    def test_a_change_away_from_the_texts_is_told_from_a_new_page(self) -> None:
        self.cover()
        self.look(3)
        self.change(100, 101, 102)
        self.assertEqual((self.look(), self.still.elsewhere), ([True], True))
        self.cover("Another page")
        self.look(3)
        self.change(*range(ACROSS * DOWN))
        self.assertEqual((self.look(), self.still.elsewhere), ([True], False))

    def test_what_changed_without_a_new_text_no_longer_counts(self) -> None:
        self.cover()
        for expected in (True, False):
            self.look(3)
            self.change(100, 101, 102)
            self.assertEqual(self.look(), [expected])
            self.cover()
        self.cover("Another page")
        self.look(3)
        self.change(100, 101, 102)
        self.assertEqual(self.look(), [True])

    def test_moving_scenery_behind_the_text_is_not_calm(self) -> None:
        self.cover()
        for _ in range(6):
            self.change(*range(len(self.screen)))
            self.assertEqual(self.look(), [False])
        self.assertFalse(self.still.calm)

    def test_the_translations_are_not_a_change(self) -> None:
        self.still.read(list(self.screen))
        self.still.read(list(self.screen))
        self.cover()
        self.change(tile(0.5, 0.42))
        self.assertEqual(self.look(), [False])

    def test_a_page_replaced_before_its_translation_is_noticed(self) -> None:
        moving = range(100, 140)
        for _ in range(2):
            self.still.read(list(self.screen))
            self.change(*moving)
        self.cover()
        self.assertEqual(self.look(), [False])  # Only what always moves.
        self.cover()
        self.change(*range(20))
        self.assertEqual(self.look(), [True])

    def test_with_one_picture_only_a_whole_new_screen_counts(self) -> None:
        self.still.read(list(self.screen))
        self.cover()
        self.change(*range(60))
        self.assertEqual(self.look(), [False])
        self.still.forget()
        self.still.read(list(self.screen))
        self.cover()
        self.change(*range(len(self.screen)))
        self.assertEqual(self.look(), [True])

    def test_a_page_that_fades_in_slowly_is_noticed(self) -> None:
        self.cover()
        self.look(3)
        looks = 0
        while not self.still.changed([(looks * 2.0,)] * len(self.screen)):
            looks += 1
            self.assertLess(looks, 15)

    def test_only_the_chosen_area_counts(self) -> None:
        self.still = Still([0.3, 0.3, 0.4, 0.4])
        self.cover()
        self.look(3)
        self.change(*range(20))
        self.assertEqual(self.look(), [False])
        self.change(*(tile(0.35 + n / ACROSS, 0.6) for n in range(4)))
        self.assertEqual(self.look(), [True])
