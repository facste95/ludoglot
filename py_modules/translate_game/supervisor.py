"""Manage a live session independently of the Decky RPC adapter."""

import asyncio
import errno
import time
from threading import Event
from typing import Any

from .assets import Assets, Paths
from .capture import HEADER, TOP, Capture
from .catalog import validate
from .live import recognize
from .region import geometry, picture
from .roles import Roles
from .scene import Scene
from .session import Session

HEARTBEAT_LIMIT = 2.0
FRAME_TIMEOUT = 8.0
DEFAULTS: dict[str, Any] = {
    "source": "en",
    "target": "it",
    "model": "hy-mt3",
    "band": "bottom",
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
    if band not in TOP or values["position"] not in ("top", "bottom"):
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
        self.capture = (
            Capture(self.band, color=True)
            if roles.graphics.model and roles.display != "classic"
            else Capture(self.band)
        )
        self.live = scene.live
        self.ready = False
        self.enabled = asyncio.Event()
        self.cancel = Event()
        self.last = time.monotonic()
        self.warning = ""
        self.message = "Verifica dei file…"
        self.worker = asyncio.create_task(self.run())
        self.watchdog = asyncio.create_task(self.watch())
        self.closing: asyncio.Task[None] | None = None

    async def run(self) -> None:
        failure = "Installa o ripara i file locali"
        try:
            paths = await self.scene.prepare(self.assets, self.cancel)
            self.message = "Caricamento del modello…"
            failure = "Caricamento non riuscito. Controlla il modello."
            await self.roles.start(paths)
            self.ready = True
            failure = "Lettura interrotta. Verifica Gamescope, GStreamer e OCR."
            await self.loop(paths)
        except (RuntimeError, OSError, ValueError) as error:
            if isinstance(error, OSError) and error.errno == errno.ENOSPC:
                failure = "Spazio su disco insufficiente"
            self.finish(f"{failure} ({type(error).__name__})")

    async def loop(self, paths: Paths) -> None:
        timing = self.roles.timing.get("ocr")
        next_read = 0.0
        while self.session.active:
            await self.enabled.wait()
            if timing:
                await asyncio.sleep(max(0, next_read - time.monotonic()))
                next_read = time.monotonic() + timing[0] / 1000
            # A second heartbeat may have opened a menu before this task resumed.
            if not self.enabled.is_set():
                continue
            generation = self.session.generation
            try:
                async with asyncio.timeout(FRAME_TIMEOUT):
                    frame = await self.capture.read()
                if generation != self.session.generation:
                    continue
                if timing:
                    line = await recognize(paths.ocr, paths.data, frame, timeout=timing[1])
                else:
                    line = await recognize(paths.ocr, paths.data, frame)
            except RuntimeError:
                if generation != self.session.generation:
                    continue
                raise
            if generation == self.session.generation:
                try:
                    box = (
                        geometry(frame[len(HEADER) :])
                        if self.roles.display != "classic" and line
                        else []
                    )
                    self.scene.frame(self.band, box, lambda: picture(self.capture.rgb))
                    self.live.feed(line)
                    self.warning = ""
                except ValueError:
                    self.warning = "Troppo testo nella fascia selezionata"

    async def watch(self) -> None:
        while self.session.active:
            remaining = HEARTBEAT_LIMIT - (time.monotonic() - self.last)
            if remaining <= 0:
                self.finish("Connessione a Decky interrotta")
                return
            await asyncio.sleep(remaining)

    async def beat(self, app: int | None, hidden: bool) -> str:
        now = time.monotonic()
        if now - self.last >= HEARTBEAT_LIMIT:
            self.finish("Connessione a Decky interrotta")
            return ""
        self.last = now
        if self.session.update(app, hidden, self.ready, now):
            self.enabled.set()
            self.message = "Traduzione attiva"
            try:
                return self.live.text
            except RuntimeError:
                self.finish("Traduzione interrotta. Verifica provider, modello o connessione.")
        elif not self.session.active:
            self.finish("Gioco cambiato")
        elif self.ready:
            self.message = (
                "Chiudi i menu Steam" if hidden is not False else "Attesa prima di leggere…"
            )
            if self.enabled.is_set():
                self.enabled.clear()
                # Stop the in-flight translator as well as the optional summary.
                self.scene.pause()
                try:
                    await self.capture.pause()
                except (RuntimeError, OSError):
                    self.finish("Cattura interrotta")
        return ""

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
