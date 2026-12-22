import unittest

from translate_game.capture import BAND_HEIGHT, WIDTH, Capture
from translate_game.region import geometry, picture


class RegionTest(unittest.TestCase):
    def test_scoped_png(self) -> None:
        Capture("middle", color=True)
        pixels = b"\xff\x00\x00" * (WIDTH * BAND_HEIGHT)
        data = picture(pixels)
        self.assertTrue(data.startswith(b"\x89PNG"))
        with self.assertRaises(ValueError):
            picture(pixels[:-3])

    def test_location(self) -> None:
        data = b"\xff" * (WIDTH * BAND_HEIGHT)
        self.assertEqual(geometry(data), [])
        for i in [40, 60, 80, 100, 120]:
            data = data[: i * WIDTH + 80] + bytes(400) + data[i * WIDTH + 480 :]
        box = geometry(data)
        self.assertEqual(len(box), 4)
        self.assertTrue(0 <= box[0] < 0.25)
        self.assertTrue(0 < box[2] < 0.65)
