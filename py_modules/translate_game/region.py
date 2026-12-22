"""Picture and main text area of one captured band. Pixels stay in memory."""

import struct
import zlib
from collections import Counter

from .capture import BAND_HEIGHT, FRAME_BYTES, RGB_BYTES, WIDTH
from .providers import PNG_SIGNATURE

STRIDE = WIDTH * RGB_BYTES // FRAME_BYTES
PNG_HEADER = struct.pack(">IIBBBBB", WIDTH, BAND_HEIGHT, 8, 2, 0, 0, 0)  # 8 bit RGB.
NO_FILTER = b"\0"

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


def picture(pixels: bytes) -> bytes:
    """Encode the RGB pixels of one band as PNG."""
    if len(pixels) != RGB_BYTES:
        raise ValueError("Immagine non valida")
    rows = b"".join(
        NO_FILTER + pixels[start : start + STRIDE] for start in range(0, RGB_BYTES, STRIDE)
    )
    return (
        PNG_SIGNATURE
        + _chunk(b"IHDR", PNG_HEADER)
        + _chunk(b"IDAT", zlib.compress(rows))
        + _chunk(b"IEND", b"")
    )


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
