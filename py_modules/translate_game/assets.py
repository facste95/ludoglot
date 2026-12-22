"""Model downloads require an explicit install. Game startup is always offline."""

import asyncio
import shutil
from pathlib import Path
from tempfile import mkdtemp
from threading import Event
from typing import Any, NamedTuple

from . import catalog
from .catalog import Artifact
from .install import EXTRACT_SPACE, SERVER, Installer, unpack_runtime


class InsufficientSpace(OSError):
    pass


class Paths(NamedTuple):
    server: Path | None
    model: Path | None
    ocr: Path
    data: Path


def _info(item: Artifact) -> dict[str, str | int]:
    return {"name": item.name, "url": item.url, "size": item.size}


def _items(model: str) -> tuple[Artifact, ...]:
    if model == catalog.OCR_ONLY:
        return catalog.OCR, catalog.ENGLISH
    if not isinstance(model, str) or model not in catalog.MODELS:
        raise ValueError("Modello sconosciuto")
    return (*catalog.COMMON, catalog.MODELS[model])


class Assets:
    def __init__(self, root: Path, *, bundled_server: Path | None = None) -> None:
        self._bundled_server = bundled_server
        self.root = root
        self.root.mkdir(parents=True, mode=0o700, exist_ok=True)
        self._installer = Installer(root)
        self._busy = ""
        self._message = ""
        self._progress = 0.0
        self._job: asyncio.Task[None] | None = None
        self._cancel = Event()
        self._invalid: set[Artifact] = set()
        self._preparing = False
        self._clean_partial()

    def _items(self, model: str) -> tuple[Artifact, ...]:
        items = _items(model)
        if self._bundled_server is not None:
            if model == catalog.OCR_ONLY:
                raise ValueError("OCR nativo")
            return (items[-1],)
        return items

    def _present(self, item: Artifact) -> bool:
        path = self.root / item.name
        try:
            return (
                item not in self._invalid
                and not path.is_symlink()
                and path.is_file()
                and path.stat().st_size == item.size
            )
        except FileNotFoundError:
            return False

    def catalog(self) -> dict[str, Any]:
        # File size is only a UI hint. Never start a binary without verifying the hash.
        models = {}
        for key, item in catalog.MODELS.items():
            missing = sum(i.size for i in self._items(key) if not self._present(i))
            models[key] = {
                **_info(item),
                "installed": not missing,
                "needed": missing + (0 if self._bundled_server else EXTRACT_SPACE),
            }
        ocr = () if self._bundled_server else _items(catalog.OCR_ONLY)
        needed = sum(i.size for i in ocr if not self._present(i))
        return {
            "ocr": {"installed": not needed, "needed": needed, "size": sum(i.size for i in ocr)},
            "sources": catalog.SOURCES,
            "targets": catalog.TARGETS,
            "models": models,
            "free": shutil.disk_usage(self.root).free,
            "busy": self._busy,
            "message": self._message,
            "progress": self._progress,
            "common": [_info(item) for item in catalog.COMMON],
        }

    def install(self, model: str) -> None:
        items = self._items(model)
        if self._busy or self._preparing:
            raise RuntimeError("Operazione già in corso")
        self._cancel.clear()
        self._busy = model
        self._message = "Verifica e installazione…"
        self._progress = 0
        self._job = asyncio.create_task(self._run(items))

    def _clear_runtime(self) -> None:
        # Only disposable directories made by this service live here.
        for folder in self.root.glob("engine-session-*"):
            if folder.is_dir() and not folder.is_symlink():
                shutil.rmtree(folder)

    def _clean_partial(self) -> None:
        for item in (*catalog.COMMON, *catalog.MODELS.values()):
            (self.root / f".{item.name}.part").unlink(missing_ok=True)

    def _install(self, items: tuple[Artifact, ...]) -> None:
        self._clear_runtime()
        self._clean_partial()
        missing = [item for item in items if not self._installer.verified(item, self._cancel)]
        self._invalid.update(missing)
        total = sum(i.size for i in missing)
        reserve = EXTRACT_SPACE if catalog.ENGINE in items else 0
        if shutil.disk_usage(self.root).free < total + reserve:
            raise InsufficientSpace
        done = 0

        def progress(current: int) -> None:
            self._progress = (done + current) / total

        for item in missing:
            self._installer.install(item, self._cancel, progress)
            self._invalid.discard(item)
            done += item.size
        for item in items:
            self._invalid.discard(item)

    async def _run(self, items: tuple[Artifact, ...]) -> None:
        try:
            await asyncio.to_thread(self._install, items)
            self._progress = 1
            self._message = "Installazione completata"
        except InterruptedError:
            self._message = "Download annullato"
        except InsufficientSpace:
            self._message = "Spazio su disco insufficiente"
        except ValueError:
            self._message = "File non valido. Riprova il download."
        except OSError:
            self._message = "Download interrotto. Verifica rete, permessi e spazio."
        finally:
            self._busy = ""

    def cancel(self) -> None:
        self._cancel.set()

    async def close(self) -> None:
        self.cancel()
        if self._job:
            await asyncio.shield(self._job)

    async def prepare(self, model: str, cancel: Event) -> Paths:
        items = self._items(model)
        if self._busy or self._preparing:
            raise RuntimeError("Attendi la fine dell’installazione")
        self._preparing = True
        worker = asyncio.create_task(asyncio.to_thread(self._prepare, items, cancel))
        try:
            return await asyncio.shield(worker)
        except asyncio.CancelledError:
            cancel.set()
            while not worker.done():
                try:
                    await asyncio.shield(asyncio.gather(worker, return_exceptions=True))
                except asyncio.CancelledError:
                    continue
            raise
        finally:
            self._preparing = False

    def _prepare(self, items: tuple[Artifact, ...], cancel: Event) -> Paths:
        for item in items:
            if not self._installer.verified(item, cancel):
                self._invalid.add(item)
                raise ValueError("Installa o ripara il modello")
            self._invalid.discard(item)
        self._clear_runtime()
        if self._bundled_server:
            return Paths(self._bundled_server, self.root / items[-1].name, Path(), Path())
        ocr = self.root / catalog.OCR.name
        ocr.chmod(0o700)
        if catalog.ENGINE not in items:
            return Paths(None, None, ocr, self.root / catalog.ENGLISH.name)
        folder = Path(mkdtemp(prefix="engine-session-", dir=self.root)) / "bin"
        unpack_runtime(self.root / catalog.ENGINE.name, folder)
        if cancel.is_set():
            raise InterruptedError
        return Paths(
            folder / SERVER, self.root / items[-1].name, ocr, self.root / catalog.ENGLISH.name
        )
