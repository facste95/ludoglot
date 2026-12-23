"""Private JSON-lines channel between the native window and the shared engine."""

import asyncio
import base64
import hashlib
import json
import signal
import sqlite3
import sys
from functools import partial
from pathlib import Path
from threading import Event
from typing import Any

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent / "py_modules"))

from translate_game.assets import Assets, Paths
from translate_game.catalog import MODELS, OCR_ONLY, TARGETS
from translate_game.cli import Cli, CliError
from translate_game.glossary import Entries, Glossary
from translate_game.layout import checked_screens, read_screens, save_screens
from translate_game.live import Live
from translate_game.preferences import recall, remember
from translate_game.roles import Roles, connection
from translate_game.scene import Scene
from translate_game.translation_cache import TranslationCache, configure

Message = dict[str, Any]


class Bridge:
    def __init__(self, root: Path, server: Path) -> None:
        self.root = root
        self.assets = Assets(root / "models", bundled_server=server)
        self.roles: Roles | None = None
        self.scene: Scene | None = None
        self.live: Live | None = None
        self.load: asyncio.Task[None] | None = None
        self.cancel = Event()

    def _catalog(self) -> Message:
        state = self.assets.catalog()
        return {
            "models": [{"id": key, **item} for key, item in state["models"].items()],
            "vision": state.get("vision"),
            "targets": list(TARGETS),
            "busy": bool(state["busy"]),
            "progress": state["progress"],
            "message": state["message"],
        }

    def _folder(self, msg: Message) -> Path | None:
        name = msg["profile"]
        if not isinstance(name, str) or len(name) > 500:
            raise ValueError("Invalid profile")
        return (
            self.root / "profiles" / hashlib.sha256(name.encode()).hexdigest()
            if name.strip()
            else None
        )

    def _profile(self, msg: Message, save: bool = False) -> Entries:
        folder = self._folder(msg)
        target = msg["target"]
        if target not in TARGETS:
            raise ValueError
        if folder is None:
            if save:
                raise ValueError
            return {"rules": {}}
        glossary = Glossary(folder)
        if save:
            glossary.replace(1, target, msg["rules"], msg.get("automatic"))
        return glossary.profile(1, target)

    async def _prepare(self, roles: Roles) -> None:
        if self.scene:
            await roles.start(await self.scene.prepare(self.assets, self.cancel))

    async def _start(self, msg: Message) -> None:
        if self.roles or self.assets.catalog()["busy"] or msg.get("offline") is not True:
            raise ValueError
        if "ai" in msg and not isinstance(msg["ai"], dict):
            raise ValueError
        entries = self._profile(msg)
        roles = Roles(msg.get("ai"), msg["model"], TARGETS[msg["target"]], entries["rules"])
        if isinstance(roles.translation.remote, Cli):
            roles.translation.remote.check_installed()
        folder = self._folder(msg)
        ai = msg.get("ai", {})
        if "layout" in ai and folder:
            options = msg.get("options", ai)
            if not isinstance(options, dict):
                raise ValueError
            remember(folder / "options.json", options)
        target = msg["target"]

        self.scene = Scene(
            roles,
            folder / "layout.json" if folder else None,
            partial(Glossary(folder).learn, 1, target) if folder else None,
            entries.get("automatic"),
            # The capture never includes the overlay, so every translation can show at once.
            together=False,
        )
        if folder:
            try:
                if configure(folder)["cacheLimit"]:
                    self.scene.blocks.memory = TranslationCache(folder, target, ai, roles.rules)
            except (OSError, sqlite3.Error):
                self.scene.warning = "Translation cache unavailable."
        self.cancel.clear()
        self.roles = roles
        self.live = self.scene.live
        if roles.managed != OCR_ONLY:
            self.load = asyncio.create_task(self._prepare(roles))
        else:
            await roles.start(Paths(None, None, Path(), Path()))

    async def _stop(self) -> None:
        if self.roles:
            self.cancel.set()
            self.roles.pause()
            if self.scene:
                await self.scene.close()
                self.scene = None
            if self.load:
                self.load.cancel()
                await asyncio.gather(self.load, return_exceptions=True)
            await self.roles.close()
        self.load = None
        self.roles = None
        self.live = None

    async def handle(self, msg: Message) -> Message:
        if self.roles and msg.get("cmd") == "start":
            return {"ok": False, "message": "A session is already active"}
        try:
            return {"ok": True, **await self._command(msg)}
        except (ValueError, TypeError, LookupError, RuntimeError, OSError) as error:
            if msg.get("cmd") in ("status", "feed", "start"):
                await self._stop()
            return {
                "ok": False,
                "message": str(error)
                if isinstance(error, CliError)
                else "Operation failed. Check the profile, model and connection.",
            }

    @staticmethod
    def _picture(msg: Message) -> bytes:
        return base64.b64decode(msg.get("image", ""), validate=True)

    async def _command(self, msg: Message) -> Message:
        op = msg["cmd"]
        if op == "catalog":
            return self._catalog()
        if (
            op == "install"
            and not self.roles
            and (msg["model"] in MODELS or msg["model"] == "gemma-vision")
        ):
            self.assets.install(msg["model"])
            return self._catalog()
        if op == "uninstall" and not self.roles:
            self.assets.uninstall(msg["model"])
            return self._catalog()
        if op == "cancel":
            self.assets.cancel()
            return {}
        if op == "models" and not self.roles:
            async with asyncio.timeout(18):
                return {"models": await connection(msg["choice"]).models()}
        if op == "cache" and not self.roles:
            folder = self._folder(msg)
            if not folder:
                raise ValueError
            try:
                return configure(folder, msg.get("limit"), clear=msg.get("clear") is True)
            except (OSError, sqlite3.Error):
                raise ValueError("Cache unavailable") from None
        if op == "profile" or (op == "save" and not self.roles):
            entries = self._profile(msg, op == "save")
            folder = self._folder(msg)
            cache = {}
            if folder:
                try:
                    cache = configure(folder)
                except (OSError, sqlite3.Error):
                    cache = {"cacheCount": -1}
            return {
                **cache,
                **entries,
                "options": recall(folder / "options.json" if folder else None),
                "layouts": len(read_screens(folder / "layout.json" if folder else None)),
            }
        if op in ("screens", "saveScreens") and not self.roles:
            folder = self._folder(msg)
            if not folder:
                raise ValueError
            if op == "saveScreens":
                save_screens(folder / "layout.json", checked_screens(msg["screens"]))
            return {"screens": read_screens(folder / "layout.json")}
        if op == "stop":
            changes: Message = {}
            if self.scene and self.roles and self.roles.story.added:
                self.scene.sync(refresh=True)
                changes = {
                    "rules": self.roles.rules,
                    "automatic": sorted(self.scene.automatic),
                }
            await self._stop()
            return changes
        if op == "learn" and self.scene and self.roles and self.roles.deep:
            self.scene.layouts.request()
            return {}
        if op == "start":
            await self._start(msg)
        elif op in ("pause", "suspend") and self.roles and self.live:
            if self.scene and op == "suspend":
                self.scene.suspend()
            elif self.scene:
                self.scene.pause()
        elif op == "feed" and self.scene and isinstance(msg.get("blocks"), list):
            if not self.load or self.load.done():
                exact = msg.get("exact") is True
                if msg.get("again") is True and self.scene.unchanged(
                    msg["blocks"], msg["area"], exact=exact
                ):
                    return {"unchanged": True, "active": True}
                self.scene.page(
                    msg["blocks"],
                    msg["area"],
                    lambda: self._picture(msg),
                    snapshot=msg.get("snapshot") is True,
                )
        elif op == "picture" and self.scene:
            self.scene.learn(self._picture(msg))
        elif op == "feed" and self.live and isinstance(msg.get("text"), str):
            if not self.load or self.load.done():
                try:
                    if self.scene:
                        self.scene.sync()
                    self.live.feed(msg["text"])
                except ValueError:
                    return {
                        "active": True,
                        "text": "",
                        "message": "Too much text. Select a smaller area.",
                    }
        elif op != "status":
            raise ValueError
        if self.load:
            if not self.load.done():
                return {
                    "active": True,
                    "loading": True,
                    "text": "",
                    "message": "Loading the model…",
                }
            await self.load
            self.load = None
        return {
            "active": bool(self.live),
            "text": self.live.text if self.live else "",
            "message": self.scene.message(self.roles.warning) if self.roles and self.scene else "",
            **(self.scene.info() if self.scene else {}),
        }

    async def close(self) -> None:
        await self._stop()
        await self.assets.close()


async def run() -> None:
    root = Path.home() / "Library/Application Support/TranslateGame"
    engine = Path(__file__).resolve().parent / "engine/llama-server"
    bridge = Bridge(root, engine)
    loop = asyncio.get_running_loop()
    reader = asyncio.StreamReader(limit=6 * 1024 * 1024)
    transport, _ = await loop.connect_read_pipe(
        lambda: asyncio.StreamReaderProtocol(reader), sys.stdin.buffer
    )
    loop.add_signal_handler(signal.SIGTERM, transport.close)

    async def respond(msg: Message) -> None:
        reply = await bridge.handle(msg)
        print(json.dumps({"id": msg["id"], **reply}), flush=True)

    listing: asyncio.Task[None] | None = None
    try:
        listing_id = None
        while True:
            try:
                raw = await reader.readline()
            except ValueError:
                continue
            if not raw:
                break
            try:
                msg = json.loads(raw)
            except (ValueError, RecursionError):
                continue
            if not isinstance(msg, dict) or not isinstance(msg.get("id"), int):
                continue
            if msg.get("cmd") == "models" and not bridge.roles and (not listing or listing.done()):
                listing_id = msg["id"]
                listing = asyncio.create_task(respond(msg))
            elif msg.get("cmd") == "models":
                print(
                    json.dumps(
                        {
                            "id": msg["id"],
                            "ok": False,
                            "message": "A request is already in progress",
                        }
                    ),
                    flush=True,
                )
            else:
                if msg.get("cmd") == "stop" and listing and not listing.done():
                    listing.cancel()
                    await asyncio.gather(listing, return_exceptions=True)
                    print(
                        json.dumps({"id": listing_id, "ok": False, "message": "Request canceled"}),
                        flush=True,
                    )
                await respond(msg)
            del msg, raw
    finally:
        transport.close()
        if listing:
            listing.cancel()
            await asyncio.gather(listing, return_exceptions=True)
        await bridge.close()


if __name__ == "__main__":
    asyncio.run(run())
