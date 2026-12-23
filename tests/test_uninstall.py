"""Remove models from a temporary folder. The files are synthetic and nothing is downloaded."""

import asyncio
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path
from threading import Event
from unittest import mock
from urllib.error import URLError

from translate_game import catalog
from translate_game.assets import Assets
from translate_game.catalog import Artifact

REFUSED = (ValueError, RuntimeError)


def artifact(name: str) -> Artifact:
    data = name.encode()
    return Artifact(name, f"https://example.invalid/{name}", len(data), sha256(data).hexdigest())


ENGINE, OCR, ENGLISH, HY, QWEN, GEMMA, PROJECTOR = map(
    artifact, ("engine", "ocr", "eng", "hy.gguf", "qwen.gguf", "gemma.gguf", "projector.gguf")
)
COMMON = (ENGINE, OCR, ENGLISH)
MODELS = {"hy-mt3": HY, "qwen3": QWEN, "gemma4-e2b": GEMMA}
INSTALLED = {item.name for item in (*COMMON, *MODELS.values(), PROJECTOR)}


class UninstallTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name) / "assets"
        self.outside = Path(directory.name) / "outside.gguf"
        self.outside.write_bytes(HY.name.encode())
        for patch in (
            mock.patch.multiple(
                catalog,
                MODELS=MODELS,
                COMMON=COMMON,
                ENGINE=ENGINE,
                OCR=OCR,
                ENGLISH=ENGLISH,
                PROJECTOR=PROJECTOR,
                VISION=(GEMMA, PROJECTOR),
            ),
            mock.patch("translate_game.install.urlopen", side_effect=URLError("offline")),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.assets = Assets(self.root)
        self.addAsyncCleanup(self.assets.close)
        for name in INSTALLED:
            (self.root / name).write_bytes(name.encode())

    def files(self) -> set[str]:
        return {path.name for path in self.root.iterdir()}

    def test_only_the_chosen_model_is_removed(self) -> None:
        self.assets.uninstall("qwen3")
        self.assertEqual(self.files(), INSTALLED - {QWEN.name})
        models = self.assets.catalog()["models"]
        self.assertFalse(models["qwen3"]["installed"])
        self.assertTrue(models["hy-mt3"]["installed"])

    def test_removing_vision_keeps_the_text_model_it_shares(self) -> None:
        self.assets.uninstall("gemma-vision")
        self.assertEqual(self.files(), INSTALLED - {PROJECTOR.name})
        state = self.assets.catalog()
        self.assertFalse(state["vision"]["installed"])
        self.assertTrue(state["models"]["gemma4-e2b"]["installed"])

    def test_only_catalog_models_can_be_named(self) -> None:
        for model in ("other", "", "../outside.gguf", str(self.outside), HY.name, "ocr-only"):
            with self.subTest(model=model), self.assertRaises(REFUSED):
                self.assets.uninstall(model)
        self.assertEqual(self.files(), INSTALLED)
        self.assertTrue(self.outside.exists())

    def test_a_link_is_refused_and_its_target_is_kept(self) -> None:
        link = self.root / HY.name
        link.unlink()
        link.symlink_to(self.outside)
        with self.assertRaises(REFUSED):
            self.assets.uninstall("hy-mt3")
        self.assertTrue(link.is_symlink())
        self.assertEqual(self.outside.read_bytes(), HY.name.encode())

    async def test_nothing_is_removed_during_an_installation(self) -> None:
        self.assets.install("hy-mt3")
        with self.assertRaises(REFUSED):
            self.assets.uninstall("qwen3")
        self.assertIn(QWEN.name, self.files())

    async def test_nothing_is_removed_while_a_session_prepares_its_files(self) -> None:
        cancel = Event()
        preparing = asyncio.create_task(self.assets.prepare("ocr-only", cancel))
        await asyncio.sleep(0)
        with self.assertRaises(REFUSED):
            self.assets.uninstall("qwen3")
        self.assertIn(QWEN.name, self.files())
        await preparing


class CatalogTest(unittest.TestCase):
    def test_two_larger_models_join_the_existing_ones(self) -> None:
        self.assertLessEqual({"hy-mt3", "qwen3", "gemma4-e2b"}, catalog.MODELS.keys())
        size = catalog.MODELS["qwen3"].size
        for model in ("qwen3-1.7b", "qwen3-4b"):
            with self.subTest(model=model):
                self.assertIn(model, catalog.MODELS)
                item = catalog.MODELS[model]
                # A fixed revision and a checksum keep the download reproducible.
                self.assertRegex(item.url, r"^https://huggingface\.co/.+/resolve/[0-9a-f]{40}/")
                self.assertRegex(item.sha256, r"^[0-9a-f]{64}$")
                self.assertGreater(item.size, size)
                size = item.size
