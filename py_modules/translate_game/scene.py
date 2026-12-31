"""State shared by the two capture adapters. Never retain a frame."""

import re
import sys
from collections.abc import Callable
from difflib import SequenceMatcher
from threading import Event
from time import monotonic
from typing import Any

from .assets import Assets, Paths
from .cli import Cli
from .colors import are_shades, behind, is_color, legible
from .glossary import CONTROL, Entries
from .grouping import MAX_BLOCK, Line, paragraphs
from .labels import menu_labels, speaker_label
from .live import MAX_BLOCKS, PAGE_CHARS, Blocks, Live, Reading
from .panels import Panel, covers_new, gather, inks, spread, untouched
from .providers import Remote
from .roles import Roles
from .runtime import HY_SLOTS
from .writing import is_block, together

KEY_ACTION = re.compile(r"\b(?:PRESS|TAP|HOLD|HIT|USE|PUSH)\b")
QUOTED_KEY = re.compile(r"""['‘’"“]([A-Z])["”](?=\s|$|[.,!?])""")
# Vision reads a closing quote as letters that no English text has, such as "Ạạ".
NOISE = re.compile(r"[iIl]?[\u1ea0-\u1ef9]+[iIl]?")
DASHES = re.compile(r"[-–—]+")  # The same dash of a dialogue is read as "-", "--" or "—".
SAME_TEXT = 0.85  # OCR can read the same paragraph in slightly different ways.
SAME_WORD = 0.6  # Two short words can differ in one letter out of three.
MISREAD = 0.93  # Of the characters. Stricter, because it compares one place with itself.
MIN_MISREAD = 12
MAX_MISSED = 3  # Readings in a row.
MAX_DOUBTS = 3  # Readings in a row. Then the same difference is a new text, not a misreading.
INSIDE = 0.8  # Part of a piece that must be in the place of the whole line.
HOLD = 15  # Seconds. After them a translated page shows, even if its check is not over.
SAME_PAGE = 0.6  # Share of the lines that must be where they were.
MAX_READ = 1000
REMOTE_WORKERS = 4
CLI_WORKERS = 2  # Each one is a whole program to start.
# The local model answers a few texts at once faster than one numbered list. Lists only pay off
# with the many short labels of a menu.
LABEL = 80
LABELS = 9


def _is_box(value: object) -> bool:
    return (
        isinstance(value, list)
        and len(value) == 4
        and all(type(n) in (float, int) and 0 <= n <= 1 for n in value)
        and value[2] * value[3] > 0
    )


def _clean(text: str) -> str:
    text = together(text.split())
    if NOISE.search(text):
        quote = '."' if text.count('"') % 2 else ""
        text = NOISE.sub("", NOISE.sub(quote, text, count=1) if text[-1] != '"' else text).strip()
    return text


def _key(text: str) -> str:
    """What must be equal for two readings of a text to share a translation."""
    text = DASHES.sub("-", text)
    kept = "".join(
        c
        for i, c in enumerate(text)
        if c.isalnum()
        or c in "?!%+-−[]{} "
        or (c in ",." and i > 0 and text[i - 1].isdigit() and text[i + 1 : i + 2].isdigit())
    )
    # The space between two words counts ("now here"), the one beside a symbol is noise.
    return re.sub(r"(?<!\w) | (?!\w)", "", " ".join(kept.split()))


# A one-character change can reverse a choice or change a price or a key binding.
SIGNIFICANT = re.compile(
    r"[+−-]?\d+(?:[.,]\d+)*%?|\b(?:no|not|never|off|on)\b|n['’]t\b"
    r"|\b(?:non|mai|ne|pas|jamais|nicht|kein(?:e[mnrs]?)?|nie|nunca|não|niet|geen|не|нет|ні)\b"
    r"|\b(?:cannot|none|without|nessun[oa]?|aucune?|ning[uú]n[oa]?|nenhuma?)\b"
    r"|\w+m[ae](?:z|y|d[iı])\w*"  # A Turkish verb is denied by its ending: "giremezsin".
)


def _solid(text: str) -> str:
    return _key(text).replace(" ", "")


def _details(text: str) -> tuple[list[str], list[str], list[str]]:
    # Vision sometimes reads an O in the middle of a word as zero (harb0ur).
    words = re.sub(r"(?<=[a-z])0(?=[a-z])", "o", text.lower())
    return SIGNIFICANT.findall(words), CONTROL.findall(text), QUOTED_KEY.findall(text)


def _is_short(*keys: str) -> bool:
    """Tell whether a text is too short to call a different letter a misreading."""
    return min(len(key.replace(" ", "")) for key in keys) < MIN_MISREAD


def _misread(old: str, new: str) -> bool:
    """Tell whether two texts of the same place differ only by the noise of the OCR.

    A number, an ending or a length that changes is new text, for example a sentence being written.
    """
    a, b = _key(old), _key(new)
    if _is_short(a, b) or abs(len(a) - len(b)) > 2 or a[-3:] != b[-3:]:
        return False
    if _details(old) != _details(new) or not _same_words(old, new):
        return False
    match = SequenceMatcher(None, a, b, autojunk=False)
    return match.quick_ratio() >= MISREAD and match.ratio() >= MISREAD


def _same_words(old: str, new: str, *, debris: bool = False) -> bool:
    """Tell whether the words that differ are the same ones, read a little differently.

    "Left" and "right" are not, nor "now here" and "nowhere", nor "unlock" and "lock", nor a
    sentence that goes on.
    With debris, one more letter at the end is only the noise of the OCR.
    """
    a, b = (re.findall(r"[^\W_]+(?:['’][^\W_]+)*", text.lower()) for text in (old, new))
    for kind, start, end, first, last in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        # In these writings a character can be a word, and one more can deny the sentence.
        if kind != "equal" and is_block("".join((*a[start:end], *b[first:last]))):
            return False
        if kind == "insert" and last == len(b):
            return debris and last - first == 1 and len(b[-1]) == 1 and b[-1].isalpha()
        if kind == "replace":
            left, right = "".join(a[start:end]), "".join(b[first:last])
            growing = last == len(b) and right != left and right.startswith(left)
            begun = abs(len(left) - len(right)) > 1 and (
                left.endswith(right) or right.endswith(left)
            )
            if growing or begun or left == right:
                return False
            if SequenceMatcher(None, left, right, autojunk=False).ratio() < SAME_WORD:
                return False
    return True


def _lines(values: list[dict[str, Any]], area: list[float]) -> list[Line]:
    """Validate OCR lines and move them from the area to the window.

    Boxes may exceed the area a little, so they are cut to it.
    """
    across, down = area[2], area[3]
    lines: list[Line] = []
    for value in values:
        text, box = value["text"], value["box"]
        if not isinstance(text, str):
            raise ValueError("Invalid line")  # noqa: TRY004
        if len(box) != 4 or not all(type(n) in (float, int) and -1 <= n <= 2 for n in box):
            raise ValueError("Invalid position")
        text = _clean(text)
        left, top = max(0, box[0]), max(0, box[1])
        width, height = min(1, box[0] + box[2]) - left, min(1, box[1] + box[3]) - top
        # Nothing on a screen has such a long line. One misread must not end the session.
        if 0 < len(text) <= MAX_BLOCK and width > 0 and height > 0:
            placed = [area[0] + left * across, area[1] + top * down, width * across, height * down]
            lines.append({"text": text, "box": placed})
            edges = value.get("clearance")
            if (
                isinstance(edges, list)
                and len(edges) == 2
                and all(type(n) in (float, int) and 0 <= n <= 1 for n in edges)
                and edges[0] <= edges[1]
            ):
                lines[-1]["clearance"] = [area[0] + n * across for n in edges]
            things = value.get("things")
            if (
                isinstance(things, list)
                and len(things) == 2
                and all(n is None or (type(n) in (float, int) and 0 <= n <= 1) for n in things)
            ):
                lines[-1]["things"] = [None if n is None else area[0] + n * across for n in things]
            unread = value.get("unread")
            if isinstance(unread, list) and _is_box(unread):
                x, y, wide, high = unread
                lines[-1]["unread"] = [area[0] + x * across, area[1] + y * down]
                lines[-1]["unread"] += [wide * across, high * down]
            if value.get("amount") is True:
                lines[-1]["amount"] = True
            colors = {key: value.get(key) for key in ("background", "ink")}
            lines[-1] |= {key: color for key, color in colors.items() if is_color(color)}
            if are_shades(value.get("shades")):
                lines[-1]["shades"] = value["shades"]
    return lines


def _covers(line: Line, other: Line) -> bool:
    """Tell whether a line takes at least half of the place of another one."""
    x, y, width, height = other["box"]
    left, top, across, down = line["box"]
    if y >= top + down or top >= y + height or x >= left + across or left >= x + width:
        return False
    shared = min(x + width, left + across) - max(x, left)
    shared *= min(y + height, top + down) - max(y, top)
    return bool(shared >= width * height / 2)


def _missed(old: list[Line], new: list[Line]) -> list[Line]:
    """Lines that the OCR lost for a moment on a page that is otherwise the same.

    Vision skips a short line over a moving background every few readings.
    """
    lost, same = [], 0
    for line in old:
        found = next((other for other in new if _covers(other, line)), None)
        # A shorter text in its place is a new one, and two of them would cover each other.
        found = found or next((other for other in new if _covers(line, other)), None)
        if found is None:
            if line.get("missed", 0) < MAX_MISSED:
                lost.append({**line, "missed": line.get("missed", 0) + 1})
        elif found["text"] == line["text"] or _misread(line["text"], found["text"]):
            same += 1
    return lost if same >= SAME_PAGE * len(old) else []


def _row(line: Line, new: list[Line]) -> list[Line]:
    """The new lines inside the place of an old one, from left to right."""
    x, y, width, height = line["box"]
    found = []
    for other in new:
        left, top, across, down = other["box"]
        shared = min(x + width, left + across) - max(x, left)
        if shared >= INSIDE * across and abs(top + down / 2 - y - height / 2) <= height / 2:
            found.append(other)
    return sorted(found, key=lambda other: other["box"][0])


def _shorter(old: str, new: str) -> bool:
    """Tell whether a text is an older one without some of its words or its first letters."""
    # In Chinese, Japanese and Korean the missing character can be the one that denies.
    if _details(old) != _details(new) or is_block(old + new):
        return False
    a, b = _key(old).split(), _key(new).split()
    if len(a) == len(b):
        return a[1:] == b[1:] and len(b[0]) > 1 and a[0].endswith(b[0])
    left = iter(a)
    return all(word in left for word in b) and 2 * len("".join(b)) >= len("".join(a))


def _steadied(
    old: list[Line], new: list[Line], doubtful: Callable[[str, str], bool] = lambda *_: False
) -> list[Line]:
    """The new lines, with the old one in the place where the OCR found the same words in pieces.

    Over a moving background the same line is read whole, in two parts or without a word.
    A difference that is doubtful is no longer a misreading.
    """
    changed: list[tuple[Line, list[Line], bool]] = []
    same = 0
    for line in old:
        parts = _row(line, new)
        text = together(part["text"] for part in parts)
        if text == line["text"] and len(parts) == 1:
            same += 1
        elif (
            parts
            and (_solid(text) == _solid(line["text"]) or _misread(line["text"], text))
            and (_key(text) == _key(line["text"]) or not doubtful(line["text"], text))
        ):
            same += 1
            changed.append((line, parts, True))
        elif parts and line.get("missed", 0) < MAX_MISSED and _shorter(line["text"], text):
            changed.append((line, parts, False))
    for line, parts, whole in changed:
        # Without a word it may be another text. It is not, if the rest of the page is the same.
        if not whole and same < SAME_PAGE * (len(old) - 1):
            continue
        kept = {key: value for key, value in line.items() if key != "missed"}
        if len(parts) == 1 and whole:
            kept = {**parts[0], "text": line["text"]}
        elif not whole:
            kept["missed"] = line.get("missed", 0) + 1
        new = [other for other in new if not any(other is part for part in parts)] + [kept]
    return new


class Scene:
    def __init__(
        self,
        roles: Roles,
        save: Callable[[dict[str, str]], Entries] | None,
        *,
        steady: bool = False,
    ) -> None:
        """A page shows all at once, when every translation is ready.

        With steady, the page before stays meanwhile, if most of it is still there. The Deck
        cannot do it, because it must hide the translations to read the screen again.
        """
        self.steady = steady
        self.roles = roles
        # How many readings in a row found a text, read in another way, in the place of an old one.
        self._doubts: dict[tuple[str, str], int] = {}
        self._unsure: dict[tuple[str, str], int] = {}
        self.save = save
        pause = roles.timing.get("translation", [0])[0] / 1000
        self.live = Live(
            roles.translate,
            timeout=roles.timeout,
            interval=pause,
            supersede=bool(roles.timing),
        )
        remote = roles.translation.remote
        local_lists = roles.translation.model == "hy-mt3" and not remote
        workers = CLI_WORKERS if isinstance(remote, Cli) else REMOTE_WORKERS if remote else 1
        self.blocks = Blocks(
            roles.translate,
            timeout=roles.timeout,
            interval=pause,
            together=roles.display == "replace",
            translate_page=(
                roles.translate_page
                if roles.display == "replace" and (remote or local_lists)
                else None
            ),
            workers=HY_SLOTS if local_lists else workers,
            page_from=LABELS if local_lists else 2,
            page_text=LABEL if local_lists else None,
            # The free service groups the texts by itself, in as few requests as it can.
            page_chars=sys.maxsize if roles.free else PAGE_CHARS,
            # A term can contain digits, so with a glossary a number may change the wording.
            # Polish has other forms of a word for 2, 5 and 22.
            allow_numbers=not roles.rules and roles.language != "Polish",
        )
        roles.known = self.blocks.known
        roles.revised = self.blocks.revise
        self.blocks.passing = roles.passing
        self.blocks.held = self._held
        self._ready_at = 0.0  # When all the page was translated and only its check was missing.
        self._last: tuple[list[dict[str, Any]], list[dict[str, Any]], list[Any]] | None = None
        self.area: list[float] = []  # Of the window, while blocks are read from it.
        self.raw = self.kept = 0
        self.lines: list[Line] = []  # Text of the page on screen, until it is hidden.
        self.texts: list[str] = []
        self._shown: list[tuple[str, list[float]]] = []  # The same texts with their places.
        self.hidden: list[tuple[str, list[float]]] = []  # The page the user chose not to see.
        self.panels: list[Panel] = []
        self._kept: list[list[float]] = []  # Places of the page that no translation replaces.
        self._read: dict[str, str] = {}  # The first reading of each text, for this session.
        self.snapshot = False
        self.paused_reading: Reading | None = None
        self.seen = 0
        self.last_saved = 0
        self.saved: Entries | None = None  # The glossary on disk, after a term was added to it.
        self.warning = ""

    async def prepare(self, assets: Assets, cancel: Event) -> Paths:
        roles = self.roles
        return await assets.prepare(roles.managed, cancel, roles.extra, roles.source)

    def sync(self, *, refresh: bool = False) -> None:
        """Save the terms added by the model, and take what the user changed meanwhile."""
        added = self.roles.story.added
        if len(added) == self.seen and not refresh:
            return
        self.seen = len(added)
        if not self.save:
            return
        try:
            # An empty batch reloads the current profile without rewriting it.
            self.saved = self.save(dict(list(added.items())[self.last_saved :]))
        except (OSError, ValueError):
            self.warning = "Glossary updated only in memory."
            return
        self.last_saved = self.seen
        self.warning = ""
        # A user edit made during inference also wins in the running session.
        if self.roles.adopt(self.saved["rules"], self.saved.get("automatic", [])):
            self.live.clear_cache()
            self.blocks.clear_cache()
            if self.blocks.memory:
                self.blocks.memory.glossary(self.roles.rules)

    @property
    def glossary(self) -> Entries:
        """All the terms in use, with the origin of the ones that the user did not write."""
        if self.saved:
            return self.saved
        terms = self.roles.terms
        return {"rules": self.roles.rules | terms, "automatic": list(terms)}

    def _units(self, lines: list[Line]) -> list[Line]:
        units = paragraphs(lines, self.roles.source)[:MAX_BLOCKS]
        if len(self._read) > MAX_READ:
            self._read.clear()
        for unit in units:
            # The same line of a scrolling dialogue comes back with other quotes and dashes.
            unit["text"] = self._read.setdefault(_key(unit["text"]), unit["text"])
            if unit["text"] not in self.texts:
                unit["text"] = self._steady(unit)
        # OCR can alternate the opening quote of the same single-letter key.
        # Do not rewrite ordinary dialogue, numbers or glossary-controlled text.
        if not self.roles.rules:
            for unit in units:
                text = unit["text"]
                if text.isupper() and KEY_ACTION.search(text):
                    unit["text"] = QUOTED_KEY.sub(r'"\1"', text)
        return units

    def _steady(self, unit: Line) -> str:
        """The text already on screen in this place, if the new reading is the same one.

        Otherwise a still page would lose and regain its translations at every reading. A reading
        that was asked for is taken as it is, because no other one corrects it.
        """
        text, new = self._nearest(unit, self._shown), str(unit["text"])
        if self.snapshot or not text or text == new or not _misread(text, new):
            return new
        return new if _key(text) != _key(new) and self._doubtful(text, new) else text

    def _doubtful(self, old: str, new: str, most: int = MAX_DOUBTS) -> bool:
        """Tell whether a text was read in the same other way too many times in a row."""
        times = self._doubts.get((old, new), 0) + 1
        self._unsure[old, new] = times
        return times > most

    @property
    def doubtful(self) -> bool:
        """Tell whether the last reading was not quite the page, so that another one can tell."""
        return bool(self._unsure)

    @property
    def visible(self) -> bool:
        """Tell whether the page has translations to show."""
        return self.blocks.outcome(self.raw, self.kept)["shown"] > 0

    @property
    def settled(self) -> bool:
        """Tell whether the page has nothing left of the one before, and nothing half read."""
        return self.blocks.settled and not any("missed" in line for line in self.lines)

    @property
    def news(self) -> bool:
        """Tell whether the last reading found a text that is not confirmed yet."""
        return self.blocks.news

    @property
    def fresh(self) -> bool:
        """Tell whether the last reading found another page, with little of the one before."""
        return self.blocks.fresh

    @property
    def places(self) -> list[tuple[str, list[float]]]:
        """The texts of the page, each with its place on the screen."""
        return self._shown

    @property
    def covers(self) -> list[list[float]]:
        """The places that the translations can take, often wider than the texts."""
        found = []
        for block in self.blocks.items:
            x, y, width, height = block["box"]
            left, right = block.get("sides", (x, x + width))
            found.append([left, y, right - left, height])
        return found

    @staticmethod
    def _nearest(unit: Line, page: list[tuple[str, list[float]]]) -> str:
        """The text of a page in the place of a new one, at most one line away."""
        x, y, _, height = unit["box"]
        away = [(max(abs(box[0] - x), abs(box[1] - y)), text) for text, box in page]
        distance, text = min(away, default=(height + 1, ""))
        return text if distance <= height else ""

    def _located(self, lines: list[dict[str, Any]], area: list[float]) -> list[Line]:
        if not _is_box(area) or area[0] + area[2] > 1 or area[1] + area[3] > 1:
            raise ValueError("Invalid area")
        return _lines(lines, area)

    @property
    def unfinished(self) -> bool:
        """Tell whether the same page is worth reading again."""
        return bool(self.blocks.problem or (self.snapshot and self.blocks.partial))

    def unchanged(
        self, lines: list[dict[str, Any]], area: list[float], *, exact: bool = False
    ) -> bool:
        """Tell whether a new reading shows only text already translated in the same place.

        With exact, text that left the screen is a change too, and so is a text read twice in a
        row in the same other way: "north" and "south" differ as little as a misread word.
        """

        self.roles.touch()
        if self.unfinished:
            return False
        found = self._located(lines, area)
        if exact:
            self._doubts, self._unsure = self._unsure, {}
        units = self._units(found)
        if exact and len(units) != len(self.texts):
            return False
        # An icon seen only in the pixels can flicker, and a command to hide the page must hide it.
        places = untouched(units, found, pixels=exact)
        if any(covers_new(panel, places, self._kept) for panel in self.panels):
            return False
        return all(self._known(unit, self._shown, exact) for unit in units)

    def _known(self, unit: Line, page: list[tuple[str, list[float]]], exact: bool) -> bool:
        # A page that scrolls or swaps two choices needs its translations elsewhere.
        text, old = unit["text"], self._nearest(unit, page)
        if not old or old == text:
            return bool(old)
        if _details(text) != _details(old) or not _same_words(old, text, debris=not exact):
            return False
        # In a short text one letter can be another word, as in "here" and "there".
        if exact and _is_short(_key(old), _key(text)):
            return _key(old) == _key(text)
        match = SequenceMatcher(None, old, text, autojunk=False)
        if match.quick_ratio() < SAME_TEXT or match.ratio() < SAME_TEXT:
            return False
        return not exact or _key(old) == _key(text) or not self._doubtful(old, text, 1)

    def page(
        self,
        lines: list[dict[str, Any]],
        area: list[float],
        *,
        snapshot: bool = False,
    ) -> bool:
        """Follow all the writings of an area of the window.

        Boxes of lines are relative to the area, the area to the window.
        """
        self.roles.touch()
        self.sync()
        found = self._located(lines, area)
        self._doubts, self._unsure = self._unsure, {}
        if self.hidden:
            if all(self._known(unit, self.hidden, snapshot) for unit in self._units(found)):
                return False
            self.hidden = []
        # Only continuous capture has a next frame to retire a missing line.
        if not snapshot and found and self.area == area:
            found = _steadied(self.lines, found, self._doubtful)
            found += _missed(self.lines, found)
        self.lines = found
        self.area = area
        self.raw = sum(not line.get("amount") for line in lines)
        self.snapshot = self.roles.asked = snapshot
        self._ready_at = 0.0
        units = self._units(self.lines)
        self._kept = untouched(units, self.lines)
        self.panels = gather(units, self.lines)
        inks(units)
        spread(units, self.panels, self.lines, self.area)
        self.kept = len(units)
        self.texts = [unit["text"] for unit in units]
        self._shown = [(unit["text"], unit["box"]) for unit in units]
        self.roles.meet([(unit.get("lead", ""), unit["text"]) for unit in units])
        if (
            (self.roles.source, self.roles.language) == ("en", "Italian")
            and not self.roles.translation.remote
            and self.roles.translation.model == "hy-mt3"
        ):
            labels = menu_labels(self.texts, self.roles.rules)
            for unit in units:
                if not unit.get("lead") and unit["text"] in labels:
                    unit["preset"] = labels[unit["text"]]
        self.blocks.feed(units, snapshot=self.snapshot)
        # The requests start after this call, so they already find the new page here.
        self.roles.follow(self.blocks.confirmed)
        return bool(units)

    def message(self, base: str) -> str:
        partial = "Partial translation." if self.blocks.partial else ""
        cache = (
            "Translation cache unavailable."
            if self.blocks.memory and self.blocks.memory.failed
            else ""
        )
        notes = [base, self.roles.refusal or self.blocks.problem or partial, self.warning, cache]
        return " · ".join(filter(None, notes))

    def _placed(self, block: dict[str, Any]) -> dict[str, Any]:
        """Describe a translated block for the overlay: its text, its space and its look."""
        lead = block.get("lead", "")
        if lead:
            name = lead.rstrip(" –—-")
            lead = speaker_label(name, self.roles.language, self.roles.rules) + lead[len(name) :]
        # A model can break a line where the screen did. The overlay wraps the text by itself.
        placed = {"text": lead + " ".join(block["text"].split()), "box": block["box"]}
        placed |= {
            key: block[key]
            for key in ("line", "rows", "em", "indent", "room", "panel", "sides")
            if key in block
        }
        look: dict[str, Any] = {
            key: block[key] for key in ("align", "background", "color") if key in block
        }
        style = self._style(look)
        if "panel" not in block:
            style |= self._scenery(block, {style.get("color")})
        return {**placed, "style": style} if style else placed

    def _scenery(self, item: dict[str, Any], inks: set[str | None]) -> dict[str, list[str]]:
        """The shades of the game behind a label or a panel, unless the user chose its colours."""
        chosen = self.roles.base_style
        colors = sorted(ink for ink in inks if ink)
        if (
            not {"shades", "background"} <= item.keys()
            or not colors
            or {"background", "color"} & chosen.keys()
            or chosen.get("opacity", 100) != 100
        ):
            return {}
        grid = tuple(item["shades"])
        for ink in colors:
            grid = behind(grid, ink, item["background"])
        return {"shades": list(grid)}

    def _style(self, style: dict[str, Any]) -> dict[str, Any]:
        """The choices of the user win over the colours of the game."""
        chosen = self.roles.base_style
        if "background" in chosen and "color" in style and "color" not in chosen:
            style["color"] = legible(style["color"], chosen["background"])
        return style | chosen | ({"customInk": True} if "color" in chosen else {})

    def _held(self) -> bool:
        """Tell whether a page the user asked for must wait for the check of its dialogue.

        An automatic reading shows the translation first, because the game goes on.
        """
        if not self.snapshot or not self.roles.unchecked:
            return False
        self._ready_at = self._ready_at or monotonic()
        return monotonic() - self._ready_at < HOLD

    def _page_before(self) -> bool:
        """Tell whether the last complete page can stay while a small part of it changes."""
        if not (self.steady and self._last and self.blocks.waiting):
            return False
        old = self._last[2]
        same = sum(self._nearest({"box": box}, self._shown) == text for text, box in old)
        return same >= SAME_PAGE * len(old)

    def info(self) -> dict[str, Any]:
        self.sync()
        out: dict[str, Any] = {}
        service = self.roles.translation.remote
        if isinstance(service, Remote) and service.metered:
            out["googleUsage"] = {
                "characters": service.characters,
                "limit": service.character_limit,
                "blocked": service.limit_hit,
            }
        if refusal := self.roles.refusal:
            out["refusal"] = refusal
        if self.roles.suggestions:
            out["suggestions"] = {
                k: v
                for k, v in self.roles.suggestions.items()
                if k not in self.roles.rules and k not in self.roles.terms
            }
        if self.roles.reviews:
            out["review"] = {
                "active": self.roles.checking,
                "checked": self.roles.checked,
                "corrected": self.roles.corrected,
            }
        if self.hidden:
            out["hidden"] = True
        elif self.area:
            blocks = [self._placed(block) for block in self.blocks.items]
            panels = [
                {
                    "box": panel["box"],
                    "room": panel["room"],
                    "count": panel["count"],
                    "style": self._style({k: v for k, v in panel.items() if k == "background"})
                    | self._scenery(
                        panel,
                        {
                            block.get("style", {}).get("color")
                            for block in blocks
                            if block.get("panel") == number
                        },
                    ),
                }
                for number, panel in enumerate(self.panels)
            ]
            if blocks:
                self._last = (blocks, panels, self._shown)
            elif self._last and self._page_before():
                blocks, panels, _ = self._last
            out["blocks"], out["panels"] = blocks, panels
            out["diag"] = self.blocks.outcome(self.raw, self.kept)
        elif self.paused_reading:
            out["diag"] = self.paused_reading.copy()
        return out

    def pause(self) -> None:
        self.roles.pause()
        self.live.pause()
        if self.area:
            self.paused_reading = self.blocks.outcome(self.raw, self.kept)
        self.blocks.pause()
        self.area = []
        self.lines = []
        self.texts = []
        self._shown = []
        self.panels = []
        self._last = None

    def hide(self) -> None:
        """Take the translations away until a new text appears."""
        page = self._shown or self.hidden
        self.pause()
        self.hidden = page

    async def close(self) -> None:
        self.pause()
        self.sync()
        await self.live.close()
        await self.blocks.close()
