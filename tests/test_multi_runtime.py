"""Several local models and the separate projector, with tiny files and a loopback server."""

import asyncio
import base64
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

from translate_game import catalog
from translate_game.assets import Assets, Paths
from translate_game.catalog import Artifact
from translate_game.install import EXTRACT_SPACE, unpack_runtime
from translate_game.runtime import LocalRuntime

TIMEOUT = 5
VISION = "gemma-vision"
PNG = b"\x89PNG\r\n\x1a\nprivate pixels"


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
    "mmproj.gguf": b"gemma projector",
}


def artifact(name: str) -> Artifact:
    data = CONTENT[name]
    return Artifact(name, f"https://example.invalid/{name}", len(data), sha256(data).hexdigest())


ENGINE, OCR, ENGLISH, HY, GEMMA, PROJECTOR = map(artifact, CONTENT)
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
                VISION=(GEMMA, PROJECTOR),
                PROJECTOR=PROJECTOR,
                COMMON=COMMON,
                ENGINE=ENGINE,
                OCR=OCR,
                ENGLISH=ENGLISH,
            ),
            mock.patch("translate_game.install.urlopen", self.open),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def open(self, url: str, timeout: float) -> BytesIO:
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

    async def test_projector_is_pinned_and_downloaded_only_on_request(self) -> None:
        assets = self.assets()
        await self.install(assets, "gemma4-e2b")
        self.assertNotIn(PROJECTOR.url, self.requests)
        vision = assets.catalog()["vision"]
        self.assertFalse(vision["installed"])
        self.assertEqual(vision["size"], GEMMA.size + PROJECTOR.size)
        self.assertEqual(vision["needed"], PROJECTOR.size + EXTRACT_SPACE)
        self.requests.clear()
        await self.install(assets, VISION)
        self.assertEqual(self.requests, [PROJECTOR.url])
        self.assertTrue(assets.catalog()["vision"]["installed"])

    async def test_vision_install_covers_the_text_model(self) -> None:
        assets = await self.installed(VISION)
        info = assets.catalog()
        self.assertTrue(info["vision"]["installed"])
        self.assertTrue(info["models"]["gemma4-e2b"]["installed"])
        self.assertFalse(info["models"]["hy-mt3"]["installed"])

    async def test_vision_as_first_model_returns_the_text_file(self) -> None:
        paths = await (await self.installed(VISION)).prepare(VISION, Event())
        self.assertEqual(paths.model, self.root / GEMMA.name)
        self.assertEqual(paths.projector, self.root / PROJECTOR.name)
        self.assertIsNone(paths.extra)
        self.assertEqual(self.requests, [])

    async def test_extra_models_share_one_extracted_server(self) -> None:
        assets = await self.installed("hy-mt3", VISION)
        with mock.patch("translate_game.assets.unpack_runtime", wraps=unpack_runtime) as unpack:
            paths = await assets.prepare("hy-mt3", Event(), ("gemma4-e2b", VISION))
        unpack.assert_called_once()
        assert paths.server is not None
        self.assertEqual(paths.server.read_bytes(), b"server")
        self.assertEqual(paths.model, self.root / HY.name)
        gemma = self.root / GEMMA.name
        self.assertEqual(paths.extra, {"gemma4-e2b": gemma, VISION: gemma})
        self.assertEqual(paths.projector, self.root / PROJECTOR.name)

    async def test_text_models_never_select_an_installed_projector(self) -> None:
        assets = await self.installed("hy-mt3", VISION)
        paths = await assets.prepare("hy-mt3", Event(), ("gemma4-e2b",))
        self.assertIsNone(paths.projector)

    async def test_ocr_only_with_an_extra_model_still_gets_the_server(self) -> None:
        assets = await self.installed(VISION)
        paths = await assets.prepare("ocr-only", Event(), (VISION,))
        assert paths.server is not None
        self.assertTrue(paths.server.exists())
        self.assertIsNone(paths.model)
        self.assertEqual(paths.extra, {VISION: self.root / GEMMA.name})
        self.assertEqual(paths.ocr, self.root / OCR.name)

    async def test_bundled_server_prepares_only_the_weights(self) -> None:
        engine = Path("/engine")
        assets = await self.installed("hy-mt3", VISION, server=engine)
        self.assertFalse((self.root / ENGINE.name).exists())
        paths = await assets.prepare("hy-mt3", Event(), (VISION,))
        expected = Paths(
            engine,
            self.root / HY.name,
            Path(),
            Path(),
            {VISION: self.root / GEMMA.name},
            self.root / PROJECTOR.name,
        )
        self.assertEqual(paths, expected)

    async def test_every_selected_file_is_verified_before_extraction(self) -> None:
        assets = await self.installed("hy-mt3", VISION)
        for item in (HY, GEMMA, PROJECTOR):
            with self.subTest(file=item.name):
                path = self.root / item.name
                path.write_bytes(b"x" * item.size)
                with self.assertRaises(ValueError):
                    await assets.prepare("hy-mt3", Event(), (VISION,))
                self.assertEqual(list(self.root.glob("engine-session-*")), [])
                path.write_bytes(CONTENT[item.name])
        self.assertEqual(self.requests, [])
        self.assertIsNotNone((await assets.prepare("hy-mt3", Event(), (VISION,))).projector)

    async def test_cancelled_preparation_extracts_nothing(self) -> None:
        assets = await self.installed("hy-mt3", VISION)
        cancel = Event()
        cancel.set()
        with self.assertRaises(InterruptedError):
            await assets.prepare("hy-mt3", cancel, (VISION,))
        self.assertEqual(list(self.root.glob("engine-session-*")), [])

    async def test_unknown_extra_is_refused(self) -> None:
        assets = await self.installed("hy-mt3")
        for extra in ("other", "ocr-only"):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                await assets.prepare("hy-mt3", Event(), (extra,))

    def test_restart_removes_a_partial_projector(self) -> None:
        partial_file = self.root / f".{PROJECTOR.name}.part"
        partial_file.write_bytes(b"partial")
        Assets(self.root)
        self.assertFalse(partial_file.exists())


class PinnedProjectorTest(unittest.TestCase):
    def test_official_file(self) -> None:
        self.assertEqual(
            catalog.PROJECTOR,
            Artifact(
                "gemma-4-E2B-it-mmproj.gguf",
                "https://huggingface.co/google/gemma-4-E2B-it-qat-q4_0-gguf/resolve/"
                "675cff42a74c774d6cb76f76d8eacb49b48c9b93/gemma-4-E2B-it-mmproj.gguf",
                986833664,
                "021059cce659fe7f9170d5599761d7bbaf644b798dab9503aca30dc43e6beb14",
            ),
        )
        # Vision is an extra download, never a translation model of its own.
        self.assertNotIn(VISION, catalog.MODELS)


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


class VisionRuntimeTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.server = self.root / "llama-server"
        self.server.write_text(SERVER)
        self.server.chmod(0o700)

    async def started(self, model_id: str, projector: Path | None = None) -> LocalRuntime:
        runtime = LocalRuntime(self.server, self.root / "model.gguf", model_id, projector)
        self.addAsyncCleanup(runtime.close)
        await asyncio.wait_for(runtime.start(), TIMEOUT)
        return runtime

    def recorded(self, suffix: str) -> Any:
        return json.loads((self.root / f"model.{suffix}").read_text())

    def option(self, name: str) -> str:
        args: list[str] = self.recorded("args")
        return args[args.index(name) + 1]

    async def test_image_is_sent_inline_to_a_model_with_a_projector(self) -> None:
        projector = self.root / "mmproj.gguf"
        runtime = await self.started(VISION, projector)
        self.assertEqual(self.option("--mmproj"), str(projector))
        self.assertGreaterEqual(int(self.option("-c")), 4096)
        self.assertEqual(self.option("--reasoning"), "off")
        self.assertEqual(await runtime.generate("Describe", PNG), "ok")
        url = f"data:image/png;base64,{base64.b64encode(PNG).decode()}"
        content = [
            {"type": "image_url", "image_url": {"url": url}},
            {"type": "text", "text": "Describe"},
        ]
        self.assertEqual(
            self.recorded("body"), {"messages": [{"role": "user", "content": content}]}
        )

    async def test_text_only_defaults_are_unchanged(self) -> None:
        runtime = await self.started("gemma4-e2b")
        self.assertNotIn("--mmproj", self.recorded("args"))
        self.assertEqual(self.option("-c"), "2048")
        await runtime.generate("Describe")
        self.assertEqual(
            self.recorded("body"), {"messages": [{"role": "user", "content": "Describe"}]}
        )

    async def test_unusable_images_are_refused_before_sending(self) -> None:
        text_only = await self.started("gemma4-e2b")
        with self.assertRaises(ValueError):
            await text_only.generate("Describe", PNG)
        await text_only.close()
        vision = await self.started(VISION, self.root / "mmproj.gguf")
        for image in (b"", b"\xff\xd8\xff\xe0 private pixels", PNG.ljust(4 * 1024 * 1024 + 1)):
            with self.subTest(size=len(image)), self.assertRaises(ValueError) as error:
                await vision.generate("Describe", image)
            self.assertNotIn("private", str(error.exception))
        self.assertFalse((self.root / "model.body").exists())
