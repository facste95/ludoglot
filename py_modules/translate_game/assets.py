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
    extra: dict[str, Path] | None = None


def _info(item: Artifact) -> dict[str, str | int]:
    return {"name": item.name, "url": item.url, "size": item.size}


def _reader(source: str) -> Artifact:
    if not isinstance(source, str) or source not in catalog.READERS:
        raise ValueError("Unknown language")
    return catalog.READERS[source]


def _weights(model: str) -> Artifact:
    if not isinstance(model, str) or model not in catalog.MODELS:
        raise ValueError("Unknown model")
    return catalog.MODELS[model]


def _items(model: str, extra: tuple[str, ...] = (), source: str = "en") -> tuple[Artifact, ...]:
    models = extra if model == catalog.OCR_ONLY else (model, *extra)
    weights = [_weights(name) for name in models]
    common = catalog.COMMON if weights else (catalog.OCR,)
    return tuple(dict.fromkeys((*common, _reader(source), *weights)))


class Assets:
    def __init__(self, root: Path, *, bundled_server: Path | None = None) -> None:
        self._bundled_server = bundled_server
        self.root = root
        self.root.mkdir(parents=True, mode=0o700, exist_ok=True)
        self._installer = Installer(root)
        self._busy = ""
        self._message = ""
        self._message_model = ""
        self._progress = 0.0
        self._job: asyncio.Task[None] | None = None
        self._cancel = Event()
        self._invalid: set[Artifact] = set()
        self._preparing = False
        self._clean_partial()

    def _items(
        self, model: str, extra: tuple[str, ...] = (), source: str = "en"
    ) -> tuple[Artifact, ...]:
        items = _items(model, extra, source)
        if self._bundled_server is not None:
            if model == catalog.OCR_ONLY:
                raise ValueError("OCR is built in")
            own = {*catalog.COMMON, *catalog.READERS.values()}  # The system reads the screen.
            return tuple(item for item in items if item not in own)
        return items

    def _removable(self, item: Artifact) -> bool:
        path = self.root / item.name
        return not path.is_symlink() and path.is_file()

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

    def _unpacks(self, missing: list[Artifact]) -> bool:
        """Whether a download needs room for the engine too, unlike the data of a language."""
        return not self._bundled_server and bool(
            {*missing} - {catalog.OCR, *catalog.READERS.values()}
        )

    def _status(self, model: str, source: str) -> dict[str, Any]:
        # File size is only a UI hint. Never start a binary without verifying the hash.
        items = self._items(model, source=source)
        missing = [item for item in items if not self._present(item)]
        reserve = EXTRACT_SPACE if self._unpacks(missing) else 0
        status: dict[str, Any] = {
            "installed": not missing,
            "needed": sum(item.size for item in missing) + reserve,
        }
        # The model is there, and only a small part of the rest is missing.
        if missing == [_reader(source)]:
            status["lacks"] = "reader"
        elif missing and not set(missing) - {*catalog.COMMON, _reader(source)}:
            status["lacks"] = "engine"
        return status

    def catalog(self, source: str = "en") -> dict[str, Any]:
        """What is installed, to read the given language."""
        _reader(source)
        ocr: dict[str, Any] = {"installed": True, "needed": 0, "size": 0}
        if not self._bundled_server:
            size = sum(item.size for item in _items(catalog.OCR_ONLY, source=source))
            ocr = {**self._status(catalog.OCR_ONLY, source), "size": size}
        return {
            "source": source,
            "ocr": ocr,
            "sources": catalog.SOURCES,
            "targets": catalog.TARGETS,
            "models": {
                key: {**_info(item), "present": self._removable(item), **self._status(key, source)}
                for key, item in catalog.MODELS.items()
            },
            "free": shutil.disk_usage(self.root).free,
            "busy": self._busy,
            "message": self._message,
            "messageModel": self._message_model,
            "progress": self._progress,
            "common": [_info(item) for item in (*catalog.COMMON, _reader(source))],
        }

    def uninstall(self, model: str) -> None:
        if self._busy or self._preparing:
            raise RuntimeError("An operation is already in progress")
        item = _weights(model)
        path = self.root / item.name
        if path.is_symlink() or not path.is_file():
            raise ValueError("File unavailable")
        path.unlink()
        self._invalid.discard(item)
        self._message_model = model
        self._message = "Model removed"

    def install(self, model: str, source: str = "en") -> None:
        items = self._items(model, source=source)
        if self._busy or self._preparing:
            raise RuntimeError("An operation is already in progress")
        self._cancel.clear()
        self._busy = model
        self._message_model = model
        self._message = "Verifying and installing…"
        self._progress = 0
        self._job = asyncio.create_task(self._run(items))

    def _clear_runtime(self) -> None:
        # Only disposable directories made by this service live here.
        for folder in self.root.glob("engine-session-*"):
            if folder.is_dir() and not folder.is_symlink():
                shutil.rmtree(folder)

    def _clean_partial(self) -> None:
        for item in (*catalog.COMMON, *catalog.READERS.values(), *catalog.MODELS.values()):
            (self.root / f".{item.name}.part").unlink(missing_ok=True)
        for name in catalog.OBSOLETE:
            # Nothing uses these downloads any more, and no screen lists them.
            for path in (self.root / name, self.root / f".{name}.part"):
                if path.is_file() and not path.is_symlink():
                    path.unlink()

    def _install(self, items: tuple[Artifact, ...]) -> None:
        self._clear_runtime()
        self._clean_partial()
        missing = [item for item in items if not self._installer.verified(item, self._cancel)]
        self._invalid.update(missing)
        total = sum(i.size for i in missing)
        reserve = EXTRACT_SPACE if self._unpacks(missing) else 0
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
            self._message = "Installation complete"
        except InterruptedError:
            self._message = "Download canceled"
        except InsufficientSpace:
            self._message = "Not enough disk space"
        except ValueError:
            self._message = "Invalid file. Try downloading it again."
        except OSError:
            self._message = "Download interrupted. Check the network, permissions and disk space."
        finally:
            self._busy = ""

    def cancel(self) -> None:
        self._cancel.set()

    async def close(self) -> None:
        self.cancel()
        if self._job:
            await asyncio.shield(self._job)

    async def prepare(
        self, model: str, cancel: Event, extra: tuple[str, ...] = (), source: str = "en"
    ) -> Paths:
        items = self._items(model, extra, source)
        if self._busy or self._preparing:
            raise RuntimeError("Wait for the installation to finish")
        self._preparing = True
        worker = asyncio.create_task(
            asyncio.to_thread(self._prepare, model, extra, items, cancel, source)
        )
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

    def _text_model(self, model: str) -> Path:
        return self.root / _weights(model).name

    def _prepare(
        self,
        model: str,
        extra: tuple[str, ...],
        items: tuple[Artifact, ...],
        cancel: Event,
        source: str,
    ) -> Paths:
        for item in items:
            if not self._installer.verified(item, cancel):
                self._invalid.add(item)
                raise ValueError("Install or repair the model")
            self._invalid.discard(item)
        self._clear_runtime()
        first = None if model == catalog.OCR_ONLY else self._text_model(model)
        others = {name: self._text_model(name) for name in extra} or None
        if self._bundled_server:
            return Paths(self._bundled_server, first, Path(), Path(), others)
        ocr = self.root / catalog.OCR.name
        ocr.chmod(0o700)
        data = self.root / _reader(source).name
        if catalog.ENGINE not in items:
            return Paths(None, None, ocr, data)
        folder = Path(mkdtemp(prefix="engine-session-", dir=self.root)) / "bin"
        unpack_runtime(self.root / catalog.ENGINE.name, folder)
        if cancel.is_set():
            raise InterruptedError
        return Paths(folder / SERVER, first, ocr, data, others)
