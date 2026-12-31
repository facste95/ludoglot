"""Private JSON-lines channel between the native window and the shared engine.

The Mac and the Windows app start this same file as a child process.
"""

import asyncio
import hashlib
import json
import os
import signal
import sqlite3
import sys
from collections.abc import Callable
from contextlib import suppress
from functools import partial
from pathlib import Path
from threading import Event, Thread
from typing import Any

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent / "py_modules"))

from translate_game.assets import Assets, Paths
from translate_game.catalog import MODELS, OCR_ONLY, SOURCES, TARGETS, validate
from translate_game.cli import Cli, CliError
from translate_game.glossary import Entries, Glossary
from translate_game.live import Live
from translate_game.preferences import recall, remember
from translate_game.roles import Roles, connection
from translate_game.scene import Scene
from translate_game.translation_cache import attach, configure

Message = dict[str, Any]
CHUNK = 64 * 1024
LOADING = "Loading the model…"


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
            "sources": SOURCES,
            "targets": list(TARGETS),
            "names": TARGETS,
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
        target, source = msg["target"], msg.get("source", "en")
        if target not in TARGETS or source not in SOURCES:
            raise ValueError
        if folder is None:
            if save:
                raise ValueError
            return {"rules": {}}
        glossary = Glossary(folder)
        if save:
            glossary.replace(1, target, msg["rules"], msg.get("automatic"), source)
        return glossary.profile(1, target, source)

    async def _prepare(self, roles: Roles) -> None:
        if self.scene:
            await roles.start(await self.scene.prepare(self.assets, self.cancel))

    async def _start(self, msg: Message) -> None:
        if self.roles or self.assets.catalog()["busy"] or msg.get("offline") is not True:
            raise ValueError
        if "ai" in msg and not isinstance(msg["ai"], dict):
            raise ValueError
        target, source = msg["target"], msg.get("source", "en")
        validate(source, target, msg["model"])
        entries = self._profile(msg)
        roles = Roles(
            msg.get("ai"),
            msg["model"],
            TARGETS[msg["target"]],
            entries["rules"],
            entries.get("automatic", ()),
            source,
        )
        if isinstance(roles.translation.remote, Cli):
            roles.translation.remote.check_installed()
        folder = self._folder(msg)
        ai = msg.get("ai", {})
        if ai and folder:
            options = msg.get("options", ai)
            if not isinstance(options, dict):
                raise ValueError
            remember(folder / "options.json", options)

        self.scene = Scene(
            roles,
            partial(Glossary(folder).learn, 1, target, source=source) if folder else None,
            # The capture never includes the overlay, so the page before can stay on screen.
            steady=True,
        )
        if folder:
            attach(self.scene, folder, target, ai, roles.rules, source)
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

    async def _command(self, msg: Message) -> Message:
        op = msg["cmd"]
        if op == "catalog":
            return self._catalog()
        if op == "install" and not self.roles and msg["model"] in MODELS:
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
            }
        if op == "stop":
            changes: Message = {}
            if self.scene and self.roles and self.roles.story.added:
                self.scene.sync(refresh=True)
                changes = {"automatic": [], **self.scene.glossary}
            await self._stop()
            return changes
        if op == "start":
            await self._start(msg)
        elif op == "pause" and self.roles and self.live:
            if self.scene:
                self.scene.pause()
        elif op == "hide" and self.scene:
            self.scene.hide()
        elif op == "show" and self.scene:
            self.scene.hidden = []
        elif op == "feed" and self.scene and isinstance(msg.get("blocks"), list):
            if not self.load or self.load.done():
                exact = msg.get("exact") is True
                if msg.get("again") is True and self.scene.unchanged(
                    msg["blocks"], msg["area"], exact=exact
                ):
                    same = {"unchanged": True, "active": True}
                    return same | {"doubtful": True} if exact and self.scene.doubtful else same
                self.scene.page(
                    msg["blocks"],
                    msg["area"],
                    snapshot=msg.get("snapshot") is True,
                )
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
                    "message": LOADING,
                }
            await self.load
            self.load = None
        return {
            "active": bool(self.live),
            "text": self.live.text if self.live else "",
            **({"waking": True} if self.roles and self.roles.waking else {}),
            "message": self._message(),
            **(self.scene.info() if self.scene else {}),
        }

    def _message(self) -> str:
        if not self.roles or not self.scene:
            return ""
        # After a long pause the model is loaded again.
        return LOADING if self.roles.waking else self.scene.message(self.roles.warning)

    async def close(self) -> None:
        await self._stop()
        await self.assets.close()


def answer(request: int | None, reply: Message) -> None:
    print(json.dumps({"id": request, **reply}), flush=True)


def places(system: str) -> tuple[Path, Path]:
    """The folder of the data and the engine that comes with the app."""
    bundled = Path(__file__).resolve().parent / "engine"
    if system == "win32":
        return Path(os.environ["LOCALAPPDATA"]) / "Ludoglot", bundled / "llama-server.exe"
    # The first name of the project, so that models and profiles stay where they were.
    return Path.home() / "Library/Application Support/TranslateGame", bundled / "llama-server"


def pump(fd: int, reader: asyncio.StreamReader, loop: asyncio.AbstractEventLoop) -> None:
    """Read the commands in a thread.

    Windows has no asynchronous reads on the pipe that another program gives to a new process.
    """
    # The loop can be closed while a read is waiting. Nobody needs those bytes any more.
    with suppress(RuntimeError):
        # Not sys.stdin: its lock would stop Python from exiting during a read.
        while chunk := os.read(fd, CHUNK):
            loop.call_soon_threadsafe(reader.feed_data, chunk)
        loop.call_soon_threadsafe(reader.feed_eof)


async def commands(reader: asyncio.StreamReader) -> Callable[[], None]:
    """Fill the reader with the commands of the app. The result stops doing it."""
    loop = asyncio.get_running_loop()
    if sys.platform == "win32":
        Thread(target=pump, args=(sys.stdin.fileno(), reader, loop), daemon=True).start()
        return lambda: None
    transport, _ = await loop.connect_read_pipe(
        lambda: asyncio.StreamReaderProtocol(reader), sys.stdin.buffer
    )
    loop.add_signal_handler(signal.SIGTERM, transport.close)
    return transport.close


async def run() -> None:
    bridge = Bridge(*places(sys.platform))
    reader = asyncio.StreamReader(limit=6 * 1024 * 1024)
    disconnect = await commands(reader)

    async def respond(msg: Message) -> None:
        answer(msg["id"], await bridge.handle(msg))

    listing: asyncio.Task[None] | None = None
    listing_id: int | None = None
    try:
        while True:
            try:
                raw = await reader.readline()
            except ValueError:
                # The app caps its messages, and the lost one would wait for an answer forever.
                break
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
                answer(msg["id"], {"ok": False, "message": "A request is already in progress"})
            else:
                if msg.get("cmd") == "stop" and listing and not listing.done():
                    listing.cancel()
                    await asyncio.gather(listing, return_exceptions=True)
                    answer(listing_id, {"ok": False, "message": "Request canceled"})
                await respond(msg)
            del msg, raw
    finally:
        disconnect()
        if listing:
            listing.cancel()
            await asyncio.gather(listing, return_exceptions=True)
        await bridge.close()


if __name__ == "__main__":
    asyncio.run(run())
