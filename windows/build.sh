#!/bin/bash
# Build the Windows app, x64, with a standalone Python 3.12 from uv and the official llama.cpp
# engine. It works on a Mac, on Linux and in Git Bash on Windows.
# It needs the .NET 10 SDK, uv and curl. The app is not signed.
set -euo pipefail
cd "$(dirname "$0")/.."
command -v dotnet > /dev/null || { echo "Install the .NET 10 SDK and put dotnet on PATH" >&2; exit 1; }
export DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_GENERATE_ASPNET_CERTIFICATE=false DOTNET_NOLOGO=1
version=$(sed -n 's/^  "version": "\(.*\)",$/\1/p' package.json)
tag=b13604
archive=llama-$tag-bin-win-vulkan-x64.zip
sha=9abf9b95fa803fb9f8a716b9460283511e4ac590310b72685f8b80932af94e27
cache=out/windows/download
python=cpython-3.12-windows-x86_64-none
mkdir -p "$cache"

if [[ ! -f $cache/$archive ]]; then
    curl -fsSL -o "$cache/$archive.part" "https://github.com/ggml-org/llama.cpp/releases/download/$tag/$archive"
    mv "$cache/$archive.part" "$cache/$archive"
fi
found=$( (shasum -a 256 "$cache/$archive" 2> /dev/null || sha256sum "$cache/$archive") | cut -d ' ' -f 1)
[[ $found == "$sha" ]] || { echo "Wrong checksum: $cache/$archive" >&2; exit 1; }
uv python install --quiet --no-bin --no-registry --install-dir "$cache/python" "$python"
find "$cache/python" -maxdepth 1 -type l -delete  # A shortcut that only works on Windows.
prefix=$(find "$cache/python" -maxdepth 1 -name 'cpython-3.12.*-windows-x86_64-none' | sort -V | tail -1)

temp=$(mktemp -d out/windows/app.XXXXXXXX)
trap 'rm -rf "$temp"' EXIT
app=$temp/Ludoglot
dotnet publish windows/Ludoglot.csproj --configuration Release --runtime win-x64 --self-contained \
    -p:Version="$version" -p:DebugType=none --nologo --verbosity quiet --output "$app"
mkdir -p "$app/engine" "$app/py_modules/translate_game" "$app/python" "$app/licenses"
cp desktop/bridge.py "$app/"
cp py_modules/translate_game/*.py "$app/py_modules/translate_game/"
# Only the server and what it loads: no other tools and no remote backend.
uv run --isolated --no-project --python 3.12 python - "$cache/$archive" "$app/engine" << 'END'
import fnmatch
import sys
import zipfile

WANTED = """llama-server.exe llama-server-impl.dll llama.dll llama-common.dll mtmd.dll ggml.dll
ggml-base.dll ggml-cpu-*.dll ggml-vulkan.dll libomp.dll LICENSE-LLVM-OpenMP""".split()
with zipfile.ZipFile(sys.argv[1]) as archive:
    for pattern in WANTED:
        names = fnmatch.filter(archive.namelist(), pattern)
        if not names:
            sys.exit(f"{pattern} is not in {sys.argv[1]}")
        archive.extractall(sys.argv[2], names)
END
# Python and llama-server use the Visual C++ Redistributable installed on the PC.
cp "$prefix"/{python.exe,python3.dll,python312.dll,LICENSE.txt} "$app/python/"
cp -R "$prefix/DLLs" "$app/python/DLLs"
rm -f "$app/python/DLLs"/{_tkinter.pyd,tcl*.dll,tk*.dll,_test*.pyd,*.lib}
mkdir "$app/python/Lib"
(cd "$prefix/Lib" && tar -cf - --exclude __pycache__ --exclude site-packages --exclude tkinter \
    --exclude ensurepip --exclude idlelib --exclude test --exclude turtledemo .) | tar -xf - -C "$app/python/Lib"
cp LICENSE THIRD_PARTY.md "$app/licenses/"
cp -R macos/licenses/. "$app/licenses/"
cp -R windows/licenses/. "$app/licenses/"
# Take the notices from the same NuGet packs as the published binaries.
uv run --isolated --no-project --python 3.12 python - "$app" << 'END'
import json
import shutil
import sys
from pathlib import Path

app = Path(sys.argv[1])
assets = json.loads(Path("out/windows/obj/Ludoglot/project.assets.json").read_bytes())
packs = Path(assets["project"]["restore"]["packagesPath"])
libraries = json.loads((app / "Ludoglot.deps.json").read_bytes())["libraries"]
for name, files in [
    ("Microsoft.NETCore.App.Runtime.win-x64", ["LICENSE.TXT", "THIRD-PARTY-NOTICES.TXT"]),
    ("Microsoft.WindowsDesktop.App.Runtime.win-x64", ["LICENSE"]),
]:
    version = next(key.split("/")[1] for key in libraries if key.startswith(f"runtimepack.{name}/"))
    for file in files:
        shutil.copyfile(packs / name.lower() / version / file, app / "licenses" / f"{name}-{file}")
END

name=Ludoglot-$version-Windows-x64.zip
(cd "$temp" && uv run --isolated --no-project --python 3.12 python -m zipfile -c "$name" Ludoglot)
mv "$temp/$name" "out/$name"
rm -rf out/windows/Ludoglot
mv "$app" out/windows/Ludoglot
echo "out/$name"
