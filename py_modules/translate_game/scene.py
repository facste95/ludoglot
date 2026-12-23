"""State shared by the two capture adapters. Never retain a frame."""

import re
from collections.abc import Callable
from difflib import SequenceMatcher
from pathlib import Path
from threading import Event
from typing import Any

from .assets import Assets, Paths
from .cli import Cli
from .glossary import Entries, fixed
from .grouping import MAX_BLOCK, Line, paragraphs
from .layout import Layouts
from .live import MAX_BLOCKS, Blocks, Live, Reading
from .preferences import COLOR
from .roles import Roles
from .runtime import HY_SLOTS

KEY_ACTION = re.compile(r"\b(?:PRESS|TAP|HOLD|HIT|USE|PUSH)\b")
QUOTED_KEY = re.compile(r"""['‘’"“]([A-Z])["”](?=\s|$|[.,!?])""")
SAME_TEXT = 0.85  # OCR can read the same paragraph in slightly different ways.
REMOTE_WORKERS = 4
CLI_WORKERS = 2  # Each one is a whole program to start.
# The local model answers a few texts at once faster than one numbered list, and shows them
# one by one. Lists only pay off with the many short labels of a menu.
LABEL = 80
LABELS = 9


def _is_box(value: object) -> bool:
    return (
        isinstance(value, list)
        and len(value) == 4
        and all(type(n) in (float, int) and 0 <= n <= 1 for n in value)
        and value[2] * value[3] > 0
    )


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
        text = " ".join(text.split())
        left, top = max(0, box[0]), max(0, box[1])
        width, height = min(1, box[0] + box[2]) - left, min(1, box[1] + box[3]) - top
        # Nothing on a screen has such a long line. One misread must not end the session.
        if 0 < len(text) <= MAX_BLOCK and width > 0 and height > 0:
            placed = [area[0] + left * across, area[1] + top * down, width * across, height * down]
            lines.append({"text": text, "box": placed})
            background = value.get("background")
            if isinstance(background, str) and COLOR.fullmatch(background):
                lines[-1]["background"] = background
    return lines


def _room(unit: Line, lines: list[Line], bottom: float) -> float:
    """Height that a longer translation can take before it covers other text."""
    x, y, width, height = unit["box"]
    for line in lines:
        left, top, across, down = line["box"]
        if y + height <= top + down / 2 and left < x + width and x < left + across:
            bottom = min(bottom, top)
    return float(max(height, bottom - y))


class Scene:
    def __init__(
        self,
        roles: Roles,
        path: Path | None,
        save: Callable[[dict[str, str]], Entries] | None,
        automatic: list[str] | None = None,
        *,
        together: bool = True,
    ) -> None:
        """With together, an automatic reading shows nothing until the whole page is ready.

        The Deck needs it, because it must hide the translations to read the screen again.
        """
        self.roles = roles
        self.save = save
        self.layouts = Layouts(
            roles.image if roles.deep else None, path, roles.timing.get("layout", [0, 90])[1]
        )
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
            together=roles.display == "replace" and together,
            translate_page=(
                roles.translate_page
                if roles.display == "replace" and (remote or local_lists)
                else None
            ),
            workers=HY_SLOTS if local_lists else workers,
            page_from=LABELS if local_lists else 2,
            page_text=LABEL if local_lists else None,
            # A term can contain digits, so with a glossary a number may change the wording.
            allow_numbers=not roles.rules and "autoAdd" not in roles.story.options,
        )
        roles.preview = self.blocks.preview
        self.area: list[float] = []  # Of the window, while blocks are read from it.
        self.raw = self.kept = 0
        self.lines: list[Line] = []  # Text of the page on screen, until it is hidden.
        self.texts: list[str] = []
        self.paused_reading: Reading | None = None
        self.seen = 0
        self.last_saved = 0
        self.automatic = set(automatic or [])
        self.warning = ""

    async def prepare(self, assets: Assets, cancel: Event) -> Paths:
        if self.roles.extra:
            return await assets.prepare(self.roles.managed, cancel, self.roles.extra)
        return await assets.prepare(self.roles.managed, cancel)

    def sync(self, *, refresh: bool = False) -> None:
        added = self.roles.story.added
        if len(added) == self.seen and not refresh:
            return
        self.live.clear_cache()
        self.blocks.clear_cache()
        self.automatic.update(list(added)[self.seen :])
        self.seen = len(added)
        if self.save:
            try:
                # An empty batch reloads the current profile without rewriting it.
                saved = self.save(dict(list(added.items())[self.last_saved :]))
                self.last_saved = self.seen
                # A user edit made during inference also wins in the running session.
                self.roles.rules.clear()
                self.roles.rules.update(saved["rules"])
                self.automatic = set(saved.get("automatic", []))
                self.warning = ""
            except (OSError, ValueError):
                self.warning = "Glossary updated only in memory."

        if self.blocks.memory:
            self.blocks.memory.glossary(self.roles.rules)

    def _units(self, lines: list[Line]) -> list[Line]:
        joined = self.layouts.units(lines) or paragraphs(lines)
        units = joined[:MAX_BLOCKS]
        # OCR can alternate the opening quote of the same single-letter key.
        # Do not rewrite ordinary dialogue, numbers or glossary-controlled text.
        if not self.roles.rules and "autoAdd" not in self.roles.story.options:
            for unit in units:
                text = unit["text"]
                if text.isupper() and KEY_ACTION.search(text):
                    unit["text"] = QUOTED_KEY.sub(r'"\1"', text)
        return units

    def _located(self, lines: list[dict[str, Any]], area: list[float]) -> list[Line]:
        if not _is_box(area) or area[0] + area[2] > 1 or area[1] + area[3] > 1:
            raise ValueError("Invalid area")
        return _lines(lines, area)

    @property
    def unfinished(self) -> bool:
        """Tell whether the same page is worth reading again: it failed, or must be relearned."""
        return bool(self.blocks.problem) or self.layouts.requested

    def unchanged(self, lines: list[dict[str, Any]], area: list[float]) -> bool:
        """Tell whether a new reading shows only text that is already translated on screen."""

        def known(text: str) -> bool:
            for old in self.texts:
                match = SequenceMatcher(None, old, text, autojunk=False)
                if match.quick_ratio() >= SAME_TEXT and match.ratio() >= SAME_TEXT:
                    return True
            return False

        if self.unfinished:
            return False
        return all(known(unit["text"]) for unit in self._units(self._located(lines, area)))

    def page(
        self,
        lines: list[dict[str, Any]],
        area: list[float],
        picture: Callable[[], bytes],
        *,
        snapshot: bool = False,
    ) -> bool:
        """Follow all the writings of an area of the window.

        Boxes of lines and the picture are relative to the area, the area to the window.
        """
        self.sync()
        self.lines = self._located(lines, area)
        self.area = area
        self.raw = len(lines)
        shown = self._show(snapshot=snapshot)
        if snapshot and shown and self.layouts.wanted:
            self.learn(picture())
        return shown

    def _show(self, *, snapshot: bool) -> bool:
        units = self._units(self.lines)
        bottom = self.area[1] + self.area[3]
        for unit in units:
            unit["room"] = _room(unit, self.lines, bottom)
        self.kept = len(units)
        self.texts = [unit["text"] for unit in units]
        if snapshot:
            self.roles.follow(self.texts)
        self.blocks.feed(units, snapshot=snapshot)
        return bool(units)

    @property
    def needs_picture(self) -> bool:
        """Tell whether the page on screen waits for a picture to learn its layout."""
        return bool(self.lines) and self.layouts.wanted

    def learn(self, image: bytes) -> None:
        """Learn the layout of the page on screen while its text is already being translated."""
        if not image or not self.lines:
            return
        lines = self.lines

        def regroup() -> None:
            # The reader may have hidden the page or moved on. Then the next reading uses it.
            if lines is self.lines:
                self._show(snapshot=True)

        # Even separate local models compete for the same GPU.
        local = not self.roles.layout.remote and not self.roles.translation.remote
        self.layouts.learn(lines, image, regroup, self.blocks.wait_for_labels if local else None)

    def message(self, base: str) -> str:
        partial = "Partial translation." if self.blocks.partial else ""
        cache = (
            "Translation cache unavailable."
            if self.blocks.memory and self.blocks.memory.failed
            else ""
        )
        notes = [base, self.blocks.problem or partial, self.warning, self.layouts.warning, cache]
        return " · ".join(filter(None, notes))

    def _placed(self, block: dict[str, Any]) -> dict[str, Any]:
        """Describe a translated block for the overlay: its text, its space and its look."""
        lead = block.get("lead", "")
        if lead:
            name = lead.rstrip(" –—-")
            lead = lead.replace(name, fixed(name, self.roles.rules) or name)
        style: dict[str, Any] = {"align": block["align"]} if "align" in block else {}
        if "background" in block:
            style["background"] = block["background"]
        style |= self.roles.base_style
        if "color" in self.roles.base_style:
            style["customInk"] = True
        placed = {"text": lead + block["text"], "box": block["box"]}
        placed |= {key: block[key] for key in ("line", "rows", "room") if key in block}
        return {**placed, "style": style} if style else placed

    def info(self) -> dict[str, Any]:
        self.sync()
        out: dict[str, Any] = {}
        if self.roles.suggestions:
            out["suggestions"] = {
                k: v for k, v in self.roles.suggestions.items() if k not in self.roles.rules
            }
        if self.area:
            out["blocks"] = [self._placed(block) for block in self.blocks.items]
            out["diag"] = self.blocks.outcome(self.raw, self.kept)
        elif self.paused_reading:
            out["diag"] = self.paused_reading.copy()
        if self.roles.deep:
            out["layout"] = {"state": self.layouts.state, "count": self.layouts.count}
            out["picture"] = self.needs_picture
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

    async def close(self) -> None:
        self.pause()
        self.sync()
        await self.layouts.close()
        await self.live.close()
        await self.blocks.close()
