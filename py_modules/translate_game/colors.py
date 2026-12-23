"""Compare the colours sampled around the lines of a screen. All of them are "#rrggbb"."""

import re
from collections.abc import Iterable

COLOR = re.compile(r"#[0-9a-f]{6}", re.ASCII)
READABLE = 4.5  # Even a title can shrink to normal text size in a narrow replacement.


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
