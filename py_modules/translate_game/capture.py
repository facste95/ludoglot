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


def gamescope_serial(nodes: list[dict[str, Any]]) -> str:
    sources = []
    for node in nodes:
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
        await asyncio.wait_for(process.communicate(), timeout=1.5)
    except TimeoutError:
        if process.returncode is None:
            process.kill()
        await process.communicate()
    except ProcessLookupError:
        await process.wait()


async def _source() -> str:
    proc = await asyncio.create_subprocess_exec(
        "/usr/bin/pw-dump", stdout=PIPE, stderr=DEVNULL, env=child_env()
    )
    try:
        data, _ = await asyncio.wait_for(proc.communicate(), 3)
        if proc.returncode:
            raise RuntimeError("PipeWire non disponibile")
        return gamescope_serial(json.loads(data))
    finally:
        await terminate(proc)


class Capture:
    """One reader per session. Pausing keeps the PipeWire client connected."""

    def __init__(self, band: str) -> None:
        if band not in TOP:
            raise ValueError("Area non valida")
        self._top = TOP[band]
        self._process: Process | None = None
        self._paused = False
        self._lock = asyncio.Lock()

    async def _open(self) -> Process:
        serial = await _source()
        bottom = HEIGHT - self._top - BAND_HEIGHT
        pipeline = (
            f"pipewiresrc target-object={serial} keepalive-time=250 do-timestamp=true "
            "! videorate max-rate=4 drop-only=true "
            "! videoscale add-borders=false ! videoconvert "
            f"! video/x-raw,format=GRAY8,width={WIDTH},height={HEIGHT},pixel-aspect-ratio=1/1 "
            f"! videocrop top={self._top} bottom={bottom} "
            "! fdsink fd=1 sync=false"
        )
        return await asyncio.create_subprocess_exec(
            "/usr/bin/gst-launch-1.0",
            "-q",
            *pipeline.split(),
            env=child_env(),
            stdout=PIPE,
            stderr=DEVNULL,
            limit=FRAME_BYTES,
        )

    async def read(self) -> bytes:
        async with self._lock:
            if self._process is None:
                self._process = await self._open()
            proc = self._process
            if proc.stdout is None:
                raise RuntimeError("Flusso video assente")
            if self._paused:
                proc.send_signal(signal.SIGCONT)
                self._paused = False
                # Discard data already queued in the process, pipe and reader.
                while True:
                    try:
                        await asyncio.wait_for(proc.stdout.readexactly(FRAME_BYTES), 0.08)
                    except TimeoutError:
                        break
        pixels = await proc.stdout.readexactly(FRAME_BYTES)
        return HEADER + pixels

    async def pause(self) -> None:
        async with self._lock:
            if self._process and self._process.returncode is None and not self._paused:
                self._process.send_signal(signal.SIGSTOP)
                self._paused = True

    async def close(self) -> None:
        async with self._lock:
            proc, self._process = self._process, None
            if proc is not None:
                if self._paused and proc.returncode is None:
                    proc.send_signal(signal.SIGCONT)
                self._paused = False
                await terminate(proc)
