"""Several local models, with tiny files and a loopback server."""

import asyncio
import json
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

from support import needs_unix
from translate_game import catalog
from translate_game.assets import Assets, Paths
from translate_game.catalog import Artifact
from translate_game.install import unpack_runtime
from translate_game.runtime import LocalRuntime

TIMEOUT = 5
GEMMA_ID = "gemma4-e2b"


def release() -> bytes:
    archive = BytesIO()
    with tarfile.open(fileobj=archive, mode="w:gz") as bundle:
        info = tarfile.TarInfo("llama/llama-server")
        info.size = len(b"server")
        bundle.addfile(info, BytesIO(b"server"))
    return archive.getvalue()


CONTENT = {
    "engine.tar.gz": release(),
    "tesseract": b"ocr program",
    "eng.traineddata": b"english data",
    "hy.gguf": b"hy model",
    "gemma.gguf": b"gemma text model",
}


def artifact(name: str) -> Artifact:
    data = CONTENT[name]
    return Artifact(name, f"https://example.invalid/{name}", len(data), sha256(data).hexdigest())


ENGINE, OCR, ENGLISH, HY, GEMMA = map(artifact, CONTENT)
COMMON = (ENGINE, OCR, ENGLISH)


class MultiAssetsTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.requests: list[str] = []
        self.online = {
            f"https://example.invalid/{name}": partial(BytesIO, data)
            for name, data in CONTENT.items()
        }
        for patch in (
            mock.patch.multiple(
                catalog,
                MODELS={"hy-mt3": HY, "gemma4-e2b": GEMMA},
                COMMON=(ENGINE, OCR),
                ENGINE=ENGINE,
                OCR=OCR,
                READERS={"en": ENGLISH},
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

    def assets(self, server: Path | None = None) -> Assets:
        assets = Assets(self.root, bundled_server=server)
        self.addAsyncCleanup(assets.close)
        return assets

    async def install(self, assets: Assets, *models: str) -> None:
        for model in models:
            assets.install(model)
            async with asyncio.timeout(TIMEOUT):
                while assets.catalog()["busy"]:
                    await asyncio.sleep(0.01)

    async def installed(self, *models: str, server: Path | None = None) -> Assets:
        assets = self.assets(server)
        await self.install(assets, *models)
        self.online.clear()
        self.requests.clear()
        return assets

    async def test_extra_models_share_one_extracted_server(self) -> None:
        assets = await self.installed("hy-mt3", GEMMA_ID)
        with mock.patch("translate_game.assets.unpack_runtime", wraps=unpack_runtime) as unpack:
            paths = await assets.prepare("hy-mt3", Event(), (GEMMA_ID,))
        unpack.assert_called_once()
        assert paths.server is not None
        self.assertEqual(paths.server.read_bytes(), b"server")
        self.assertEqual(paths.model, self.root / HY.name)
        gemma = self.root / GEMMA.name
        self.assertEqual(paths.extra, {GEMMA_ID: gemma})

    async def test_ocr_only_with_an_extra_model_still_gets_the_server(self) -> None:
        assets = await self.installed(GEMMA_ID)
        paths = await assets.prepare("ocr-only", Event(), (GEMMA_ID,))
        assert paths.server is not None
        self.assertTrue(paths.server.exists())
        self.assertIsNone(paths.model)
        self.assertEqual(paths.extra, {GEMMA_ID: self.root / GEMMA.name})
        self.assertEqual(paths.ocr, self.root / OCR.name)

    async def test_bundled_server_prepares_only_the_weights(self) -> None:
        engine = Path("/engine")
        assets = await self.installed("hy-mt3", GEMMA_ID, server=engine)
        self.assertFalse((self.root / ENGINE.name).exists())
        paths = await assets.prepare("hy-mt3", Event(), (GEMMA_ID,))
        expected = Paths(
            engine,
            self.root / HY.name,
            Path(),
            Path(),
            {GEMMA_ID: self.root / GEMMA.name},
        )
        self.assertEqual(paths, expected)

    async def test_every_selected_file_is_verified_before_extraction(self) -> None:
        assets = await self.installed("hy-mt3", GEMMA_ID)
        for item in (HY, GEMMA):
            with self.subTest(file=item.name):
                path = self.root / item.name
                path.write_bytes(b"x" * item.size)
                with self.assertRaises(ValueError):
                    await assets.prepare("hy-mt3", Event(), (GEMMA_ID,))
                self.assertEqual(list(self.root.glob("engine-session-*")), [])
                path.write_bytes(CONTENT[item.name])
        self.assertEqual(self.requests, [])
        self.assertIsNotNone((await assets.prepare("hy-mt3", Event(), (GEMMA_ID,))).extra)

    async def test_cancelled_preparation_extracts_nothing(self) -> None:
        assets = await self.installed("hy-mt3", GEMMA_ID)
        cancel = Event()
        cancel.set()
        with self.assertRaises(InterruptedError):
            await assets.prepare("hy-mt3", cancel, (GEMMA_ID,))
        self.assertEqual(list(self.root.glob("engine-session-*")), [])

    async def test_unknown_extra_is_refused(self) -> None:
        assets = await self.installed("hy-mt3")
        for extra in ("other", "ocr-only"):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                await assets.prepare("hy-mt3", Event(), (extra,))

    def test_the_old_picture_model_is_removed(self) -> None:
        name = catalog.OBSOLETE[0]
        for path in (self.root / name, self.root / f".{name}.part", self.root / GEMMA.name):
            path.write_bytes(b"x")
        Assets(self.root)
        self.assertEqual([path.name for path in self.root.iterdir()], [GEMMA.name])


# Replies to every request and records its arguments and the last body next to the model.
SERVER = r"""#!/usr/bin/env python3
import json, sys, socketserver
from http.server import BaseHTTPRequestHandler
from pathlib import Path

model = Path(sys.argv[sys.argv.index("-m") + 1])
model.with_suffix(".args").write_text(json.dumps(sys.argv))

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self):
        data = json.dumps({"choices": [{"message": {"content": "ok"}}]}).encode()
        self.send_response(200)
        self.end_headers()
        self.wfile.write(data)

    do_GET = reply

    def do_POST(self):
        model.with_suffix(".body").write_bytes(
            self.rfile.read(int(self.headers["Content-Length"]))
        )
        self.reply()

socketserver.UnixStreamServer(sys.argv[sys.argv.index("--host") + 1], Handler).serve_forever()
"""


@needs_unix
class ServerTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.server = self.root / "llama-server"
        self.server.write_text(SERVER)
        self.server.chmod(0o700)

    async def started(self, model_id: str) -> LocalRuntime:
        runtime = LocalRuntime(self.server, self.root / "model.gguf", model_id)
        self.addAsyncCleanup(runtime.close)
        await asyncio.wait_for(runtime.start(), TIMEOUT)
        return runtime

    def recorded(self, suffix: str) -> Any:
        return json.loads((self.root / f"model.{suffix}").read_text())

    def option(self, name: str) -> str:
        args: list[str] = self.recorded("args")
        return args[args.index(name) + 1]

    async def test_a_general_model_reads_one_text_at_a_time(self) -> None:
        runtime = await self.started("gemma4-e2b")
        self.assertEqual(self.option("-c"), "2048")
        await runtime.generate("Describe")
        self.assertEqual(
            self.recorded("body"), {"messages": [{"role": "user", "content": "Describe"}]}
        )
