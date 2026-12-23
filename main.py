"""Decky RPC adapter and lifetime of a single offline game session."""

import asyncio
import errno
import json
import os
import time
from functools import partial
from pathlib import Path

from translate_game.assets import Assets
from translate_game.catalog import TARGETS
from translate_game.cli import Cli, CliError
from translate_game.glossary import Glossary
from translate_game.preferences import recall, remember
from translate_game.roles import Roles, connection
from translate_game.scene import Scene
from translate_game.session import Session, valid_game
from translate_game.storage import save_private
from translate_game.styles import save_styles, style_profile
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
            raise RuntimeError("Service unavailable")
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
            raise RuntimeError("Model list unavailable") from None

    async def install(self, model: str) -> bool:
        if not self.ready or self._occupied():
            return False
        try:
            self.assets.install(model)
            return True
        except (RuntimeError, ValueError):
            return False

    async def uninstall(self, model: str) -> bool:
        if not self.ready or self._occupied():
            return False
        try:
            self.assets.uninstall(model)
            return True
        except (ValueError, RuntimeError, OSError):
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
            if config["band"] != "custom":
                config["band"] = "whole"
            language = config["target"] if target == "" else target
            identity = app if glossary is None else glossary
            if type(identity) is not int or (identity and not valid_game(identity)):
                return {}
            folder = self.root / "profiles" / str(app) if identity else None
            options = recall(folder / "options.json" if folder else None)
            if options:
                config["options"] = options
            entries = self.glossary.profile(identity, language) if identity else {"rules": {}}
            return {"settings": config, **entries, **style_profile(folder)}
        except (OSError, ValueError, TypeError, KeyError):
            return {}

    async def save_styles(
        self, app: int, layout: str, regions: list[Status], previous: list[Status] | None = None
    ) -> bool:
        if not self.ready or self._occupied() or not valid_game(app):
            return False
        try:
            save_styles(self.root / "profiles" / str(app), layout, regions, previous)
            return True
        except (ValueError, OSError):
            return False

    async def save_rules(
        self, app: int, target: str, rules: dict[str, str], automatic: list[str] | None = None
    ) -> bool:
        if not self.ready or self._occupied():
            return False
        try:
            self.glossary.replace(app, target, rules, automatic)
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
        try:
            info = run.scene.info() if active else {}
        except CliError as error:
            run.finish(str(error))
            return {"active": False, "message": run.message, "text": ""}
        if run.full and not run.replace_until and not (run.manual and run.scanned):
            info.pop("blocks", None)
        return {
            "active": active,
            "message": run.scene.message(message),
            "text": text if active else "",
            **info,
            **({"canSnap": run.can_snap} if active and run.manual else {}),
            **({"replace": run.band} if active and text and run.replace_until else {}),
        }

    async def start(self, app: int, offline: bool, config: Status) -> Status:
        if self._occupied():
            if self.running and self.running.closing:
                return {
                    "active": False,
                    "message": "Stopping. Try again in a moment.",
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
                raise ValueError("Invalid profile")
            rules = self.glossary.read(identity, values["target"]) if identity else {}
            if "ai" in config and not isinstance(config["ai"], dict):
                raise ValueError
            roles = Roles(config.get("ai"), values["model"], TARGETS[values["target"]], rules)
            if isinstance(roles.translation.remote, Cli):
                roles.translation.remote.check_installed()
            # No await between profile validation, glossary snapshot and starting.
            path = self.root / f"{app}.json"
            folder = self.root / "profiles" / str(app) if identity else None
            if folder:
                save_private(path, json.dumps(values))
                if "graphics" in config.get("ai", {}):
                    preferences = config["ai"]
                    if preferences.get("linked") and isinstance(config.get("options"), dict):
                        preferences = {**config["options"], "linked": True}
                    remember(folder / "options.json", preferences)

            scene = Scene(
                roles,
                folder / "styles.json" if folder else None,
                partial(self.glossary.learn, identity, values["target"]) if identity else None,
            )
            self.running = Running(self.assets, session, values, roles, scene)
            return self._status()
        except CliError as error:
            return {"active": False, "message": str(error), "text": ""}
        except (OSError, ValueError, KeyError, TypeError) as error:
            message = "Check the offline game, installation and settings"
            if isinstance(error, OSError) and error.errno == errno.ENOSPC:
                message = "Not enough disk space"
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

    async def correct(
        self, layout: str, regions: list[Status], previous: list[Status] | None = None
    ) -> bool:
        if (
            self.running
            and self.running.session.active
            and self.running.scene.styles.layout == layout
        ):
            try:
                self.running.scene.styles.replace(regions, previous)
                return True
            except (ValueError, OSError):
                pass
        return False

    async def heartbeat(
        self, app: int | None, hidden: bool, clear: bool = False, snapshot: bool = False
    ) -> Status:
        run = self.running
        if run and run.session.active:
            text = await run.beat(app, hidden, clear, snapshot)
            return self._status(text if self.running is run else "")
        return self._status()

    async def stop(self) -> None:
        if self.running:
            await asyncio.shield(self.running.finish("Translation stopped"))

    async def _unload(self) -> None:
        if not self.ready:
            return
        self.ready = False
        try:
            await self.stop()
        finally:
            await self.assets.close()
