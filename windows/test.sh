#!/bin/bash
# Check the parts of the Windows app that need no window. On Windows it uses the app of build.sh,
# with its own Python. On a Mac or on Linux it uses the Python of uv.
set -euo pipefail
cd "$(dirname "$0")/.."
export DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_GENERATE_ASPNET_CERTIFICATE=false DOTNET_NOLOGO=1
app=out/windows/Ludoglot
python=$app/python/python.exe
if [[ ${OS:-} != Windows_NT ]]; then python=$(uv python find 3.12); fi
[[ -d $app ]] || { echo "Run windows/build.sh first" >&2; exit 1; }
dotnet run --project windows/tests/Checks.csproj --configuration Release -- "$python" "$app"
