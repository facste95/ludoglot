"""Manage a live session independently of the Decky RPC adapter."""

import asyncio
import errno
import time
from threading import Event
from typing import Any

from .assets import Assets, Paths
from .capture import MANUAL_RATE, TOP, Capture, rectangle
from .catalog import validate
from .cli import CliError
from .devices import Devices, shortcut
from .grouping import SENTENCE_END
from .live import ReadingTimeout, recognize
from .region import lines
from .roles import Roles
from .scene import Scene
from .session import Session

HEARTBEAT_LIMIT = 2.0
# Counted while awake: this clock stops with the console.
SLEEP_LIMIT = 120.0
WAKE_LIMIT = 15.0
FRAME_TIMEOUT = 8.0
SHOW_SECONDS = 3.6
PAGE_OCR_TIMEOUT = 8
MAX_TIMEOUTS = 3
QUIET = 0.35
RECHECK = 0.5
MAX_RECHECKS = 3
DEFAULTS: dict[str, Any] = {
    "source": "en",
    "target": "it",
    "model": "hy-mt3",
    "band": "whole",
    "position": "top",
    "delay": 5,
}
Status = dict[str, Any]
# What a shortcut can do, by the name of its setting.
TRANSLATE, PAUSE, SESSION = SHORTCUTS = ("shortcut", "pauseShortcut", "sessionShortcut")


def settings(config: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(config, dict):
        raise TypeError
    values = {key: config[key] for key in DEFAULTS}
    validate(values["source"], values["target"], values["model"])
    band = values["band"]
    for key in ("manual", "onInput", "enhancedOCR"):
        if key in config:
            if type(config[key]) is not bool or band not in ("whole", "custom"):
                raise ValueError("Invalid mode")
            values[key] = config[key]
    if values.get("manual") and values.get("onInput"):
        raise ValueError("Invalid mode")
    for key in SHORTCUTS:
        if key in config:
            values[key] = config[key]
    translate = shortcut(values.get(TRANSLATE, "upper"))
    used = [
        translate,
        shortcut(values.get(PAUSE, "upper" if translate == shortcut("lower") else "lower")),
        shortcut(values.get(SESSION, "panel")),
    ]
    if "deviceKeys" in config:
        extra = config["deviceKeys"]
        if not isinstance(extra, dict) or not extra.keys() <= set(SHORTCUTS):
            raise ValueError("Invalid shortcut")
        used += [_device_keys(keys) for keys in extra.values()]
        values["deviceKeys"] = extra
    used = [keys for keys in used if keys]
    if len(set(used)) != len(used):
        raise ValueError("Choose different shortcuts")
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


def _device_keys(keys: Any) -> tuple[int, ...]:
    return shortcut({"device": "evdev", "keys": keys})


def _native(config: Status, action: str) -> list[tuple[int, ...]]:
    """The combinations of an action that Steam does not report, so the plugin reads them."""
    found = [shortcut(value)] if isinstance(value := config.get(action), dict) else []
    if keys := config.get("deviceKeys", {}).get(action):
        found.append(_device_keys(keys))
    return found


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
        self.enhanced = config.get("enhancedOCR", False)
        self.manual = config.get("manual", False)
        self.on_input = config.get("onInput", False)
        self.snapshot = self.manual or self.on_input
        self.suspended = False
        self.devices = Devices()
        self.device_scan = 0.0
        self.native = {
            action: chords for action in SHORTCUTS if (chords := _native(config, action))
        }
        self.next_read = 0.0
        self.reschedule = asyncio.Event()
        self.previous: list[str] | None = None
        self.rechecks = 0
        self.ocr: asyncio.Task[None] | None = None
        self.requested = self.on_input
        self.can_snap = False
        self.scanned = False
        self.compare = False  # The next reading may find what was just hidden.
        self.awaiting_clear = False
        self.capture_epoch = 0
        self.capture = Capture(
            self.band,
            area=config.get("area"),
            color=self.full,
            **({"rate": MANUAL_RATE} if self.snapshot else {}),
        )
        self.live = scene.live
        self.replace_until = 0.0
        self.ready = False
        self.enabled = asyncio.Event()
        self.cancel = Event()
        self.last = time.monotonic()
        self.tolerance = HEARTBEAT_LIMIT
        self.settled = 0.0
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
        table = await recognize(
            paths.ocr, paths.data, frame, timeout=timeout, tsv=True, enhanced=self.enhanced
        )
        if token != self._frame_id or not self.enabled.is_set():
            return
        size = self.capture.size
        detected = lines(table, *size, self.capture.rgb, enhanced=self.enhanced)
        if self.on_input:
            if self.scene.texts and self.scene.unchanged(detected, self.area, exact=True):
                self.scanned = True
                self.enabled.clear()
                await self.capture.pause()
                return
            # Do not translate fragments just to compare readings: only the final one
            # goes to Scene.page, which can also start story analysis.
            texts = [row["text"] for row in detected]
            complete = texts and SENTENCE_END.search(texts[-1])
            if not complete and texts != self.previous and self.rechecks < MAX_RECHECKS:
                self.previous = texts
                self.rechecks += 1
                self.next_read = time.monotonic() + RECHECK
                return
            self.previous = None
        compare, self.compare = self.compare, False
        if compare and self.scene.unchanged(detected, self.area):
            # The same page as before, so the command only meant to hide its translation.
            self.scene.pause()
            self.enabled.clear()
            await self.capture.pause()
            return
        found = self.scene.page(
            detected,
            self.area,
            snapshot=self.snapshot,
        )
        self.scanned = found
        self.warning = ""
        if self.snapshot:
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
        if token != self._frame_id:
            return
        try:
            self.scene.sync()
            self.live.feed(line)
            self.warning = ""
        except ValueError:
            self.warning = "Too much text in the selected area"

    async def loop(self, paths: Paths) -> None:
        timing = self.roles.timing.get("ocr")
        timeouts = 0
        while self.session.active:
            await self.enabled.wait()
            if not self.enabled.is_set():
                continue
            token = self._frame_id
            delay = self.next_read - time.monotonic()
            if delay > 0:
                self.reschedule.clear()
                try:
                    await asyncio.wait_for(self.reschedule.wait(), delay)
                except TimeoutError:
                    pass
                continue
            if timing and not self.snapshot:
                self.next_read = time.monotonic() + timing[0] / 1000
            try:
                async with asyncio.timeout(FRAME_TIMEOUT):
                    frame = await self.capture.read()
                if token != self._frame_id or self.replace_until:
                    continue
                reading = (
                    self._read_page(paths, frame, token, timing[1] if timing else PAGE_OCR_TIMEOUT)
                    if self.full
                    else self._read_band(paths, frame, token)
                )
                self.ocr = asyncio.create_task(reading)
                try:
                    await self.ocr
                except asyncio.CancelledError:
                    if self.worker.cancelling() or token == self._frame_id:
                        raise
                finally:
                    self.ocr = None
                timeouts = 0
            except ReadingTimeout:
                if token != self._frame_id:
                    continue
                if self.snapshot:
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
            remaining = self.tolerance - (time.monotonic() - self.last)
            if remaining <= 0:
                self.finish("Connection to Decky lost")
                return
            await asyncio.sleep(min(remaining, HEARTBEAT_LIMIT))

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
            if self.scanned and self.scene.blocks.items:
                # Hide the translation, which the capture would see, and read again. A new
                # dialogue replaces it with one command. The same page stays hidden.
                self.scanned = False
                self.compare = self.requested = True
                self.capture_epoch += 1
            elif self.scanned or self.enabled.is_set() or self.requested:
                self.scene.pause()
                await self._interrupt()
                self.can_snap = True
            else:
                self.requested = True
        if self.requested and clear is True:
            self.requested = False
            self.warning = ""
            self.enabled.set()
        if not self.scanned and not self.enabled.is_set():
            self.message = "Waiting for the shortcut"

    async def _interrupt(self) -> None:
        self.capture_epoch += 1
        self.enabled.clear()
        if self.ocr and not self.ocr.cancelling():
            self.ocr.cancel()
        self.previous = None
        self.rechecks = 0
        self.scanned = self.compare = self.can_snap = False
        self.requested = self.on_input
        self.next_read = self.replace_until = 0
        self.reschedule.set()
        await self.capture.pause()

    async def suspend(self, on: bool) -> None:
        if self.suspended == on:
            return
        self.suspended = on
        self.devices.close()
        self.device_scan = 0
        self.warning = ""
        if on:
            self.message = "Translation hidden"
            self.scene.pause()
            self.awaiting_clear = self.full
            await self._interrupt()
        else:
            self.message = "Translation active"

    async def _input(self, now: float, pressed: bool, clear: bool) -> None:
        if pressed:
            await self._interrupt()
            self.next_read = now + QUIET
        if self.requested and clear is True:
            self.requested = False
            self.warning = ""
            self.enabled.set()

    async def beat(
        self,
        app: int | None,
        hidden: bool,
        clear: bool = False,
        snapshot: bool = False,
        pressed: bool = False,
    ) -> str:
        now = time.monotonic()
        if now - self.last >= self.tolerance:
            self.finish("Connection to Decky lost")
            return ""
        self.last = now
        if self.tolerance == SLEEP_LIMIT:
            self.tolerance = WAKE_LIMIT
            self.settled = now + WAKE_LIMIT
        elif now >= self.settled:
            self.tolerance = HEARTBEAT_LIMIT
        allowed = self.session.update(app, hidden, self.ready, now)
        if allowed:
            try:
                shortcuts = self.native
                if not self.manual or self.suspended:
                    shortcuts = {k: v for k, v in shortcuts.items() if k != TRANSLATE}
                count = self.on_input and not self.suspended
                if count or shortcuts:
                    if now >= self.device_scan:
                        self.devices.scan()
                        self.device_scan = now + 1
                    events = self.devices.poll(shortcuts, count=count)
                    if SESSION in events.actions:
                        self.finish("Translation stopped")
                        return ""
                    if PAUSE in events.actions:
                        await self.suspend(not self.suspended)
                        return ""
                    snapshot = snapshot or TRANSLATE in events.actions
                    pressed = pressed or bool(events.presses)
                if self.suspended:
                    return ""
                self.message = "Translation active"
                if self.on_input:
                    await self._input(now, pressed is True, clear)
                    return ""
                if self.manual:
                    await self._manual(snapshot, clear)
                    return ""
                if self.full:
                    await self._refresh(now, clear)
                    return ""
                self.enabled.set()
                return self.live.text
            except CliError as error:
                self.finish(str(error))
            except (RuntimeError, OSError):
                self.finish("Translation interrupted. Check the provider, model or connection.")
        elif not self.session.active:
            self.finish("Game changed")
        elif self.ready:
            await self._pause(
                "Close the Steam menus" if hidden is not False else "Waiting before reading…"
            )
        return ""

    async def _pause(self, message: str) -> None:
        self.devices.close()
        self.device_scan = 0
        if self.suspended:
            return
        self.message = message
        if self.on_input:
            self.requested = True
        if self.enabled.is_set() or self.scanned or self.can_snap or self.scene.area:
            self.awaiting_clear = self.awaiting_clear or bool(self.replace_until)
            self.scene.pause()
            try:
                await self._interrupt()
            except (RuntimeError, OSError):
                self.finish("Capture interrupted")

    async def sleep(self) -> None:
        """Release the screen and wait for the console. The first heartbeat ends the sleep."""
        self.last = time.monotonic()
        self.tolerance = SLEEP_LIMIT
        self.session.pause()
        if self.ready:
            await self._pause("Paused while the console sleeps")

    def finish(self, message: str) -> asyncio.Task[None]:
        if not self.closing:
            self.session.stop()
            self.devices.close()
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
