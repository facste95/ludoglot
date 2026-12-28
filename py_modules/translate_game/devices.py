"""Passive input for offline sessions and an explicit, time-limited shortcut recording."""

import asyncio
import os
import struct
import time
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from fcntl import ioctl
from pathlib import Path
from typing import Any

from . import pad

EVENT = struct.Struct("@llHHi")  # Linux input_event uses two native longs for timeval.
EV_KEY = 1
EVIOCGNAME = 0x81004506  # _IOC(_IOC_READ, 'E', 6, 256)
# Power, sleep, system menu, Guide, Deck quick access, touch and proximity sensors.
RESERVED = {116, 142, 143, 172, 316, 0x126, *range(320, 336)}
# ControllerInputGamepadButton to Linux button codes, for detecting equivalent bindings.
PAD = {
    0: 304,
    1: 305,
    2: 307,
    3: 308,
    4: 544,
    5: 547,
    6: 545,
    7: 546,
    8: 315,
    9: 314,
    25: 317,
    28: 312,
    29: 313,
    30: 310,
    31: 311,
    32: 550,
    33: 551,
    35: 314,
    36: 315,
    37: 289,
    39: 290,
    41: 318,
    44: 548,
    45: 549,
}
LEGACY = {"upper": [44, 45], "lower": [32, 33], "panel": []}
MAX_KEYS = 4
SCAN_SECONDS = 1.0
# The kernel keeps a quarter of a second of the pad, less than a late heartbeat.
DRAIN_SECONDS = 0.05
# The pad and its virtual copy, made by Steam, report the same press.
ECHO_SECONDS = 0.5


def allowed(code: int) -> bool:
    return 0 < code <= 0x2FF and code not in RESERVED


def shortcut(value: Any) -> tuple[int, ...]:
    native = isinstance(value, dict)
    if native:
        if value.get("device") != "evdev" or value.keys() != {"device", "keys"}:
            raise ValueError("Invalid shortcut")
        value = value["keys"]
    elif isinstance(value, str):
        value = LEGACY.get(value)
    if (
        not isinstance(value, list)
        or not int(native) <= len(value) <= MAX_KEYS
        or any(type(k) is not int or not (allowed(k) if native else k in PAD) for k in value)
        or len(set(value)) != len(value)
    ):
        raise ValueError("Invalid shortcut")
    return tuple(sorted(value if native else (PAD[k] for k in value)))


@dataclass
class Input:
    presses: int = 0
    actions: set[str] = field(default_factory=set)


@dataclass
class _Device:
    fd: int
    name: str
    inode: int
    held: set[int] = field(default_factory=set)
    # Complete combinations that a longer one contains, until a button goes up.
    waiting: dict[str, tuple[int, ...]] = field(default_factory=dict)
    tail: bytes = b""
    pad: bool = False
    pressed: int | None = None
    queue: list[tuple[int, int]] = field(default_factory=list)

    def drain(self) -> None:
        """Turn the waiting reports of the pad into events. Raises when it is gone."""
        for _ in range(pad.REPORTS_KEPT):
            try:
                report = os.read(self.fd, pad.REPORT_BYTES)
            except BlockingIOError:
                return
            if not report:
                raise OSError("Pad disconnected")
            pressed = pad.buttons(report)
            if pressed is None or pressed == self.pressed:
                continue
            if self.pressed is None:
                # Already down before listening: part of a combination, but not a press.
                self.held.update(code for code, _ in pad.changes(0, pressed))
            else:
                self.queue += pad.changes(self.pressed, pressed)
            self.pressed = pressed


class Devices:
    def __init__(
        self,
        root: Path = Path("/dev/input"),
        pads: Callable[[], Iterable[Path]] = lambda: (),
    ) -> None:
        self.root = root
        self._pads = pads
        self._scanned = 0.0
        self._fired: dict[str, tuple[float, bool]] = {}
        self._drainer: asyncio.Task[None] | None = None
        self._open: dict[Path, _Device] = {}
        self._recording: _Device | None = None
        self._chord: set[int] = set()

    @property
    def names(self) -> list[str]:
        return [device.name for device in self._open.values()]

    def _drop(self, path: Path) -> None:
        device = self._open.pop(path)
        if self._recording is device:
            self._recording = None
            self._chord.clear()
        os.close(device.fd)

    def close(self) -> None:
        self._scanned = 0.0
        if self._drainer:
            self._drainer.cancel()
            self._drainer = None
        for path in list(self._open):
            self._drop(path)

    def refresh(self) -> None:
        """Look for devices at most once a second, and follow the pad between two polls."""
        now = time.monotonic()
        if self._scanned and now - self._scanned < SCAN_SECONDS:
            return
        self._scanned = now
        self.scan()
        if self._drainer is None and any(device.pad for device in self._open.values()):
            self._drainer = asyncio.create_task(self._follow())

    async def _follow(self) -> None:
        while True:
            self._drain()
            await asyncio.sleep(DRAIN_SECONDS)

    def _drain(self) -> None:
        for path, device in list(self._open.items()):
            if device.pad:
                try:
                    device.drain()
                except OSError:
                    self._drop(path)

    def scan(self) -> None:
        """Hotplug can reuse the same event number for a different device."""
        found = {}
        try:
            pads = set(self._pads())
            for path in (*pads, *self.root.glob("event[0-9]*")):
                try:
                    found[path] = path.stat().st_ino
                except OSError:
                    continue
        except OSError:
            self.close()
            return
        for path, device in list(self._open.items()):
            if found.get(path) != device.inode:
                self._drop(path)
        for path, inode in found.items():
            if path in self._open:
                continue
            try:
                fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
            except OSError:
                continue  # Permissions belong to the desktop session.
            if path in pads:
                self._open[path] = _Device(fd, "Steam Deck", inode, pad=True)
                continue
            try:
                name = ioctl(fd, EVIOCGNAME, bytes(256)).split(b"\0")[0].decode(errors="replace")
            except OSError:
                name = path.name
            self._open[path] = _Device(fd, name, inode)

    def _events(self) -> Iterator[tuple[_Device, int, int]]:
        self._drain()
        for path, device in list(self._open.items()):
            if device.pad:
                queue, device.queue = device.queue, []
                for code, value in queue:
                    yield device, code, value
                continue
            # Bound work per heartbeat even for a fast mouse or gyro.
            for _ in range(8):
                try:
                    chunk = os.read(device.fd, EVENT.size * 128)
                except BlockingIOError:
                    break
                except OSError:
                    chunk = b""
                if not chunk:
                    self._drop(path)
                    break
                data = device.tail + chunk
                end = len(data) // EVENT.size * EVENT.size
                device.tail = data[end:]
                for _, _, kind, code, value in EVENT.iter_unpack(data[:end]):
                    if kind == EV_KEY and value in (0, 1):
                        yield device, code, value

    def poll(
        self, shortcuts: Mapping[str, Sequence[tuple[int, ...]]], *, count: bool = True
    ) -> Input:
        """Between polls retain only the buttons of configured shortcuts.

        Each action can have several combinations, for example one of a keyboard and one of a pad.
        When a longer combination contains another, the short one answers on release, and only if
        the long one was not completed.
        """
        result = Input()
        now = time.monotonic()
        chosen = [(action, chord) for action, chords in shortcuts.items() for chord in chords]
        used = {code for _, chord in chosen for code in chord}

        def answer(device: _Device, action: str) -> None:
            if self._echo(device, action, now):
                return
            self._fired[action] = now, device.pad
            result.actions.add(action)

        for device, code, down in self._events():
            if not allowed(code):
                continue
            if not down:
                device.held.discard(code)
                for action, chord in list(device.waiting.items()):
                    if code in chord:
                        del device.waiting[action]
                        if action in shortcuts:
                            answer(device, action)
                continue
            if code in device.held:
                continue
            if count:
                result.presses += 1
            if code not in used:
                continue
            device.held.add(code)
            complete = [(a, c) for a, c in chosen if code in c and device.held.issuperset(c)]
            for action, chord in complete:
                if any(set(chord) < set(other) for _, other in complete):
                    continue
                if self._echo(device, action, now):
                    continue
                # Also while this one waits: only the longest one can answer on release.
                for inner, short in chosen:
                    if inner != action and set(short) < set(chord):
                        self._replace(inner, device.pad, now)
                if any(set(chord) < set(other) for _, other in chosen):
                    device.waiting[action] = chord
                    # Its echo comes now, also as a key chosen in Steam, and not on release.
                    self._fired[action] = now, device.pad
                    continue
                answer(device, action)
        return result

    def _echo(self, device: _Device, action: str, now: float) -> bool:
        """Whether this press is the one that the pad, or its copy, has just reported."""
        fired, by_pad = self._fired.get(action, (0.0, device.pad))
        return by_pad != device.pad and now - fired < ECHO_SECONDS

    def _replace(self, action: str, by_pad: bool, now: float) -> None:
        """A longer combination answers for this one, also on the copy of the pad."""
        self._fired[action] = now, by_pad
        for device in self._open.values():
            device.waiting.pop(action, None)

    def record(self) -> list[int] | None:
        """Finish on first release. Too many buttons return no codes."""
        for device, code, down in self._events():
            if not allowed(code):
                continue
            # Steam repeats the buttons of the pad on devices of its own, without the back ones.
            if down and (not self._recording or (device.pad and not self._recording.pad)):
                self._recording = device
                self._chord.clear()
            if device is not self._recording:
                continue
            if down:
                self._chord.add(code)
                if len(self._chord) > MAX_KEYS:
                    self.close()
                    return []
            elif code in self._chord:
                chord = sorted(self._chord)
                self.close()
                return chord
        return None
