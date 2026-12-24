"""SteamOS adapter. Only connect to Gamescope, never a default video input."""

import asyncio
import json
import os
import signal
from asyncio.subprocess import DEVNULL, PIPE, Process
from collections.abc import Coroutine, Sequence
from typing import Any

from .ocr_image import mean

WIDTH, HEIGHT = 1280, 800
BAND_HEIGHT = 240
TOP = {"top": 0, "middle": 280, "bottom": 560}
FRAME_BYTES = WIDTH * BAND_HEIGHT
RGB_CHANNELS = 3
ROW_ALIGNMENT = 4  # GStreamer pads the rows of raw video to a multiple of this many bytes.
EXIT_TIMEOUT = 1.5
PROBE_TIMEOUT = 3
RESUME_DISCARD_FRAMES = 2
RATE = 4  # Frames per second of a continuous reading.
MANUAL_RATE = 12  # A one-shot reading waits for the discarded frames, so they must be short.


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


class Capture:
    """One reader per session. Pausing keeps the PipeWire client connected.

    The band is a key of TOP, "whole", or "custom" with an area. The area is
    [x, y, width, height] as fractions of the screen.
    With color, rgb holds the pixels of the frame that read() returned last.
    """

    def __init__(
        self,
        band: str,
        *,
        area: Sequence[float] | None = None,
        color: bool = False,
        rate: int = RATE,
    ) -> None:
        self._left, self._top, self._width, self._height = rectangle(band, area)
        self.rgb = b""
        self._color = color
        self._rate = rate
        self._row_bytes = self._width * (RGB_CHANNELS if color else 1)
        self._stride = -(-self._row_bytes // ROW_ALIGNMENT) * ROW_ALIGNMENT
        self._frame_bytes = self._stride * self._height
        self._process: Process | None = None
        self._paused = False
        self._lock = asyncio.Lock()
        self._pump: asyncio.Task[None] | None = None
        self._available = asyncio.Event()
        self._latest: bytes | None = None
        self._skip = 0

    @property
    def size(self) -> tuple[int, int]:
        """Width and height in pixels of the frames that read() returns."""
        return self._width, self._height

    def _unpadded(self, pixels: bytes) -> bytes:
        if self._stride == self._row_bytes:
            return pixels
        return b"".join(
            pixels[start : start + self._row_bytes]
            for start in range(0, self._frame_bytes, self._stride)
        )

    async def _open(self) -> Process:
        serial = await _source()
        right = WIDTH - self._left - self._width
        bottom = HEIGHT - self._top - self._height
        pixel_format = "RGB" if self._color else "GRAY8"
        pipeline = (
            f"pipewiresrc target-object={serial} keepalive-time=250 do-timestamp=true "
            "stream-properties=p,node.dont-fallback=(string)true "
            f"! videorate drop-only=true ! video/x-raw,framerate={self._rate}/1 "
            "! videoscale add-borders=false ! videoconvert "
            f"! video/x-raw,format={pixel_format},width={WIDTH},height={HEIGHT},pixel-aspect-ratio=1/1 "
            f"! videocrop left={self._left} right={right} top={self._top} bottom={bottom} "
            "! fdsink fd=1 sync=false"
        )
        return await asyncio.create_subprocess_exec(
            "/usr/bin/setpriv",
            "--pdeathsig",
            "KILL",
            "/usr/bin/gst-launch-1.0",
            "-q",
            *pipeline.split(),
            env=child_env(),
            stdout=PIPE,
            stderr=DEVNULL,
            limit=self._frame_bytes,
        )

    async def _drain(self, stream: asyncio.StreamReader) -> None:
        # Keep draining while OCR works. Store only the newest complete frame.
        try:
            while True:
                pixels = await stream.readexactly(self._frame_bytes)
                if self._paused:
                    continue
                if self._skip:
                    self._skip -= 1
                    continue
                self._latest = pixels
                self._available.set()
        except (asyncio.IncompleteReadError, OSError):
            self._latest = None
        finally:
            self._available.set()

    async def read(self) -> bytes:
        async with self._lock:
            if self._process is None:
                try:
                    self._process = await self._open()
                except OSError as exc:
                    raise RuntimeError("Could not start GStreamer") from exc
                if self._process.stdout is None:
                    raise RuntimeError("No video stream")
                self._available.clear()
                self._pump = asyncio.create_task(self._drain(self._process.stdout))
            if self._process.returncode is not None or self._pump is None or self._pump.done():
                raise RuntimeError("Capture interrupted")
            if self._paused:
                # A partially written frame can finish after SIGCONT. Also discard
                # any in-flight conversion instead of waiting for a gap in input.
                self._skip = RESUME_DISCARD_FRAMES
                self._paused = False
                self._available.clear()
                try:
                    self._process.send_signal(signal.SIGCONT)
                except ProcessLookupError as exc:
                    raise RuntimeError("Capture interrupted") from exc
        await self._available.wait()
        if self._latest is None or self._paused:
            raise RuntimeError("Capture interrupted")
        self._available.clear()
        pixels, self._latest = self._unpadded(self._latest), None
        if self._color:
            self.rgb = pixels
            # Red and green together. Green alone would lose red text on a dark panel.
            pixels = mean(pixels[::RGB_CHANNELS], pixels[1::RGB_CHANNELS])
        return _header(*self.size) + pixels

    async def pause(self) -> None:
        async with self._lock:
            self.rgb = b""
            if self._process and self._process.returncode is None and not self._paused:
                self._process.send_signal(signal.SIGSTOP)
                self._paused = True
                self._latest = None
                self._available.set()

    async def _shutdown(self) -> None:
        async with self._lock:
            proc = self._process
            if proc is None:
                return
            if self._pump:
                self._pump.cancel()
                await asyncio.gather(self._pump, return_exceptions=True)
            self._latest = None
            self.rgb = b""
            self._available.set()
            try:
                if self._paused and proc.returncode is None:
                    proc.send_signal(signal.SIGCONT)
            finally:
                await terminate(proc)
                self._paused = False
                self._process = None

    async def close(self) -> None:
        await finish_cleanup(self._shutdown())
