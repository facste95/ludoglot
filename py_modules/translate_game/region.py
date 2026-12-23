"""Picture and text areas of one captured frame. Pixels stay in memory."""

import struct
import zlib
from collections import Counter
from typing import Any

from .capture import BAND_HEIGHT, FRAME_BYTES, RGB_CHANNELS, WIDTH
from .providers import PNG_SIGNATURE

NO_FILTER = b"\0"

TSV_COLUMNS = 12
WORD_LEVEL = "5"  # Rows of other levels describe pages, blocks, paragraphs and lines.

SAMPLE_STEP = 5  # Pixels between samples. Text strokes still change many of them.
# The band divides into a power of two cells per side, so box fractions are exact.
CELL_WIDTH, CELL_HEIGHT = 40, 15
CONTRAST = 80
MIN_CHANGES = 4  # Changes between neighboring samples that make a cell look like text.
REACH = 2  # Cells. Joins words and lines of the same text.
OFFSETS = range(-REACH, REACH + 1)
MAX_RIVAL = 0.5  # Share of the main text that a second one may reach.
MAX_AREA = 0.8  # Contrast over more of the band than this is scenery.

Cell = tuple[int, int]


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


def lines(tsv: str, width: int, height: int) -> list[dict[str, Any]]:
    """Join the words of a Tesseract TSV into lines, in the order of the TSV.

    Each line has its text and its box, [x, y, width, height] as fractions of the frame.
    """
    found: dict[tuple[str, ...], list[tuple[str, int, int, int, int]]] = {}
    for row in tsv.split("\n"):
        cells = row.split("\t", TSV_COLUMNS - 1)
        if len(cells) < TSV_COLUMNS or cells[0] != WORD_LEVEL or not cells[-1].strip():
            continue
        left, top, across, down = map(int, cells[6:10])
        word = (cells[-1].strip(), left, top, left + across, top + down)
        found.setdefault(tuple(cells[1:5]), []).append(word)
    result = []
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
    return result


def _changes(gray: bytes) -> Counter[Cell]:
    """Count per cell the samples that contrast with the one to their left or above."""
    changes: Counter[Cell] = Counter()
    above = b""
    for y in range(0, BAND_HEIGHT, SAMPLE_STEP):
        row = gray[y * WIDTH : (y + 1) * WIDTH : SAMPLE_STEP]
        left = row[:1] + row[:-1]
        for index, (level, before, over) in enumerate(zip(row, left, above or row, strict=True)):
            found = (abs(level - before) >= CONTRAST) + (abs(level - over) >= CONTRAST)
            if found:
                changes[index * SAMPLE_STEP // CELL_WIDTH, y // CELL_HEIGHT] += found
        above = row
    return changes


def _groups(cells: set[Cell]) -> list[list[Cell]]:
    """Split cells into groups that are more than REACH apart. Empties the given set."""
    groups = []
    while cells:
        group = [cells.pop()]
        for column, row in group:  # Grows while neighbors are found.
            near = cells.intersection(
                (column + right, row + down) for right in OFFSETS for down in OFFSETS
            )
            group.extend(near)
            cells -= near
        groups.append(group)
    return groups


def geometry(gray: bytes) -> list[float]:
    """Estimate [x, y, width, height] of the main text as fractions of the band.

    Takes the pixels without the PGM header. Returns [] when no single text stands out.
    """
    if len(gray) != FRAME_BYTES:
        return []
    changes = _changes(gray)
    groups = _groups({cell for cell, count in changes.items() if count >= MIN_CHANGES})
    if not groups:
        return []
    weights = [sum(changes[cell] for cell in group) for group in groups]
    main = max(weights)
    if sum(weight >= main * MAX_RIVAL for weight in weights) > 1:
        return []
    columns, rows = zip(*groups[weights.index(main)], strict=True)
    left, top = min(columns), min(rows)
    width = (max(columns) + 1 - left) * CELL_WIDTH / WIDTH
    height = (max(rows) + 1 - top) * CELL_HEIGHT / BAND_HEIGHT
    if width * height > MAX_AREA:
        return []
    return [left * CELL_WIDTH / WIDTH, top * CELL_HEIGHT / BAND_HEIGHT, width, height]
