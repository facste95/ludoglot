"""Prepare a grayscale frame for Tesseract. Standard library only: the Deck has no NumPy.

Tesseract splits the whole frame into ink and paper with a single threshold, so dim text in a
dark panel disappears as soon as another part of the screen is bright. Here every tile is
stretched around its own background and becomes dark ink on light paper.
"""

import struct
from bisect import bisect_left
from functools import lru_cache
from zlib import compress, crc32

SCALE = 2  # What double() does to each side.
BOX = slice(6, 10)  # Left, top, width and height among the columns of a TSV row.
TILE_WIDTH, TILE_HEIGHT = 80, 40
SAMPLE = 7  # Pixels between two samples. It shares no factor with the tile width.
TAIL = 0.01  # Share of the samples that may be brighter or darker than the letters.
MIN_SPREAD = 32  # Below it the tile holds no text, and stretching would only show noise.
NEIGHBOUR = 0.75  # Share of the strongest contrast nearby that a tile must reach to stand alone.

SAME_PAPER = 40  # Tiles whose backgrounds differ more belong to separate panels.


def _measure(samples: bytes) -> tuple[int, int]:
    """Return the most common shade, and how far the letters are from it. Darker is negative."""
    counts = [0] * 32
    for shade in samples:
        counts[shade >> 3] += 1
    common = counts.index(max(counts))
    ordered = sorted(samples)
    paper = ordered[bisect_left(ordered, common << 3) + counts[common] // 2]
    tail = int(len(ordered) * TAIL)
    darker, lighter = ordered[tail] - paper, ordered[-1 - tail] - paper
    return paper, lighter if lighter >= -darker else darker


def _strongest(measures: list[list[tuple[int, int]]], i: int, j: int) -> int:
    """Return the highest contrast among a tile and the ones around it on the same background."""
    paper = measures[i][j][0]
    return max(
        (
            spread
            for row in measures[max(0, i - 1) : i + 2]
            for shade, spread in row[max(0, j - 1) : j + 2]
            if abs(shade - paper) <= SAME_PAPER
        ),
        key=abs,
    )


@lru_cache(maxsize=512)  # The tiles of a frame share a few hundred of them.
def _ramp(paper: int, sign: int, limit: int) -> bytes:
    return bytes(255 - min(255, max(0, sign * (v - paper)) * 255 // limit) for v in range(256))


def _table(paper: int, spread: int, strongest: int) -> bytes:
    """Map the background to white and the letters to black."""
    # A faint tile next to real text is scenery, or the tip of a letter. A gain of its own
    # would draw the noise as strokes and change the weight of the letters across a word.
    if abs(spread) < abs(strongest) * NEIGHBOUR:
        spread = int(strongest * NEIGHBOUR)
    return _ramp(paper, 1 if spread >= 0 else -1, max(MIN_SPREAD, abs(spread)))


def flatten(pixels: bytes, width: int, height: int) -> bytes:
    """Return the same frame as dark letters on an even light background."""
    tops = range(0, height, TILE_HEIGHT)
    lefts = range(0, width, TILE_WIDTH)
    tiles = [
        [
            b"".join(
                pixels[y * width + left : y * width + min(width, left + TILE_WIDTH)]
                for y in range(top, min(height, top + TILE_HEIGHT))
            )
            for left in lefts
        ]
        for top in tops
    ]
    measures = [[_measure(tile[::SAMPLE]) for tile in row] for row in tiles]
    result = bytearray(len(pixels))
    for i, top in enumerate(tops):
        for j, left in enumerate(lefts):
            tile = tiles[i][j].translate(_table(*measures[i][j], _strongest(measures, i, j)))
            across = min(width - left, TILE_WIDTH)
            for row in range(len(tile) // across):
                at = (top + row) * width + left
                result[at : at + across] = tile[row * across : (row + 1) * across]
    return bytes(result)


def mean(first: bytes, second: bytes) -> bytes:
    """Average two rows of pixels, all bytes at once inside one large integer."""
    size = len(first)
    a, b = int.from_bytes(first, "big"), int.from_bytes(second, "big")
    half = int.from_bytes(b"\x7f" * size, "big")
    return ((a & b) + (((a ^ b) >> 1) & half)).to_bytes(size, "big")


def double(pixels: bytes, width: int, height: int) -> bytes:
    """Enlarge a frame to twice its size with linear interpolation."""
    size = len(pixels)
    wide = bytearray(size * 2)
    wide[::2] = pixels
    wide[1::2] = mean(pixels, pixels[1:] + pixels[-1:])
    for end in range(width - 1, size, width):  # The last column has no neighbour in its row.
        wide[2 * end + 1] = pixels[end]
    stride = width * 2
    between = mean(bytes(wide), bytes(wide[stride:] + wide[-stride:]))
    rows: list[bytes | bytearray] = []
    for start in range(0, size * 2, stride):
        rows += (wide[start : start + stride], between[start : start + stride])
    return b"".join(rows)


def prepare(frame: bytes) -> bytes:
    """Return a PGM frame flattened and twice as large, because Tesseract misses small letters."""
    magic, size, depth, pixels = frame.split(b"\n", 3)
    width, height = map(int, size.split())
    if magic != b"P5" or depth != b"255" or len(pixels) != width * height or not pixels:
        raise ValueError("Invalid image")
    header = f"P5\n{width * SCALE} {height * SCALE}\n255\n".encode()
    return header + double(flatten(pixels, width, height), width, height)


def restore(tsv: str) -> str:
    """Bring the positions that Tesseract found in a prepared frame back to the original one."""
    rows = []
    for row in tsv.split("\n"):
        cells = row.split("\t", BOX.stop)
        if len(cells) > BOX.stop and cells[0].isdigit():
            left, top, width, height = map(int, cells[BOX])
            right, bottom = left + width, top + height
            left, top = left // SCALE, top // SCALE
            # Round outwards, so that the box still covers every letter.
            box = left, top, -(-right // SCALE) - left, -(-bottom // SCALE) - top
            cells[BOX] = map(str, box)
        rows.append("\t".join(cells))
    return "\n".join(rows)


def png(rgb: bytes, width: int, height: int) -> bytes:
    """Encode quickly rather than tightly: the picture only goes to the panel."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc32(kind + data))

    row = width * 3
    rows = b"".join(b"\0" + rgb[start : start + row] for start in range(0, height * row, row))
    return b"".join(
        (
            b"\x89PNG\r\n\x1a\n",
            chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)),
            chunk(b"IDAT", compress(rows, 1)),
            chunk(b"IEND", b""),
        )
    )
