"""Turn the lines that OCR reads on a screen into the blocks to translate."""

import re
from typing import Any

from .live import MAX_LINE

# Boxes are fractions of an area of unknown shape, so vertical distances are measured in
# line heights and horizontal ones in average characters.
MAX_GAP = 1.0
MAX_OVERLAP = 0.5
MAX_HEIGHT_RATIO = 1.7  # Tight boxes are lower on a line without tall letters.
MAX_SHIFT = 2.0
EDGES = (0, 0.5, 1)  # Left, center and right of a line.

SENTENCE_WORDS = 4  # Shorter texts are more often buttons than parts of a sentence.
SENTENCE_END = re.compile(r"[.!?…][\"'”’)\]]*$")
OPEN_END = re.compile(r"[,;–—-]$")
SPLIT_WORD = re.compile(r"\w-$")
BULLET = re.compile(r"[•·*>▶►–—-]")
# Particles such as "in" or "on" are left out, because they also close buttons: "Log in".
OPEN_WORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "because",
        "but",
        "by",
        "for",
        "from",
        "her",
        "his",
        "if",
        "into",
        "is",
        "my",
        "of",
        "or",
        "our",
        "than",
        "that",
        "the",
        "their",
        "to",
        "was",
        "were",
        "with",
        "your",
    }
)
WORD = re.compile(r"[^\W\d_]+")
METERS = frozenset(
    {
        "avg",
        "c",
        "cpu",
        "fps",
        "gb",
        "ghz",
        "gpu",
        "hz",
        "mb",
        "mhz",
        "ms",
        "ram",
        "rpm",
        "vram",
        "w",
    }
)

Line = dict[str, Any]


def _is_meter(text: str) -> bool:
    """Recognize performance readings such as "FPS 60" or "GPU 45% 61°C"."""
    words = {word.casefold() for word in WORD.findall(text)}
    measured = "fps" in words or any(character.isdigit() for character in text)
    return bool(words) and words <= METERS and measured


def _is_near(above: Line, below: Line) -> bool:
    x, y, width, height = above["box"]
    u, v, across, down = below["box"]
    low, high = sorted((height, down))
    if high > low * MAX_HEIGHT_RATIO or not -MAX_OVERLAP * low <= v - y - height <= MAX_GAP * high:
        return False
    reach = MAX_SHIFT * max(width / len(above["text"]), across / len(below["text"]))
    return any(abs(x + edge * width - u - edge * across) <= reach for edge in EDGES)


def _starts_lower(text: str) -> bool:
    return next(filter(str.isalnum, text), "").islower()


def _continues(text: str, line: str) -> bool:
    """Tell whether line looks like the rest of the sentence in text.

    When in doubt it is a separate block, so that menus and choices stay distinct.
    """
    if BULLET.match(line):
        return False
    if SENTENCE_END.search(text):
        return _starts_lower(line)
    words = text.split()
    if OPEN_END.search(text) or words[-1].casefold() in OPEN_WORDS:
        return True
    is_long = len(words) >= SENTENCE_WORDS
    if _starts_lower(line):
        return is_long or not _starts_lower(text)  # Some menus have no capital letters.
    return is_long and line.endswith(".")


def _joined(lines: list[Line]) -> str:
    text = ""
    for line in lines:
        text += line["text"] if not text or SPLIT_WORD.search(text) else " " + line["text"]
    return text


def _box(lines: list[Line]) -> list[float]:
    boxes = [line["box"] for line in lines]
    left, top = min(box[0] for box in boxes), min(box[1] for box in boxes)
    right, bottom = max(box[0] + box[2] for box in boxes), max(box[1] + box[3] for box in boxes)
    return [left, top, right - left, bottom - top]


def paragraphs(lines: list[Line]) -> list[Line]:
    """Join the lines of the same sentence, from top to bottom.

    Lines and results have a text and a box, [x, y, width, height] as fractions of the area.
    Numbers alone and performance readings are left out.
    """
    groups: list[list[Line]] = []
    for line in sorted(lines, key=lambda line: (line["box"][1], line["box"][0])):
        if _is_meter(line["text"]):
            continue
        # The most recent group is the closest one above.
        for group in reversed(groups):
            text = _joined(group)
            if (
                _is_near(group[-1], line)
                and _continues(text, line["text"])
                and len(text) + 1 + len(line["text"]) <= MAX_LINE
            ):
                group.append(line)
                break
        else:
            groups.append([line])
    blocks: list[Line] = [{"text": _joined(group), "box": _box(group)} for group in groups]
    return [block for block in blocks if WORD.search(block["text"])]
