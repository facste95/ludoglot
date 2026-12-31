"""Scenery under loose labels, from the OCR frame to the colours sent to the overlay."""

import unittest
from collections.abc import Callable
from functools import partial
from typing import Any

from translate_game.colors import behind, contrast, distance, is_color
from translate_game.grouping import block
from translate_game.panels import gather
from translate_game.region import lines
from translate_game.scene import _lines


class ShadesTest(unittest.TestCase):
    def assert_shades(self, row: dict[str, Any], expected: list[str]) -> None:
        self.assertIn("shades", row)
        self.assertEqual(len(row["shades"]), 12)
        for i, (actual, wanted) in enumerate(zip(row["shades"], expected, strict=True)):
            self.assertTrue(is_color(actual), actual)
            self.assertLessEqual(distance(actual, wanted), 12, f"cell {i}: {actual} vs {wanted}")

    def test_a_gradient_survives_bright_letters_covering_most_of_one_cell(self) -> None:
        row = "5\t1\t1\t1\t1\t1\t12\t4\t120\t24\t96\tHill"
        frame = bytearray()
        for y in range(32):
            for x in range(144):
                # A thick H in the third column and thinner strokes elsewhere.
                h = 53 <= x < 71 and (x < 60 or x >= 64 or 14 <= y < 18)
                ink = 4 <= y < 28 and (h or x in (12, 13, 30, 31, 82, 83, 106, 107, 130, 131))
                frame.extend((255, 255, 255) if ink else (x, 40, 160 - x))
        expected = [f"#{x:02x}28{160 - x:02x}" for x in range(22, 132, 20)]
        self.assert_shades(lines(row, 144, 32, bytes(frame))[0], expected * 2)

    def test_sky_over_a_wall_at_the_frame_edge_and_a_noisy_flat_dialogue(self) -> None:
        row = "5\t1\t1\t1\t1\t1\t0\t0\t120\t24\t96\tGate"
        sky, wall = "#3b6890", "#774424"

        def read(pixels: bytes) -> dict[str, Any]:
            return lines(row, 120, 24, pixels)[0]

        noise = bytes(40 + (i * 13 % 15) for i in range(120 * 24 * 3))
        self.assertNotIn("shades", read(noise))
        thin = lines(row.replace("\t24\t", "\t1\t"), 120, 1, noise[:360])
        self.assertEqual(thin[0]["text"], "Gate")
        frame = bytes.fromhex(sky[1:]) * 1440 + bytes.fromhex(wall[1:]) * 1440
        self.assert_shades(read(frame), [sky] * 6 + [wall] * 6)

    def test_only_a_complete_grid_of_colours_survives_the_ocr_boundary(self) -> None:
        row = {"text": "Gate", "box": [0.1, 0.1, 0.4, 0.03], "background": "#123456"}
        grid = ["#123456", "#577799"] * 6

        def placed(value: object) -> dict[str, Any]:
            return _lines([{**row, "shades": value}], [0.2, 0.1, 0.6, 0.7])[0]

        for bad in (None, tuple(grid), grid[:-1], grid * 2, [*grid[:-1], "#zzzzzz"], [1] * 12):
            with self.subTest(bad=bad):
                self.assertNotIn("shades", placed(bad))
        self.assertEqual(placed(grid).get("shades"), grid)

    def test_a_paragraph_samples_its_outer_rows_at_the_same_screen_positions(self) -> None:
        dark, blue, red, green = "#101010", "#205080", "#903030", "#308040"
        first: dict[str, Any] = {
            "text": "Go to the",
            "box": [0.1, 0.1, 0.6, 0.04],
            "background": dark,
            "shades": [blue] * 3 + [red] * 3 + [dark] * 6,
        }
        last: dict[str, Any] = {
            "text": "old harbour.",
            "box": [0.3, 0.15, 0.4, 0.04],
            "background": dark,
            "shades": [dark] * 6 + [green] * 3 + [blue] * 3,
        }
        # The shorter last line starts in the third column of the block.
        joined = block([first, last])
        self.assertIn("shades", joined)
        self.assertEqual(joined["shades"][:6], [blue] * 3 + [red] * 3)
        self.assertEqual(joined["shades"][-4:], [green, green, blue, blue])
        del last["shades"]
        self.assertEqual(block([first, last])["shades"][6:], [dark] * 6)
        flat = {key: value for key, value in first.items() if key != "shades"}
        self.assertNotIn("shades", block([flat, last]))
        del last["background"]
        self.assertNotIn("shades", block([first, last]))

    def test_things_beside_a_flat_text_are_not_its_scenery(self) -> None:
        flat, other, white = "#213141", "#a23c18", "#ffffff"
        beside: dict[str, Callable[[int, int], bool]] = {
            "a highlight below": lambda x, y: y >= 42,
            "a border above": lambda x, y: 13 <= y < 17,
            "an icon above": lambda x, y: y < 19 and 30 <= x < 60,
            "a row below": lambda x, y: y >= 42 and x % 8 < 6,
        }

        def beside_flat(covers: Callable[[int, int], bool], color: str, x: int, y: int) -> str:
            return color if covers(x, y) else flat

        for color in (other, white, "#8a929a"):
            for name, covers in beside.items():
                with self.subTest(name, color=color):
                    text = self.drawn(partial(beside_flat, covers, color))
                    self.assertEqual((text["background"], text["ink"]), (flat, white))
                    self.assertNotIn("shades", text)

    def test_a_button_that_ends_beside_its_text_keeps_its_color(self) -> None:
        text = self.drawn(lambda _, y: "#a23c18" if 18 <= y < 43 else "#213141")
        self.assertEqual(text["background"], "#a23c18")
        self.assertNotIn("shades", text)

    def test_the_letters_of_a_bold_word_are_not_its_background(self) -> None:
        for beyond, background in ((0, "#101420"), (3, "#e8c478")):
            frame = bytearray()
            for y in range(60):
                for x in range(140):
                    bar = 40 - beyond <= x < 100 + beyond and 20 - beyond <= y < 40 + beyond
                    gap = 40 <= x < 100 and 20 <= y < 40 and (x - 40) % 10 >= 7
                    frame += bytes.fromhex("e8c478" if bar and not gap else "101420")
            row = "5\t1\t1\t1\t1\t1\t40\t20\t60\t20\t96\tMIRA"
            text = lines(row, 140, 60, bytes(frame))[0]
            self.assertEqual(text["background"], background, beyond)
            self.assertNotEqual(text["ink"], background)
            self.assertNotIn("shades", text)

    def test_an_outline_keeps_its_measures_and_shows_the_scenery(self) -> None:
        sky, wall = "#7090b0", "#617141"
        text = self.drawn(lambda _, y: sky if y < 30 else wall, outline=2)
        self.assertEqual((text["background"], text["ink"]), ("#000000", "#ffffff"))
        self.assert_shades(text, [sky] * 6 + [wall] * 6)
        # The layout still sees the end of the outline, as before the shades.
        self.assertGreater(text["clearance"][0], 0.15)

    def drawn(self, scenery: Callable[[int, int], str], outline: int = 0) -> dict[str, Any]:
        """Read white strokes as large as bold letters, with an outline, from (40, 20) to (160, 40)."""
        frame = bytearray()
        for y in range(60):
            for x in range(200):
                color = scenery(x, y)
                stroke, period = (3, 10) if outline else (5, 12)
                step = (x - 40) % period
                near = min(max(0, step - stroke + 1), period - step)
                if 40 - outline <= x < 160 and 20 - outline <= y < 40 + outline and near <= outline:
                    inside = 20 <= y < 40 and x >= 40 and near == 0
                    color = "#ffffff" if inside else "#000000"
                frame += bytes.fromhex(color[1:])
        row = "5\t1\t1\t1\t1\t1\t40\t20\t120\t20\t96\tContinue"
        return lines(row, 200, 60, bytes(frame))[0]

    def test_the_colours_between_two_shades_are_readable_too(self) -> None:
        for ink, background, pair in (
            ("#000000", "#ededed", ("#b90000", "#006a00")),
            ("#000000", "#ffffff", ("#df0000", "#00be00")),
            ("#707070", "#ffffff", ("#000000", "#ffffff")),
            ("#ffffff", "#101010", ("#905040", "#ffee88")),
        ):
            for grid in (pair * 6, (pair[0],) * 6 + (pair[1],) * 6, pair * 3 + pair[::-1] * 3):
                with self.subTest(ink=ink, grid=grid):
                    shades = [bytes.fromhex(c[1:]) for c in behind(grid, ink, background)]
                    for at in (0, 1, 2, 3, 4):
                        corners = [shades[at + n] for n in (0, 1, 6, 7)]
                        for step in range(65 * 5):
                            across, down = step % 65 / 64, step // 65 / 4
                            shares = [
                                (1 - down) * (1 - across),
                                (1 - down) * across,
                                down * (1 - across),
                                down * across,
                            ]
                            mixed = bytes(
                                round(sum(n * s for n, s in zip(channel, shares, strict=True)))
                                for channel in zip(*corners, strict=True)
                            )
                            self.assertGreaterEqual(contrast("#" + mixed.hex(), ink), 3)

    def test_a_line_without_a_measured_colour_leaves_the_block_flat(self) -> None:
        line = {"text": "Go", "box": [0.1, 0.1, 0.6, 0.04], "background": "#101010"}
        rows: list[dict[str, Any]] = [
            {**line, "shades": ["#205080"] * 12},
            {"text": "to the", "box": [0.1, 0.15, 0.6, 0.04]},
            {**line, "box": [0.1, 0.2, 0.6, 0.04]},
        ]
        self.assertNotIn("shades", block(rows))
        rows[1]["background"] = "#101010"
        self.assertIn("shades", block(rows))

    def test_a_sky_that_changes_only_between_the_rows_is_not_flat(self) -> None:
        rows: list[dict[str, Any]] = [
            {
                "text": text,
                "box": [0.05, 0.06 + i * 0.045, 0.28, 0.03],
                "background": background,
                "ink": "#f4efe3",
            }
            for i, (text, background) in enumerate(
                (
                    ("Find the keeper of the old lighthouse", "#5a5db5"),
                    ("Ask all the sailors about the storm", "#6264b9"),
                    ("Then go back to the harbour at night", "#6a68bb"),
                )
            )
        ]
        units = [block([row]) for row in rows]
        (panel,) = gather(units, rows)
        self.assertEqual(panel["shades"], ["#5a5db5"] * 6 + ["#6a68bb"] * 6)
        for row in rows:
            row["background"] = "#5a5db5"
        (panel,) = gather([block([row]) for row in rows], rows)
        self.assertNotIn("shades", panel)
