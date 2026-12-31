import base64
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent.parent
ARCHIVE = ROOT / "out" / "Ludoglot.zip"
# AtkinsonHyperlegibleNext-Medium.woff2 and OFL.txt of googlefonts/atkinson-hyperlegible-next at
# commit 7925f50f649b3813257faf2f4c0b381011f434f1.
FONT = "bfc725eb446c7f1fb5671e42ee95f2ca7380e81edefcbf0ae725f9287c96613b"
FONT_LICENCE = "aca6a428580965d2297d1b718042dd427c2a9443ece3b0d02d758e161e0c4030"

# Mirrors how Decky Loader starts a plugin: py_modules is appended to sys.path,
# main.py is executed by path and Plugin is instantiated.
LOAD_PLUGIN = """
import runpy, sys
sys.path.append("py_modules")
runpy.run_path("main.py")["Plugin"]()
import translate_game
"""


class PackageTest(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        with ZipFile(ARCHIVE) as archive:
            self.names = archive.namelist()
            archive.extractall(directory.name)
        self.plugin = Path(directory.name) / "Ludoglot"

    def test_contains_only_the_loader_files_and_the_licences(self) -> None:
        modules = (ROOT / "py_modules" / "translate_game").glob("*.py")
        expected = [
            "Ludoglot/LICENSE",
            "Ludoglot/THIRD_PARTY.md",
            "Ludoglot/assets/fonts/OFL.txt",
            "Ludoglot/dist/index.js",
            "Ludoglot/docs/LGPL-2.1.txt",
            "Ludoglot/main.py",
            "Ludoglot/package.json",
            "Ludoglot/plugin.json",
            *(f"Ludoglot/{path.relative_to(ROOT).as_posix()}" for path in modules),
        ]
        self.assertCountEqual(self.names, expected)

    def test_the_legible_font_is_in_the_bundle_with_its_licence(self) -> None:
        bundle = (self.plugin / "dist" / "index.js").read_text("utf-8")
        # Every WOFF2 file starts with "wOF2", which is "d09GMg" in base64.
        fonts = re.findall(r"d09GMg[A-Za-z0-9+/]{1000,}=*", bundle)
        digests = [hashlib.sha256(base64.b64decode(font)).hexdigest() for font in fonts]
        self.assertEqual(digests, [FONT], "the official file, once")
        licence = self.plugin / "assets" / "fonts" / "OFL.txt"
        self.assertTrue(licence.is_file(), "the licence of the font is missing")
        self.assertEqual(hashlib.sha256(licence.read_bytes()).hexdigest(), FONT_LICENCE)

    def test_does_not_request_root(self) -> None:
        manifest = json.loads((self.plugin / "plugin.json").read_text("utf-8"))
        self.assertEqual(manifest["flags"], [])

    def test_backend_loads_from_the_extracted_package(self) -> None:
        result = subprocess.run(
            [sys.executable, "-I", "-c", LOAD_PLUGIN],
            check=False,
            cwd=self.plugin,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_does_not_contain_paths_of_the_build_machine(self) -> None:
        for path in self.plugin.rglob("*"):
            if path.is_file():
                with self.subTest(path=path.name):
                    self.assertNotIn(str(Path.home()).encode(), path.read_bytes())

    def test_rebuild_from_a_fresh_copy_is_identical(self) -> None:
        shutil.copytree(ROOT / "scripts", self.plugin / "scripts")
        subprocess.run([sys.executable, self.plugin / "scripts" / "build_zip.py"], check=True)
        rebuilt = self.plugin / "out" / "Ludoglot.zip"
        self.assertEqual(rebuilt.read_bytes(), ARCHIVE.read_bytes())

    def test_failed_build_preserves_the_previous_archive(self) -> None:
        shutil.copytree(ROOT / "scripts", self.plugin / "scripts")
        output = self.plugin / "out" / ARCHIVE.name
        output.parent.mkdir()
        shutil.copyfile(ARCHIVE, output)
        (self.plugin / "dist" / "index.js").unlink()
        result = subprocess.run(
            [sys.executable, self.plugin / "scripts" / "build_zip.py"],
            check=False,
            capture_output=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(output.read_bytes(), ARCHIVE.read_bytes())
        self.assertEqual(list(output.parent.iterdir()), [output])
