"""Decky RPC adapter and lifetime of a single offline game session."""

import asyncio
import errno
import json
import os
import time
from pathlib import Path
from threading import Event
from typing import Any

from translate_game.assets import Assets, Paths
from translate_game.capture import TOP, Capture
from translate_game.catalog import TARGETS, validate
from translate_game.glossary import Glossary, render
from translate_game.live import Live, recognize
from translate_game.runtime import LocalRuntime
from translate_game.session import Session, valid_game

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
        self, assets: Assets, session: Session, config: Status, rules: dict[str, str]
    ) -> None:
        self.session = session
        self.assets = assets
        self.config = config
        self.rules = rules
        self.capture = Capture(config["band"])
        self.runtime: LocalRuntime | None = None
        self.live = Live(self.translate)
        self.ready = False
        self.enabled = asyncio.Event()
        self.cancel = Event()
        self.last = time.monotonic()
        self.message = "Verifica dei file…"
        self.worker = asyncio.create_task(self.run())
        self.watchdog = asyncio.create_task(self.watch())
        self.closing: asyncio.Task[None] | None = None

    async def translate(self, text: str) -> str:
        runtime = self.runtime
        if not runtime:
            raise RuntimeError("Modello non disponibile")
        return await render(
            text,
            self.rules,
            lambda line, hints: runtime.translate(line, TARGETS[self.config["target"]], hints),
        )

    async def run(self) -> None:
        failure = "Installa o ripara i file locali"
        try:
            model = self.config["model"]
            paths = await self.assets.prepare(model, self.cancel)
            self.message = "Caricamento del modello…"
            failure = "Caricamento non riuscito. Controlla il modello."
            self.runtime = LocalRuntime(paths.server, paths.model, model)
            await self.runtime.start()
            self.ready = True
            failure = "Lettura interrotta. Verifica Gamescope, GStreamer e OCR."
            await self.loop(paths)
        except (RuntimeError, OSError, ValueError) as error:
            if isinstance(error, OSError) and error.errno == errno.ENOSPC:
                failure = "Spazio su disco insufficiente"
            self.finish(f"{failure} ({type(error).__name__})")

    async def loop(self, paths: Paths) -> None:
        while self.session.active:
            await self.enabled.wait()
            # A second heartbeat may have opened a menu before this task resumed.
            if not self.enabled.is_set():
                continue
            generation = self.session.generation
            try:
                async with asyncio.timeout(FRAME_TIMEOUT):
                    frame = await self.capture.read()
                if generation != self.session.generation:
                    continue
                line = await recognize(paths.ocr, paths.data, frame)
            except RuntimeError:
                if generation != self.session.generation:
                    continue
                raise
            if generation == self.session.generation:
                try:
                    self.live.feed(line)
                except ValueError:
                    self.message = "Troppo testo nella fascia selezionata"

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
                self.finish("Traduzione interrotta. Riavvia il modello.")
        elif not self.session.active:
            self.finish("Gioco cambiato")
        elif self.ready:
            self.message = (
                "Chiudi i menu Steam" if hidden is not False else "Attesa prima di leggere…"
            )
            if self.enabled.is_set():
                self.enabled.clear()
                self.live.reset()
                try:
                    await self.capture.pause()
                except (RuntimeError, OSError):
                    self.finish("Cattura interrotta")
        return ""

    def finish(self, message: str) -> asyncio.Task[None]:
        if not self.closing:
            self.session.stop()
            self.enabled.clear()
            self.live.reset()
            self.cancel.set()
            self.message = message
            self.closing = asyncio.create_task(self.release())
        return self.closing

    async def release(self) -> None:
        self.watchdog.cancel()
        self.worker.cancel()
        await asyncio.gather(self.watchdog, self.worker, return_exceptions=True)
        try:
            await self.live.close()
            await self.capture.close()
        finally:
            if self.runtime:
                await self.runtime.close()


class Plugin:
    def __init__(self) -> None:
        self.running: Running | None = None
        self.ready = False

    async def _main(self) -> None:
        folder = os.environ.get("DECKY_PLUGIN_SETTINGS_DIR")
        if not folder or self.ready:
            return
        self.root = Path(folder)
        self.root.mkdir(parents=True, exist_ok=True)
        self.assets = Assets(Path(os.getenv("DECKY_PLUGIN_RUNTIME_DIR", folder)) / "assets")
        self.glossary = Glossary(self.root / "glossary")
        self.ready = True

    async def available(self) -> bool:
        return self.ready

    async def catalog(self) -> Status:
        if not self.ready:
            raise RuntimeError("Servizio non disponibile")
        return self.assets.catalog()

    def _occupied(self) -> bool:
        return bool(self.running and (not self.running.closing or not self.running.closing.done()))

    async def install(self, model: str) -> bool:
        if not self.ready or self._occupied():
            return False
        try:
            self.assets.install(model)
            return True
        except (RuntimeError, ValueError):
            return False

    async def cancel_install(self) -> bool:
        if not self.ready:
            return False
        self.assets.cancel()
        return True

    async def profile(self, app: int, target: str) -> Status:
        if not self.ready or not valid_game(app):
            return {}
        try:
            path = self.root / f"{app}.json"
            config = settings(json.loads(path.read_text())) if path.exists() else DEFAULTS.copy()
        except (ValueError, TypeError, KeyError):
            config = DEFAULTS.copy()
        except OSError:
            return {}
        try:
            language = config["target"] if target == "" else target
            return {"settings": config, "rules": self.glossary.read(app, language)}
        except (OSError, ValueError, TypeError, KeyError):
            return {}

    async def save_rules(self, app: int, target: str, rules: dict[str, str]) -> bool:
        if not self.ready or self._occupied():
            return False
        try:
            self.glossary.replace(app, target, rules)
            return True
        except (OSError, ValueError):
            return False

    def _status(self, text: str = "") -> Status:
        run = self.running
        active = bool(run and run.session.active)
        return {
            "active": active,
            "message": run.message if run else "",
            "text": text if active else "",
        }

    async def start(self, app: int, offline: bool, config: Status) -> Status:
        if self._occupied():
            if self.running and self.running.closing:
                return {
                    "active": False,
                    "message": "Arresto in corso. Riprova tra poco.",
                    "text": "",
                }
            return self._status()
        try:
            if not self.ready or self.assets.catalog()["busy"]:
                raise ValueError
            values = settings(config)
            session = Session()
            session.start(app, offline, values["delay"], time.monotonic())
            rules = self.glossary.read(app, values["target"])
            # No await between profile validation, glossary snapshot and starting.
            path = self.root / f"{app}.json"
            partial = path.with_suffix(".part")
            partial.unlink(missing_ok=True)
            partial.touch(mode=0o600, exist_ok=False)
            partial.write_text(json.dumps(values))
            partial.replace(path)
            self.running = Running(self.assets, session, values, rules)
            return self._status()
        except (OSError, ValueError, KeyError, TypeError):
            return {
                "active": False,
                "message": "Verifica gioco offline, installazione e impostazioni",
                "text": "",
            }

    async def heartbeat(self, app: int | None, hidden: bool) -> Status:
        run = self.running
        if run and run.session.active:
            text = await run.beat(app, hidden)
            if self.running is run and not run.session.active:
                await self.stop()
            return self._status(text if self.running is run else "")
        if run and run.closing:
            await asyncio.shield(run.closing)
        return self._status()

    async def stop(self) -> None:
        if self.running:
            await asyncio.shield(self.running.finish("Traduzione fermata"))

    async def _unload(self) -> None:
        if not self.ready:
            return
        self.ready = False
        await self.stop()
        await self.assets.close()
