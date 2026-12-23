"""Validate the area of the screen that a session may read."""

import json
import unittest
from typing import Any

from translate_game.supervisor import DEFAULTS, settings

CONFIG = {
    "source": "en",
    "target": "it",
    "model": "hy-mt3",
    "band": "whole",
    "position": "top",
    "delay": 0,
}
AREA = [0.25, 0.1, 0.5, 0.4]


class FullscreenTest(unittest.TestCase):
    def test_the_whole_screen_is_the_default_and_needs_no_area(self) -> None:
        self.assertEqual(DEFAULTS["band"], "whole")
        values = settings(CONFIG)
        self.assertEqual((values["band"], values["position"]), ("whole", "top"))

    def test_a_custom_area_survives_saving(self) -> None:
        values = settings({**CONFIG, "band": "custom", "area": AREA})
        self.assertEqual((values["band"], values["area"]), ("custom", AREA))
        self.assertEqual(settings(json.loads(json.dumps(values))), values)

    def test_a_custom_area_is_required_and_stays_on_the_screen(self) -> None:
        settings({**CONFIG, "band": "custom", "area": [0, 0, 1, 1]})
        refused: list[Any] = [
            None,
            [],
            [0, 0, 1],
            [0, 0, 0, 1],
            [0.5, 0, 0.6, 1],
            [-0.1, 0, 0.5, 0.5],
            [0, 0, float("nan"), 1],
            [0, 0, "1", 1],
            {"x": 0},
        ]
        with self.assertRaises((ValueError, TypeError, KeyError)):
            settings({**CONFIG, "band": "custom"})
        for area in refused:
            with self.subTest(area=area), self.assertRaises((ValueError, TypeError)):
                settings({**CONFIG, "band": "custom", "area": area})
