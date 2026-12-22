"""SteamOS adapter. Only connect to Gamescope, never a default video input."""

import asyncio
import json
import os
import signal
from asyncio.subprocess import DEVNULL, PIPE, Process
from typing import Any

WIDTH, HEIGHT = 1280, 800
BAND_HEIGHT = 240
TOP = {"top": 0, "middle": 280, "bottom": 560}
HEADER = f"P5\n{WIDTH} {BAND_HEIGHT}\n255\n".encode()
FRAME_BYTES = WIDTH * BAND_HEIGHT
RGB_BYTES = FRAME_BYTES * 3
EXIT_TIMEOUT = 1.5
PROBE_TIMEOUT = 3
RESUME_DISCARD_FRAMES = 2


def gamescope_serial(nodes: list[dict[str, Any]]) -> str:
    if not isinstance(nodes, list):
        raise RuntimeError("Risposta PipeWire illeggibile")  # noqa: TRY004 - external command failure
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
        raise RuntimeError("Serve una sola sorgente video Gamescope")
    serial = sources[0]
    if type(serial) is not int or serial <= 0:
        raise RuntimeError("Sorgente Gamescope non valida")
    return str(serial)


def child_env() -> dict[str, str]:
    # The loader injects its own library paths. Never forward them to system binaries.
    return {"PATH": "/usr/bin:/bin", "XDG_RUNTIME_DIR": f"/run/user/{os.getuid()}"}


async def terminate(process: Process) -> None:
    if process.returncode is not None:
        return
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
        raise RuntimeError("Verifica pw-dump e PipeWire") from exc


async def _probe() -> str:
    proc = await asyncio.create_subprocess_exec(
        "/usr/bin/pw-dump", stdout=PIPE, stderr=DEVNULL, env=child_env()
    )
    try:
        data, _ = await asyncio.wait_for(proc.communicate(), PROBE_TIMEOUT)
        if proc.returncode:
            raise RuntimeError("PipeWire non disponibile")
        try:
            return gamescope_serial(json.loads(data))
        except (TypeError, ValueError) as exc:
            raise RuntimeError("Risposta PipeWire illeggibile") from exc
    finally:
        await terminate(proc)


class Capture:
    """One reader per session. Pausing keeps the PipeWire client connected.

    With color, rgb holds the pixels of the frame that read() returned last.
    """

    def __init__(self, band: str, *, color: bool = False) -> None:
        if band not in TOP:
            raise ValueError("Area non valida")
        self.rgb = b""
        self._color = color
        self._frame_bytes = RGB_BYTES if color else FRAME_BYTES
        self._top = TOP[band]
        self._process: Process | None = None
        self._paused = False
        self._lock = asyncio.Lock()
        self._pump: asyncio.Task[None] | None = None
        self._available = asyncio.Event()
        self._latest: bytes | None = None
        self._skip = 0

    async def _open(self) -> Process:
        serial = await _source()
        bottom = HEIGHT - self._top - BAND_HEIGHT
        pixel_format = "RGB" if self._color else "GRAY8"
        pipeline = (
            f"pipewiresrc target-object={serial} keepalive-time=250 do-timestamp=true "
            "stream-properties=p,node.dont-fallback=(string)true ! videorate drop-only=true ! video/x-raw,framerate=4/1 "
            "! videoscale add-borders=false ! videoconvert "
            f"! video/x-raw,format={pixel_format},width={WIDTH},height={HEIGHT},pixel-aspect-ratio=1/1 "
            f"! videocrop top={self._top} bottom={bottom} "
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
                    raise RuntimeError("Avvio GStreamer non riuscito") from exc
                if self._process.stdout is None:
                    raise RuntimeError("Flusso video assente")
                self._available.clear()
                self._pump = asyncio.create_task(self._drain(self._process.stdout))
            if self._process.returncode is not None or self._pump is None or self._pump.done():
                raise RuntimeError("Cattura interrotta")
            if self._paused:
                # A partially written frame can finish after SIGCONT. Also discard
                # any in-flight conversion instead of waiting for a gap in input.
                self._skip = RESUME_DISCARD_FRAMES
                self._paused = False
                self._available.clear()
                try:
                    self._process.send_signal(signal.SIGCONT)
                except ProcessLookupError as exc:
                    raise RuntimeError("Cattura interrotta") from exc
        await self._available.wait()
        if self._latest is None or self._paused:
            raise RuntimeError("Cattura interrotta")
        self._available.clear()
        pixels, self._latest = self._latest, None
        if self._color:
            self.rgb = pixels
            pixels = pixels[1::3]  # Green carries most of the luminance.
        return HEADER + pixels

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
        shutdown = asyncio.create_task(self._shutdown())
        cancelled = False
        while not shutdown.done():
            try:
                await asyncio.shield(shutdown)
            except asyncio.CancelledError:
                cancelled = True
        shutdown.result()
        if cancelled:
            raise asyncio.CancelledError
