"""Turn the lines that OCR reads on a screen into the blocks to translate."""

import re
from typing import Any

# A whole paragraph is one request, so its sentences keep their meaning. Still a bounded one.
MAX_BLOCK = 1200

# Boxes are fractions of an area of unknown shape, so vertical distances are measured in
# line heights and horizontal ones in average characters.
MAX_GAP = 1.0
MAX_OVERLAP = 0.5
MAX_HEIGHT_RATIO = 1.7  # Tight boxes are lower on a line without tall letters.
MAX_SHIFT = 2.0
EDGES = (0, 0.5, 1)  # Left, center and right of a line.

SENTENCE_WORDS = 4  # Shorter texts are more often buttons than parts of a sentence.
SENTENCE_END = re.compile(r"[.!?…][\"'”’)\]]*$")
INNER_END = re.compile(r"[.!?…][\"'”’)\]]?\s+\S")
OPEN_END = re.compile(r"[,;–—-]$")
SPLIT_WORD = re.compile(r"\w-$")
BULLET = re.compile(r"[•·*>▶►–—-]")
# "1. " or "2) ". The space keeps decimals such as "1.5 kg" out.
NUMBERED = re.compile(r"\(?\d{1,2}[.):\]]\s*[–—-]?\s+(?=\S)")
# "RUBY — " or "LOGIC [Easy: Success] - ". Names are in capitals and the dash is spaced.
SPEAKER = re.compile(
    r"(?=[^a-z\[(]*[A-ZÀ-Þ]{2})[A-ZÀ-Þ][A-ZÀ-Þ0-9 .,'’&/-]*(?:[\[(][^\])]{1,40}[\])]\s*)?\s?[–—-]\s+(?=\S)"
)
PROSE = 24  # Characters. Shorter lines are labels more often than the first line of a paragraph.
FULL = 1.5  # Characters that a wrapped line may miss from the right edge of its paragraph.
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


def marker(text: str) -> str:
    """The number of a choice or the name of a speaker that opens a new block, if any."""
    match = NUMBERED.match(text) or SPEAKER.match(text)
    return match[0] if match else ""


def _wrapped(group: list[Line], line: Line) -> bool:
    """Tell whether the first word of line had no room at the end of the previous one."""
    last = group[-1]
    if len(last["text"]) < PROSE:
        return False
    right = max(row["box"][0] + row["box"][2] for row in (*group, line))
    character = last["box"][2] / len(last["text"])
    word = len(line["text"].split()[0]) + FULL
    return bool(last["box"][0] + last["box"][2] + word * character >= right)


def _continues(group: list[Line], line: Line, *, prose: bool = False) -> bool:
    """Tell whether line looks like the rest of the sentence or of the paragraph in group.

    When in doubt it is a separate block, so that menus and choices stay distinct. With prose,
    the lines are already known to be paragraphs.
    """
    text, following = _joined(group), line["text"]
    if BULLET.match(following) or marker(following):
        return False
    # A label has neither a speaker nor a full stop in the middle.
    is_prose = prose or len(group) > 1 or bool(marker(text) or INNER_END.search(text))
    if SENTENCE_END.search(text):
        # A sentence that fills its line inside a paragraph is followed by another one.
        return _starts_lower(following) or (is_prose and _wrapped(group, line))
    words = text.split()
    if OPEN_END.search(text) or words[-1].casefold() in OPEN_WORDS:
        return True
    is_long = len(words) >= SENTENCE_WORDS
    if _starts_lower(following):
        return is_long or not _starts_lower(text)  # Some menus have no capital letters.
    if is_long and SENTENCE_END.search(following):
        return True
    # Names have a capital letter even in the middle of a sentence.
    return is_prose and _wrapped(group, line)


def joins(group: list[Line], line: Line, *, prose: bool = False) -> bool:
    """Tell whether line is the next one of the block in group."""
    return _is_near(group[-1], line) and _continues(group, line, prose=prose)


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


def block(lines: list[Line]) -> Line:
    """One unit to translate. The number or speaker stays apart, because models alter both."""
    text = _joined(lines)
    lead = marker(text)
    heights = sorted(line["box"][3] for line in lines)
    result = {
        "text": text[len(lead) :],
        "box": _box(lines),
        "line": heights[len(heights) // 2],
        "rows": len(lines),
    }
    if lead:
        result["lead"] = lead
    # The longest line has the most samples behind its colour.
    if background := max(lines, key=lambda line: len(line["text"])).get("background"):
        result["background"] = background
    return result


def readable(text: str) -> bool:
    return bool(WORD.search(text)) and not _is_meter(text)


def paragraphs(lines: list[Line]) -> list[Line]:
    """Join the lines of the same paragraph, from top to bottom.

    Lines and results have a text and a box, [x, y, width, height] as fractions of the area.
    Numbers alone and performance readings are left out.
    """
    ordered = sorted(lines, key=lambda line: (line["box"][1], line["box"][0]))
    groups: list[list[Line]] = []
    for line in ordered:
        if _is_meter(line["text"]):
            continue
        # The most recent group is the closest one above.
        for group in reversed(groups):
            size = sum(len(row["text"]) + 1 for row in group) + len(line["text"])
            if size <= MAX_BLOCK and joins(group, line):
                group.append(line)
                break
        else:
            groups.append([line])
    return [unit for unit in map(block, groups) if WORD.search(unit["text"])]
