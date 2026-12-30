"""Prepare a grayscale frame for Tesseract. Standard library only: the Deck has no NumPy.

Tesseract splits the whole frame into ink and paper with a single threshold, so dim text in a
dark panel disappears as soon as another part of the screen is bright. Here every tile is
stretched around its own background and becomes dark ink on light paper.
"""

import re
import struct
from bisect import bisect_left
from dataclasses import dataclass
from functools import lru_cache
from zlib import compress, crc32

SCALE = 2  # What double() does to each side.
BOX = slice(6, 10)  # Left, top, width and height among the columns of a TSV row.
TILE_WIDTH, TILE_HEIGHT = 80, 40
SAMPLE = 7  # Pixels between two samples. It shares no factor with the tile width.
TAIL = 0.01  # Share of the samples that may be brighter or darker than the letters.
MIN_SPREAD = 32  # Below it the tile holds no text, and stretching would only show noise.
# Contrast of a letter, out of 255, that still counts as background. Without it the soft shapes of
# a scene become grey stains, and Tesseract loses the letters beside them.
FAINT = 80
NEIGHBOUR = 0.75  # Share of the strongest contrast nearby that a tile must reach to stand alone.

LINE = 64  # Pixels. No letter has a stroke as wide.
INK = 224  # A pixel at least as dark belongs to a stroke, also of a faint border.
THIN = 5  # Pixels. A thicker one is a bar or a picture.
BOX_SIDE = 10  # Pixels from the straight part of a border to its side, past a round corner.
TALLEST = 120  # Pixels between the two borders of a button.

FLAT = 44  # Pixels. The narrowest button, such as "Exit".
WIDEST = 640  # Pixels. More is a panel, and its tiles are already even.
SMALLEST, ROW = 8, 48  # Pixels between the flat rows above and below a text.
HIGHEST = 64  # Pixels of a button with one line. A panel can hold a dim text beside a bright one.
CHANGE = re.compile(rb"[^\0]")
CLEAR = 48  # How far the letters of a button must be from it.
EVEN, EDGE = 16, 5
SIDE = 0.8  # Of the rows of a button, with another shade beside them.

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
    inks = (min(255, max(0, sign * (v - paper)) * 255 // limit) for v in range(256))
    return bytes(255 - max(0, ink - FAINT) * 255 // (255 - FAINT) for ink in inks)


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


def _buttons(pixels: bytes, width: int, height: int) -> list[tuple[int, ...]]:
    """The boxes of one shade around a text: left, right, top, bottom and the widest left and right.

    Above and below the letters a button has rows of a single shade, as wide as the button.
    """
    even = pixels.translate(bytes(value >> 3 for value in range(256)))
    # Zero where a pixel is like the one on its right.
    changes = int.from_bytes(even, "big") ^ int.from_bytes(even[1:] + even[-1:], "big")
    steps = changes.to_bytes(len(even), "big")
    found: list[tuple[int, ...]] = []
    open_: list[_Flat] = []
    for y in range(height):
        row = steps[y * width : (y + 1) * width]
        end = 0
        while (start := row.find(b"\0" * FLAT, end)) >= 0:
            change = CHANGE.search(row, start)
            end = change.start() + 1 if change else width
            shade = even[y * width + start]
            # A bar or a slider is not a text, and what is above it is not the edge of a button.
            closed = [
                box
                for box in open_
                if box.shade != shade
                and 2 * (min(box.right, end) - max(box.left, start)) > box.right - box.left
            ]
            found += [box.whole for box in closed if box.text]
            open_ = [box for box in open_ if box not in closed]
            if end - start > WIDEST:
                continue
            box = next((box for box in open_ if box.goes_on(start, end, shade)), None)
            if box is None:
                open_.append(_Flat(start, end, y, y, shade, (start, end), (start, end)))
                continue
            box.inner = max(box.inner[0], start), min(box.inner[1], end)
            box.outer = min(box.outer[0], start), max(box.outer[1], end)
            box.text = box.text or y - box.last >= SMALLEST
            box.left, box.right, box.last = start, end, y
        closed = [box for box in open_ if y - box.last > ROW or y == height - 1]
        found += [box.whole for box in closed if box.text]
        open_ = [box for box in open_ if y - box.last <= ROW]
    return found


@dataclass
class _Flat:
    """Rows of a single shade, one below the other."""

    left: int
    right: int
    first: int
    last: int
    shade: int
    inner: tuple[int, int]  # What all of them share: a button drawn by hand has rough sides.
    outer: tuple[int, int]
    text: bool = False  # Something was written between them.

    @property
    def whole(self) -> tuple[int, ...]:
        return *self.inner, self.first, self.last + 1, *self.outer

    def goes_on(self, start: int, end: int, shade: int) -> bool:
        return (
            self.shade == shade
            and abs(self.left - start) <= BOX_SIDE
            and abs(self.right - end) <= BOX_SIDE
        )


def _strokes(dark: bytes, width: int, height: int) -> list[tuple[int, int, int, int]]:
    """The long lines of zeros and ones: first and last pixel, first and last row."""
    found: list[tuple[int, int, int, int]] = []
    growing: list[tuple[int, int, int, int]] = []
    for y in range(height + 1):
        row = dark[y * width : (y + 1) * width]
        touched = []
        end = 0
        while (start := row.find(b"\1" * LINE, end)) >= 0:
            end = row.find(b"\0", start)
            end = width if end < 0 else end
            above = [line for line in growing if line[0] < end and start < line[1]]
            growing = [line for line in growing if line not in above]
            whole = [(start, end, y, y + 1), *above]
            touched.append(
                (
                    min(w[0] for w in whole),
                    max(w[1] for w in whole),
                    min(w[2] for w in whole),
                    y + 1,
                )
            )
        found += growing
        growing = touched
    return found


def unframe(pixels: bytes, width: int, height: int) -> bytes:
    """Erase thin borders. Tesseract takes a text in a frame for a picture, and leaves it out."""
    dark = pixels.translate(bytes(value <= INK for value in range(256)))
    result = bytearray(pixels)

    def erase(left: int, right: int, top: int, bottom: int) -> None:
        left, right = max(0, left), min(width, right)
        for y in range(max(0, top), min(height, bottom)):
            result[y * width + left : y * width + right] = b"\xff" * (right - left)

    def sided(side: range, top: int, bottom: int) -> bool:
        """Two lines with a text between them are not a frame, unless something joins them."""
        start, end = max(0, side.start), min(width, side.stop)
        rows = [dark[y * width + start : y * width + end] for y in range(top, bottom)]
        return sum(b"\1" in row for row in rows) >= SIDE * len(rows)

    lines = [line for line in _strokes(dark, width, height) if line[3] - line[2] <= THIN]
    for i, (left, right, top, bottom) in enumerate(lines):
        erase(left - 1, right + 1, top - 1, bottom + 1)
        for start, end, above, below in lines[i + 1 :]:
            if abs(start - left) > BOX_SIDE or abs(end - right) > BOX_SIDE:
                continue
            if bottom < above <= bottom + TALLEST and any(
                sided(side, bottom, above)
                for side in (
                    range(left - BOX_SIDE, left + THIN),
                    range(right - THIN, right + BOX_SIDE),
                )
            ):
                erase(left - BOX_SIDE, left + THIN, top, below)
                erase(right - THIN, right + BOX_SIDE, top, below)
                break
    columns = b"".join(dark[x::width] for x in range(width))
    for top, bottom, left, right in _strokes(columns, height, width):
        if right - left <= THIN:
            erase(left - 1, right + 1, top, bottom)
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


def _is_edge(pixels: bytes, width: int, x: int, top: int, bottom: int, paper: int) -> bool:
    """Tell whether another shade runs along the side of a box, instead of a letter beside it."""
    if not 0 <= x < width:
        return False
    # A letter ends where its row ends, but the outside of a button goes on above and below it.
    beside = pixels[max(0, top - EDGE) * width + x : (bottom + EDGE) * width : width]
    return sum(abs(value - paper) >= EVEN for value in beside) >= SIDE * len(beside)


def redraw(pixels: bytes, flat: bytes, width: int, height: int) -> bytes:
    """Flatten each button by itself. A tile can hold half a button and the bright sky beside it."""
    result = bytearray(flat)
    boxes = _buttons(pixels, width, height)
    # A panel first, then the button inside it.
    for left, right, top, bottom, first, last in sorted(boxes, key=lambda box: box[0] - box[1]):
        if right - left < FLAT or bottom - top > HIGHEST:
            continue
        paper = pixels[top * width + left + (right - left) // 2]
        if not (
            _is_edge(pixels, width, first - 2, top, bottom, paper)
            and _is_edge(pixels, width, last + 1, top, bottom, paper)
        ):
            continue  # Even around: the tiles are right, and a letter may stand beside it.
        rows = [pixels[y * width + left : y * width + right] for y in range(top, bottom)]
        ordered = sorted(b"".join(row[4:-4] for row in rows)[::SAMPLE])
        tail = int(len(ordered) * TAIL)
        darker, lighter = ordered[tail] - paper, ordered[-1 - tail] - paper
        spread = lighter if lighter >= -darker else darker
        if abs(spread) < CLEAR:
            continue
        table = _ramp(paper, 1 if spread > 0 else -1, abs(spread))
        # What stands beside the edge would look like one more letter.
        start = max(0, first - EDGE)
        end = min(width, last + EDGE)
        for y, row in enumerate(rows, top):
            line = b"\xff" * (left - start) + row.translate(table) + b"\xff" * (end - right)
            result[y * width + start : y * width + end] = line
        for y, near in (
            (top - 2, range(top - EDGE, top)),
            (bottom + 1, range(bottom, bottom + EDGE)),
        ):
            if not 0 <= y < height:
                continue
            outside = pixels[y * width + left : y * width + right]
            if sum(abs(value - paper) >= EVEN for value in outside) < SIDE * len(outside):
                continue
            for i in near:
                if 0 <= i < height:
                    result[i * width + start : i * width + end] = b"\xff" * (end - start)
    return bytes(result)


def prepare(frame: bytes) -> bytes:
    """Return a PGM frame flattened and twice as large, because Tesseract misses small letters."""
    magic, size, depth, pixels = frame.split(b"\n", 3)
    width, height = map(int, size.split())
    if magic != b"P5" or depth != b"255" or len(pixels) != width * height or not pixels:
        raise ValueError("Invalid image")
    header = f"P5\n{width * SCALE} {height * SCALE}\n255\n".encode()
    return header + double(
        unframe(redraw(pixels, flatten(pixels, width, height), width, height), width, height),
        width,
        height,
    )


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
