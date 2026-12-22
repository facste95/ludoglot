"""Private JSON-lines channel between the native window and the shared engine."""

import asyncio
import hashlib
import json
import sys
from pathlib import Path
from threading import Event
from typing import Any

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent / "py_modules"))

from translate_game.assets import Paths
from translate_game.catalog import MODELS, OCR_ONLY, TARGETS
from translate_game.glossary import Glossary
from translate_game.install import Installer
from translate_game.live import Live
from translate_game.providers import REPLY_TIMEOUT
from translate_game.roles import Roles, connection

Message = dict[str, Any]


class Bridge:
    def __init__(self, root: Path, server: Path) -> None:
        self.root = root
        self.server = server
        self.folder = root / "models"
        self.installer = Installer(self.folder)
        self.roles: Roles | None = None
        self.live: Live | None = None
        self.load: asyncio.Task[None] | None = None
        self.download: asyncio.Task[None] | None = None
        self.cancel = Event()
        self.progress = 0.0
        self.message = ""

    def _catalog(self) -> Message:
        models = []
        for key, item in MODELS.items():
            path = self.folder / item.name
            installed = (
                not path.is_symlink() and path.is_file() and path.stat().st_size == item.size
            )
            models.append({"id": key, "name": item.name, "size": item.size, "installed": installed})
        return {
            "models": models,
            "targets": list(TARGETS),
            "busy": self.downloading,
            "progress": self.progress,
            "message": self.message,
        }

    @property
    def downloading(self) -> bool:
        return bool(self.download and not self.download.done())

    async def _install(self, key: str) -> None:
        item = MODELS[key]

        def progress(size: int) -> None:
            self.progress = size / item.size

        try:
            await asyncio.to_thread(self.installer.install, item, self.cancel, progress)
            self.message = "Modello pronto"
        except InterruptedError:
            self.message = "Download annullato"
        except (ValueError, OSError):
            self.message = "Download non riuscito. Verifica spazio e rete."

    def _profile(self, msg: Message, save: bool = False) -> dict[str, str]:
        name = msg["profile"]
        target = msg["target"]
        if not isinstance(name, str) or len(name) > 500 or target not in TARGETS:
            raise ValueError
        if not name.strip():
            if save:
                raise ValueError
            return {}
        # A profile is a label, never a path. Keep each namespace separate.
        folder = self.root / "profiles" / hashlib.sha256(name.encode()).hexdigest()
        glossary = Glossary(folder)
        if save:
            glossary.replace(1, target, msg["rules"])
        return glossary.read(1, target)

    async def _prepare(self, roles: Roles) -> None:
        model = MODELS[roles.managed]
        if not await asyncio.to_thread(self.installer.verified, model, self.cancel):
            raise ValueError
        await roles.start(Paths(self.server, self.folder / model.name, Path(), Path()))

    async def _start(self, msg: Message) -> None:
        if self.roles or self.downloading or msg.get("offline") is not True:
            raise ValueError
        if "ai" in msg and not isinstance(msg["ai"], dict):
            raise ValueError
        rules = self._profile(msg)
        roles = Roles(msg.get("ai"), msg["model"], TARGETS[msg["target"]], rules)
        self.cancel.clear()
        self.roles = roles
        self.live = Live(
            roles.translate, timeout=REPLY_TIMEOUT if roles.translation.remote else None
        )
        if roles.managed != OCR_ONLY:
            self.load = asyncio.create_task(self._prepare(roles))
        else:
            await roles.start(Paths(None, None, Path(), Path()))

    async def _stop(self) -> None:
        if self.roles:
            self.cancel.set()
            self.roles.pause()
            if self.live:
                await self.live.close()
            if self.load:
                self.load.cancel()
                await asyncio.gather(self.load, return_exceptions=True)
            await self.roles.close()
        self.load = None
        self.roles = None
        self.live = None

    async def handle(self, msg: Message) -> Message:
        try:
            return {"ok": True, **await self._command(msg)}
        except (ValueError, TypeError, LookupError, RuntimeError, OSError):
            if msg.get("cmd") in ("status", "feed", "start"):
                await self._stop()
            return {
                "ok": False,
                "message": "Operazione non riuscita. Controlla profilo, modello e connessione.",
            }

    async def _command(self, msg: Message) -> Message:
        op = msg["cmd"]
        if op == "catalog":
            return self._catalog()
        if op == "install" and not self.downloading and not self.roles and msg["model"] in MODELS:
            self.progress = 0
            self.message = "Download e verifica…"
            self.cancel.clear()
            self.download = asyncio.create_task(self._install(msg["model"]))
            return self._catalog()
        if op == "cancel" and self.downloading:
            self.cancel.set()
            return {}
        if op == "models":
            async with asyncio.timeout(18):
                return {"models": await connection(msg["choice"]).models()}
        if op == "profile" or (op == "save" and not self.roles):
            return {"rules": self._profile(msg, op == "save")}
        if op == "stop":
            await self._stop()
            return {}
        if op == "start":
            await self._start(msg)
        elif op == "pause" and self.roles and self.live:
            self.roles.pause()
            self.live.pause()
        elif op == "feed" and self.live and isinstance(msg.get("text"), str):
            if not self.load or self.load.done():
                try:
                    self.live.feed(msg["text"])
                except ValueError:
                    return {
                        "active": True,
                        "text": "",
                        "message": "Troppo testo. Seleziona una fascia più piccola.",
                    }
        elif op != "status":
            raise ValueError
        if self.load:
            if not self.load.done():
                return {
                    "active": True,
                    "loading": True,
                    "text": "",
                    "message": "Caricamento del modello…",
                }
            await self.load
            self.load = None
        return {
            "active": bool(self.live),
            "text": self.live.text if self.live else "",
            "message": self.roles.warning if self.roles else "",
        }

    async def close(self) -> None:
        await self._stop()
        self.cancel.set()
        if self.download:
            await self.download


async def run() -> None:
    root = Path.home() / "Library/Application Support/TranslateGame"
    engine = Path(__file__).resolve().parent / "engine/llama-server"
    bridge = Bridge(root, engine)
    try:
        while raw := await asyncio.to_thread(sys.stdin.buffer.readline):
            msg = json.loads(raw)
            reply = await bridge.handle(msg)
            print(json.dumps({"id": msg["id"], **reply}), flush=True)
            del msg, reply, raw
    finally:
        await bridge.close()


if __name__ == "__main__":
    asyncio.run(run())
