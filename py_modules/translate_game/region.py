"""Picture and text lines of one captured frame. Pixels stay in memory."""

import struct
import zlib
from typing import Any

from .capture import BAND_HEIGHT, RGB_CHANNELS, WIDTH
from .providers import PNG_SIGNATURE

NO_FILTER = b"\0"

TSV_COLUMNS = 12
WORD_LEVEL = "5"  # Rows of other levels describe pages, blocks, paragraphs and lines.

MIN_CONFIDENCE = 30  # Percent. Below it Tesseract reads letters in the scenery.


def _chunk(kind: bytes, body: bytes) -> bytes:
    checksum = zlib.crc32(kind + body)
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", checksum)


def picture(pixels: bytes, width: int = WIDTH, height: int = BAND_HEIGHT) -> bytes:
    """Encode the RGB pixels of one frame as PNG."""
    stride = width * RGB_CHANNELS
    if len(pixels) != stride * height:
        raise ValueError("Invalid image")
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)  # 8 bit RGB.
    rows = b"".join(
        NO_FILTER + pixels[start : start + stride] for start in range(0, len(pixels), stride)
    )
    return (
        PNG_SIGNATURE
        + _chunk(b"IHDR", header)
        + _chunk(b"IDAT", zlib.compress(rows))
        + _chunk(b"IEND", b"")
    )


def _median(samples: list[bytes]) -> bytes:
    return bytes(sorted(channel)[len(samples) // 2] for channel in zip(*samples, strict=True))


def _light(rgb: bytes) -> int:
    return 299 * rgb[0] + 587 * rgb[1] + 114 * rgb[2]


def _colors(rgb: bytes, width: int, left: int, top: int, right: int, bottom: int) -> dict[str, str]:
    # Reuse a single grid of at most 40 x 8 pixels. The first 40% may be a speaker name.
    groups: dict[int, list[bytes]] = {}
    letters = []
    start = left + (right - left) * 0.4
    across = max(1, (right - left + 39) // 40)
    down = max(1, (bottom - top + 7) // 8)
    for i, y in enumerate(range(top + down // 2, bottom, down)):
        for x in range(left + i % across, right, across):
            offset = (y * width + x) * RGB_CHANNELS
            sample = rgb[offset : offset + RGB_CHANNELS]
            r, g, b = sample
            groups.setdefault((r >> 5) * 64 + (g >> 5) * 8 + (b >> 5), []).append(sample)
            if x >= start:
                letters.append(sample)
    if not groups:
        return {}
    background = _median(max(groups.values(), key=len))
    result = {"background": "#" + background.hex()}
    if len(letters) >= 20:
        base = _light(background)
        letters.sort(key=lambda c: abs(_light(c) - base), reverse=True)
        result["ink"] = "#" + _median(letters[: max(5, len(letters) // 20)]).hex()
    return result


def lines(tsv: str, width: int, height: int, rgb: bytes = b"") -> list[dict[str, Any]]:
    """Join the words of a Tesseract TSV into lines, in the order of the TSV.

    Each line has its text and its box, [x, y, width, height] as fractions of the frame.
    """
    found: dict[tuple[str, ...], list[tuple[str, int, int, int, int]]] = {}
    for row in tsv.split("\n"):
        cells = row.split("\t", TSV_COLUMNS - 1)
        if len(cells) < TSV_COLUMNS or cells[0] != WORD_LEVEL or not cells[-1].strip():
            continue
        if float(cells[10]) < MIN_CONFIDENCE:
            continue
        left, top, across, down = map(int, cells[6:10])
        word = (cells[-1].strip(), left, top, left + across, top + down)
        found.setdefault(tuple(cells[1:5]), []).append(word)
    result: list[dict[str, Any]] = []
    for words in found.values():
        texts, lefts, tops, rights, bottoms = zip(*words, strict=True)
        left, top = min(lefts), min(tops)
        box = [
            left / width,
            top / height,
            (max(rights) - left) / width,
            (max(bottoms) - top) / height,
        ]
        result.append({"text": " ".join(texts), "box": box})
        if rgb and len(rgb) == width * height * RGB_CHANNELS:
            result[-1].update(
                _colors(
                    rgb,
                    width,
                    max(0, left),
                    max(0, top),
                    min(width, max(rights)),
                    min(height, max(bottoms)),
                )
            )
    return result
