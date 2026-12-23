import unittest

from translate_game.capture import BAND_HEIGHT, WIDTH, Capture
from translate_game.region import picture


class RegionTest(unittest.TestCase):
    def test_scoped_png(self) -> None:
        Capture("middle", color=True)
        pixels = b"\xff\x00\x00" * (WIDTH * BAND_HEIGHT)
        data = picture(pixels)
        self.assertTrue(data.startswith(b"\x89PNG"))
        with self.assertRaises(ValueError):
            picture(pixels[:-3])
