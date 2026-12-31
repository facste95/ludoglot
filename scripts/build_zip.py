"""Build the installable Decky ZIP from the sources and the bundled frontend."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parent.parent
PLUGIN_FILES = (
    "LICENSE",
    "THIRD_PARTY.md",
    "assets/fonts/OFL.txt",
    "dist/index.js",
    "docs/LGPL-2.1.txt",
    "main.py",
    "package.json",
    "plugin.json",
)
FILE_MODE = 0o100644
UNIX_SYSTEM = 3


def build_archive() -> Path:
    name = json.loads((ROOT / "plugin.json").read_text("utf-8"))["name"]
    modules = (ROOT / "py_modules" / "translate_game").glob("*.py")
    sources = sorted([*(ROOT / file for file in PLUGIN_FILES), *modules])

    output = ROOT / "out" / f"{name}.zip"
    output.parent.mkdir(exist_ok=True)
    # A missing input or interrupted build must leave the previous package usable.
    with TemporaryDirectory(dir=output.parent) as folder:
        staged = Path(folder) / output.name
        with ZipFile(staged, "w") as archive:
            for source in sources:
                # Default ZipInfo date, fixed mode and no compression keep the bytes
                # independent of the checkout, the host and the zlib version.
                entry = ZipInfo(f"{name}/{source.relative_to(ROOT).as_posix()}")
                entry.create_system = UNIX_SYSTEM
                entry.external_attr = FILE_MODE << 16
                archive.writestr(entry, source.read_bytes())
        staged.replace(output)
    return output


if __name__ == "__main__":
    print(build_archive())
