"""Check the frame that Tesseract receives, and the positions that come back."""

import sys
import tempfile
import unittest
from pathlib import Path

from support import needs_unix
from translate_game.live import recognize
from translate_game.ocr_image import double, flatten, prepare, restore
from translate_game.region import lines

WIDTH, HEIGHT = 320, 160


def frame(paper: int, ink: int, *, right: tuple[int, int] | None = None) -> bytes:
    """Vertical strokes on a flat background, with other shades in the right half."""
    rows = bytearray()
    for y in range(HEIGHT):
        for x in range(WIDTH):
            shades = right if right and x >= WIDTH // 2 else (paper, ink)
            rows.append(shades[1] if x % 8 < 2 and y % 40 >= 20 else shades[0])
    return bytes(rows)


def pgm(pixels: bytes, width: int, height: int) -> bytes:
    return f"P5\n{width} {height}\n255\n".encode() + pixels


class FlattenTest(unittest.TestCase):
    def test_dim_and_bright_text_of_either_polarity_become_dark_on_white(self) -> None:
        for paper, ink in ((20, 235), (30, 80), (235, 20), (205, 160)):
            with self.subTest(paper=paper, ink=ink):
                self.assertEqual(flatten(frame(paper, ink), WIDTH, HEIGHT), frame(255, 0))

    def test_a_dim_panel_is_readable_beside_a_bright_one(self) -> None:
        result = flatten(frame(20, 70, right=(230, 20)), WIDTH, HEIGHT)
        for x in (0, 80, 160, 240):
            stroke, paper = result[30 * WIDTH + x], result[30 * WIDTH + x + 5]
            self.assertEqual(paper, 255)
            self.assertLess(stroke, 200, x)

    def test_an_even_area_and_faint_noise_do_not_become_letters(self) -> None:
        self.assertEqual(set(flatten(bytes([90]) * WIDTH * HEIGHT, WIDTH, HEIGHT)), {255})
        self.assertGreater(min(flatten(frame(90, 94), WIDTH, HEIGHT)), 200)

    def test_noise_beside_text_keeps_the_gain_of_the_text(self) -> None:
        result = flatten(frame(20, 220, right=(20, 50)), WIDTH, HEIGHT)
        self.assertGreater(result[30 * WIDTH + 160], 200)

    def test_sizes_that_are_not_a_multiple_of_a_tile(self) -> None:
        for width, height in ((1, 1), (3, 97), (161, 41)):
            with self.subTest(width=width, height=height):
                self.assertEqual(
                    flatten(bytes(width * height), width, height), b"\xff" * width * height
                )


class DoubleTest(unittest.TestCase):
    def test_new_pixels_lie_between_their_neighbours(self) -> None:
        self.assertEqual(
            list(double(bytes((0, 100, 200, 50)), 2, 2)),
            [0, 50, 100, 100, 100, 87, 75, 75, 200, 125, 50, 50, 200, 125, 50, 50],
        )

    def test_a_row_does_not_leak_into_the_next(self) -> None:
        self.assertEqual(list(double(bytes((0, 255)), 1, 2)), [0, 0, 127, 127, 255, 255, 255, 255])


class PrepareTest(unittest.TestCase):
    def test_the_frame_doubles_and_new_lines_among_the_pixels_are_kept(self) -> None:
        header, pixels = prepare(pgm(b"\n" * 12, 4, 3)).split(b"255\n", 1)
        self.assertEqual((header, len(pixels)), (b"P5\n8 6\n", 48))

    def test_a_truncated_frame_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            prepare(pgm(b"\0" * 11, 4, 3))


class RestoreTest(unittest.TestCase):
    def test_positions_return_to_the_captured_frame_and_text_is_untouched(self) -> None:
        head = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight"
        table = f"{head}\tconf\ttext\n5\t1\t1\t1\t1\t1\t129\t160\t360\t65\t96.5\tOpen"
        expected = f"{head}\tconf\ttext\n5\t1\t1\t1\t1\t1\t64\t80\t181\t33\t96.5\tOpen"
        self.assertEqual(restore(table), expected)
        self.assertEqual(restore(""), "")


@needs_unix
class RecognizeTest(unittest.IsolatedAsyncioTestCase):
    async def test_a_page_is_read_enlarged_and_a_band_as_it_is(self) -> None:
        reader = f"""#!{sys.executable}
import sys
size = sys.stdin.buffer.read().split(b"\\n")[1].decode()
if "tessedit_create_tsv=1" in sys.argv:
    print("5\\t1\\t1\\t1\\t1\\t1\\t80\\t40\\t160\\t20\\t96\\t" + "Size" + size.replace(" ", "x"))
else:
    print(size)
"""
        with tempfile.TemporaryDirectory() as folder:
            executable = Path(folder, "tesseract")
            executable.write_text(reader)
            executable.chmod(0o700)
            data = Path(folder, "eng.traineddata")
            image = pgm(bytes(WIDTH * HEIGHT), WIDTH, HEIGHT)
            self.assertEqual(await recognize(executable, data, image), "320 160")
            basic = await recognize(executable, data, image, tsv=True)
            self.assertEqual(lines(basic, WIDTH, HEIGHT)[0]["text"], "Size320x160")
            table = await recognize(executable, data, image, tsv=True, enhanced=True)
        row = lines(table, WIDTH, HEIGHT)[0]
        self.assertEqual((row["text"], row["box"]), ("Size640x320", [0.125, 0.125, 0.25, 0.0625]))


if __name__ == "__main__":
    unittest.main()
