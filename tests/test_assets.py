"""Exercise the asset service with real files, a tiny release archive and no network."""

import asyncio
import os
import tarfile
import tempfile
import unittest
from functools import partial
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from threading import Event
from typing import Any
from unittest import mock
from urllib.error import URLError

from translate_game import catalog
from translate_game.assets import Assets
from translate_game.catalog import Artifact
from translate_game.install import EXTRACT_SPACE

TIMEOUT = 5


def release() -> bytes:
    archive = BytesIO()
    with tarfile.open(fileobj=archive, mode="w:gz") as bundle:
        for name, content in (("llama-server", b"server"), ("libllama.so", b"library")):
            info = tarfile.TarInfo(f"llama/{name}")
            info.size = len(content)
            bundle.addfile(info, BytesIO(content))
    return archive.getvalue()


CONTENT = {
    "engine.tar.gz": release(),
    "tesseract": b"ocr program",
    "eng.traineddata": b"english data",
    "hy.gguf": b"hy model",
    "qwen.gguf": b"small qwen model",
    "jpn.traineddata": b"japanese data",
}


def artifact(name: str) -> Artifact:
    data = CONTENT[name]
    return Artifact(name, f"https://example.invalid/{name}", len(data), sha256(data).hexdigest())


ENGINE, OCR, ENGLISH, HY, QWEN, JAPANESE = map(artifact, CONTENT)
COMMON = (ENGINE, OCR, ENGLISH)
MODELS = {"hy-mt3": HY, "qwen3": QWEN}


class HeldStream(BytesIO):
    """Delivers half of the file, then waits until the test releases the rest."""

    def __init__(self, data: bytes) -> None:
        super().__init__(data)
        self.half = len(data) // 2
        self.reached = Event()
        self.release = Event()

    def read(self, size: int | None = -1, /) -> bytes:
        if self.tell():
            self.reached.set()
            self.release.wait(TIMEOUT)
        return super().read(self.half)

    read1 = read


class AssetsTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name) / "assets"  # Absent on the first run.
        self.requests: list[str] = []
        self.online = {
            item.url: partial(BytesIO, CONTENT[item.name])
            for item in (*COMMON, JAPANESE, *MODELS.values())
        }
        for patch in (
            mock.patch.multiple(
                catalog,
                MODELS=MODELS,
                COMMON=(ENGINE, OCR),
                ENGINE=ENGINE,
                OCR=OCR,
                READERS={"en": ENGLISH, "ja": JAPANESE},
            ),
            mock.patch("translate_game.install.urlopen", self.open),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def open(self, url: str, timeout: float, context: object) -> BytesIO:
        self.requests.append(url)
        if url not in self.online:
            raise URLError("offline")
        return self.online[url]()

    def go_offline(self) -> None:
        self.online.clear()
        self.requests.clear()

    def assets(self) -> Assets:
        """A service on the same folder, as after a plugin restart."""
        assets = Assets(self.root)
        self.addAsyncCleanup(assets.close)
        return assets

    async def idle(self, assets: Assets) -> None:
        async with asyncio.timeout(TIMEOUT):
            while assets.catalog()["busy"]:
                await asyncio.sleep(0.01)

    async def install(self, assets: Assets, model: str = "hy-mt3") -> None:
        assets.install(model)
        self.assertEqual(assets.catalog()["busy"], model)
        await self.idle(assets)

    async def installed(self) -> Assets:
        assets = self.assets()
        await self.install(assets)
        self.assertTrue(self.model(assets)["installed"], assets.catalog()["message"])
        return assets

    async def held(self) -> tuple[Assets, HeldStream]:
        """A service stopped halfway through the download of its first model."""
        stream = HeldStream(CONTENT[HY.name])
        self.addCleanup(stream.release.set)
        assets = self.assets()
        with mock.patch.dict(self.online, {HY.url: lambda: stream}):
            assets.install("hy-mt3")
            self.assertTrue(await asyncio.to_thread(stream.reached.wait, TIMEOUT))
        return assets, stream

    def model(self, assets: Assets, model: str = "hy-mt3") -> dict[str, Any]:
        entry: dict[str, Any] = assets.catalog()["models"][model]
        return entry

    def test_catalog_describes_downloads_and_space_before_the_first_install(self) -> None:
        with mock.patch("shutil.disk_usage") as disk:
            disk.return_value.free = 1234
            offered = Assets(self.root).catalog()
        shared = sum(item.size for item in COMMON)
        models = {
            key: {
                "name": item.name,
                "url": item.url,
                "size": item.size,
                "present": False,
                "installed": False,
                "needed": item.size + shared + EXTRACT_SPACE,
            }
            for key, item in MODELS.items()
        }
        common = [{"name": item.name, "url": item.url, "size": item.size} for item in COMMON]
        self.assertEqual(offered["models"], models)
        self.assertEqual(offered["common"], common)
        self.assertEqual(offered["sources"], catalog.SOURCES)
        self.assertEqual(offered["targets"], catalog.TARGETS)
        self.assertEqual((offered["free"], offered["busy"]), (1234, ""))
        self.assertEqual(self.requests, [])

    async def test_first_install_downloads_only_the_chosen_model_and_shared_files(self) -> None:
        assets = await self.installed()
        self.assertCountEqual(self.requests, [item.url for item in (*COMMON, HY)])
        self.assertFalse(self.model(assets, "qwen3")["installed"])

    async def test_another_language_only_adds_what_reads_it(self) -> None:
        assets = await self.installed()
        self.assertEqual(assets.catalog("ja")["source"], "ja")
        entry = assets.catalog("ja")["models"]["hy-mt3"]
        self.assertEqual((entry["installed"], entry["lacks"]), (False, "reader"))
        self.assertEqual(assets.catalog("ja")["ocr"]["needed"], JAPANESE.size)
        with self.assertRaises(ValueError):
            await assets.prepare("hy-mt3", Event(), (), "ja")
        self.requests.clear()
        assets.install("hy-mt3", "ja")
        await self.idle(assets)
        self.assertEqual(self.requests, [JAPANESE.url])
        paths = await assets.prepare("hy-mt3", Event(), (), "ja")
        self.assertEqual(paths.data.name, "jpn.traineddata")
        # English is still there, and its catalog says so.
        self.assertTrue(self.model(assets)["installed"])
        (self.root / ENGINE.name).unlink()
        self.assertEqual(self.model(assets)["lacks"], "engine")

    def test_an_unknown_language_is_refused(self) -> None:
        assets = self.assets()
        for source in ("xx", "", None, ["en"]):
            with self.subTest(source=source), self.assertRaises(ValueError):
                assets.catalog(source)  # type: ignore[arg-type]

    async def test_ocr_only_needs_neither_a_model_nor_the_server(self) -> None:
        assets = self.assets()
        await self.install(assets, "ocr-only")
        self.assertCountEqual(self.requests, [OCR.url, ENGLISH.url])
        self.assertTrue(assets.catalog()["ocr"]["installed"])
        self.go_offline()
        paths = await assets.prepare("ocr-only", Event())
        for path, item in ((paths.ocr, OCR), (paths.data, ENGLISH)):
            self.assertEqual(path.read_bytes(), CONTENT[item.name])
        self.assertTrue(os.access(paths.ocr, os.X_OK))
        self.assertEqual(self.requests, [])

    async def test_second_model_reuses_the_shared_files(self) -> None:
        assets = await self.installed()
        self.assertEqual(self.model(assets, "qwen3")["needed"], QWEN.size + EXTRACT_SPACE)
        self.requests.clear()
        await self.install(assets, "qwen3")
        self.assertEqual(self.requests, [QWEN.url])
        for model in MODELS:
            self.assertTrue(self.model(assets, model)["installed"])

    async def test_restart_without_network_prepares_runnable_files(self) -> None:
        await self.installed()
        self.go_offline()
        paths = await self.assets().prepare("hy-mt3", Event())
        assert paths.server is not None and paths.model is not None
        self.assertEqual(paths.server.read_bytes(), b"server")
        self.assertEqual((paths.server.parent / "libllama.so").read_bytes(), b"library")
        for path, item in ((paths.model, HY), (paths.ocr, OCR), (paths.data, ENGLISH)):
            self.assertEqual(path.read_bytes(), CONTENT[item.name])
        for program in (paths.server, paths.ocr):
            self.assertTrue(os.access(program, os.X_OK), program.name)
        self.assertEqual(self.requests, [])

    async def test_altered_file_is_refused_without_downloading(self) -> None:
        assets = await self.installed()
        self.go_offline()
        for item in (*COMMON, HY):
            with self.subTest(file=item.name):
                (path,) = self.root.rglob(item.name)
                path.unlink()
                path.write_bytes(b"x" * item.size)
                with self.assertRaises(ValueError):
                    await assets.prepare("hy-mt3", Event())
                self.assertFalse(self.model(assets)["installed"])
                with mock.patch.dict(self.online, {item.url: partial(BytesIO, CONTENT[item.name])}):
                    await self.install(assets)
                self.assertEqual(self.requests, [item.url])
                self.assertTrue(self.model(assets)["installed"])
                self.go_offline()
        self.assertEqual(self.requests, [])

    async def test_new_session_replaces_the_runtime_left_by_a_crash(self) -> None:
        crashed = await (await self.installed()).prepare("hy-mt3", Event())
        current = await self.assets().prepare("hy-mt3", Event())
        assert current.server is not None and crashed.server is not None
        self.assertNotEqual(current.server, crashed.server)
        self.assertTrue(current.server.exists())
        self.assertFalse(crashed.server.exists())

    async def test_stopping_the_session_interrupts_preparation(self) -> None:
        assets = await self.installed()
        cancel = Event()
        cancel.set()
        with self.assertRaises(InterruptedError):
            await assets.prepare("hy-mt3", cancel)

    async def test_failed_download_is_reported_and_keeps_the_installed_model(self) -> None:
        assets = await self.installed()
        for fault in ({}, {QWEN.url: partial(BytesIO, b"x" * QWEN.size)}):
            with self.subTest(altered=bool(fault)):
                self.online = fault
                await self.install(assets, "qwen3")
                self.assertTrue(assets.catalog()["message"])
                self.assertEqual(assets.catalog()["messageModel"], "qwen3")
                self.assertFalse(self.model(assets, "qwen3")["installed"])
                paths = await assets.prepare("hy-mt3", Event())
                assert paths.model is not None
                self.assertEqual(paths.model.read_bytes(), CONTENT[HY.name])

    async def test_missing_space_is_reported_before_downloading(self) -> None:
        assets = self.assets()
        with mock.patch("shutil.disk_usage") as disk:
            disk.return_value.free = self.model(assets)["needed"] - 1
            await self.install(assets)
        self.assertTrue(assets.catalog()["message"])
        self.assertEqual(self.requests, [])

    async def test_download_reports_progress_and_refuses_a_second_one(self) -> None:
        assets, stream = await self.held()
        self.assertEqual(assets.catalog()["busy"], "hy-mt3")
        self.assertTrue(0 < assets.catalog()["progress"] < 1)
        with self.assertRaises(RuntimeError):
            assets.install("qwen3")
        with self.assertRaises(RuntimeError):
            await assets.prepare("hy-mt3", Event())
        stream.release.set()
        await self.idle(assets)
        self.assertTrue(self.model(assets)["installed"])
        self.assertNotIn(QWEN.url, self.requests)

    async def test_cancelled_install_can_be_retried(self) -> None:
        assets, stream = await self.held()
        assets.cancel()
        stream.release.set()
        await self.idle(assets)
        self.assertFalse(self.model(assets)["installed"])
        await self.install(assets)
        self.assertTrue(self.model(assets)["installed"])

    async def test_close_cancels_the_download_and_waits_for_it(self) -> None:
        assets, stream = await self.held()
        closing = asyncio.create_task(assets.close())
        await asyncio.sleep(0.05)
        self.assertFalse(closing.done())
        stream.release.set()
        await asyncio.wait_for(closing, TIMEOUT)
        self.assertEqual(assets.catalog()["busy"], "")
        self.assertFalse(self.model(assets)["installed"])

    async def test_unknown_model_is_refused(self) -> None:
        assets = self.assets()
        with self.assertRaises(ValueError):
            assets.install("other")
        with self.assertRaises(ValueError):
            await assets.prepare("other", Event())
        self.assertEqual(self.requests, [])

    async def test_switch_after_interruption_frees_previous_partial(self) -> None:
        assets = self.assets()
        leftover = self.root / f".{HY.name}.part"
        leftover.write_bytes(b"partial")
        await self.install(assets, "qwen3")
        self.assertFalse(leftover.exists())
        self.assertTrue(self.model(assets, "qwen3")["installed"])
