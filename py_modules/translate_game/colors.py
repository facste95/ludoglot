"""Compare the colours sampled around the lines of a screen. All of them are "#rrggbb"."""

import re
from collections.abc import Iterable

COLOR = re.compile(r"#[0-9a-f]{6}", re.ASCII)
READABLE = 3.0  # Contrast that WCAG asks for large text. Games often use a dim or a red one.


def is_color(value: object) -> bool:
    return isinstance(value, str) and COLOR.fullmatch(value) is not None


def _channels(color: str) -> tuple[int, int, int]:
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


def distance(a: str, b: str) -> int:
    """The widest difference of a channel, from 0 to 255."""
    return max(abs(x - y) for x, y in zip(_channels(a), _channels(b), strict=True))


def middle(colors: Iterable[str]) -> str | None:
    """The median of each channel, which ignores a few wrong samples."""
    rows = [_channels(color) for color in colors]
    if not rows:
        return None
    return "#" + "".join(
        f"{sorted(channel)[len(rows) // 2]:02x}" for channel in zip(*rows, strict=True)
    )


def _luminance(color: str) -> float:
    parts = []
    for channel in _channels(color):
        value = channel / 255
        parts.append(value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4)
    return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]


def contrast(a: str, b: str) -> float:
    low, high = sorted((_luminance(a), _luminance(b)))
    return (high + 0.05) / (low + 0.05)


def legible(ink: str | None, background: str) -> str:
    """The colour of the game when it can be read, otherwise black or white."""
    if ink and contrast(ink, background) >= READABLE:
        return ink
    return max("#ffffff", "#000000", key=lambda color: contrast(color, background))
