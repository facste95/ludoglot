"""SteamOS adapter. Only connect to Gamescope, never a default video input."""

import asyncio
import json
import os
from asyncio.subprocess import DEVNULL, PIPE, Process
from collections.abc import Coroutine, Sequence
from pathlib import Path
from typing import Any

from .ocr_image import mean
from .screen_reader import HEIGHT, REPLY, WIDTH
from .still import Print, prints

BAND_HEIGHT = 240
TOP = {"top": 0, "middle": 280, "bottom": 560}
FRAME_BYTES = WIDTH * BAND_HEIGHT
RGB_CHANNELS = 3
SCREEN_BYTES = WIDTH * HEIGHT * RGB_CHANNELS
EXIT_TIMEOUT = 1.5
PROBE_TIMEOUT = 3


def _header(width: int, height: int) -> bytes:
    return f"P5\n{width} {height}\n255\n".encode()


HEADER = _header(WIDTH, BAND_HEIGHT)


def rectangle(band: str, area: Sequence[float] | None) -> tuple[int, int, int, int]:
    """Return left, top, width and height in pixels."""
    if area is None:
        if band == "whole":
            return 0, 0, WIDTH, HEIGHT
        if band in TOP:
            return 0, TOP[band], WIDTH, BAND_HEIGHT
    elif (
        band == "custom"
        and isinstance(area, Sequence)
        and len(area) == 4
        and all(type(n) in (int, float) and 0 <= n <= 1 for n in area)
    ):
        x, y, width, height = area
        left, top = round(x * WIDTH), round(y * HEIGHT)
        right, bottom = round((x + width) * WIDTH), round((y + height) * HEIGHT)
        if x + width <= 1 and y + height <= 1 and left < right and top < bottom:
            return left, top, right - left, bottom - top
    raise ValueError("Invalid area")


def gamescope_serial(nodes: list[dict[str, Any]]) -> str:
    if not isinstance(nodes, list):
        raise RuntimeError("Unreadable PipeWire response")  # noqa: TRY004 - external command failure
    sources = []
    for node in nodes:
        if not isinstance(node, dict):
            continue
        info = node.get("info")
        if node.get("type") != "PipeWire:Interface:Node" or not isinstance(info, dict):
            continue
        props = info.get("props")
        if not isinstance(props, dict) or props.get("media.class") != "Video/Source":
            continue
        if props.get("node.name") == "gamescope":
            sources.append(props.get("object.serial"))
    if len(sources) != 1:
        raise RuntimeError("Exactly one Gamescope video source is required")
    serial = sources[0]
    if type(serial) is not int or serial <= 0:
        raise RuntimeError("Invalid Gamescope source")
    return str(serial)


def child_env() -> dict[str, str]:
    # The loader injects its own library paths. Never forward them to system binaries.
    return {"PATH": "/usr/bin:/bin", "XDG_RUNTIME_DIR": f"/run/user/{os.getuid()}"}


async def finish_cleanup(cleanup: Coroutine[Any, Any, None]) -> None:
    """A second cancellation must not strand a subprocess during shutdown."""
    shutdown = asyncio.create_task(cleanup)
    cancelled = False
    while not shutdown.done():
        try:
            await asyncio.shield(shutdown)
        except asyncio.CancelledError:
            cancelled = True
    shutdown.result()
    if cancelled:
        raise asyncio.CancelledError


async def terminate(process: Process) -> None:
    if process.returncode is None:
        await finish_cleanup(_terminate(process))


async def _terminate(process: Process) -> None:
    try:
        process.terminate()
        await asyncio.wait_for(process.communicate(), timeout=EXIT_TIMEOUT)
    except TimeoutError:
        if process.returncode is None:
            process.kill()
        await process.communicate()
    except ProcessLookupError:
        await process.wait()


async def _source() -> str:
    try:
        return await _probe()
    except OSError as exc:
        raise RuntimeError("Check pw-dump and PipeWire") from exc


async def _probe() -> str:
    proc = await asyncio.create_subprocess_exec(
        "/usr/bin/pw-dump", stdout=PIPE, stderr=DEVNULL, env=child_env()
    )
    try:
        data, _ = await asyncio.wait_for(proc.communicate(), PROBE_TIMEOUT)
        if proc.returncode:
            raise RuntimeError("PipeWire unavailable")
        try:
            return gamescope_serial(json.loads(data))
        except (TypeError, ValueError) as exc:
            raise RuntimeError("Unreadable PipeWire response") from exc
    finally:
        await terminate(proc)


class Screen:
    """The only reader of the screen, shared by every session until the plugin is unloaded."""

    def __init__(self) -> None:
        self._process: Process | None = None
        self._pump: asyncio.Task[None] | None = None
        self._opening: asyncio.Task[None] | None = None
        self._waiting: dict[int, asyncio.Future[bytes]] = {}
        self._last = 0

    async def _launch(self) -> Process:
        # Without a parent-death signal: an abrupt end is what can crash Gamescope. The reader
        # leaves by itself when its input ends.
        return await asyncio.create_subprocess_exec(
            "/usr/bin/python3",
            "-I",
            str(Path(__file__).with_name("screen_reader.py")),
            await _source(),
            env=child_env(),
            stdin=PIPE,
            stdout=PIPE,
            stderr=DEVNULL,
            limit=SCREEN_BYTES,
        )

    async def _open(self) -> None:
        try:
            process = await self._launch()
        except OSError as exc:
            raise RuntimeError("Could not read the screen") from exc
        if process.stdout is None or process.stdin is None:
            raise RuntimeError("No video stream")
        self._process = process
        self._pump = asyncio.create_task(self._receive(process.stdout))

    async def _receive(self, stream: asyncio.StreamReader) -> None:
        try:
            while True:
                (number,) = REPLY.unpack(await stream.readexactly(REPLY.size))
                pixels = await stream.readexactly(SCREEN_BYTES)
                waiting = self._waiting.pop(number, None)
                if waiting and not waiting.done():
                    waiting.set_result(pixels)
                del pixels, waiting  # Keep no picture until the next one.
        except (asyncio.IncompleteReadError, OSError):
            pass
        finally:
            for waiting in self._waiting.values():
                if not waiting.done():
                    waiting.set_exception(RuntimeError("Capture interrupted"))
            self._waiting.clear()

    async def open(self) -> None:
        process = self._process
        if process is None or process.returncode is not None or not self._pump or self._pump.done():
            if self._opening is None or self._opening.done():
                self._opening = asyncio.create_task(self._open())
                # Its error has been seen even when the reading that needed it was cancelled.
                self._opening.add_done_callback(lambda task: task.cancelled() or task.exception())
            # A cancelled reading must not leave a reader half open.
            await asyncio.shield(self._opening)

    def request(self) -> asyncio.Future[bytes]:
        """Ask for a frame produced from now on, as RGB pixels of the whole screen."""
        process = self._process
        if process is None or process.stdin is None or not self._pump or self._pump.done():
            raise RuntimeError("Capture interrupted")
        self._last = (self._last + 1) % 2**32
        waiting: asyncio.Future[bytes] = asyncio.get_running_loop().create_future()
        self._waiting[self._last] = waiting
        process.stdin.write(REPLY.pack(self._last))
        return waiting

    async def _shutdown(self) -> None:
        if self._opening and not self._opening.done():
            await asyncio.gather(self._opening, return_exceptions=True)
        process, self._process = self._process, None
        if process is None:
            return
        if process.stdin:
            process.stdin.close()
        # The pump goes on reading, so that a full pipe cannot hold the reader back.
        for end in (process.terminate, process.kill, None):
            try:
                await asyncio.wait_for(process.wait(), EXIT_TIMEOUT)
                break
            except TimeoutError:
                if end:
                    end()
        if self._pump:
            self._pump.cancel()
            await asyncio.gather(self._pump, return_exceptions=True)

    async def close(self) -> None:
        await finish_cleanup(self._shutdown())


class Capture:
    """What one session reads of the screen.

    The band is a key of TOP, "whole", or "custom" with an area. The area is
    [x, y, width, height] as fractions of the screen.
    With color, rgb holds the pixels of the frame that read() returned last.
    """

    def __init__(
        self,
        band: str,
        *,
        screen: Screen,
        area: Sequence[float] | None = None,
        color: bool = False,
    ) -> None:
        self._left, self._top, self._width, self._height = rectangle(band, area)
        self.rgb = b""
        self.tiles: list[Print] = []  # What tells whether the screen has changed.
        self._screen = screen
        self._color = color
        self._epoch = 0
        self._waiting: asyncio.Future[bytes] | None = None

    @property
    def size(self) -> tuple[int, int]:
        """Width and height in pixels of the frames that read() returns."""
        return self._width, self._height

    def _cropped(self, pixels: bytes) -> bytes:
        if self.size == (WIDTH, HEIGHT):
            return pixels
        row, stride = self._width * RGB_CHANNELS, WIDTH * RGB_CHANNELS
        first = self._top * stride + self._left * RGB_CHANNELS
        return b"".join(
            pixels[start : start + row]
            for start in range(first, first + self._height * stride, stride)
        )

    async def look(self) -> bytes:
        """The RGB pixels of the whole screen."""
        epoch = self._epoch
        await self._screen.open()
        if epoch != self._epoch:
            raise RuntimeError("Capture interrupted")
        self._waiting = self._screen.request()
        try:
            pixels = await self._waiting
        finally:
            self._waiting = None
        if epoch != self._epoch:
            raise RuntimeError("Capture interrupted")
        self.tiles = prints(pixels)
        return pixels

    async def read(self) -> bytes:
        pixels = self._cropped(await self.look())
        if self._color:
            self.rgb = pixels
        # Red and green together. Green alone would lose red text on a dark panel.
        return _header(*self.size) + mean(pixels[::RGB_CHANNELS], pixels[1::RGB_CHANNELS])

    async def pause(self) -> None:
        """Interrupt the reading in progress. The stream is already idle between readings."""
        self.rgb = b""
        self._epoch += 1
        if self._waiting and not self._waiting.done():
            self._waiting.set_exception(RuntimeError("Capture interrupted"))

    async def close(self) -> None:
        await self.pause()
