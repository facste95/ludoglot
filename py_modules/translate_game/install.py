"""Install immutable artifacts in a private directory. Called off the event loop."""

import re
import shutil
import tarfile
from collections.abc import Callable
from contextlib import AbstractContextManager
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from threading import Event
from typing import BinaryIO, cast
from urllib.request import urlopen

from .catalog import OCR, Artifact

CHUNK = 512 * 1024
SERVER = "llama-server"
EXTRACT_SPACE = 128 * 1024 * 1024
Opener = Callable[[str], AbstractContextManager[BinaryIO]]


def _open(url: str) -> AbstractContextManager[BinaryIO]:
    return cast(AbstractContextManager[BinaryIO], urlopen(url, timeout=12))


def _check(cancel: Event) -> None:
    if cancel.is_set():
        raise InterruptedError("Installazione annullata")


def _verified(path: Path, item: Artifact, cancel: Event) -> bool:
    _check(cancel)
    if path.is_symlink() or not path.is_file() or path.stat().st_size != item.size:
        return False
    digest = sha256()
    with path.open("rb") as source:
        while chunk := source.read(CHUNK):
            _check(cancel)
            digest.update(chunk)
    return digest.hexdigest() == item.sha256


class Installer:
    def __init__(self, root: Path, *, opener: Opener = _open) -> None:
        self.root = root
        self._opener = opener

    def verified(self, item: Artifact, cancel: Event) -> bool:
        return _verified(self.root / item.name, item, cancel)

    def install(self, item: Artifact, cancel: Event, progress: Callable[[int], None]) -> Path:
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = self.root / item.name
        if not self.verified(item, cancel):
            if shutil.disk_usage(self.root).free < item.size:
                raise OSError("Spazio insufficiente")
            with NamedTemporaryFile(dir=self.root, delete=False) as target:
                partial = Path(target.name)
            try:
                self._download(item, partial, cancel, progress)
                _check(cancel)
                partial.replace(path)
            finally:
                partial.unlink(missing_ok=True)
        if item == OCR:
            path.chmod(0o700)
        progress(item.size)
        return path

    def _download(
        self, item: Artifact, path: Path, cancel: Event, progress: Callable[[int], None]
    ) -> None:
        digest = sha256()
        size = 0
        with self._opener(item.url) as source, path.open("wb") as target:
            while chunk := source.read(CHUNK):
                _check(cancel)
                size += len(chunk)
                if size > item.size:
                    raise ValueError("File troppo grande")
                target.write(chunk)
                digest.update(chunk)
                progress(size)
        if size != item.size or digest.hexdigest() != item.sha256:
            raise ValueError("File incompleto o non valido")


def _members(bundle: tarfile.TarFile) -> dict[str, tarfile.TarInfo]:
    entries: dict[str, tarfile.TarInfo] = {}
    root = None
    for member in bundle:
        parts = member.name.split("/")
        if any(part in {"", ".", ".."} for part in parts) or len(parts) > 2:
            raise ValueError("Percorso non consentito")
        root = root or parts[0]
        if parts[0] != root or len(parts) != (1 if member.isdir() else 2):
            raise ValueError("Struttura archivio non valida")
        if member.isdir():
            continue
        if member.issym():
            if "/" in member.linkname or member.linkname in {"", ".", ".."}:
                raise ValueError("Collegamento non valido")
        elif not member.isfile():
            raise ValueError("Tipo di file non consentito")
        if parts[1] in entries:
            raise ValueError("File duplicato")
        entries[parts[1]] = member
    if SERVER not in entries or not entries[SERVER].isfile():
        raise ValueError("Server assente")
    return entries


def _library(name: str) -> bool:
    return re.fullmatch(r"lib[\w.-]+\.so(?:\.\d+)*", name) is not None


def _resolve(entries: dict[str, tarfile.TarInfo], name: str) -> tarfile.TarInfo:
    seen = set()
    while entries[name].issym():
        seen.add(name)
        name = entries[name].linkname
        if name in seen or name not in entries or not _library(name):
            raise ValueError("Collegamento non risolvibile")
    return entries[name]


def unpack_runtime(archive: Path, destination: Path) -> None:
    """Stage only the server and its libraries, resolving aliases without filesystem links."""
    with TemporaryDirectory(dir=destination.parent) as folder:
        stage = Path(folder)
        try:
            with tarfile.open(archive, "r:gz") as bundle:
                entries = _members(bundle)
                remaining = EXTRACT_SPACE
                for name in entries:
                    if name != SERVER and not _library(name):
                        continue
                    member = _resolve(entries, name)
                    remaining -= member.size
                    source = bundle.extractfile(member)
                    if source is None or remaining < 0:
                        raise ValueError("Dimensione archivio non valida")
                    with source, (stage / name).open("xb") as target:
                        shutil.copyfileobj(source, target)
        except (tarfile.TarError, EOFError) as error:
            raise ValueError("Archivio danneggiato") from error
        (stage / SERVER).chmod(0o700)
        stage.rename(destination)
