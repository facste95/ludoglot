#!/bin/bash
# Check the parts of the Windows app that need no window. On Windows it uses the app of build.sh,
# with its own Python. On a Mac or on Linux it uses the Python of uv.
set -euo pipefail
cd "$(dirname "$0")/.."
command -v dotnet > /dev/null || { echo "Install the .NET 10 SDK and put dotnet on PATH" >&2; exit 1; }
export DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_GENERATE_ASPNET_CERTIFICATE=false DOTNET_NOLOGO=1
app=out/windows/Ludoglot
python=$app/python/python.exe
if [[ ${OS:-} != Windows_NT ]]; then python=$(uv python find 3.12); fi
[[ -d $app ]] || { echo "Run windows/build.sh first" >&2; exit 1; }
dotnet run --project windows/tests/Checks.csproj --configuration Release -- "$python" "$app"
# Check the files that will be shipped, including UTF-16 paths in Windows binaries.
uv run --isolated --no-project --python 3.12 python - "$HOME" "$PWD" << 'PY'
import json
import sys
import zipfile
from pathlib import Path

version = json.loads(Path("package.json").read_bytes())["version"]
paths = [p.encode(codec) for p in sys.argv[1:] for codec in ("utf-8", "utf-16le")]
with zipfile.ZipFile(f"out/Ludoglot-{version}-Windows-x64.zip") as archive:
    for file in Path("windows/licenses").rglob("*"):
        if file.is_file() and archive.read("Ludoglot/" + file.relative_to("windows").as_posix()) != file.read_bytes():
            sys.exit(f"Wrong notice: {file}")
    for name in archive.namelist():
        if name.startswith("Ludoglot/python/vcruntime"):
            sys.exit(f"Unexpected Visual C++ runtime: {name}")
        data = archive.read(name)
        if any(path in data for path in paths):
            sys.exit(f"{name} contains a local path")
    for name in [
        "engine/LICENSE-LLVM-OpenMP", "python/LICENSE.txt",
        "licenses/Microsoft.NETCore.App.Runtime.win-x64-THIRD-PARTY-NOTICES.TXT",
        "licenses/Microsoft.WindowsDesktop.App.Runtime.win-x64-LICENSE",
    ]:
        if not archive.read(f"Ludoglot/{name}"):
            sys.exit(f"Empty notice: {name}")
    if archive.read("Ludoglot/Ludoglot.dll") != Path("out/windows/Ludoglot/Ludoglot.dll").read_bytes():
        sys.exit("The Windows ZIP and the tested app differ")
PY
