"""Decky RPC adapter and lifetime of a single offline game session."""

import asyncio
import errno
import json
import os
import time
from pathlib import Path

from translate_game.assets import Assets
from translate_game.catalog import TARGETS
from translate_game.glossary import Glossary
from translate_game.roles import Roles, connection
from translate_game.session import Session, valid_game
from translate_game.storage import save_private
from translate_game.supervisor import DEFAULTS, Running, Status, settings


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

    async def list_models(self, choice: dict[str, str]) -> list[str]:
        if not self.ready:
            return []
        try:
            async with asyncio.timeout(18):
                return await connection(choice).models()
        except (RuntimeError, ValueError, TypeError, OSError):
            raise RuntimeError("Elenco dei modelli non disponibile") from None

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
        if not run:
            return {"active": False, "message": "", "text": ""}
        active = run.session.active
        message = run.message
        if active and run.roles.warning:
            message = f"{run.roles.warning} · {message}"
        if active and run.warning:
            message = f"{run.warning} · {message}"
        return {
            "active": active,
            "message": message,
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
            if "ai" in config and not isinstance(config["ai"], dict):
                raise ValueError
            roles = Roles(config.get("ai"), values["model"], TARGETS[values["target"]], rules)
            # No await between profile validation, glossary snapshot and starting.
            path = self.root / f"{app}.json"
            save_private(path, json.dumps(values))
            self.running = Running(self.assets, session, values, roles)
            return self._status()
        except (OSError, ValueError, KeyError, TypeError) as error:
            message = "Verifica gioco offline, installazione e impostazioni"
            if isinstance(error, OSError) and error.errno == errno.ENOSPC:
                message = "Spazio su disco insufficiente"
            return {"active": False, "message": message, "text": ""}

    async def heartbeat(self, app: int | None, hidden: bool) -> Status:
        run = self.running
        if run and run.session.active:
            text = await run.beat(app, hidden)
            return self._status(text if self.running is run else "")
        return self._status()

    async def stop(self) -> None:
        if self.running:
            await asyncio.shield(self.running.finish("Traduzione fermata"))

    async def _unload(self) -> None:
        if not self.ready:
            return
        self.ready = False
        try:
            await self.stop()
        finally:
            await self.assets.close()
