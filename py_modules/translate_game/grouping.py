"""Turn the lines that OCR reads on a screen into the blocks to translate."""

import re
from contextvars import ContextVar
from itertools import groupby, pairwise
from typing import Any
from unicodedata import east_asian_width

from .colors import EVEN, SHADES, distance
from .writing import count_words, is_caseless, is_dense, together, weight

# A whole paragraph is one request, so its sentences keep their meaning. Still a bounded one.
MAX_BLOCK = 1200

# Boxes are fractions of an area of unknown shape, so vertical distances are measured in
# line heights and horizontal ones in average characters.
MAX_GAP = 1.0
MAX_OVERLAP = 0.5
AIRY = 1.2  # Of the distance between two rows of a sentence. Further is another paragraph.
SAME_HEIGHT = 1.25
MAX_HEIGHT_RATIO = 1.7  # Tight boxes are lower on a line without tall letters.
MAX_SHIFT = 2.0
HANGING = 5.0  # Many games indent a reply below the name of its speaker or its number.
EDGES = (0, 0.5, 1)  # Left, center and right of a line.
SAME_COLOR = 48

SENTENCE_WORDS = 4  # Shorter texts are more often buttons than parts of a sentence.
SENTENCE_END = re.compile(r"[.!?…。！？][\"'”’)\]»」』）]*$")
FULL_STOP = re.compile(r"(?<![.])[.!?。！？][\"'”’)\]»」』）]*$")  # A menu can have "options...".
INNER_END = re.compile(r"[.!?…][\"'”’)\]»]?\s+\S|[。！？][」』）]?\s*[^\s」』）]")
OPEN_END = re.compile(r"[,;–—、，；-]$")
SPLIT_WORD = re.compile(r"\w-$")
# "*very* mysterious" is a stressed word, and only an asterisk before a space opens an item.
BULLET = re.compile(r"[•·・>▶►–—-]|\*(?=\s)")
SENDER = re.compile(r"[\w'-]+:\s")
# "1. " or "2) ". The space keeps decimals such as "1.5 kg" out.
NUMBERED = re.compile(r"\(?\d{1,2}[.):\]]\s*[–—-]?\s+(?=\S)")


def is_choice(lead: str) -> bool:
    """Tell whether what was kept apart from a text is the number of a choice."""
    return bool(NUMBERED.match(lead + "."))  # The pattern needs the text that follows.


# "RUBY — " or "LOGIC [Easy: Success] - ". Names are in capitals and the dash is spaced.
CAPITALS = "A-ZÀ-ÖØ-ÞĄĆĘŁŃŚŹŻĞİŞŒА-ЯЁІЇЄҐ"
SPEAKER = re.compile(
    rf"(?=[^a-z\[(]*[{CAPITALS}]{{2}})[{CAPITALS}][{CAPITALS}0-9 .,'’&/-]*(?:[\[(][^\])]{{1,40}}[\])]\s*)?\s?[–—-]\s+(?=\S)"
)
SPEAKER_WORDS = 3  # In a text all in capitals, a longer beginning is a sentence and not a name.
CAPITAL = 0.9  # Of the letters of a name in capitals.
LIST_LINES = 3  # A sentence rarely wraps after each word so many times.
COLUMN_LINES = 3  # Fewer lines do not show where a column ends.
COLUMN_GAP = 3.0  # Line heights. A title can stand between two paragraphs of a column.
PROSE = 24  # Characters. Shorter lines are labels more often than the first line of a paragraph.
LONG = 28  # The same for a line without spaces or capital letters, which says less.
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
# Without single Latin letters, which can be keys.
# fmt: off
_OPEN_WORDS = {
    "en": OPEN_WORDS,
    "it": frozenset({
        "al", "alla", "allo", "che", "con", "da", "dal", "dalla", "degli", "dei", "del", "della",
        "delle", "dello", "di", "ed", "gli", "il", "la", "le", "lo", "nel", "nella", "per", "un",
        "una",
    }),
    "fr": frozenset({
        "au", "aux", "avec", "dans", "de", "des", "du", "et", "la", "le", "les", "mon", "par",
        "pour", "que", "qui", "son", "sur", "ton", "un", "une",
    }),
    "es": frozenset({
        "al", "con", "de", "del", "el", "en", "la", "las", "los", "para", "por", "que", "un",
        "una",
    }),
    "pt": frozenset({
        "com", "da", "das", "de", "do", "dos", "em", "os", "para", "por", "que", "um", "uma",
    }),
    "de": frozenset({
        "das", "dass", "dem", "den", "der", "des", "die", "ein", "eine", "einem", "einen", "für",
        "mit", "und", "von", "zum", "zur",
    }),
    "nl": frozenset({
        "de", "een", "en", "het", "met", "naar", "van", "voor",
    }),
    "pl": frozenset({
        "dla", "do", "na", "od", "że",
    }),
    "tr": frozenset({
        "bir", "için", "ve",
    }),
    "ru": frozenset({
        "в", "во", "для", "до", "за", "и", "из", "к", "как", "ко", "на", "не", "но", "о", "об",
        "от", "по", "с", "со", "у", "что",
    }),
    "uk": frozenset({
        "в", "від", "для", "до", "з", "за", "й", "на", "не", "про", "та", "у", "що", "і", "із",
    }),
}
# fmt: on
_SOURCE = ContextVar("source", default="en")  # The language of the texts being joined.


def _opens(word: str) -> bool:
    """Tell whether a sentence goes on after a word, such as "the"."""
    return word.casefold() in _OPEN_WORDS.get(_SOURCE.get(), ())


NARROW = frozenset("filtrjI.,:;'’!|()[] ")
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
KEYS = frozenset({"alt", "caps", "ctrl", "esc", "lmb", "mmb", "rmb", "shift", "tab"})

Line = dict[str, Any]


def same_background(above: Line, below: Line) -> bool:
    a, b = above.get("background"), below.get("background")
    return not (a and b) or a == b or distance(a, b) <= SAME_COLOR


HALVES = re.compile(r"(?:\W*[^\W\d_]{3,}-(?:\s+|$))+")  # "DOPPELG-", or two of them in a row.


def _is_meter(text: str) -> bool:
    """Recognize performance readings such as "FPS 60" or "GPU 45% 61°C"."""
    words = {word.casefold() for word in WORD.findall(text)}
    measured = "fps" in words or any(character.isdigit() for character in text)
    return bool(words) and words <= METERS and measured


def _is_key(text: str) -> bool:
    """Recognize the names printed on the keys, alone or together, such as "Ctrl + Tab"."""
    words = {word.casefold() for word in WORD.findall(text)}
    return bool(words) and words <= KEYS and not any(map(str.isdigit, text))


def _is_near(above: Line, below: Line, shift: float = MAX_SHIFT) -> bool:
    x, y, width, height = above["box"]
    u, v, across, down = below["box"]
    low, high = sorted((height, down))
    if high > low * MAX_HEIGHT_RATIO or not -MAX_OVERLAP * low <= v - y - height <= MAX_GAP * high:
        return False
    if x + width <= u or u + across <= x:
        return False
    reach = shift * max(width / len(above["text"]), across / len(below["text"]))
    return any(abs(x + edge * width - u - edge * across) <= reach for edge in EDGES)


def _starts_lower(text: str) -> bool:
    return next(filter(str.isalnum, text), "").islower()


def marker(text: str) -> str:
    """The number of a choice or the name of a speaker that opens a new block, if any."""
    if match := NUMBERED.match(text):
        return match[0]
    match = SPEAKER.match(text)
    if not match or (text.isupper() and len(WORD.findall(match[0])) > SPEAKER_WORDS):
        return ""
    return match[0]


def _is_name(above: str, below: str) -> bool:
    """Tell whether a row in capitals is the name or the title of the text below it."""
    # "STRENGTH DC 15: SUCCESS" has three words, and small capitals can be read as "Dc".
    words = WORD.findall(above)
    capitals = sum(map(str.isupper, above))
    return (
        capitals > 0
        and capitals >= CAPITAL * sum(c.isupper() or c.islower() for c in above)
        and not below.isupper()
        and len(words) <= SPEAKER_WORDS
        and sum(map(str.isalpha, above)) > 1
        and not SENTENCE_END.search(above)
        and not OPEN_END.search(above)
    )


def _wrapped(group: list[Line], line: Line, edge: float | None = None) -> bool:
    """Tell whether the first word of line had no room at the end of the previous one.

    The edge is the right side of their column, when the other lines of the screen show it.
    """
    last = group[-1]
    if edge is None and weight(last["text"]) < PROSE:
        return False
    right = edge or max(row["box"][0] + row["box"][2] for row in (*group, line))
    character = last["box"][2] / len(last["text"])
    # Without spaces a line ends after any character.
    word = (1 if is_dense(line["text"][:1]) else len(line["text"].split()[0])) + FULL
    return bool(last["box"][0] + last["box"][2] + word * character >= right)


def _continues(
    group: list[Line],
    line: Line,
    *,
    prose: bool = False,
    edge: float | None = None,
) -> bool:
    """Tell whether line looks like the rest of the sentence or of the paragraph in group.

    When in doubt it is a separate block, so that menus and choices stay distinct. With prose,
    the lines are already known to be paragraphs.
    """
    text, following = _joined(group), line["text"]
    if BULLET.match(following) or marker(following):
        return False
    if len(group) == 1 and _is_name(text, following):
        return False
    # In a chat the next sender starts a message even if the previous one has no full stop.
    if SENDER.match(following) and SENDER.match(text):
        return False
    # A label has neither a speaker nor a full stop in the middle.
    is_prose = prose or len(group) > 1 or bool(marker(text) or INNER_END.search(text))
    if SENTENCE_END.search(text):
        # A sentence that fills its line inside a paragraph is followed by another one.
        return _starts_lower(following) or (is_prose and _wrapped(group, line, edge))
    words = text.split()
    if OPEN_END.search(text) or _opens(words[-1]):
        return True
    is_long = count_words(text) >= SENTENCE_WORDS
    if is_caseless(following):
        # Nothing but the end of the line tells an entry of a menu from a sentence.
        return (is_prose or weight(text) >= LONG) and _wrapped(group, line, edge)
    if _starts_lower(following):
        # Some menus have no capital letters, but they have no full stop either.
        return is_long or not _starts_lower(text) or bool(FULL_STOP.search(following))
    # Even a short sentence can wrap at a name. If the next line is so much wider that
    # its first word would have fitted above, it is more likely a description under a title.
    if is_long and SENTENCE_END.search(following):
        return _wrapped(group, line, edge or line["box"][0] + line["box"][2])
    is_prose = is_prose or (is_long and bool(INNER_END.search(following)))
    if is_long and _SOURCE.get() == "de":  # There a capital letter only shows a noun.
        is_prose = is_prose or any(word[:1].islower() for word in following.split()[1:])
    return is_prose and _wrapped(group, line, edge)


def joins(
    group: list[Line],
    line: Line,
    *,
    prose: bool = False,
    edge: float | None = None,
) -> bool:
    """Tell whether line is the next one of the block in group."""
    hanging = len(group) == 1 and marker(group[0]["text"]) and line["box"][0] > group[0]["box"][0]
    shift = HANGING if hanging else MAX_SHIFT
    last = group[-1]
    # A subtitle over a varied scene has a different colour behind each row, so an open sentence
    # goes on across them. Otherwise another background is another part of the screen.
    if not (same_background(last, line) or _is_open(last["text"], line["text"])):
        return False
    return _is_near(last, line, shift) and _continues(group, line, prose=prose, edge=edge)


def _is_open(above: str, below: str) -> bool:
    """Tell whether the words alone show that a sentence goes on, even without punctuation."""
    if SENTENCE_END.search(above) or marker(below) or _is_name(above, below):
        return False
    if is_caseless(below):
        return weight(above) >= LONG or bool(OPEN_END.search(above))
    return bool(OPEN_END.search(above)) or _opens(above.split()[-1]) or _starts_lower(below)


def _is_centered(group: list[Line], line: Line) -> bool:
    """Tell whether line is under the middle of a paragraph whose lines have uneven edges."""
    if len(group) < 2 or SENTENCE_END.search(group[-1]["text"]) or marker(line["text"]):
        return False
    rows = [*group, line]
    boxes = [row["box"] for row in rows]
    character = max(box[2] / len(row["text"]) for box, row in zip(boxes, rows, strict=True))
    middles = [box[0] + box[2] / 2 for box in boxes]
    lefts = [box[0] for box in boxes[-2:]]
    return bool(max(middles) - min(middles) <= character and max(lefts) - min(lefts) > character)


def _columns(lines: list[Line]) -> list[tuple[list[Line], float]]:
    """Columns that surely hold prose, each with its right edge.

    A text all in capitals and without full stops looks like a list of labels, unless one of its
    lines breaks a sentence where the column ends. Then all the column is prose.
    """
    columns: list[list[Line]] = []
    for line in lines:
        left, top, width, height = line["box"]
        reach = MAX_SHIFT * width / len(line["text"])
        for column in reversed(columns):
            last = column[-1]["box"]
            gap = top - last[1] - last[3]
            if (
                abs(last[0] - left) <= reach
                and max(height, last[3]) <= MAX_HEIGHT_RATIO * min(height, last[3])
                and gap <= COLUMN_GAP * max(height, last[3])
            ):
                column.append(line)
                break
        else:
            columns.append([line])
    result = []
    for column in columns:
        if len(column) < COLUMN_LINES or max(weight(line["text"]) for line in column) < PROSE:
            continue
        edge = max(line["box"][0] + line["box"][2] for line in column)
        if any(
            _is_near(a, b) and _is_open(a["text"], b["text"]) and _wrapped([a], b, edge)
            for a, b in pairwise(column)
        ):
            result.append((column, edge))
    return result


def _listed(lines: list[Line]) -> set[int]:
    """The ids of the rows of a list, such as "Wait", "leave" and "fight": one word each."""
    stacks: list[list[Line]] = []
    for line in lines:
        reach = line["box"][2] / len(line["text"])
        for stack in reversed(stacks):
            last = stack[-1]
            if abs(last["box"][0] - line["box"][0]) <= reach and _is_near(last, line):
                stack.append(line)
                break
        else:
            stacks.append([line])
    listed: set[int] = set()
    for stack in stacks:
        # A heading can stand above the entries, or a longer entry among them.
        runs = [list(run) for _, run in groupby(stack, key=lambda line: _is_entry(line["text"]))]
        for i, run in enumerate(runs):
            if len(run) < LIST_LINES or not _is_entry(run[0]["text"]):
                continue
            if not _goes_on([line["text"] for after in runs[i + 1 :] for line in after]):
                listed.update(map(id, run))
    return listed


def _goes_on(texts: list[str]) -> bool:
    """Tell whether single words close a sentence, such as "arrives." after "until" and "dawn"."""
    for text in texts:
        if not text[:1].islower() or len(text.split()) > 1:
            return False
        if SENTENCE_END.search(text):
            return True
    return False


def _is_entry(text: str) -> bool:
    return (
        len(text.split()) == 1
        and weight(text) < LONG
        and not SENTENCE_END.search(text)
        and not OPEN_END.search(text)
        and not _opens(text)
    )


def _joined(lines: list[Line]) -> str:
    text = ""
    for line in lines:
        if SPLIT_WORD.search(text):
            text += line["text"]
        else:
            text = together([text, line["text"]]) if text else line["text"]
    return text


def union(boxes: list[list[float]]) -> list[float]:
    left, top = min(box[0] for box in boxes), min(box[1] for box in boxes)
    right, bottom = max(box[0] + box[2] for box in boxes), max(box[1] + box[3] for box in boxes)
    return [left, top, right - left, bottom - top]


def _covers_other(rows: list[Line], centres: list[tuple[float, float]]) -> bool:
    """A wider description below a name must not hide the price beside it."""
    left, top, width, height = union([row["box"] for row in rows])
    right, bottom = left + width, top + height
    # Each row already accounts for one centre inside the box.
    return sum(left <= x <= right and top <= y <= bottom for x, y in centres) > len(rows)


def _ems(text: str) -> float:
    """About how wide a text is in the plain font of the overlay, for a font size of 1."""
    total = 0.0
    for character in text:
        if character in NARROW:
            total += 0.27
        elif character in "mwMW":
            total += 0.83
        elif east_asian_width(character) in "WF":
            total += 1
        else:
            total += 0.64 if character.isupper() or character.isdigit() else 0.52
    return total


def _letters(lines: list[Line]) -> float:
    """The font size, in widths of the area, that makes the text as wide as on the screen.

    The height of a row depends on the font of the game, so alone it often gives letters too wide.
    """
    return float(sum(line["box"][2] for line in lines) / sum(_ems(line["text"]) for line in lines))


def _hanging(lines: list[Line]) -> float:
    """How much further right than the first row the other ones start. Negative if further left."""
    if len(lines) < 2:
        return 0
    return float(min(line["box"][0] for line in lines[1:]) - lines[0]["box"][0])


def _has_one_middle(lines: list[Line]) -> bool:
    """Tell whether the rows are centred: the same middle, but different edges."""
    character = max(line["box"][2] / len(line["text"]) for line in lines)
    lefts = [line["box"][0] for line in lines]
    middles = [line["box"][0] + line["box"][2] / 2 for line in lines]
    return bool(
        max(middles) - min(middles) <= character and max(lefts) - min(lefts) > 2 * character
    )


def shades(lines: list[Line], box: list[float], background: str) -> list[str] | None:
    """The colours around a block or a panel: the top of its first line and the bottom of its last one."""
    ends = (lines[0], lines[-1])
    if any("background" not in line for line in lines):
        return None
    columns, rows = SHADES
    result = []
    for row, line in enumerate(ends):
        grid = line.get("shades") or [line["background"]] * columns * rows
        left, width = line["box"][0], line["box"][2]
        for column in range(columns):
            # The lines can have different widths. Beside a shorter one, its last colour goes on.
            x = box[0] + box[2] * (column + 0.5) / columns
            at = int((x - left) / width * columns)
            result.append(grid[row * columns + min(columns - 1, max(0, at))])
    return result if any(distance(shade, background) > EVEN for shade in result) else None


def block(lines: list[Line]) -> Line:
    """One unit to translate. The number or speaker stays apart, because models alter both."""
    text = _joined(lines)
    lead = marker(text)
    heights = sorted(line["box"][3] for line in lines)
    result = {
        "text": text[len(lead) :],
        "box": union([line["box"] for line in lines]),
        "line": heights[len(heights) // 2],
        "rows": len(lines),
        "em": _letters(lines),
    }
    if lead:
        result["lead"] = lead
        if (indent := _hanging(lines)) > 0:
            result["indent"] = indent
    elif _has_one_middle(lines):
        result["align"] = "center"
    # The longest line has the most samples behind its colours.
    longest = max(lines, key=lambda line: len(line["text"]))
    result |= {key: longest[key] for key in ("background", "ink") if key in longest}
    if grid := shades(lines, result["box"], longest.get("background", "")):
        result["shades"] = grid
    return result


def readable(text: str) -> bool:
    """Tell whether a text says something. Clocks, prices and codes are mostly digits."""
    if _is_key(text):
        return False  # A player looks for the same name on the keyboard.
    if HALVES.fullmatch(text):
        return False  # The other half was not read, so a translation would cover only one.
    letters = sum(map(str.isalpha, text))
    return letters > 0 and letters >= sum(map(str.isdigit, text)) and not _is_meter(text)


def _pitch(above: Line, below: Line) -> float:
    """The distance between the middles of two rows."""
    _, y, _, height = above["box"]
    _, v, _, down = below["box"]
    return float(v + down / 2 - y - height / 2)


def _pitches(ordered: list[Line]) -> list[tuple[float, float]]:
    """The height of the rows where a sentence surely goes on, and how far the next one is."""
    found = []
    for i, line in enumerate(ordered):
        for below in ordered[i + 1 : i + 6]:
            if _is_near(line, below) and _is_open(line["text"], below["text"]):
                found.append((line["box"][3], _pitch(line, below)))
                break
    return found


def _is_apart(last: Line, line: Line, pitches: list[tuple[float, float]]) -> bool:
    """Tell whether a new sentence is further than the rows of a paragraph on the same page.

    The replies of a dialogue have a number that Tesseract often misses, but also more space.
    """
    height = last["box"][3]
    same = [far for tall, far in pitches if max(tall, height) <= SAME_HEIGHT * min(tall, height)]
    return bool(
        same and SENTENCE_END.search(last["text"]) and _pitch(last, line) > AIRY * max(same)
    )


def paragraphs(lines: list[Line], source: str = "en") -> list[Line]:
    """Join the lines of the same paragraph, as the language of the game writes them."""
    before = _SOURCE.set(source)
    try:
        return _paragraphs(lines)
    finally:
        _SOURCE.reset(before)


def _paragraphs(lines: list[Line]) -> list[Line]:
    """Join the lines of the same paragraph, from top to bottom.

    Lines and results have a text and a box, [x, y, width, height] as fractions of the area.
    Numbers alone and performance readings are left out.
    """
    ordered = sorted(lines, key=lambda line: (line["box"][1], line["box"][0]))
    centres = [(x + w / 2, y + h / 2) for x, y, w, h in (line["box"] for line in lines)]
    ordered = [line for line in ordered if "amount" not in line and not _is_meter(line["text"])]
    # Only lines of the same column share an edge. A title in between keeps the plain rules.
    edges = {id(line): edge for column, edge in _columns(ordered) for line in column}
    listed = _listed(ordered)
    pitches = _pitches(ordered)
    groups: list[list[Line]] = []
    active: list[list[Line]] = []
    for line in ordered:
        edge = edges.get(id(line))
        # The lines are in reading order. Even the tallest compatible next line
        # can no longer join a group past this gap. Keep output order separately.
        top = line["box"][1]
        active = [
            group
            for group in active
            if top - (box := group[-1]["box"])[1] - box[3] <= MAX_GAP * (box[3] * MAX_HEIGHT_RATIO)
        ]
        for group in reversed(active):
            if id(line) in listed or id(group[-1]) in listed:
                continue
            size = sum(len(row["text"]) + 1 for row in group) + len(line["text"])
            last = group[-1]
            shared = edge if edge is not None and edges.get(id(last)) == edge else None
            # Only an open sentence leaves its column. A title next to it is another text.
            crossing = edges.get(id(last)) != edge
            if (
                crossing
                and not _is_open(last["text"], line["text"])
                and not _is_centered(group, line)
            ):
                continue
            if size <= MAX_BLOCK and joins(group, line, prose=shared is not None, edge=shared):
                if _covers_other([*group, line], centres) or _is_apart(last, line, pitches):
                    continue
                group.append(line)
                break
        else:
            groups.append([line])
            active.append(groups[-1])
    return [unit for unit in map(block, groups) if readable(unit["text"])]
