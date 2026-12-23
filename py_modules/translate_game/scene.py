"""State shared by the two capture adapters. Never retain a frame."""

from collections.abc import Callable
from pathlib import Path
from threading import Event
from typing import Any

from .assets import Assets, Paths
from .glossary import Entries
from .grouping import paragraphs
from .live import MAX_BLOCKS, MAX_LINE, Blocks, Live, Reading
from .roles import Roles
from .styles import DEFAULTS, Region, Styles

MIN_CONFIDENCE = 0.65
MIN_COVER = 0.5  # Share of a block that must lie inside a region to take its style.
ROWS = 3  # Of the coarse grid that tells one arrangement of blocks from another.


def _area(box: list[float]) -> float:
    return box[2] * box[3]


def _overlap(box: list[float], candidate: list[float]) -> float:
    x, y, w, h = box
    a, b, u, v = candidate
    return max(0, min(x + w, a + u) - max(x, a)) * max(0, min(y + h, b + v) - max(y, b))


def _score(box: list[float], candidate: list[float]) -> float:
    intersection = _overlap(box, candidate)
    return intersection / (_area(box) + _area(candidate) - intersection)


def _is_box(value: object) -> bool:
    return (
        isinstance(value, list)
        and len(value) == 4
        and all(type(n) in (float, int) and 0 <= n <= 1 for n in value)
        and _area(value) > 0
    )


def _side(box: list[float]) -> float:
    return 0.0 if box[0] < 0.16 else 1.0 if sum(box[0:3:2]) > 0.88 else 0.5


def _lines(values: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Validate OCR lines. Boxes may exceed the area a little, so they are cut to it."""
    lines = []
    for value in values:
        text, box = value["text"], value["box"]
        if not isinstance(text, str) or len(text) > MAX_LINE:
            raise ValueError("Invalid line")
        if len(box) != 4 or not all(type(n) in (float, int) and -1 <= n <= 2 for n in box):
            raise ValueError("Invalid position")
        text = " ".join(text.split())
        left, top = max(0, box[0]), max(0, box[1])
        width, height = min(1, box[0] + box[2]) - left, min(1, box[1] + box[3]) - top
        if text and width > 0 and height > 0:
            lines.append({"text": text, "box": [left, top, width, height]})
    return lines


class Scene:
    def __init__(
        self,
        roles: Roles,
        path: Path | None,
        save: Callable[[dict[str, str]], Entries] | None,
        automatic: list[str] | None = None,
    ) -> None:
        self.roles = roles
        self.save = save
        interval, timeout = roles.timing.get("graphics", [30000, 90])
        self.styles = Styles(
            roles.visual,
            roles.display,
            interval / 1000,
            timeout,
            roles.image if roles.graphics.model else None,
            path,
        )
        pause = roles.timing.get("translation", [0])[0] / 1000
        self.live = Live(
            roles.translate,
            timeout=roles.timeout,
            interval=pause,
            supersede=bool(roles.timing),
        )
        self.blocks = Blocks(
            roles.translate,
            timeout=roles.timeout,
            interval=pause,
            # A term can contain digits, so with a glossary a number may change the wording.
            allow_numbers=not roles.rules and "autoAdd" not in roles.story.options,
        )
        self.box: list[float] = []
        self.area: list[float] = []  # Of the window, while blocks are read from it.
        self.arrangement = ""
        self.raw = self.kept = 0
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

    def frame(self, band: str, box: list[float], picture: Callable[[], bytes]) -> None:
        self.sync()
        if self.roles.display == "classic":
            return
        if band not in ("top", "middle", "bottom", "whole"):
            raise ValueError("Invalid area")
        if not _is_box(box):
            self.box = []
            if self.styles.manual and self.styles.needs_picture:
                self.styles.offer(picture(), band + "-manual")
            return
        self.box = box
        # Coarse location tolerates line wrapping and different dialogue lengths.
        key = (
            band
            + "-"
            + "-".join(str(round(v * 5)) for v in (_side(box), box[1] + box[3] / 2, box[3]))
        )
        self._offer(key, picture)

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
        if not _is_box(area) or area[0] + area[2] > 1 or area[1] + area[3] > 1:
            raise ValueError("Invalid area")
        blocks = paragraphs(_lines(lines))[:MAX_BLOCKS]
        self.area = area
        self.blocks.feed(blocks, snapshot=snapshot)
        self.raw, self.kept = len(lines), len(blocks)
        if self.roles.display == "classic" or not blocks:
            return bool(blocks)
        cells = {
            (int((box[1] + box[3] / 2) * ROWS), round(_side(box) * 2))
            for box in (block["box"] for block in blocks)
        }
        # Regions are relative to the area, so each area has its own layouts.
        parts = [round(n * 100) for n in area] + [row * ROWS + side for row, side in sorted(cells)]
        key = "page-" + "-".join(map(str, parts))
        # One misread frame must neither drop the known style nor send another picture.
        confirmed, self.arrangement = key == self.arrangement, key
        if confirmed or snapshot:
            self._offer(key, picture, snapshot=snapshot)
        return True

    def _offer(self, key: str, picture: Callable[[], bytes], *, snapshot: bool = False) -> None:
        self.styles.offer(b"", key)
        if self.styles.needs_picture:
            image = picture()
            if image:
                # A shared local model interrupts image work to serve the next label.
                # A one-shot reading will never have a second frame to retry with.
                shared = (
                    self.roles.graphics == self.roles.translation and not self.roles.graphics.remote
                )
                after = self.blocks.wait_for_labels if snapshot and shared else None
                self.styles.offer(image, key, after=after)

    def message(self, base: str) -> str:
        partial = "Partial translation." if self.blocks.partial else ""
        return " · ".join(filter(None, [base, partial, self.warning, self.styles.warning]))

    def _look(self, region: Region) -> dict[str, Any]:
        """Only the enabled parts of a style. The box is left to the caller."""
        look = {k: region[k] for k in DEFAULTS if k in self.roles.visual}
        if "types" in self.roles.visual:
            look["kind"] = region["kind"]
        return look

    def _block_style(self, box: list[float]) -> dict[str, Any] | None:
        regions = self.styles.regions
        if {"areas", "position"}.intersection(self.roles.visual):
            regions = [r for r in regions if _overlap(box, r["box"]) >= _area(box) * MIN_COVER]
        elif len(regions) > 1:
            return None  # Without positions nothing tells which region is which.
        best = max(regions, key=lambda r: _score(box, r["box"]), default=None)
        if best is None or best["confidence"] < MIN_CONFIDENCE:
            return None
        return {**self._look(best), "confidence": best["confidence"]}

    def _placed(self, block: dict[str, Any]) -> dict[str, Any]:
        """Move a translated block from the area to the window and add its style, if known."""
        x, y, width, height = block["box"]
        left, top, across, down = self.area
        placed = {
            "text": block["text"],
            "box": [left + x * across, top + y * down, width * across, height * down],
        }
        style = None if self.roles.display == "classic" else self._block_style(block["box"])
        return placed if style is None else {**placed, "style": style}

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
        if self.roles.display == "classic":
            return out
        out.update(
            regions=self.styles.regions,
            layout=self.styles.layout,
            picture=self.styles.needs_picture,
        )
        if self.box and self.styles.regions:
            best = max(self.styles.regions, key=lambda r: _score(self.box, r["box"]))
            score = (
                _score(self.box, best["box"])
                if {"areas", "position"}.intersection(self.roles.visual)
                else 1
            )
            if best["confidence"] >= MIN_CONFIDENCE and score >= 0.25:
                chosen = DEFAULTS | self._look(best)
                chosen["confidence"] = (
                    best["confidence"] if "position" in self.roles.visual and score >= 0.55 else 0
                )
                chosen["box"] = best["box"] if "position" in self.roles.visual else self.box
                out["style"] = chosen
        return out

    def pause(self) -> None:
        self.roles.pause()
        self.styles.pause()
        self.live.pause()
        if self.area:
            self.paused_reading = self.blocks.outcome(self.raw, self.kept)
        self.blocks.pause()
        self.box = []
        self.area = []
        self.arrangement = ""

    async def close(self) -> None:
        self.pause()
        self.sync()
        await self.styles.close()
        await self.live.close()
        await self.blocks.close()
