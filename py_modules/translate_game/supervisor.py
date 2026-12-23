"""Manage a live session independently of the Decky RPC adapter."""

import asyncio
import errno
import time
from threading import Event
from typing import Any

from .assets import Assets, Paths
from .capture import HEADER, TOP, Capture, rectangle
from .catalog import validate
from .cli import CliError
from .live import ReadingTimeout, recognize
from .region import geometry, lines, picture
from .roles import Roles
from .scene import Scene
from .session import Session

HEARTBEAT_LIMIT = 2.0
FRAME_TIMEOUT = 8.0
SHOW_SECONDS = 3.6
PAGE_OCR_TIMEOUT = 8
MAX_TIMEOUTS = 3
DEFAULTS: dict[str, Any] = {
    "source": "en",
    "target": "it",
    "model": "hy-mt3",
    "band": "whole",
    "position": "top",
    "delay": 5,
}
Status = dict[str, Any]


def settings(config: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(config, dict):
        raise TypeError
    values = {key: config[key] for key in DEFAULTS}
    validate(values["source"], values["target"], values["model"])
    band = values["band"]
    if "manual" in config:
        if type(config["manual"]) is not bool or band not in ("whole", "custom"):
            raise ValueError("Invalid mode")
        values["manual"] = config["manual"]
        if "shortcut" in config:
            if config["shortcut"] not in ("upper", "lower", "panel"):
                raise ValueError("Invalid shortcut")
            values["shortcut"] = config["shortcut"]
    if band == "custom":
        area = config.get("area")
        if not isinstance(area, list):
            raise ValueError("Invalid area")
        rectangle("custom", area)
        values["area"] = area
    if band not in (*TOP, "whole", "custom") or values["position"] not in ("top", "bottom"):
        raise ValueError
    if values["position"] == band:
        values["position"] = "bottom" if band == "top" else "top"
    if type(values["delay"]) is not int or values["delay"] not in (0, 5):
        raise ValueError
    return values


class Running:
    def __init__(
        self, assets: Assets, session: Session, config: Status, roles: Roles, scene: Scene
    ) -> None:
        self.session = session
        self.assets = assets
        self.roles = roles
        self.band = config["band"]
        self.scene = scene
        self.area = config.get("area", [0, 0, 1, 1])
        self.full = self.band in ("whole", "custom")
        self.manual = config.get("manual", False)
        self.can_snap = False
        self.requested = False
        self.scanned = False
        self.awaiting_clear = False
        self.capture_epoch = 0
        self.capture = Capture(
            self.band,
            area=config.get("area"),
            color=bool(roles.graphics.model) and roles.display != "classic",
        )
        self.live = scene.live
        self.replace_until = 0.0
        self.cleared_at = 0.0
        self.last_replaced = ""
        self.ready = False
        self.enabled = asyncio.Event()
        self.cancel = Event()
        self.last = time.monotonic()
        self.warning = ""
        self.message = "Checking files…"
        self.worker = asyncio.create_task(self.run())
        self.watchdog = asyncio.create_task(self.watch())
        self.closing: asyncio.Task[None] | None = None

    async def run(self) -> None:
        failure = "Install or repair the local files"
        try:
            paths = await self.scene.prepare(self.assets, self.cancel)
            self.message = "Loading the model…"
            failure = "Loading failed. Check the model."
            await self.roles.start(paths)
            self.ready = True
            failure = "Reading interrupted. Check Gamescope, GStreamer and OCR."
            await self.loop(paths)
        except (RuntimeError, OSError, ValueError) as error:
            if isinstance(error, OSError) and error.errno == errno.ENOSPC:
                failure = "Not enough disk space"
            self.finish(f"{failure} ({type(error).__name__})")

    @property
    def _frame_id(self) -> tuple[int, int]:
        return self.session.generation, self.capture_epoch

    async def _read_page(
        self, paths: Paths, frame: bytes, token: tuple[int, int], timeout: int
    ) -> None:
        table = await recognize(paths.ocr, paths.data, frame, timeout=timeout, tsv=True)
        if token != self._frame_id or not self.enabled.is_set():
            return
        size = self.capture.size
        detected = lines(table, *size)
        found = self.scene.page(
            detected,
            self.area,
            lambda: picture(self.capture.rgb, *size),
            snapshot=self.manual,
        )
        self.scanned = found
        self.warning = ""
        if self.manual:
            self.enabled.clear()
            if not detected:
                self.warning = "No text detected."
            await self.capture.pause()

    async def _read_band(self, paths: Paths, frame: bytes, token: tuple[int, int]) -> None:
        """Compatibility with explicit band requests from previous RPC clients."""
        timing = self.roles.timing.get("ocr")
        if timing:
            line = await recognize(paths.ocr, paths.data, frame, timeout=timing[1])
        else:
            line = await recognize(paths.ocr, paths.data, frame)
        if token != self._frame_id or self.replace_until:
            return
        try:
            box = geometry(frame[len(HEADER) :]) if self.roles.display != "classic" and line else []
            self.scene.frame(self.band, box, lambda: picture(self.capture.rgb))
            self.live.feed(line)
            self.warning = ""
        except ValueError:
            self.warning = "Too much text in the selected area"

    async def loop(self, paths: Paths) -> None:
        timing = self.roles.timing.get("ocr")
        next_read = 0.0
        timeouts = 0
        while self.session.active:
            await self.enabled.wait()
            if timing and not self.manual:
                await asyncio.sleep(max(0, next_read - time.monotonic()))
                next_read = time.monotonic() + timing[0] / 1000
            if not self.enabled.is_set():
                continue
            token = self._frame_id
            try:
                async with asyncio.timeout(FRAME_TIMEOUT):
                    frame = await self.capture.read()
                if token != self._frame_id or self.replace_until:
                    continue
                if self.full:
                    await self._read_page(
                        paths, frame, token, timing[1] if timing else PAGE_OCR_TIMEOUT
                    )
                    timeouts = 0
                else:
                    await self._read_band(paths, frame, token)
            except ReadingTimeout:
                if token != self._frame_id:
                    continue
                if self.manual:
                    self.enabled.clear()
                    self.warning = "OCR is slow. Try again with a longer timeout."
                    await self.capture.pause()
                    continue
                timeouts += 1
                if not self.full or timeouts >= MAX_TIMEOUTS:
                    self.finish("OCR is too slow. Increase the reading timeout.")
                    return
                self.warning = "OCR is slow. Retrying…"
            except RuntimeError:
                if token == self._frame_id and not self.replace_until:
                    raise

    async def watch(self) -> None:
        while self.session.active:
            remaining = HEARTBEAT_LIMIT - (time.monotonic() - self.last)
            if remaining <= 0:
                self.finish("Connection to Decky lost")
                return
            await asyncio.sleep(remaining)

    async def _refresh(self, now: float, clear: bool) -> None:
        # Capture stays paused until React has removed all labels for two paints.
        if self.replace_until:
            if now < self.replace_until:
                return
            self.replace_until = 0
            self.awaiting_clear = True
            return
        if self.awaiting_clear:
            if clear is not True:
                return
            self.awaiting_clear = False
            self.scanned = False
        if self.scanned and self.scene.blocks.items:
            self.enabled.clear()
            self.replace_until = now + SHOW_SECONDS
            self.capture_epoch += 1
            await self.capture.pause()
        else:
            self.enabled.set()

    async def _manual(self, trigger: bool, clear: bool) -> None:
        self.can_snap = True
        if trigger is True:
            if self.scanned or self.enabled.is_set() or self.requested:
                self.requested = self.scanned = False
                self.capture_epoch += 1
                self.enabled.clear()
                self.scene.pause()
                await self.capture.pause()
            else:
                self.requested = True
        if self.requested and clear is True:
            self.requested = False
            self.warning = ""
            self.enabled.set()
        if not self.scanned and not self.enabled.is_set():
            self.message = "Waiting for the shortcut"

    async def beat(
        self, app: int | None, hidden: bool, clear: bool = False, snapshot: bool = False
    ) -> str:
        now = time.monotonic()
        if now - self.last >= HEARTBEAT_LIMIT:
            self.finish("Connection to Decky lost")
            return ""
        self.last = now
        if self.session.update(app, hidden, self.ready, now):
            self.message = "Translation active"
            try:
                if self.manual:
                    await self._manual(snapshot, clear)
                    return ""
                if self.full:
                    await self._refresh(now, clear)
                    return ""
                text = self.live.text
                if self.replace_until:
                    if now < self.replace_until:
                        return text
                    # One heartbeat removes the in-band overlay. Resume only on a later
                    # heartbeat. Capture discards buffered frames on resumption.
                    if not self.cleared_at:
                        self.cleared_at = now
                    if now < self.cleared_at + 0.65:
                        return ""
                    self.replace_until = 0
                if self.last_replaced != text:
                    self.last_replaced = ""
                    if self.roles.display == "replace" and self._fits(text):
                        self.last_replaced = text
                        self.cleared_at = 0.0
                        self.replace_until = now + SHOW_SECONDS
                        self.enabled.clear()
                        await self.capture.pause()
                        return text
                self.enabled.set()
                return text
            except CliError as error:
                self.finish(str(error))
            except (RuntimeError, OSError):
                self.finish("Translation interrupted. Check the provider, model or connection.")
        elif not self.session.active:
            self.finish("Game changed")
        elif self.ready:
            if self.manual:
                self.can_snap = self.requested = False
                if self.scanned:
                    self.scene.pause()
            if self.full:
                self.scanned = False
                if self.awaiting_clear or self.replace_until:
                    self.awaiting_clear = True
                    self.replace_until = 0
                    self.scene.pause()
            if self.replace_until:
                self.replace_until = 0
                self.scene.pause()
            self.message = (
                "Close the Steam menus" if hidden is not False else "Waiting before reading…"
            )
            if self.enabled.is_set():
                self.enabled.clear()
                # Stop the in-flight translator as well as the optional summary.
                self.scene.pause()
                try:
                    await self.capture.pause()
                except (RuntimeError, OSError):
                    self.finish("Capture interrupted")
        return ""

    def _fits(self, text: str) -> bool:
        style = self.scene.info().get("style")
        if not text or not style or style["confidence"] < 0.9 or len(text) > 50:
            return False
        _, _, w, h = style["box"]
        return bool(h * 240 >= 46 and w * 1280 >= len(text) * 26 + 26)

    def finish(self, message: str) -> asyncio.Task[None]:
        if not self.closing:
            self.session.stop()
            self.scene.pause()
            self.enabled.clear()
            self.cancel.set()
            self.message = message
            self.closing = asyncio.create_task(self.release())
        return self.closing

    async def release(self) -> None:
        self.watchdog.cancel()
        self.worker.cancel()
        await asyncio.gather(self.watchdog, self.worker, return_exceptions=True)
        try:
            await self.scene.close()
            await self.capture.close()
        finally:
            await self.roles.close()
