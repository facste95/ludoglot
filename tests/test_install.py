import os
import tarfile
import tempfile
import unittest
from collections.abc import Callable
from functools import partial
from hashlib import sha256
from http.client import IncompleteRead
from io import BytesIO
from itertools import permutations
from pathlib import Path
from threading import Event
from unittest import mock

from translate_game.catalog import MODELS, READERS, SOURCES, TARGETS, Artifact, validate
from translate_game.install import Installer, unpack_runtime

LANGUAGES = "it Italian, es Spanish, fr French, de German, pt Portuguese, nl Dutch, pl Polish, tr Turkish, ja Japanese, ko Korean, en English, ru Russian, uk Ukrainian, zh-Hans Simplified Chinese, zh-Hant Traditional Chinese"
# Source, size and SHA-256 approved in the specification.
APPROVED = {
    "qwen3-1.7b": "https://huggingface.co/Qwen/Qwen3-1.7B-GGUF/resolve/90862c4b9d2787eaed51d12237eafdfe7c5f6077/Qwen3-1.7B-Q8_0.gguf"
    " 1834426016 061b54daade076b5d3362dac252678d17da8c68f07560be70818cace6590cb1a",
    "qwen3-4b": "https://huggingface.co/Qwen/Qwen3-4B-GGUF/resolve/bc640142c66e1fdd12af0bd68f40445458f3869b/Qwen3-4B-Q4_K_M.gguf"
    " 2497280256 7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5",
    "hy-mt3": "https://huggingface.co/tencent/Hy-MT3-1.8B-GGUF/resolve/02969629feae5b30a9c084179517a5de188f8862/Hy-MT3-1.8B-Q4_K_M.gguf"
    " 1348432160 bae6e591103654ff43ef0de7d1492f6e6df1f955505f6bb2cc52e86fc399a942",
    "qwen3": "https://huggingface.co/Qwen/Qwen3-0.6B-GGUF/resolve/23749fefcc72300e3a2ad315e1317431b06b590a/Qwen3-0.6B-Q8_0.gguf"
    " 639446688 9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031",
    "gemma4-e2b": "https://huggingface.co/google/gemma-4-E2B-it-qat-q4_0-gguf/resolve/675cff42a74c774d6cb76f76d8eacb49b48c9b93/gemma-4-E2B_q4_0-it.gguf"
    " 3349516256 fa401b55b07ee70a54c6dae3903c783a6e65064312529ea57175cb5f8dec6634",
}
Source = Callable[[], BytesIO]
OLD, NEW = b"old model", b"new model"
SERVER = ("llama/llama-server", b"server")


def artifact(data: bytes, name: str = "model.gguf", size: int = len(NEW)) -> Artifact:
    return Artifact(name, f"https://example.invalid/{name}", size, sha256(data).hexdigest())


class SlowStream(BytesIO):
    """Returns one byte per read, after a hook that can cancel or drop the download."""

    def __init__(self, hook: Callable[[], object]) -> None:
        super().__init__(NEW)
        self.hook = hook

    def read(self, size: int | None = -1, /) -> bytes:
        self.hook()
        return super().read(1)

    read1 = read


class CatalogTest(unittest.TestCase):
    def test_offers_every_language_from_every_other_with_every_model(self) -> None:
        self.assertEqual(SOURCES["en"], "English")
        offered = {f"{code} {name}" for code, name in TARGETS.items()}
        self.assertEqual(offered, set(LANGUAGES.split(", ")))
        self.assertEqual(set(SOURCES), set(TARGETS))
        self.assertEqual(set(SOURCES), set(READERS))
        for source, target in permutations(SOURCES, 2):
            for model in APPROVED:
                validate(source, target, model)

    def test_rejects_unknown_languages_and_models(self) -> None:
        for choice in (
            ("xx", "it", "qwen3"),
            ("en", "xx", "qwen3"),
            ("en", "it", "other"),
            ("it", "it", "qwen3"),
        ):
            with self.subTest(choice=choice), self.assertRaises(ValueError):
                validate(*choice)

    def test_rejects_an_array_from_rpc(self) -> None:
        with self.assertRaises(ValueError):
            validate(["en"], "it", "qwen3")  # type: ignore[arg-type]

    def test_models_are_the_approved_files_and_do_not_overwrite_each_other(self) -> None:
        pinned = {key: f"{item.url} {item.size} {item.sha256}" for key, item in MODELS.items()}
        self.assertEqual(pinned, APPROVED)
        self.assertEqual(len({item.name for item in MODELS.values()}), len(APPROVED))


class InstallTest(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.cancel = Event()

    def install(self, item: Artifact, stream: BytesIO | None = None) -> Path:
        online = {} if stream is None else {item.url: stream}
        self.cancel.clear()
        path = Installer(self.root, opener=online.pop).install(item, self.cancel, lambda _: None)
        self.assertEqual(path, self.root / item.name)
        return path

    def check_failure(self, error: type[Exception], item: Artifact, source: Source) -> None:
        path = self.root / item.name
        for previous in (None, OLD):
            with self.subTest(previous=previous):
                path.unlink(missing_ok=True)
                if previous is not None:
                    path.write_bytes(previous)
                with self.assertRaises(error):
                    self.install(item, source())
                self.assertEqual(path.read_bytes() if path.exists() else None, previous)
                self.assertEqual(list(self.root.iterdir()), [] if previous is None else [path])

    def test_restart_without_network_reuses_every_verified_model(self) -> None:
        models = {data: artifact(data, f"{data.decode()}.gguf") for data in (OLD, NEW)}
        for data, item in models.items():
            self.install(item, BytesIO(data))
        for data, item in models.items():
            self.assertEqual(self.install(item).read_bytes(), data)

    def test_wrong_hash_or_size_is_never_installed(self) -> None:
        for data in (b"bad model", NEW[:-1], NEW + b"!"):
            self.check_failure(ValueError, artifact(NEW), partial(BytesIO, data))

    def test_lost_connection_keeps_the_previous_file(self) -> None:
        def drop(exc: Exception) -> BytesIO:
            return SlowStream(mock.Mock(side_effect=(None, exc)))

        for error in (ConnectionResetError(), IncompleteRead(b"")):
            self.check_failure(
                OSError,
                artifact(NEW),
                partial(drop, error),
            )

    def test_cancelled_download_can_be_retried_over_an_old_file(self) -> None:
        def cancel_once() -> None:
            self.assertFalse(self.cancel.is_set(), "continued to read after cancellation")
            self.cancel.set()

        self.check_failure(InterruptedError, artifact(NEW), lambda: SlowStream(cancel_once))
        self.assertEqual(self.install(artifact(NEW), BytesIO(NEW)).read_bytes(), NEW)

    def test_insufficient_space_keeps_the_previous_file(self) -> None:
        self.check_failure(OSError, artifact(NEW, size=2**60), lambda: BytesIO(NEW))

    def unpack(self, *members: tuple[str, bytes | str]) -> Path:
        """Unpack an archive in which bytes are a file and text is the target of a symlink."""
        archive, plugin = self.root / "release.tar.gz", self.root / "plugin"
        plugin.mkdir(exist_ok=True)
        with tarfile.open(archive, "w:gz") as release:
            for name, content in members:
                info = tarfile.TarInfo(name)
                if isinstance(content, str):
                    info.type, info.linkname, content = tarfile.SYMTYPE, content, b""
                info.size = len(content)
                release.addfile(info, BytesIO(content))
        unpack_runtime(archive, plugin / "runtime")
        return plugin / "runtime"

    def test_unpacks_only_the_server_and_its_libraries_without_symlinks(self) -> None:
        links = [("llama/libllama.so", "libllama.so.0"), ("llama/libllama.so.0", "libllama.so.0.1")]
        files = [("llama/libllama.so.0.1", b"library"), ("llama/llama-cli", b"other")]
        runtime = self.unpack(*links, *files, SERVER)
        self.assertFalse(any(path.is_symlink() for path in runtime.iterdir()))
        installed = {path.name: path.read_bytes() for path in runtime.iterdir()}
        libraries = dict.fromkeys(("libllama.so", "libllama.so.0", "libllama.so.0.1"), b"library")
        self.assertEqual(installed, {"llama-server": b"server", **libraries})
        self.assertTrue(os.access(runtime / "llama-server", os.X_OK))

    def test_refuses_an_archive_that_leaves_its_directory(self) -> None:
        for name, content in (
            ("llama/../../evil.so", b"evil"),
            (f"{self.root}/evil.so", b"evil"),
            ("llama/evil.so", "../../release.tar.gz"),
            ("llama/evil.so", f"{self.root}/release.tar.gz"),
        ):
            with self.subTest(name=name, content=content):
                with self.assertRaises(ValueError):
                    self.unpack(SERVER, (name, content))
                left = {path.name for path in self.root.rglob("*")}
                self.assertEqual(left, {"release.tar.gz", "plugin"})

    def test_retry_reclaims_partial_and_reports_progress(self) -> None:
        leftover = self.root / ".model.gguf.part"
        leftover.write_bytes(OLD)
        progress: list[int] = []
        stream = SlowStream(lambda: None)
        Installer(self.root, opener=lambda _: stream).install(
            artifact(NEW), self.cancel, progress.append
        )
        self.assertFalse(leftover.exists())
        self.assertTrue(0 < progress[0] < progress[-1])
        self.assertEqual(progress[-1], len(NEW))

    def test_cancel_wins_over_connection_timeout(self) -> None:
        def interrupted() -> None:
            self.cancel.set()
            raise TimeoutError

        self.check_failure(InterruptedError, artifact(NEW), lambda: SlowStream(interrupted))

    def test_damaged_gzip_checksum_is_rejected(self) -> None:
        archive = self.root / "broken.tar.gz"
        with tarfile.open(archive, "w:gz") as bundle:
            bundle.addfile(tarfile.TarInfo(SERVER[0]))
        data = archive.read_bytes()
        for damaged in (data[:-6], data[:-8] + bytes([data[-8] ^ 1]) + data[-7:]):
            archive.write_bytes(damaged)
            with self.assertRaises(ValueError):
                unpack_runtime(archive, self.root / "runtime")
