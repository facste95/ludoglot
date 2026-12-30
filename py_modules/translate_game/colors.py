"""Compare the colours sampled around the lines of a screen. All of them are "#rrggbb"."""

import re
from collections.abc import Iterable
from functools import lru_cache

COLOR = re.compile(r"#[0-9a-f]{6}", re.ASCII)
READABLE = 4.5  # Even a title can shrink to normal text size in a narrow replacement.
SHADES = (6, 2)  # Columns and rows of the colours around a text, from the top left.
ALIKE = 24  # A smaller distance between two pixels is noise or compression.
EVEN = 3  # Between two shades, which are measured on many pixels. The eye sees more than this.
VISIBLE = 3  # The contrast that a text keeps over each of its shades.
STEPS = 16  # Of a smooth change between two shades, to look for its darkest colour.


def is_color(value: object) -> bool:
    return isinstance(value, str) and COLOR.fullmatch(value) is not None


def _channels(color: str) -> tuple[int, int, int]:
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


def distance(a: str, b: str) -> int:
    """The widest difference of a channel, from 0 to 255."""
    return max(abs(x - y) for x, y in zip(_channels(a), _channels(b), strict=True))


def are_shades(value: object) -> bool:
    count = SHADES[0] * SHADES[1]
    return isinstance(value, list) and len(value) == count and all(map(is_color, value))


def middle(colors: Iterable[str]) -> str | None:
    """The median of each channel, which ignores a few wrong samples."""
    rows = [_channels(color) for color in colors]
    if not rows:
        return None
    return "#" + "".join(
        f"{sorted(channel)[len(rows) // 2]:02x}" for channel in zip(*rows, strict=True)
    )


def _light(color: tuple[float, float, float]) -> float:
    parts = []
    for channel in color:
        value = channel / 255
        parts.append(value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4)
    return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]


def contrast(a: str, b: str) -> float:
    low, high = sorted((_light(_channels(a)), _light(_channels(b))))
    return (high + 0.05) / (low + 0.05)


def legible(ink: str | None, background: str) -> str:
    """Retain the tint of a choice or speaker when the sampled ink is too dim."""
    if ink and contrast(ink, background) >= READABLE:
        return ink
    target = max("#ffffff", "#000000", key=lambda color: contrast(color, background))
    if ink:
        channels = _channels(ink)
        if max(channels) - min(channels) >= 20:
            end = 255 if target == "#ffffff" else 0
            for step in range(1, 16):
                mixed = bytes(round(c + (end - c) * step / 16) for c in channels)
                candidate = "#" + mixed.hex()
                if contrast(candidate, background) >= READABLE:
                    return candidate
    return target


def _darkest(corners: list[tuple[int, int, int]], enough: float) -> float:
    """At most the light of the darkest colour that a smooth picture draws between four points.

    The lightest one is always a corner, because the curve of the light bends upwards. Halfway
    between red and green, instead, there is a brown darker than both.
    """
    channels = list(zip(*corners, strict=True))
    red, green, blue = (min(channel) for channel in channels)
    low = _light((red, green, blue))
    if low >= enough:
        return low  # No mix is darker than this, so there is no need to look for one.
    found = 1.0
    for row in range(STEPS + 1):
        down = row / STEPS
        sides = [(a + (c - a) * down, b + (d - b) * down) for a, b, c, d in channels]
        for column in range(STEPS + 1):
            red_, green_, blue_ = (a + (b - a) * column / STEPS for a, b in sides)
            found = min(found, _light((red_, green_, blue_)))
    # Between two steps the light can only be this much lower, from its first two derivatives.
    ranges = [(max(channel) - min(channel)) / 255 for channel in channels]
    missed = (
        sum(
            weight * (6.04 * wide * wide + 4.55 * wide)
            for weight, wide in zip((0.2126, 0.7152, 0.0722), ranges, strict=True)
        )
        / (2 * STEPS) ** 2
    )
    return max(low, found - missed)


@lru_cache(maxsize=512)
def behind(shades: tuple[str, ...], ink: str, background: str) -> tuple[str, ...]:
    """Move the shades that would hide the text towards its flat background.

    The overlay stretches them smoothly, so the colours in between must be readable too.
    """
    columns, rows = SHADES
    base, text = _channels(background), _light(_channels(ink))
    lighter = _light(base) > text

    # A little more than the limit, because a screen draws whole numbers.
    margin = VISIBLE + 0.05
    limit = margin * (text + 0.05) - 0.05 if lighter else (text + 0.05) / margin - 0.05

    def readable(color: tuple[int, int, int]) -> bool:
        return _light(color) >= limit if lighter else _light(color) <= limit

    result = [_channels(shade) for shade in shades]
    steps = [0] * len(result)

    def move(at: int) -> None:
        steps[at] += 1
        red, green, blue = (
            round(a + (b - a) * steps[at] / 8)
            for a, b in zip(_channels(shades[at]), base, strict=True)
        )
        result[at] = red, green, blue

    for i in range(len(result)):
        while steps[i] < 8 and not readable(result[i]):
            move(i)
    squares = [
        [row * columns + column + n for n in (0, 1, columns, columns + 1)]
        for row in range(rows - 1)
        for column in range(columns - 1)
    ]
    unsure = lighter
    while unsure:
        unsure = False
        for square in squares:
            while _darkest([result[i] for i in square], limit) < limit:
                movable = [i for i in square if steps[i] < 8]
                if not movable:
                    break
                # The darkest corner moves, and the others keep the shade of the game.
                move(min(movable, key=lambda i: _light(result[i])))
                unsure = True
    return tuple("#" + bytes(color).hex() for color in result)
