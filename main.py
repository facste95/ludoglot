"""Decky RPC adapter and lifetime of a single offline game session."""

import asyncio
import base64
import errno
import json
import logging
import os
import signal
import sqlite3
import time
from collections.abc import Awaitable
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

log = logging.getLogger("ludoglot")
# The panel asks five times a second. A menu stops it, and the buttons pressed there do not count.
LISTEN_SECONDS = 0.6


def hang_up_with_decky(loop: asyncio.AbstractEventLoop) -> None:
    """Stop listening to Decky as soon as it asks the plugin to close, with SIGTERM.

    Decky 4.0.0 closes its end of the channel right after. The loop that reads the channel then
    never waits again and keeps the processor: nothing else runs, until Decky kills the plugin.
    """

    def hang_up(*_: object) -> None:
        for task in asyncio.all_tasks(loop):
            if getattr(task.get_coro(), "__name__", "") == "_listen_for_method_call":
                task.cancel()

    # The handler of Decky is in asyncio, which is woken up in another way and still runs it.
    # This one runs before, also when the loop is busy and both events are waiting for it.
    if callable(signal.getsignal(signal.SIGTERM)):
        signal.signal(signal.SIGTERM, hang_up)


class Plugin:
    def __init__(self) -> None:
        self.running: Running | None = None
        self.screen = Screen()
        self.recorder = Devices(pads=pads)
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
        hang_up_with_decky(asyncio.get_running_loop())
        self.ready = True

    async def available(self) -> bool:
        return self.ready

    async def catalog(self, source: str = "en") -> Status:
        if not self.ready:
            raise RuntimeError("Service unavailable")
        ids = {
            int(p.stem.split("-")[0])
            for p in (self.root / "glossary").glob("*-*.json")
            if p.stem.split("-")[0].isdecimal() and len(p.stem) < 40
        }
        return {**self.assets.catalog(source), "profiles": sorted(n for n in ids if valid_game(n))}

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

    async def install(self, model: str, source: str = "en") -> bool:
        if not self.ready or self._occupied():
            return False
        try:
            self.assets.install(model, source)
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

    async def profile(
        self, app: int, target: str, glossary: int | None = None, source: str = ""
    ) -> Status:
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
            source = config["source"] if source == "" else source
            identity = config.get("glossary", app) if glossary is None else glossary
            if type(identity) is not int or (identity and not valid_game(identity)):
                return {}
            folder = self._folder(app) if identity else None
            options = recall(folder / "options.json" if folder else None)
            if options:
                config["options"] = options
            try:
                entries = (
                    self.glossary.profile(identity, language, source) if identity else {"rules": {}}
                )
            except (OSError, ValueError):
                if glossary is not None or identity == app:
                    raise
                # The damaged glossary of another game must not lock the profile of this one.
                del config["glossary"]
                entries = self.glossary.profile(app, language, source)
            return {"settings": config, **entries}
        except (OSError, ValueError, TypeError, KeyError):
            return {}

    async def save_profile(self, app: int, config: Status) -> bool:
        """Keep a change at once, so that it does not wait for Start."""
        if not self.ready or not valid_game(app):
            return False
        try:
            values = settings(config)
            if options := config.get("options"):
                remember(self._folder(app) / "options.json", options)
            save_private(self.root / f"{app}.json", json.dumps(values))
            return True
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return False

    def _end_recording(self) -> None:
        self.recorder.close()
        if self.expiry:
            self.expiry.cancel()
            self.expiry = None

    async def record_shortcut(self, action: str) -> list[int] | None:
        """Only return a completed chord, and only during an explicit recording."""
        if action == "begin" and self.ready and not self._occupied():
            self._end_recording()
            self.recorder.refresh()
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
        self,
        app: int,
        target: str,
        rules: dict[str, str],
        automatic: list[str] | None = None,
        source: str = "en",
    ) -> bool:
        if not self.ready or self._occupied():
            return False
        try:
            self.glossary.replace(app, target, rules, automatic, source)
            return True
        except (OSError, ValueError):
            return False

    def _status(self, text: str = "") -> Status:
        run = self.running
        if not run:
            return {"active": False, "suspended": False, "message": "", "text": ""}
        active = run.session.active
        hidden = active and (run.suspended or run.hidden)
        message = "Translation hidden" if hidden else run.message
        if active and run.roles.warning:
            message = f"{run.roles.warning} · {message}"
        if active and run.warning:
            message = f"{run.warning} · {message}"
        try:
            info = run.scene.info() if active else {}
        except CliError as error:
            run.finish(str(error))
            return {"active": False, "suspended": False, "message": run.message, "text": ""}
        shown = run.replace_until or run.covered or (run.snapshot and run.scanned)
        reading = run.full and not shown
        if reading or run.hidden:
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
        saved = False
        if self._occupied():
            if self.running and self.running.closing:
                return {
                    "saved": False,
                    "active": False,
                    "suspended": False,
                    "message": "Stopping. Try again in a moment.",
                    "text": "",
                }
            return {**self._status(), "saved": saved}
        try:
            if not self.ready or self.assets.catalog()["busy"]:
                raise ValueError
            self._end_recording()
            self._stop_waiting()
            values = settings(config)
            session = Session()
            delay = 0 if values.get("manual") else values["delay"]
            session.start(app, offline, delay, time.monotonic())
            identity = config.get("glossary", app)
            if type(identity) is not int or (identity and not valid_game(identity)):
                raise ValueError("Invalid profile")
            entries: Entries = {"rules": {}}
            if identity:
                entries = self.glossary.profile(identity, values["target"], values["source"])
            if "ai" in config and not isinstance(config["ai"], dict):
                raise ValueError
            roles = Roles(
                config.get("ai"),
                values["model"],
                TARGETS[values["target"]],
                entries["rules"],
                entries.get("automatic", ()),
                values["source"],
            )
            if isinstance(roles.translation.remote, Cli):
                roles.translation.remote.check_installed()
            # No await between profile validation, glossary snapshot and starting.
            path = self.root / f"{app}.json"
            folder = self._folder(app) if identity else None
            if folder:
                try:
                    save_private(path, json.dumps(values))
                    if config.get("ai"):
                        preferences = config["ai"]
                        if preferences.get("linked") and isinstance(config.get("options"), dict):
                            preferences = {**config["options"], "linked": True}
                        remember(folder / "options.json", preferences)
                    saved = True
                except OSError:
                    # Only a draft already carries a warning about the failed save.
                    if config.get("unsaved") is not True:
                        raise

            scene = Scene(
                roles,
                partial(self.glossary.learn, identity, values["target"], source=values["source"])
                if identity
                else None,
            )
            if folder:
                attach(
                    scene,
                    folder,
                    values["target"],
                    config.get("ai") or {},
                    roles.rules,
                    values["source"],
                )
            self.running = Running(self.assets, session, values, roles, scene, self.screen)
            return {**self._status(), "saved": saved}
        except CliError as error:
            return {
                "saved": saved,
                "active": False,
                "suspended": False,
                "message": str(error),
                "text": "",
            }
        except (OSError, ValueError, KeyError, TypeError) as error:
            message = "Check the offline game, installation and settings"
            if isinstance(error, OSError) and error.errno == errno.ENOSPC:
                message = "Not enough disk space"
            return {
                "saved": saved,
                "active": False,
                "suspended": False,
                "message": message,
                "text": "",
            }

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
        self.assets.cancel()  # A download needs a moment to notice.
        try:
            await self._close("session", self.stop())
        finally:
            await self._close("screen reader", self.screen.close())
            await self._close("downloads", self.assets.close())

    async def _close(self, name: str, closing: Awaitable[None]) -> None:
        """Decky ends the plugin after five seconds. Its log tells which part was slow."""
        started = time.monotonic()
        try:
            await closing
        finally:
            log.info("Closed %s in %.1f s", name, time.monotonic() - started)
