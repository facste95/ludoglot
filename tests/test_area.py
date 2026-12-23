import unittest

from translate_game import region
from translate_game.capture import Capture


class AreaTest(unittest.TestCase):
    def test_select_whole_and_crop(self) -> None:
        full = Capture("whole")
        self.assertEqual(full.size, (1280, 800))
        crop = Capture("custom", area=[0.25, 0.1, 0.5, 0.4])
        self.assertEqual(crop.size, (640, 320))
        png = region.picture(bytes(640 * 320 * 3), *crop.size)
        self.assertEqual(int.from_bytes(png[16:20]), 640)
        self.assertEqual(int.from_bytes(png[20:24]), 320)
        for area in ([0, 0, 0, 1], [0.5, 0, 0.6, 1], [-0.1, 0, 0.5, 0.1]):
            with self.assertRaises(ValueError):
                Capture("custom", area=area)

    def test_tesseract_lines(self) -> None:
        tsv = (
            "level page_num block_num par_num line_num word_num left top width height conf text\n"
            "5 1 1 1 1 1 10 5 10 10 98.33 Open\n"
            "5 1 1 1 1 2 22 5 8 10 95 gate\n"
            "5 1 2 1 1 1 10 70 40 20 90 Close\n"
        ).replace(" ", "\t")
        self.assertEqual(
            region.lines(tsv, 100, 100),
            [
                {"text": "Open gate", "box": [0.1, 0.05, 0.2, 0.1]},
                {"text": "Close", "box": [0.1, 0.7, 0.4, 0.2]},
            ],
        )
