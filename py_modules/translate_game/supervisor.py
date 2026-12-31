"""Manage a live session independently of the Decky RPC adapter."""

import asyncio
import errno
import logging
import time
from collections.abc import Mapping
from contextlib import suppress
from hashlib import sha256
from threading import Event
from traceback import format_tb
from typing import Any

from .assets import Assets, Paths
from .capture import TOP, Capture, Screen, rectangle
from .catalog import validate
from .cli import CliError
from .devices import Devices, shortcut
from .grouping import SENTENCE_END
from .live import ReadingTimeout, recognize
from .pad import pads
from .region import lines
from .roles import Roles
from .scene import Scene
from .session import Session, valid_game
from .still import Still

log = logging.getLogger("ludoglot")

HEARTBEAT_LIMIT = 2.0
# Counted while awake: this clock stops with the console.
SLEEP_LIMIT = 120.0
WAKE_LIMIT = 15.0
FRAME_TIMEOUT = 8.0
SHOW_SECONDS = 3.6
# A page that stays as it is keeps its translations longer. Text exactly under one of them can
# change without a trace, so they still leave the screen now and then.
STILL_SECONDS = 12.0
LOOK_INTERVAL = 0.4
MAX_UNSETTLED = 5  # Readings of a page that changed only in part, before it shows as it is.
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
LOADING = "Loading the model…"
# What the reading of a page means to the player. The other phases keep their name.
OUTCOMES = {
    "ready": "done",
    "retry": "translating",
    "stabilizing": "translating",
    "filtered": "empty",
}
# What a shortcut can do, by the name of its setting.
TRANSLATE, PAUSE, SESSION = SHORTCUTS = ("shortcut", "pauseShortcut", "sessionShortcut")


def settings(config: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(config, dict):
        raise TypeError
    values = {key: config[key] for key in DEFAULTS}
    validate(values["source"], values["target"], values["model"])
    if type(config.get("offline")) is bool:
        values["offline"] = config["offline"]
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
    used = [shortcut(value) for value in _bindings(values).values()]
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
    if valid_game(config.get("glossary")):
        values["glossary"] = config["glossary"]
    if band not in (*TOP, "whole", "custom") or values["position"] not in ("top", "bottom"):
        raise ValueError
    if values["position"] == band:
        values["position"] = "bottom" if band == "top" else "top"
    if type(values["delay"]) is not int or values["delay"] not in (0, 5):
        raise ValueError
    return values


def _device_keys(keys: Any) -> tuple[int, ...]:
    return shortcut({"device": "evdev", "keys": keys})


def listen(chosen: Mapping[str, Any], extra: Mapping[str, Any]) -> dict[str, list[tuple[int, ...]]]:
    """Every combination of each action, from its buttons and from a keyboard or a mouse."""
    found = {}
    for action in chosen:
        chords = [shortcut(chosen[action])]
        if keys := extra.get(action):
            chords.append(_device_keys(keys))
        if chords := [chord for chord in chords if chord]:
            found[action] = chords
    return found


def _bindings(config: Status) -> dict[str, Any]:
    translate = config.get(TRANSLATE, "upper")
    spare = "upper" if shortcut(translate) == shortcut("lower") else "lower"
    return {
        TRANSLATE: translate,
        PAUSE: config.get(PAUSE, spare),
        SESSION: config.get(SESSION, "panel"),
    }


class Running:
    def __init__(
        self,
        assets: Assets,
        session: Session,
        config: Status,
        roles: Roles,
        scene: Scene,
        screen: Screen,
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
        self.hidden = False  # In Manual, a translated page that is ready to be shown again.
        self.devices = Devices(pads=pads)
        self.shortcuts = listen(_bindings(config), config.get("deviceKeys", {}))
        self.next_read = 0.0
        self.reschedule = asyncio.Event()
        self.previous: list[str] | None = None
        self.rechecks = 0
        self.ocr: asyncio.Task[None] | None = None
        self.requested = self.on_input
        self.can_snap = False
        self.scanned = False
        self.compare = False  # The next reading may find what was just hidden.
        self.last_page: tuple[bytes, list[dict[str, Any]]] | None = None  # Digest and its lines.
        self.awaiting_clear = self.full  # The notice about loading may still be on screen.
        self.capture_epoch = 0
        self.capture = Capture(self.band, screen=screen, area=config.get("area"), color=self.full)
        self.live = scene.live
        self.replace_until = 0.0
        # The translations are back on screen while the picture taken without them is being read.
        self.covered = False
        self.again = False  # The next reading is the first one after them, and nothing has moved.
        self.calm = False  # Nothing moves around the translations.
        self.unsettled = 0  # Readings in a row that found something new.
        self.opened = False  # The last one, and not the one before, found another page.
        self.looking: asyncio.Task[None] | None = None
        self.still = Still(self.area)
        self.ready = False
        self.shown = False  # The game is in front, so a notice can be drawn over it.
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
            self.message = LOADING
            failure = "Loading failed. Check the model."
            await self.roles.start(paths)
            self.ready = True
            failure = "Reading interrupted. Check Gamescope, GStreamer and OCR."
            await self.loop(paths)
        except (RuntimeError, OSError, ValueError) as error:
            if isinstance(error, OSError) and error.errno == errno.ENOSPC:
                failure = "Not enough disk space"
            self.finish(f"{failure} ({type(error).__name__})")
        except Exception as error:  # noqa: BLE001 - every task of the session ends with it.
            # Without this the panel would say that everything works, and nothing would be read.
            # Only where: the words of an error can hold a text of the game.
            log.error(
                "The session stopped: %s\n%s",
                type(error).__name__,
                "".join(format_tb(error.__traceback__)),
            )
            self.finish(f"{failure} ({type(error).__name__})")

    @property
    def stage(self) -> str:
        """What the player should know now. Empty while the screen must be clean to be read."""
        if not self.session.active or not self.shown or not self.full:
            return ""
        if not self.ready:
            return "loading"
        if self.suspended:
            return "off"
        waking = self.roles.waking
        if self.scanned and not self.enabled.is_set() and not self.requested:
            # In every mode, the capture has already ended.
            if waking:
                return "loading"
            if self.roles.refusal and self._lacking and not self.hidden:
                return "refused"
        if not self.manual or self.requested:
            return ""
        if self.hidden:
            return "hidden"
        if self.ocr:
            return "loading" if waking else "reading"
        if self.scanned:
            return OUTCOMES.get(self._phase, self._phase)
        if self.enabled.is_set() or not self.can_snap:
            return ""
        return "empty" if self.warning else "ready"

    @property
    def _waiting(self) -> bool:
        """Tell whether nothing can be translated until a model or a service comes back."""
        return self.roles.waking or bool(self.roles.refusal and not self.scene.blocks.items)

    @property
    def _partial(self) -> bool:
        """Tell whether one more reading would show the page whole.

        A new page opens with the few texts it shares with the old one, such as its buttons.
        """
        some = self.calm and self.scene.news and 0 < self.unsettled < MAX_UNSETTLED
        return self.opened or some

    @property
    def _lacking(self) -> bool:
        """Tell whether some of the page has no translation. The rest can come from the cache."""
        return self.scene.blocks.partial or not self.scene.blocks.items

    @property
    def _phase(self) -> str:
        return self.scene.blocks.outcome(self.scene.raw, self.scene.kept)["phase"]

    @property
    def _frame_id(self) -> tuple[int, int]:
        return self.session.generation, self.capture_epoch

    async def _read_page(
        self, paths: Paths, frame: bytes, token: tuple[int, int], timeout: int
    ) -> None:
        self.roles.touch()  # The model comes back while the text is being read.
        digest = sha256(self.capture.rgb or frame).digest()
        # A still screen has the same text, but a new command in Manual deserves a new reading.
        same = self.last_page is not None and self.last_page[0] == digest
        self.calm = self.calm or same
        if self.last_page and same and (not self.manual or self.compare):
            detected = self.last_page[1]
            if not self.snapshot:
                self.next_read = max(self.next_read, time.monotonic() + RECHECK)
        else:
            table = await recognize(
                paths.ocr, paths.data, frame, timeout=timeout, tsv=True, enhanced=self.enhanced
            )
            if token != self._frame_id or not self.enabled.is_set():
                return
            size = self.capture.size
            detected = lines(
                table, *size, self.capture.rgb, enhanced=self.enhanced, source=self.roles.source
            )
            self.last_page = digest, detected
        # An amount alone only matters for the layout of the texts.
        texts = [row["text"] for row in detected if "amount" not in row]
        if self.on_input:
            if self.scene.texts and self.scene.unchanged(detected, self.area, exact=True):
                if self.scene.doubtful and self.rechecks < MAX_RECHECKS:
                    self.rechecks += 1
                    self.next_read = time.monotonic() + RECHECK
                    return
                self.scanned = True
                self.enabled.clear()
                await self.capture.pause()
                return
            # Do not translate fragments just to compare readings: only the final one
            # goes to Scene.page, which can also start story analysis.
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
        self.unsettled = 0 if self.scene.settled else self.unsettled + 1
        self.opened = self.scene.fresh and not self.opened
        self.warning = ""
        if self.snapshot:
            self.enabled.clear()
            if not texts:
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
                if self.full and not self.snapshot:
                    self.still.read(self.capture.tiles)
                # Reading takes a second or more, and the page is most likely the same.
                self.covered = self.again and self.scene.visible
                self.again = False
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
                    if self.covered:
                        self.enabled.clear()  # Another picture would show the translations.
                timeouts = 0
            except ReadingTimeout:
                if token != self._frame_id:
                    continue
                if self.snapshot:
                    self.enabled.clear()
                    self.compare = False  # Nothing was compared: the next command reads.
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

    async def _look(self, shown: float) -> None:
        """Keep the translations while the page behind them is the same, and not a moment more."""
        still = self.still
        places = self.scene.places
        still.cover([text for text, _ in places], [box for _, box in places], self.scene.covers)
        with suppress(RuntimeError, OSError):  # The next reading tells what is wrong.
            while True:
                await asyncio.sleep(LOOK_INTERVAL)
                await self.capture.look()
                calm = still.calm
                if still.changed(self.capture.tiles):
                    # The news of a menu changed: its entries can stay while they are read again.
                    self.again = still.elsewhere
                    self.replace_until = min(self.replace_until, time.monotonic())
                    return
                self.calm = calm
                self.replace_until = shown + (
                    STILL_SECONDS if still.quiet and not self.unsettled else SHOW_SECONDS
                )

    async def _look_away(self) -> None:
        task, self.looking = self.looking, None
        if task:
            task.cancel()
            await self.capture.pause()

    async def _refresh(self, now: float, clear: bool) -> None:
        # Capture stays paused until React has removed all labels for two paints.
        if self.replace_until:
            if now < self.replace_until:
                return
            await self._look_away()
            self.replace_until = 0
            self.awaiting_clear = True
            return
        if self.covered:
            if self.ocr:
                return
            self.covered = False
            if (
                not self.scanned
                or not self.scene.visible
                or (self.calm and self.scene.news)
                or self.opened
            ):
                self.awaiting_clear = True  # Another page, which takes one more reading.
                self.enabled.clear()
                return
        if self.awaiting_clear:
            if clear is not True or (self.scanned and self._waiting):
                return
            self.awaiting_clear = False
            self.scanned = False
        if self.scanned and self._waiting:
            # The notice about it can only be on screen while nothing is captured.
            self.awaiting_clear = True
            self.enabled.clear()
            self.capture_epoch += 1
            await self.capture.pause()
        elif self._partial:
            self.enabled.set()  # Half of the old page and half of the new one would show.
        elif self.scanned and self.scene.blocks.items:
            self.again = True
            self.enabled.clear()
            self.replace_until = now + SHOW_SECONDS
            self.capture_epoch += 1
            await self.capture.pause()
            self.looking = asyncio.create_task(self._look(now))
        else:
            self.enabled.set()

    async def _manual(self, trigger: bool, clear: bool) -> None:
        self.can_snap = True
        if trigger:
            if self.scanned and self.scene.blocks.items:
                # Hide the translation, which the capture would see, and read again. A new
                # dialogue replaces it with one command. The same page stays hidden, unless it
                # already was: then the command asks to see it.
                self.compare = not self.hidden
                self.scanned = self.hidden = False
                self.requested = True
                self.capture_epoch += 1
            elif self.scanned or self.enabled.is_set() or self.requested:
                # In progress, a second command cancels it. After a failure, it tries again.
                failed = self.scanned and self._phase == "failed"
                self.scene.pause()
                await self._interrupt()
                self.can_snap = True
                self.requested = failed
            else:
                self.requested = True
        if self.requested and clear is True:
            self.requested = False
            self.warning = ""
            self.enabled.set()
        if not self.scanned and not self.enabled.is_set():
            self.message = "Waiting for the shortcut"

    async def _toggle(self) -> None:
        """Hide the page or show it again as it was, without a reading. Translate goes on."""
        if self.scanned and self.scene.blocks.items:
            self.hidden = not self.hidden
        elif self.enabled.is_set() or self.requested:
            self.scene.pause()
            await self._interrupt()
            self.can_snap = True

    async def _interrupt(self) -> None:
        self.capture_epoch += 1
        self.enabled.clear()
        if self.ocr and not self.ocr.cancelling():
            self.ocr.cancel()
        self.still.forget()
        self.previous = None
        self.rechecks = 0
        self.scanned = self.hidden = self.compare = self.can_snap = False
        self.covered = self.again = False
        self.requested = self.on_input
        self.next_read = self.replace_until = 0
        await self._look_away()
        self.reschedule.set()
        await self.capture.pause()

    async def suspend(self, on: bool) -> None:
        if self.suspended == on:
            return
        self.suspended = on
        self.devices.close()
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
        self.shown = hidden is False
        allowed = self.session.update(app, hidden, self.ready, now)
        if allowed:
            try:
                shortcuts = self.shortcuts
                if not self.manual or self.suspended:
                    shortcuts = {k: v for k, v in shortcuts.items() if k != TRANSLATE}
                count = self.on_input and not self.suspended
                self.devices.refresh()
                events = self.devices.poll(shortcuts, count=count)
                if SESSION in events.actions:
                    self.finish("Translation stopped")
                    return ""
                if PAUSE in events.actions:
                    # Nothing is read in Manual without a command, so there is nothing to stop.
                    if self.manual and not self.suspended:
                        await self._toggle()
                    else:
                        await self.suspend(not self.suspended)
                    return ""
                if self.suspended:
                    return ""
                self.message = LOADING if self.roles.waking else "Translation active"
                if self.on_input:
                    await self._input(now, events.presses > 0, clear)
                    return ""
                if self.manual:
                    await self._manual(snapshot is True or TRANSLATE in events.actions, clear)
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
        if self.suspended:
            return
        self.message = message
        if self.on_input:
            self.requested = True
        if self.enabled.is_set() or self.scanned or self.can_snap or self.scene.area:
            self.awaiting_clear = self.awaiting_clear or self.covered or bool(self.replace_until)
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
        await self.roles.rest()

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
        tasks = [self.watchdog, self.worker]
        if self.looking:
            self.looking.cancel()
            tasks.append(self.looking)
        await asyncio.gather(*tasks, return_exceptions=True)
        self.last_page = None
        try:
            await self.scene.close()
            await self.capture.close()
        finally:
            await self.roles.close()
