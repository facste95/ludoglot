"""Decky RPC adapter and lifetime of a single offline game session."""

import asyncio
import base64
import errno
import json
import os
import sqlite3
import time
from functools import partial
from pathlib import Path
from typing import Any

from translate_game.accounts import Account, load_accounts, save_account
from translate_game.assets import Assets
from translate_game.capture import Screen
from translate_game.catalog import TARGETS
from translate_game.cli import Cli, CliError
from translate_game.devices import Devices
from translate_game.glossary import Entries, Glossary
from translate_game.ocr_image import png
from translate_game.pad import pads
from translate_game.preferences import recall, remember
from translate_game.roles import Roles, connection
from translate_game.scene import Scene
from translate_game.screen_reader import HEIGHT, WIDTH
from translate_game.session import Session, valid_game
from translate_game.storage import save_private
from translate_game.supervisor import DEFAULTS, Running, Status, listen, settings
from translate_game.translation_cache import attach, configure

# The panel asks five times a second. A menu stops it, and the buttons pressed there do not count.
LISTEN_SECONDS = 0.6


class Plugin:
    def __init__(self) -> None:
        self.running: Running | None = None
        self.screen = Screen()
        self.recorder = Devices()
        self.waiting: Devices | None = None  # For the shortcut that opens the panel.
        self.idle: asyncio.TimerHandle | None = None
        self.expiry: asyncio.TimerHandle | None = None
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
            if p.stem.split("-")[0].isdecimal() and len(p.stem) < 22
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

    async def accounts(self) -> dict[str, Account]:
        if not self.ready:
            raise RuntimeError("Service unavailable")
        return load_accounts(self.root / "accounts.json")

    async def save_account(self, service: str, token: str, base: str) -> bool:
        if not self.ready:
            return False
        try:
            save_account(self.root / "accounts.json", service, {"token": token, "base": base})
            return True
        except (OSError, ValueError, TypeError):
            return False

    async def cache(self, app: int, limit: int | None = None, clear: bool = False) -> Status:
        """The translations kept between the sessions of a game. No limit only reads them."""
        changes = limit is not None or clear
        if not self.ready or not valid_game(app) or (changes and self._occupied()):
            return {}
        try:
            return dict(configure(self._folder(app), limit, clear=clear is True))
        except (OSError, ValueError, sqlite3.Error):
            return {}

    def _folder(self, app: int) -> Path:
        return self.root / "profiles" / str(app)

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
            # Small letters over a drawn background are common on the screen of the Deck.
            new = {**DEFAULTS, "enhancedOCR": True}
            config = settings(json.loads(path.read_text())) if path.exists() else new
        except (ValueError, TypeError, KeyError, RecursionError):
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
            folder = self._folder(app) if identity else None
            options = recall(folder / "options.json" if folder else None)
            if options:
                config["options"] = options
            entries = self.glossary.profile(identity, language) if identity else {"rules": {}}
            return {"settings": config, **entries}
        except (OSError, ValueError, TypeError, KeyError):
            return {}

    async def input_devices(self) -> list[str]:
        if not self.ready or self._occupied():
            return []
        devices = Devices()
        try:
            devices.scan()
            return devices.names
        finally:
            devices.close()

    def _end_recording(self) -> None:
        self.recorder.close()
        if self.expiry:
            self.expiry.cancel()
            self.expiry = None

    async def record_shortcut(self, action: str) -> list[int] | None:
        """Only return a completed chord, and only during an explicit recording."""
        if action == "begin" and self.ready and not self._occupied():
            self._end_recording()
            self.recorder.scan()
            self.expiry = asyncio.get_running_loop().call_later(10, self._end_recording)
            return None
        if action == "poll" and self.expiry:
            result = self.recorder.record()
            if result is None:
                return None
            self._end_recording()
            return result
        self._end_recording()
        return []

    def _stop_waiting(self) -> None:
        if self.idle:
            self.idle.cancel()
            self.idle = None
        if self.waiting:
            self.waiting.close()
            self.waiting = None

    async def opening(self, chosen: Any, extra: Any = None) -> bool:
        """Whether the shortcut was pressed since the last call. Listening ends without calls."""
        if not self.ready or self._occupied():
            return False
        try:
            shortcuts = listen({"open": chosen}, {"open": extra} if extra else {})
        except ValueError:
            return False
        if self.idle:
            self.idle.cancel()
        if self.waiting is None:
            self.waiting = Devices(pads=pads)
        self.idle = asyncio.get_running_loop().call_later(LISTEN_SECONDS, self._stop_waiting)
        self.waiting.refresh()
        return bool(self.waiting.poll(shortcuts, count=False).actions)

    async def picture(self, app: int) -> str:
        """The game as it is now, to choose an area on it. It stays on this console."""
        if not self.ready or not valid_game(app) or self._occupied():
            return ""
        try:
            async with asyncio.timeout(8):
                await self.screen.open()
                pixels = await self.screen.request()
            image = await asyncio.to_thread(png, pixels, WIDTH, HEIGHT)
        except (RuntimeError, OSError):
            return ""
        return "data:image/png;base64," + base64.b64encode(image).decode()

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
            return {"active": False, "suspended": False, "message": "", "text": ""}
        active = run.session.active
        message = "Translation hidden" if active and run.suspended else run.message
        if active and run.roles.warning:
            message = f"{run.roles.warning} · {message}"
        if active and run.warning:
            message = f"{run.warning} · {message}"
        try:
            info = run.scene.info() if active else {}
        except CliError as error:
            run.finish(str(error))
            return {"active": False, "suspended": False, "message": run.message, "text": ""}
        if run.full and not run.replace_until and not (run.snapshot and run.scanned):
            info.pop("blocks", None)
        return {
            "active": active,
            "suspended": active and run.suspended,
            "message": run.scene.message(message),
            "text": text if active else "",
            **info,
            **({"stage": run.stage} if active and run.stage else {}),
            **({"canSnap": run.can_snap} if active and run.manual else {}),
        }

    async def start(self, app: int, offline: bool, config: Status) -> Status:
        if self._occupied():
            if self.running and self.running.closing:
                return {
                    "active": False,
                    "suspended": False,
                    "message": "Stopping. Try again in a moment.",
                    "text": "",
                }
            return self._status()
        try:
            if not self.ready or self.assets.catalog()["busy"]:
                raise ValueError
            self._end_recording()
            self._stop_waiting()
            values = settings(config)
            session = Session()
            session.start(app, offline, values["delay"], time.monotonic())
            identity = config.get("glossary", app)
            if type(identity) is not int or (identity and not valid_game(identity)):
                raise ValueError("Invalid profile")
            entries: Entries = {"rules": {}}
            if identity:
                entries = self.glossary.profile(identity, values["target"])
            if "ai" in config and not isinstance(config["ai"], dict):
                raise ValueError
            roles = Roles(
                config.get("ai"),
                values["model"],
                TARGETS[values["target"]],
                entries["rules"],
                entries.get("automatic", ()),
            )
            if isinstance(roles.translation.remote, Cli):
                roles.translation.remote.check_installed()
            # No await between profile validation, glossary snapshot and starting.
            path = self.root / f"{app}.json"
            folder = self._folder(app) if identity else None
            if folder:
                save_private(path, json.dumps(values))
                if config.get("ai"):
                    preferences = config["ai"]
                    if preferences.get("linked") and isinstance(config.get("options"), dict):
                        preferences = {**config["options"], "linked": True}
                    remember(folder / "options.json", preferences)

            scene = Scene(
                roles,
                partial(self.glossary.learn, identity, values["target"]) if identity else None,
            )
            if folder:
                attach(scene, folder, values["target"], config.get("ai") or {}, roles.rules)
            self.running = Running(self.assets, session, values, roles, scene, self.screen)
            return self._status()
        except CliError as error:
            return {"active": False, "suspended": False, "message": str(error), "text": ""}
        except (OSError, ValueError, KeyError, TypeError) as error:
            message = "Check the offline game, installation and settings"
            if isinstance(error, OSError) and error.errno == errno.ENOSPC:
                message = "Not enough disk space"
            return {"active": False, "suspended": False, "message": message, "text": ""}

    async def suspend(self, on: bool) -> bool:
        run = self.running
        if type(on) is not bool or not run or not run.session.active:
            return False
        try:
            await run.suspend(on)
            return True
        except (RuntimeError, OSError):
            run.finish("Capture interrupted")
            return False

    async def sleep(self) -> bool:
        run = self.running
        if not run or not run.session.active:
            return False
        await run.sleep()
        return True

    async def heartbeat(
        self,
        app: int | None,
        hidden: bool,
        clear: bool = False,
        snapshot: bool = False,
    ) -> Status:
        run = self.running
        if run and run.session.active:
            text = await run.beat(app, hidden, clear, snapshot)
            return self._status(text if self.running is run else "")
        return self._status()

    async def stop(self) -> None:
        self._end_recording()
        self._stop_waiting()
        if self.running:
            await asyncio.shield(self.running.finish("Translation stopped"))

    async def _unload(self) -> None:
        if not self.ready:
            return
        self.ready = False
        try:
            await self.stop()
        finally:
            await self.screen.close()
            await self.assets.close()
