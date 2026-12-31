"""Text lines of one captured frame. Pixels stay in memory."""

import re
from functools import partial
from itertools import pairwise
from typing import Any
from unicodedata import normalize

from .capture import RGB_CHANNELS
from .colors import ALIKE, EVEN, SHADES, contrast
from .writing import HANGUL, is_block, together

# Text, left, top, right, bottom and confidence.
Word = tuple[str, int, int, int, int, float]
Short = frozenset[str]  # The words of two letters of the language, or none to accept them all.
Box = tuple[int, int, int, int]  # Left, top, right and bottom.
# The first word of a possible cell, the right side of the cell and the index of its row.
Start = tuple[Word, int, int]

TSV_COLUMNS = 12
WORD_LEVEL = "5"  # Rows of other levels describe pages, blocks, paragraphs and lines.

MIN_CONFIDENCE = 30
ENHANCED_CONFIDENCE = 50  # Local contrast also makes scenery more likely to resemble text.
# Scenery is read as short and doubtful words, such as "ee" or "wey". A row of real text has at
# least one word that is sure: the confidence it needs, by its number of letters.
SURE = {2: 90, 3: 80, 4: 70}
SURE_WORD = 60  # Longer words are rarely an accident.
FAR = 3  # Heights of the row between two words. So far apart, they are always two texts.
# A smaller gap is the edge of a column only if a row nearby has a text that begins there too.
# Justified prose has gaps below this one.
COLUMN_GAP = 1.5
COLUMN_SHIFT = 0.5
COLUMN_REACH = 6  # Heights between two rows of the same table.
STROKE = "|"  # What Tesseract often reads for the pronoun "I", but also for a border.
PRICE = re.compile(r"[$€£¥x×+-]?\d[\d.,:/x]*[%€]?")
# The words of two letters that a menu or a sentence can have alone on a row.
TWO = frozenset(
    [
        "ok",
        "on",
        "no",
        "go",
        "up",
        "in",
        "by",
        "to",
        "of",
        "or",
        "at",
        "an",
        "as",
        "is",
        "it",
        "me",
        "my",
        "we",
        "us",
        "do",
        "be",
        "he",
        "if",
        "so",
        "hi",
    ]
)
# fmt: off
SHORT = {
    "en": TWO,
    "it": frozenset({
        "ad", "ai", "al", "ci", "da", "di", "do", "ed", "fa", "ha", "ho", "il", "in", "io", "la",
        "le", "lo", "ma", "me", "mi", "ne", "no", "se", "si", "sì", "so", "su", "te", "ti", "tu",
        "un", "va", "vi",
    }),
    "fr": frozenset({
        "ai", "as", "au", "ce", "de", "du", "en", "es", "et", "il", "je", "la", "le", "ma", "me",
        "ne", "on", "ou", "où", "sa", "se", "si", "ta", "te", "tu", "un", "va", "vu", "ça",
    }),
    "de": frozenset({
        "ab", "am", "an", "da", "du", "er", "es", "im", "in", "ja", "ob", "so", "um", "wo", "zu",
    }),
    "es": frozenset({
        "al", "de", "el", "en", "es", "ha", "he", "la", "le", "lo", "me", "mi", "ni", "no", "se",
        "si", "sí", "su", "te", "tu", "tú", "un", "va", "ve", "ya", "yo",
    }),
    "pt": frozenset({
        "ao", "as", "da", "de", "do", "em", "eu", "há", "já", "me", "na", "no", "os", "ou",
        "se", "só", "te", "tu", "um", "vá",
    }),
    "nl": frozenset({
        "af", "al", "de", "en", "er", "ga", "ik", "in", "is", "ja", "je", "me", "na", "nu", "of",
        "om", "op", "te", "uw", "we", "wo", "ze", "zo",
    }),
    "pl": frozenset({
        "bo", "by", "ci", "co", "do", "go", "ja", "je", "ma", "mi", "mu", "my", "na", "ni",
        "no", "od", "on", "po", "są", "ta", "te", "to", "tu", "ty", "we", "wy", "za", "ze", "że",
    }),
    "tr": frozenset({"al", "at", "ay", "az", "bu", "de", "da", "ne", "o", "su", "ve", "ya"}),
}
# fmt: on
PRICE_SURE = 80  # An amount alone is never translated, but a panel must not cover it.
NEXT = 0.35  # Heights between a text and a thing beside it. A space between two words is narrower.
BORDER = 2  # Pixels on each side of the border of a thing.
NUMBER = re.compile(r"\(?\d{1,2}[.):\]]")  # Of a reply in a list.
JUSTIFIED = 0.25  # Heights. The spaces of a justified row differ less than this.
BESIDE = 1.1  # Heights between two parts of one text that Tesseract gave apart.
QUOTED = 1.9  # The same, with a quote or a comma that Tesseract did not read between them.
QUOTES = "'\"‘’“”,"
KOREAN = re.compile(f"[{HANGUL}][{HANGUL}.,?!]")
SYLLABLE = 0.27  # Heights between two syllables of a word. A space is wider.
PARAGRAPH = 4  # Heights between the first rows of a paragraph and the ones that prove it is one.
LOGO = 96  # Pixels. The title of a game is a drawing, and a label over it would be as large.
BUTTON = re.compile(r"[(\[{©®@&]?\w?[)\]}©®@]?|\w\w\)|\(\wD|\[\d\d|[(\[{]\w[;:]")
DRAWN = 1.4  # Heights of the smallest word of its row.
SAME_ROW = 1.25  # Between the heights of two words of a row, if both had tall and deep letters.
GAP = 3  # Rows of pixels between the letters and something else.
SWOLLEN = 1.5  # Heights of its row, for a word whose box also has a part of the drawing.
DIM = 35  # Confidence of a word beside a sure one, in the same row.
DIM_WORD = re.compile(rf"[{QUOTES}]*[^\W\d_]+(?:['’][^\W\d_]+)*[{QUOTES}]*[.!?:;]?")
RULE = re.compile(r"[-–—_]{2,}")  # A line drawn before a title. A dialogue opens with one dash.
SENTENCE_WORDS, WHOLE_WORD = 3, 4  # Words before a dim one that ends a row, and its letters.
FAINT = 24  # Levels between the darkest text that can be noticed and what is behind it.
UNREAD = 5  # Heights between two texts that can still be one column.
FAINTEST = 10  # Confidence of a word close between two sure ones.
CUT = 20  # Confidence of a last word that a narrow box cuts: "Scr…".
AGAIN = 60  # Enough confidence for a word that another row has alone and sure, such as "Off".
ENTRY = 4  # Letters of an entry of a menu that only its place makes sure.
PIECE = 70  # Enough confidence for a short word that stands in a column.
# Shares of the height from the top of "d" to the bottom of "p" that "x" leaves empty.
ABOVE, BELOW = 0.21, 0.22
TALL = frozenset("bdfhijkltßбфії\u0300\u0301\u0302\u0303\u0306\u0307\u0308\u030a\u030c")
DEEP = frozenset("gjpqyруфцщџ\u0327\u0328")
ICONS = frozenset("()[]{}@©®»«=\\|~¢€°_<>")  # What the drawing of a button is read as.


def _median(samples: list[bytes]) -> bytes:
    return bytes(sorted(channel)[len(samples) // 2] for channel in zip(*samples, strict=True))


def _light(rgb: bytes) -> int:
    return 299 * rgb[0] + 587 * rgb[1] + 114 * rgb[2]


def _alike(color: bytes, samples: list[bytes], limit: int = ALIKE) -> list[bytes]:
    r, g, b = color
    return [
        c
        for c in samples
        if abs(c[0] - r) <= limit and abs(c[1] - g) <= limit and abs(c[2] - b) <= limit
    ]


def _far(a: bytes, b: bytes) -> int:
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]), abs(a[2] - b[2]))


def _is_blend(color: bytes, background: bytes, ink: bytes) -> bool:
    """Tell whether a colour can be the blurred border of a letter."""
    widest = max(range(RGB_CHANNELS), key=lambda i: abs(ink[i] - background[i]))
    share = (color[widest] - background[widest]) / ((ink[widest] - background[widest]) or 1)
    mix = (round(b + (i - b) * share) for b, i in zip(background, ink, strict=True))
    return 0 < share < 1 and max(abs(c - m) for c, m in zip(color, mix, strict=True)) <= ALIKE


def _main(samples: list[bytes]) -> bytes | None:
    """The colour of most samples, if they have one."""
    if not samples:
        return None
    shade = _median(samples)
    return shade if 3 * len(_alike(shade, samples)) >= 2 * len(samples) else None


def _shade(
    inside: list[bytes], rim: bytes | None, background: bytes, ink: bytes | None
) -> bytes | None:
    """The colour of the scenery in one part of a row, or None if only letters are visible."""
    # Letters can cover most of a part, so a quarter of it is enough to recognise the background.
    near = _alike(background, inside)
    if near and 4 * len(near) >= len(inside):
        return _median(near)
    if rim and _far(rim, background) <= ALIKE:
        return rim
    samples = [c for c in inside if not ink or _far(c, background) < _far(c, ink)]
    if rim:
        # A border, an icon or another row near the text does not go on among its letters.
        shared = len(_alike(rim, samples))
        if 10 * shared >= len(inside) and not (ink and _is_blend(rim, background, ink)):
            return rim
    if len(samples) < 3:
        return None
    # The blurred borders of the letters have many colours, while scenery has a main one.
    shade = _median(samples)
    main = len(_alike(shade, samples))
    if ink and _is_blend(shade, background, ink):
        return shade if 2 * main >= len(inside) else None
    return shade if 3 * main >= len(samples) else None


def _outlined(
    rims: list[bytes | None], edges: list[list[bytes]], ink: bytes | None
) -> list[bytes | None]:
    """The scenery behind outlined letters. The outline hides it inside the row."""
    found = [
        # The scenery reaches the letters, while a button goes on a little around them.
        rim
        if rim and 4 * len(_alike(rim, edge)) >= len(edge) and not (ink and _far(rim, ink) <= ALIKE)
        else None
        for rim, edge in zip(rims, edges, strict=True)
    ]
    if 2 * sum(shade is not None for shade in found) < len(found):
        return [None] * len(found)
    columns = SHADES[0]
    known = [i for i, shade in enumerate(found) if shade]

    def away(a: int, b: int) -> int:
        return 2 * abs(a // columns - b // columns) + abs(a % columns - b % columns)

    return [found[min(known, key=partial(away, i))] for i in range(len(found))]


def _around(
    rgb: bytes, box: tuple[int, int, int, int], width: int, gaps: tuple[int, ...]
) -> list[list[bytes]]:
    """Samples of the space above and below a text, for each column of its shades."""
    left, top, right, bottom = box
    columns, _ = SHADES
    parts: list[list[bytes]] = [[] for _ in range(2 * columns)]
    across = max(1, (right - left + 39) // 40)
    for gap in gaps:
        for first, y in ((0, top - 1 - gap), (columns, bottom + gap)):
            if not 0 <= y < len(rgb) // (width * RGB_CHANNELS):
                continue
            for x in range(left, right, across):
                offset = (y * width + x) * RGB_CHANNELS
                part = first + (x - left) * columns // (right - left)
                parts[part].append(rgb[offset : offset + RGB_CHANNELS])
    return parts


def _is_inverted(
    rgb: bytes, width: int, box: tuple[int, int, int, int], background: bytes, ink: bytes
) -> bool:
    """Tell whether the letters of a short bold word cover more than what is behind them.

    They end with their box, while a background goes on around it.
    """
    edge = _around(rgb, box, width, (max(1, (box[3] - box[1]) // 12),))
    samples = [sample for part in edge for sample in part]
    behind = len(_alike(ink, samples))
    return 4 * behind >= 3 * len(samples) > 0 == len(_alike(background, samples))


def _shades(
    rgb: bytes,
    width: int,
    box: tuple[int, int, int, int],
    parts: list[list[bytes]],
    background: bytes,
    ink: bytes | None,
) -> list[str] | None:
    """The colours of the scenery around a text, or None on a uniform background."""
    height = box[3] - box[1]
    # An outline or a shadow is thinner than these.
    outside = _around(rgb, box, width, (max(3, height // 6), max(4, height // 4)))
    samples = [sample for part in outside for sample in part]
    same = len(_alike(background, samples))
    if samples and len(_alike(background, samples, EVEN)) == len(samples):
        return None
    rims = list(map(_main, outside))
    found: list[bytes | None] = [None] * len(parts)
    if samples and 20 * same < len(samples):
        # The background is only beside the letters. It can be their outline.
        found = _outlined(rims, _around(rgb, box, width, (max(1, height // 12),)), ink)
    if not any(found):
        found = [
            _shade(part, rim, background, ink) if part else None
            for part, rim in zip(parts, rims, strict=True)
        ]
    if all(shade is None or _far(shade, background) <= EVEN for shade in found):
        return None
    columns = SHADES[0]
    return [
        "#" + (shade or found[(i + columns) % len(found)] or background).hex()
        for i, shade in enumerate(found)
    ]


def _colors(rgb: bytes, width: int, left: int, top: int, right: int, bottom: int) -> dict[str, Any]:
    # Reuse a single grid of at most 40 x 8 pixels. The first 40% may be a speaker name.
    groups: dict[int, list[bytes]] = {}
    letters = []
    columns, rows = SHADES
    parts: list[list[bytes]] = [[] for _ in range(columns * rows)]
    start = left + (right - left) * 0.4
    across = max(1, (right - left + 39) // 40)
    down = max(1, (bottom - top + 7) // 8)
    for i, y in enumerate(range(top + down // 2, bottom, down)):
        first = (y - top) * rows // (bottom - top) * columns
        for x in range(left + i % across, right, across):
            offset = (y * width + x) * RGB_CHANNELS
            sample = rgb[offset : offset + RGB_CHANNELS]
            parts[first + (x - left) * columns // (right - left)].append(sample)
            r, g, b = sample
            groups.setdefault((r >> 5) * 64 + (g >> 5) * 8 + (b >> 5), []).append(sample)
            if x >= start:
                letters.append(sample)
    if not groups:
        return {}
    background = _median(max(groups.values(), key=len))
    result: dict[str, Any] = {"background": "#" + background.hex()}
    ink = None
    if len(letters) >= 20:
        base = _light(background)
        letters.sort(key=lambda c: abs(_light(c) - base), reverse=True)
        ink = _median(letters[: max(5, len(letters) // 20)])
        if _is_inverted(rgb, width, (left, top, right, bottom), background, ink):
            background, ink = ink, background
            result["background"] = "#" + background.hex()
        result["ink"] = "#" + ink.hex()
        # A colour so close to the background is scenery, because letters must be readable.
        if contrast(result["ink"], result["background"]) < 2:
            ink = None
    box = (left, top, right, bottom)
    if shades := _shades(rgb, width, box, parts, background, ink):
        result["shades"] = shades
    return result


def _clearance(
    rgb: bytes, width: int, box: tuple[int, int, int, int], color: str
) -> tuple[list[float], list[float | None]]:
    """Stop at a change across the row, ignoring isolated flecks (as in WindowOCR).

    Tell also where something stands on each side, such as an icon or a digit that was not read.
    """
    left, top, right, bottom = box
    base = bytes.fromhex(color[1:])
    offsets = [(top + (bottom - top) * i // 8) * width * RGB_CHANNELS for i in range(1, 8)]

    def differs(x: int, other: int | None = None) -> bool:
        """Compare a column of pixels with another one, or with the background."""
        at = x * RGB_CHANNELS
        changes = 0
        for offset in offsets:
            behind = base
            if other is not None:
                start = offset + other * RGB_CHANNELS
                behind = rgb[start : start + RGB_CHANNELS]
            change = _far(rgb[offset + at : offset + at + RGB_CHANNELS], behind)
            changes += (change >= 36) + (change >= 85)
            if changes >= 3:
                return True
        return False

    def edge(start: int, step: int) -> tuple[float, float | None]:
        free = None
        for distance in range(min(360, max(12, 8 * (bottom - top)))):
            x = start + step * distance
            if not 0 <= x < width:
                break
            if free is None and not differs(x):
                continue
            place = min(width, max(0, x - step * 2)) / width
            # A picture behind the text changes slowly, while a thing has a border.
            near, far = (min(width - 1, max(0, x + step * n)) for n in (-BORDER, BORDER))
            border = differs(near, far)
            # Closer than this it can be an outline or the last letter of the text.
            apart = distance + 2 >= NEXT * (bottom - top)
            if free is None:
                free = place
                if border and not apart:
                    break
            if border and apart:
                return free, place
        return free if free is not None else float(step > 0), None

    (start, before), (end, after) = edge(left - 3, -1), edge(right + 2, 1)
    return [start, end], [before, after]


def _unread(rgb: bytes, width: int, above: Box, below: Box) -> Box | None:
    """Something drawn between two texts of a column, such as a choice too dark to be read.

    An underline or the tail of a letter takes few rows of pixels.
    """
    left, right = max(above[0], below[0]), min(above[2], below[2])
    top, bottom = above[3], below[1]
    letters = min(above[3] - above[1], below[3] - below[1])
    if right - left < letters or not letters <= bottom - top <= UNREAD * letters:
        return None
    inked = []
    for y in range(top, bottom):
        row = rgb[(y * width + left) * RGB_CHANNELS : (y * width + right) * RGB_CHANNELS]
        if any(max(row[c::3]) - min(row[c::3]) >= FAINT for c in range(RGB_CHANNELS)):
            inked.append(y)
    if len(inked) < letters / 2:
        return None
    return left, inked[0], right, inked[-1] + 1


def _with_pronouns(rows: list[list[Word]], source: str) -> list[list[Word]]:
    """Read a lone stroke as "I" if it stands in a sentence like a letter, or leave it out."""
    if source != "en":
        return [row for words in rows if (row := [word for word in words if word[0] != STROKE])]
    strokes = [
        (word, word[3], index)
        for index, row in enumerate(rows)
        for word in row
        if word[0] == STROKE
    ]
    if not strokes:
        return rows
    # A sentence goes on in lower case, while the rows of a table open like a title.
    borders = [stroke for stroke in strokes if not rows[stroke[2]][0][0][0].islower()]
    result = []
    for index, row in enumerate(rows):
        letters = [word for word in row if word[0] != STROKE]
        height = _height(letters)
        words: list[Word] = []
        for word, after, gap in zip(row, [*row[1:], None], [*_gaps(row), 0], strict=True):
            if word[0] != STROKE:
                words.append(word)
            elif (
                after
                and after[0][0].islower()
                and gap < COLUMN_GAP
                and abs(word[4] - word[2] - height) <= height / 3
                # "Save | load" above "Play | exit" has a separator, but replies begin alike.
                and (
                    not words
                    or NUMBER.fullmatch(words[-1][0])
                    or row[0][0][0].islower()
                    or not _is_column(word, index, rows, borders)
                )
            ):
                words.append(("I", *word[1:5], 0))  # A guess is no evidence for its neighbours.
        result.append(words)
    return result


def _is_sure(text: str, confidence: float, short: Short = TWO) -> bool:
    # A Chinese character or a Korean syllable is as much evidence as two letters.
    letters = sum(1 + is_block(c) for c in text if c.isalpha())
    # Only the Latin letters are what scenery looks like.
    if letters == 2 and text.islower() and short and text.strip(".,:;!?") not in short:
        return False
    return letters > 1 and confidence >= SURE.get(letters, SURE_WORD)


def _is_count(text: str) -> bool:
    """Tell an amount that has a letter, so that it does not look like a text: "x2" or "2x"."""
    return PRICE.fullmatch(text) is not None and any(map(str.isalpha, text))


def _is_meter(text: str) -> bool:
    """Tell the short name of a value in a frame, whose border is read as a letter: "|FTG| 0"."""
    if re.search(r"[^\W\d_]{4}", text):
        return False
    before = text.split(")")[0]
    odd = before != text and "(" not in text and len(before) > 1 and not before.isdigit()
    return odd or re.search(r"\|\w|\w\|", text) is not None


def _whole(text: str, top: int, bottom: int) -> tuple[int, int]:
    """The top and the bottom of a row if it had letters as tall as "d" and as deep as "p".

    The box of a word ends with its letters, so "Rope" and "Lantern" have different heights.
    """
    block = is_block(text)
    # An accent is above its letter, and a cedilla below. "б" and "ф" are tall, "р" and "у" deep.
    text = normalize("NFD", text)
    tall = block or any(c.isupper() or c.isdigit() or c in TALL for c in text)
    deep = block or any(c in DEEP for c in text)
    height = (bottom - top) / (1 - (not tall) * ABOVE - (not deep) * BELOW)
    return top - round((not tall) * ABOVE * height), bottom + round((not deep) * BELOW * height)


def _spaced(boxes: list[Box], bodies: list[Box]) -> list[Box]:
    """Keep the whole rows of a dense list apart. The bodies are the letters that were read."""
    result = list(boxes)
    tight: dict[int, int] = {}  # How much the rows with another one just below could grow.
    for i in sorted(range(len(boxes)), key=lambda i: bodies[i][1]):
        left, first, right, last = boxes[i]
        _, top, _, bottom = bodies[i]
        for n, (start, above, end, below) in enumerate(bodies):
            if n == i or start >= right or left >= end:
                continue
            if below <= top:
                first = max(first, min(top, (below + top + 1) // 2))
                # The last row of a list has the same height as the others.
                if n in tight and top - below <= bottom - top:
                    last = min(last, bottom + tight[n])
            elif above >= bottom and (bottom + above) // 2 <= last:
                last = (bottom + above) // 2
                tight[i] = last - bottom
        result[i] = left, first, right, last
    return result


def _height(row: list[Word]) -> int:
    heights = sorted(word[4] - word[2] for word in row)
    return heights[len(heights) // 2]


def _has_gap(rgb: bytes, width: int, left: int, top: int, right: int, bottom: int) -> bool:
    """Tell if there are some rows of pixels with nothing drawn, one below the other."""
    empty = 0
    for y in range(top, bottom):
        row = rgb[(y * width + left) * RGB_CHANNELS : (y * width + right) * RGB_CHANNELS]
        drawn = any(max(row[c::3]) - min(row[c::3]) >= FAINT for c in range(RGB_CHANNELS) if row)
        empty = 0 if drawn or not row else empty + 1
        if empty >= GAP:
            return True
    return False


def _level(row: list[Word], rgb: bytes, width: int) -> list[Word]:
    """Give the height of its row to a word whose box also has a part of the drawing behind it.

    Unless most words agree, there must be nothing between the letters and the drawing.
    """
    spans = [_whole(word[0], word[2], word[4]) for word in row]
    # A comma or a dash alone is always lower.
    heights = [
        last - first
        for word, (first, last) in zip(row, spans, strict=True)
        if any(map(str.isalpha, word[0]))
    ]
    lowest = min(heights, default=0)
    usual = [span for span in spans if lowest <= span[1] - span[0] <= SAME_ROW * lowest]
    if len(row) < SENTENCE_WORDS or len(usual) < 2:
        return row
    top, bottom = (sorted(side)[len(usual) // 2] for side in zip(*usual, strict=True))
    result = []
    for word, (first, last) in zip(row, spans, strict=True):
        text, left, above, right, below, confidence = word
        if last - first > SWOLLEN * (bottom - top) and above < bottom and below > top:
            apart = (above >= top or _has_gap(rgb, width, left, above, right, top)) and (
                below <= bottom or _has_gap(rgb, width, left, bottom, right, below)
            )
            if apart or 2 * len(usual) > len(row):
                word = text, left, max(above, top), right, min(below, bottom), confidence
        result.append(word)
    return result


def _sentence(words: list[Word]) -> str:
    """Join the words of a row. Tesseract often gives each syllable of a Korean word apart."""
    near = SYLLABLE * _height(words)
    parts: list[str] = []
    right = 0
    for text, left, _, end, *_ in words:
        if parts and left - right < near and KOREAN.fullmatch(parts[-1][-1] + text[0]):
            parts[-1] += text
        else:
            parts.append(text)
        right = end
    return together(parts)


def _gaps(row: list[Word]) -> list[float]:
    """The spaces between the words, in heights of a tall letter: "are" alone looks smaller."""
    heights = sorted(word[4] - word[2] for word in row)
    tall = heights[len(heights) * 3 // 4]
    return [
        (word[1] - last[3]) / max(1, tall, last[4] - last[2], word[4] - word[2])
        for last, word in pairwise(row)
    ]


def _starts(rows: list[list[Word]]) -> list[Start]:
    """The words that may open a cell: the first ones and those after a gap."""
    starts = []
    for index, row in enumerate(rows):
        opens = [0, *(i for i, gap in enumerate(_gaps(row), 1) if gap >= COLUMN_GAP)]
        starts += [
            (row[first], row[after - 1][3], index) for first, after in pairwise([*opens, len(row)])
        ]
    return starts


def _is_even(gaps: list[float]) -> bool:
    """Tell whether a row may be justified prose, whose spaces are all as wide."""
    return len(gaps) > 1 and max(gaps) - min(gaps) <= JUSTIFIED


def _is_column(word: Word, index: int, rows: list[list[Word]], starts: list[Start]) -> bool:
    """Tell whether another row nearby has a cell with the same left or right side."""
    height = _height(rows[index])
    right = next((end for start, end, _ in starts if start is word), None)
    # Justified rows end in line too, so there the right side only counts for numbers.
    even = _is_even(_gaps(rows[index]))
    return any(
        other != index
        and abs(start[2] - word[2]) <= COLUMN_REACH * height
        and (
            abs(start[1] - word[1]) <= COLUMN_SHIFT * height
            or (
                right is not None
                and abs(end - right) <= COLUMN_SHIFT * height
                and (not even or (word[0][-1].isdigit() and start[0][-1].isdigit()))
            )
        )
        for start, end, other in starts
    )


def _is_entry(words: list[Word], rows: list[list[Word]]) -> bool:
    """Tell a grey entry of a menu, hard to read, from its place in the column of the others."""
    if not any(sum(map(str.isalpha, word[0])) >= ENTRY for word in words):
        return False
    height = _height(words)
    return 2 <= sum(
        abs(row[0][1] - words[0][1]) <= COLUMN_SHIFT * height
        and abs(_height(row) - height) <= height / 3
        and abs(row[0][2] - words[0][2]) <= COLUMN_REACH * height
        for row in rows
    )


def _without_buttons(row: list[Word], short: Short) -> list[Word]:
    """Leave out the round buttons at the ends of a row, read as "(A)". The game shows them."""
    height = min(word[4] - word[2] for word in row)

    def is_button(word: Word) -> bool:
        return (
            not is_block(word[0])
            and bool(BUTTON.fullmatch(word[0]))
            and word[4] - word[2] >= DRAWN * height
        )

    row = list(row)
    while len(row) > 1 and is_button(row[-1]):
        row.pop()
    while len(row) > 1 and (is_button(row[0]) or _is_key(row[0][0], row[1][0], short)):
        row.pop(0)
    return row


def _is_key(text: str, following: str, short: Short) -> bool:
    """Tell the small letters of a button such as "RT" before the capitals of its action."""
    name = text.rstrip(")")
    return (
        len(name) == 2
        and name.isalpha()
        and name.islower()
        and name.isascii()
        and name not in (short or TWO)
        and (text != name or following.isupper() or following.istitle())
    )


def _with_dim(row: list[Word], dim: list[Word], short: Short) -> list[Word]:
    """Take back the words hard to read that stand right beside a sure one."""
    height = _height(row)
    row = list(row)
    for word in sorted(dim, key=lambda word: -word[1]):
        after = next((i for i, other in enumerate(row) if other[1] >= word[3]), len(row))
        # Scenery often starts where a sentence ends, so there a whole word is needed.
        last = after == len(row)
        if last and (len(row) < SENTENCE_WORDS or sum(map(str.isalpha, word[0])) < WHOLE_WORD):
            continue
        other = row[after - last]
        if not _is_sure(other[0], other[5], short):
            continue
        gap = word[1] - other[3] if last else other[1] - word[3]
        before = row[after - 1] if after and not last else None
        # Close between two sure words, even letters that nobody can read are a word.
        inside = (
            before is not None
            and _is_sure(before[0], before[5], short)
            and 0 <= word[1] - before[3] <= height
        )
        if word[5] < DIM and not inside:
            continue
        level = abs((word[2] + word[4]) - (other[2] + other[4])) <= height
        if level and 0 <= gap <= height and word[4] - word[2] <= 2 * height:
            # Part of the drawing beside it may be in its box.
            deep = round(BELOW * height) if set(word[0]) & set("gjpqy") else 0
            top, bottom = max(word[2], other[2]), min(word[4], other[4] + deep)
            if top < bottom:
                text = word[0] if last or inside else word[0].lstrip(QUOTES)
                row.insert(after, (text, word[1], top, word[3], bottom, SURE_WORD))
    return row


def _is_prose(gap: tuple[int, int], row: list[Word], rows: list[list[Word]]) -> bool:
    """Tell whether the rows of the same paragraph run across the space between two words."""
    height = _height(row)
    across = 0
    for other in rows:
        if (
            other is not row
            and abs(other[0][2] - row[0][2]) <= PARAGRAPH * height
            and abs(other[0][1] - row[0][1]) <= COLUMN_SHIFT * height
            and abs(_height(other) - height) <= height / 3
            and other[-1][3] >= gap[1]
            and max(_gaps(other), default=0) < COLUMN_GAP
        ):
            across += 1
    return across > 1


def _together(rows: list[list[Word]]) -> list[list[Word]]:
    """Join the parts of a row that Tesseract gave as separate texts, as in "Full" "Screen"."""
    bounds = [(min(w[2] for w in row), max(w[4] for w in row)) for row in rows]
    after: dict[int, int] = {}
    opened = {i: row[0][0].lstrip(QUOTES)[:1].isupper() for i, row in enumerate(rows)}
    for i in sorted(opened, key=lambda i: rows[i][0][1]):
        row = rows[i]
        top, bottom = _whole(" ".join(word[0] for word in row), *bounds[i])
        height = bottom - top
        for n, other in enumerate(rows):
            space = other[0][1] - row[-1][3]
            if n == i or not 0 < space <= FAR * height:
                continue
            last, first = row[-1][0].rstrip(QUOTES), other[0][0].lstrip(QUOTES)
            if not (last[-1:].isalpha() and first[:1].isalpha()):
                continue  # An amount beside a name is another cell.
            # Tesseract misses a quote, and its place looks like a wider space.
            quoted = last != row[-1][0] or first != other[0][0]
            quoted = quoted or (opened[i] and first[0].islower())
            if space > (QUOTED if quoted else BESIDE) * height and not _is_prose(
                (row[-1][3], other[0][1]), row, rows
            ):
                continue
            start, end = _whole(" ".join(word[0] for word in other), *bounds[n])
            if max(abs(start - top), abs(end - bottom)) <= COLUMN_SHIFT / 2 * height:
                if i in after and rows[after[i]][0][1] < other[0][1]:
                    continue
                after[i] = n
                opened[n] = opened[i] or opened[n]
    joined = set(after.values())
    result = []
    for i, row in enumerate(rows):
        if i in joined:
            continue
        whole = list(row)
        while i in after:
            i = after.pop(i)
            whole += rows[i]
        result.append(whole)
    return result


def _cells(rows: list[list[Word]], short: Short) -> list[list[Word]]:
    """Split the rows where Tesseract joined two buttons or two cells of a table."""
    starts = _starts(rows)
    parts: list[list[Word]] = []
    for index, row in enumerate(rows):
        cells = [[row[0]]]
        gaps = _gaps(row)
        wide = [word for word, gap in zip(row[1:], gaps, strict=True) if gap >= COLUMN_GAP]
        columns = [word for word in wide if _is_column(word, index, rows, starts)]
        # In justified prose all the spaces are wide, and some words begin in line by chance.
        if len(columns) < len(wide) and _is_even(gaps):
            columns = []
        for word, gap in zip(row[1:], gaps, strict=True):
            if gap > FAR or word in columns:
                cells.append([])
            cells[-1].append(word)
        parts += [
            cell
            for cell in cells
            if len(cells) == 1
            or _is_text(cell, short, in_column=_is_column(cell[0], index, rows, starts))
        ]
    return [part for part in parts if any(map(str.isalnum, "".join(word[0] for word in part)))]


def _is_text(cell: list[Word], short: Short, *, in_column: bool) -> bool:
    """Tell scenery from a cell. A number stays, because the layout must not cover it."""
    return any(
        _is_sure(word[0], word[5], short)
        or any(map(str.isdigit, word[0]))
        or (in_column and word[5] >= PIECE)
        for word in cell
    )


def lines(
    tsv: str,
    width: int,
    height: int,
    rgb: bytes = b"",
    *,
    enhanced: bool = False,
    source: str = "en",
) -> list[dict[str, Any]]:
    """Join the words of a Tesseract TSV into lines, in the order of the TSV.

    Each line has its text and its box, [x, y, width, height] as fractions of the frame.
    """
    short = SHORT.get(source, frozenset())
    found: dict[tuple[str, ...], list[Word]] = {}
    sure: set[tuple[str, ...]] = set()
    amounts: set[tuple[str, ...]] = set()
    bullets: dict[tuple[str, ...], Word] = {}
    dim: dict[tuple[str, ...], list[Word]] = {}
    for row in tsv.split("\n"):
        cells = row.split("\t", TSV_COLUMNS - 1)
        if len(cells) < TSV_COLUMNS or cells[0] != WORD_LEVEL or not cells[-1].strip():
            continue
        text = cells[-1].strip()
        if float(cells[10]) < (ENHANCED_CONFIDENCE if enhanced else MIN_CONFIDENCE) and not (
            enhanced
            and float(cells[10]) >= CUT
            and re.fullmatch(r"[^\W\d_]{3,}(?:…|\.{1,3})", text)
            and len(found.get(tuple(cells[1:5]), [])) > 1
        ):
            if enhanced and float(cells[10]) >= FAINTEST and DIM_WORD.fullmatch(text):
                left, top, across, down = map(int, cells[6:10])
                word = (text, left, top, left + across, top + down, float(cells[10]))
                dim.setdefault(tuple(cells[1:5]), []).append(word)
            continue
        if text != STROKE and ICONS.issuperset(text):
            continue
        if RULE.fullmatch(text) and tuple(cells[1:5]) not in found:
            continue
        left, top, across, down = map(int, cells[6:10])
        key = tuple(cells[1:5])
        if text in ("o", "O") and key not in found:
            bullets[key] = (text, left, top, left + across, top + down, float(cells[10]))
            continue  # The dot of a list, unless the row shows that it is a word.
        word = (text, left, top, left + across, top + down, float(cells[10]))
        found.setdefault(key, []).append(word)
        if _is_sure(text, word[5], short):
            sure.add(key)
        elif word[5] >= PRICE_SURE and PRICE.fullmatch(text):
            amounts.add(key)
    for key, bullet in bullets.items():
        if key in found and bullet[0] == "O" and not found[key][0][0].isupper():
            found[key].insert(0, bullet)
    for key in sure:
        found[key] = _without_buttons(found[key], short)
    labels = {found[key][0][0] for key in sure if len(found[key]) == 1}
    for key, words in found.items():
        # The same value beside another option of a menu, only a little harder to read.
        if len(words) == 1 and words[0][0] in labels and words[0][5] >= AGAIN:
            sure.add(key)
    rows = [found[key] for key in sure]
    sure.update([key for key in found.keys() - sure if _is_entry(found[key], rows)])
    for key in sure & dim.keys():
        found[key] = _with_dim(found[key], dim[key], short)
    for key in sure:
        found[key] = _level(found[key], rgb, width)
    # Nothing to translate there, but the layout must leave them in view.
    alone = {
        word
        for key in amounts - sure
        for word in found[key]
        if word[5] >= PRICE_SURE and PRICE.fullmatch(word[0])
    }
    result: list[dict[str, Any]] = []
    placed: list[tuple[dict[str, Any], Box]] = []
    kept = [
        row if key in sure else [word for word in row if word in alone]
        for key, row in found.items()
        if key in sure or key in amounts
    ]
    # An amount also shows where the columns of the other rows are.
    pieces = _cells(_together(_with_pronouns(kept, source)), short)
    bodies = []
    for words in pieces:
        # A slash or a bracket alone is taller than the letters around it.
        written = [word for word in words if any(map(str.isalnum, word[0]))] or words
        bodies.append(
            (
                min(word[1] for word in words),
                min(word[2] for word in written),
                max(word[3] for word in words),
                max(word[4] for word in written),
            )
        )
    texts = [_sentence(words) for words in pieces]
    whole = [
        (left, *_whole(text, top, bottom), right)
        for text, (left, top, right, bottom) in zip(texts, bodies, strict=True)
    ]
    boxes = _spaced([(left, first, right, last) for left, first, last, right in whole], bodies)
    for words, text, body, box in zip(pieces, texts, bodies, boxes, strict=True):
        left, first, right, last = box
        place = [left / width, first / height, (right - left) / width, (last - first) / height]
        result.append({"text": text, "box": place})
        # Beside a name, "x2" has a row with sure words, but it is an amount all the same.
        if (
            alone.issuperset(words)
            or (len(words) == 1 and _is_count(text))
            or _is_meter(text)
            or _height(words) > LOGO
        ):
            result[-1]["amount"] = True
            continue
        if rgb and len(rgb) == width * height * RGB_CHANNELS:
            bounds = max(0, left), max(0, body[1]), min(width, right), min(height, body[3])
            colors = _colors(rgb, width, *bounds)
            result[-1].update(colors)
            if "background" in colors:
                placed.append((result[-1], bounds))
            if "background" in colors and len(result) <= 96:
                edges, things = _clearance(rgb, width, bounds, colors["background"])
                if edges != [0, 1]:
                    result[-1]["clearance"] = edges
                if things != [None, None]:
                    result[-1]["things"] = things
    for line, bounds in placed:
        under = [
            other
            for _, other in placed
            if other[1] >= bounds[3] and min(bounds[2], other[2]) > max(bounds[0], other[0])
        ]
        if not under:
            continue
        found_box = _unread(rgb, width, bounds, min(under, key=lambda other: other[1]))
        if found_box:
            left, first, right, last = found_box
            size = [(right - left) / width, (last - first) / height]
            line["unread"] = [left / width, first / height, *size]
    return result
