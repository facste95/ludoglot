"""Text lines of one captured frame. Pixels stay in memory."""

from typing import Any

from .capture import RGB_CHANNELS

Word = tuple[str, int, int, int, int]  # Text, left, top, right and bottom.

TSV_COLUMNS = 12
WORD_LEVEL = "5"  # Rows of other levels describe pages, blocks, paragraphs and lines.

MIN_CONFIDENCE = 30
ENHANCED_CONFIDENCE = 50  # Local contrast also makes scenery more likely to resemble text.
# Scenery is read as short and doubtful words, such as "ee" or "wey". A row of real text has at
# least one word that is sure: the confidence it needs, by its number of letters.
SURE = {2: 90, 3: 80, 4: 70}
SURE_WORD = 60  # Longer words are rarely an accident.
FAR = 3  # Heights of the row between two words.
ICONS = frozenset("()[]{}@©®»«=\\|~¢€°_<>")  # What the drawing of a button is read as.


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


def _clearance(rgb: bytes, width: int, box: tuple[int, int, int, int], color: str) -> list[float]:
    """Stop at a change across the row, ignoring isolated flecks (as in WindowOCR)."""
    left, top, right, bottom = box
    r, g, b = bytes.fromhex(color[1:])
    offsets = [(top + (bottom - top) * i // 8) * width * RGB_CHANNELS for i in range(1, 8)]

    def edge(start: int, step: int) -> float:
        for distance in range(min(360, max(12, 8 * (bottom - top)))):
            x = start + step * distance
            if not 0 <= x < width:
                break
            changes = 0
            for offset in offsets:
                pos = offset + x * RGB_CHANNELS
                red = abs(rgb[pos] - r)
                green = abs(rgb[pos + 1] - g)
                blue = abs(rgb[pos + 2] - b)
                if red < 36 and green < 36 and blue < 36:
                    continue
                changes += 2 if max(red, green, blue) >= 85 else 1
                if changes >= 3:
                    return min(width, max(0, x - step * 2)) / width
        return 0.0 if step < 0 else 1.0

    return [edge(left - 3, -1), edge(right + 2, 1)]


def _is_sure(text: str, confidence: float) -> bool:
    letters = sum(map(str.isalpha, text))
    return letters > 1 and confidence >= SURE.get(letters, SURE_WORD)


def _apart(words: list[Word]) -> list[list[Word]]:
    """Two buttons far apart on the same row are two texts, even if Tesseract joins them."""
    parts = [[words[0]]]
    for word in words[1:]:
        last = parts[-1][-1]
        height = max(last[4] - last[2], word[4] - word[2])
        if word[1] - last[3] > FAR * height:
            parts.append([])
        parts[-1].append(word)
    return [part for part in parts if any(map(str.isalnum, "".join(word[0] for word in part)))]


def lines(
    tsv: str, width: int, height: int, rgb: bytes = b"", *, enhanced: bool = False
) -> list[dict[str, Any]]:
    """Join the words of a Tesseract TSV into lines, in the order of the TSV.

    Each line has its text and its box, [x, y, width, height] as fractions of the frame.
    """
    found: dict[tuple[str, ...], list[Word]] = {}
    sure: set[tuple[str, ...]] = set()
    for row in tsv.split("\n"):
        cells = row.split("\t", TSV_COLUMNS - 1)
        if len(cells) < TSV_COLUMNS or cells[0] != WORD_LEVEL or not cells[-1].strip():
            continue
        if float(cells[10]) < (ENHANCED_CONFIDENCE if enhanced else MIN_CONFIDENCE):
            continue
        text = cells[-1].strip()
        if ICONS.issuperset(text):
            continue
        left, top, across, down = map(int, cells[6:10])
        key = tuple(cells[1:5])
        found.setdefault(key, []).append((text, left, top, left + across, top + down))
        if _is_sure(text, float(cells[10])):
            sure.add(key)
    result: list[dict[str, Any]] = []
    for words in (part for key, row in found.items() if key in sure for part in _apart(row)):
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
            bounds = (max(0, left), max(0, top), min(width, max(rights)), min(height, max(bottoms)))
            colors = _colors(rgb, width, *bounds)
            result[-1].update(colors)
            if "background" in colors and len(result) <= 96:
                edges = _clearance(rgb, width, bounds, colors["background"])
                if edges != [0, 1]:
                    result[-1]["clearance"] = edges
    return result
