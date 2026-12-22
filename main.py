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
from translate_game.preferences import recall, remember
from translate_game.roles import Roles, connection
from translate_game.scene import Scene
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
        ids = {
            int(p.stem.split("-")[0])
            for p in (self.root / "glossary").glob("*-*.json")
            if p.stem.split("-")[0].isdigit() and len(p.stem) < 22
        }
        return {**self.assets.catalog(), "profiles": sorted(n for n in ids if valid_game(n))}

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

    async def profile(self, app: int, target: str, glossary: int | None = None) -> Status:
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
            identity = app if glossary is None else glossary
            if type(identity) is not int or (identity and not valid_game(identity)):
                return {}
            options = recall(self.root / "profiles" / str(app) / "options.json") if identity else {}
            if options:
                config["options"] = options
            return {
                "settings": config,
                "rules": self.glossary.read(identity, language) if identity else {},
            }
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
            "message": run.scene.message(message),
            "text": text if active else "",
            **(run.scene.info() if active else {}),
            **({"replace": run.band} if active and text and run.replace_until else {}),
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
            identity = config.get("glossary", app)
            if type(identity) is not int or (identity and not valid_game(identity)):
                raise ValueError("Profilo non valido")
            rules = self.glossary.read(identity, values["target"]) if identity else {}
            if "ai" in config and not isinstance(config["ai"], dict):
                raise ValueError
            roles = Roles(config.get("ai"), values["model"], TARGETS[values["target"]], rules)
            # No await between profile validation, glossary snapshot and starting.
            path = self.root / f"{app}.json"
            folder = self.root / "profiles" / str(app) if identity else None
            if folder:
                save_private(path, json.dumps(values))
                if "graphics" in config.get("ai", {}):
                    remember(folder / "options.json", config["ai"])

            def save(items: dict[str, str]) -> None:
                self.glossary.replace(identity, values["target"], items)

            scene = Scene(
                roles, folder / "styles.json" if folder else None, save if identity else None
            )
            self.running = Running(self.assets, session, values, roles, scene)
            return self._status()
        except (OSError, ValueError, KeyError, TypeError) as error:
            message = "Verifica gioco offline, installazione e impostazioni"
            if isinstance(error, OSError) and error.errno == errno.ENOSPC:
                message = "Spazio su disco insufficiente"
            return {"active": False, "message": message, "text": ""}

    async def analyze(self) -> bool:
        if (
            self.running
            and self.running.session.active
            and self.running.roles.graphics.model
            and self.running.roles.display != "classic"
        ):
            self.running.scene.styles.request()
            return True
        return False

    async def correct(self, layout: str, regions: list[Status]) -> bool:
        if (
            self.running
            and self.running.session.active
            and self.running.scene.styles.layout == layout
        ):
            try:
                self.running.scene.styles.replace(regions)
                return True
            except (ValueError, OSError):
                pass
        return False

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
