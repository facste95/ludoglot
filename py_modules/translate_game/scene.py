"""State shared by the two capture adapters. Never retain a frame."""

from collections.abc import Callable
from pathlib import Path
from threading import Event
from typing import Any

from .assets import Assets, Paths
from .live import Live
from .roles import Roles
from .styles import DEFAULTS, Styles


def _area(box: list[float]) -> float:
    return box[2] * box[3]


def _score(box: list[float], candidate: list[float]) -> float:
    x, y, w, h = box
    a, b, u, v = candidate
    intersection = max(0, min(x + w, a + u) - max(x, a)) * max(0, min(y + h, b + v) - max(y, b))
    return intersection / (_area(box) + _area(candidate) - intersection)


class Scene:
    def __init__(
        self, roles: Roles, path: Path | None, save: Callable[[dict[str, str]], None] | None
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
        self.live = Live(
            roles.translate,
            timeout=roles.timeout,
            interval=roles.timing.get("translation", [0])[0] / 1000,
            supersede=bool(roles.timing),
        )
        self.box: list[float] = []
        self.last_saved = 0
        self.warning = ""

    async def prepare(self, assets: Assets, cancel: Event) -> Paths:
        if self.roles.extra:
            return await assets.prepare(self.roles.managed, cancel, self.roles.extra)
        return await assets.prepare(self.roles.managed, cancel)

    def sync(self) -> None:
        if len(self.roles.story.added) == self.last_saved:
            return
        self.live.clear_cache()
        self.last_saved = len(self.roles.story.added)
        if self.save:
            try:
                self.save(self.roles.rules)
            except (OSError, ValueError):
                self.warning = "Glossario aggiornato solo in memoria."

    def frame(self, band: str, box: list[float], picture: Callable[[], bytes]) -> None:
        self.sync()
        if self.roles.display == "classic":
            return
        if band not in ("top", "middle", "bottom", "whole"):
            raise ValueError("Area non valida")
        if not (
            isinstance(box, list)
            and len(box) == 4
            and all(type(n) in (float, int) and 0 <= n <= 1 for n in box)
            and _area(box) > 0
        ):
            self.box = []
            if self.styles.manual and self.styles.needs_picture:
                self.styles.offer(picture(), band + "-manual")
            return
        self.box = box
        # Coarse location tolerates line wrapping and different dialogue lengths.
        key = (
            band
            + "-"
            + "-".join(
                str(round(v * 5))
                for v in (
                    0.0 if box[0] < 0.16 else 1.0 if sum(box[0:3:2]) > 0.88 else 0.5,
                    box[1] + box[3] / 2,
                    box[3],
                )
            )
        )
        self.styles.offer(b"", key)
        if self.styles.needs_picture:
            image = picture()
            if image:
                self.styles.offer(image, key)

    def message(self, base: str) -> str:
        return " · ".join(filter(None, [base, self.warning, self.styles.warning]))

    def info(self) -> dict[str, Any]:
        self.sync()
        out: dict[str, Any] = {}
        if self.roles.suggestions:
            out["suggestions"] = {
                k: v for k, v in self.roles.suggestions.items() if k not in self.roles.rules
            }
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
            if best["confidence"] >= 0.65 and score >= 0.25:
                chosen = {k: best[k] if k in self.roles.visual else v for k, v in DEFAULTS.items()}
                if "types" in self.roles.visual:
                    chosen["kind"] = best["kind"]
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
        self.box = []

    async def close(self) -> None:
        self.pause()
        self.sync()
        await self.styles.close()
        await self.live.close()
