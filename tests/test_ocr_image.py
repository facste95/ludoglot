"""Check the frame that Tesseract receives, and the positions that come back."""

import sys
import tempfile
import unittest
from pathlib import Path

from support import needs_unix
from translate_game.live import recognize
from translate_game.ocr_image import double, flatten, prepare, redraw, restore, unframe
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

    def test_the_soft_shapes_of_a_scene_stay_white(self) -> None:
        self.assertEqual(set(flatten(frame(40, 50), WIDTH, HEIGHT)), {255})

    def test_noise_beside_text_keeps_the_gain_of_the_text(self) -> None:
        result = flatten(frame(20, 220, right=(20, 50)), WIDTH, HEIGHT)
        self.assertGreater(result[30 * WIDTH + 160], 200)

    def test_sizes_that_are_not_a_multiple_of_a_tile(self) -> None:
        for width, height in ((1, 1), (3, 97), (161, 41)):
            with self.subTest(width=width, height=height):
                self.assertEqual(
                    flatten(bytes(width * height), width, height), b"\xff" * width * height
                )


class Scene:
    """A frame to draw on, with shades instead of colours."""

    def __init__(self, paper: int) -> None:
        self.pixels = bytearray([paper]) * (WIDTH * HEIGHT)

    def box(self, left: int, right: int, top: int, bottom: int, shade: int) -> None:
        for y in range(top, bottom):
            self.pixels[y * WIDTH + left : y * WIDTH + right] = bytes([shade]) * (right - left)

    def letters(self, left: int, right: int, top: int, bottom: int, shade: int) -> None:
        for x in range(left, right, 8):
            self.box(x, x + 2, top, bottom, shade)

    def redrawn(self) -> bytes:
        pixels = bytes(self.pixels)
        return redraw(pixels, flatten(pixels, WIDTH, HEIGHT), WIDTH, HEIGHT)


class RedrawTest(unittest.TestCase):
    def test_a_dark_button_over_a_bright_sky_is_as_clear_as_a_page(self) -> None:
        scene = Scene(235)
        scene.box(100, 180, 50, 90, 10)
        scene.letters(110, 170, 62, 78, 140)
        result = scene.redrawn()
        for y in range(45, 95):
            for x in range(96, 184):
                ink = 62 <= y < 78 and 110 <= x < 170 and (x - 110) % 8 < 2
                self.assertEqual(result[y * WIDTH + x], 0 if ink else 255, (x, y))

    def test_a_button_drawn_by_hand_has_rough_sides(self) -> None:
        scene = Scene(235)
        for y in range(50, 90):
            scene.box(100 + y % 5, 180 - y % 7, y, y + 1, 10)
        scene.letters(112, 168, 62, 78, 140)
        result = scene.redrawn()
        self.assertEqual({result[70 * WIDTH + x] for x in range(98, 111)}, {255})
        self.assertEqual({result[70 * WIDTH + x] for x in range(112, 168, 8)}, {0})

    def test_rows_that_drift_apart_do_not_stop_the_reading(self) -> None:
        scene = Scene(235)
        for step in range(12):
            top = 2 + step * 10
            scene.box(8 * step, 8 * step + 48, top, top + 1, 10)
        self.assertEqual(len(scene.redrawn()), WIDTH * HEIGHT)

    def test_a_letter_beside_an_even_area_keeps_its_strokes(self) -> None:
        scene = Scene(20)
        scene.letters(40, 120, 60, 76, 220)
        pixels = bytes(scene.pixels)
        self.assertEqual(scene.redrawn(), flatten(pixels, WIDTH, HEIGHT))

    def test_a_panel_is_left_to_its_tiles(self) -> None:
        scene = Scene(235)
        scene.box(40, 280, 20, 140, 20)
        for top, shade in ((40, 240), (70, 90), (100, 240)):
            scene.letters(60, 260, top, top + 16, shade)
        self.assertEqual(scene.redrawn(), flatten(bytes(scene.pixels), WIDTH, HEIGHT))


class UnframeTest(unittest.TestCase):
    def test_a_thin_frame_goes_and_the_text_inside_stays(self) -> None:
        page = Scene(255)
        page.letters(110, 170, 62, 78, 0)
        text = bytes(page.pixels)
        for left, right, top, bottom in (
            (90, 190, 50, 52),
            (90, 190, 88, 90),
            (90, 92, 50, 90),
            (188, 190, 50, 90),
        ):
            page.box(left, right, top, bottom, 0)
        self.assertEqual(unframe(bytes(page.pixels), WIDTH, HEIGHT), text)

    def test_two_separate_lines_are_not_a_frame(self) -> None:
        page = Scene(255)
        page.box(90, 93, 62, 78, 0)
        text = bytes(page.pixels)
        page.box(90, 190, 50, 52, 0)
        page.box(90, 190, 88, 90, 0)
        self.assertEqual(unframe(bytes(page.pixels), WIDTH, HEIGHT), text)

    def test_a_thick_bar_and_letters_are_not_a_frame(self) -> None:
        page = Scene(255)
        page.box(90, 190, 50, 70, 0)
        page.letters(90, 190, 100, 130, 0)
        self.assertEqual(unframe(bytes(page.pixels), WIDTH, HEIGHT), bytes(page.pixels))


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
        self.assertEqual((row["text"], row["box"]), ("Size640x320", [0.125, 0.125, 0.25, 0.08125]))


if __name__ == "__main__":
    unittest.main()
