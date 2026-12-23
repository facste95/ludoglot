#!/bin/bash
# Local Apple Silicon test build. Use a standalone Python 3.12 from uv and
# llama-b13604-bin-macos-arm64.tar.gz from the official llama.cpp release.
set -euo pipefail
cd "$(dirname "$0")/.."
archive=${1:?Pass the macOS arm64 llama.cpp b13604 archive}
expected=6f1b5a131eb41899f116b56f26fb7d41853b9eafc8d960d6f9e5231b8c109b9a
[[ $(shasum -a 256 "$archive" | cut -d' ' -f1) == "$expected" ]] || { echo "Invalid archive"; exit 1; }
python=$(uv python find --offline --managed-python 3.12)
prefix=$("$python" -I -c 'import sys;print(sys.base_prefix)')
sdk=/Library/Developer/CommandLineTools/SDKs/MacOSX26.5.sdk
[[ -d "$sdk" ]] || sdk=$(xcrun --show-sdk-path)
mkdir -p out
temp=$(mktemp -d out/mac.XXXXXXXX)
trap 'rm -rf "$temp"' EXIT
app=$temp/Ludoglot.app
bin=$app/Contents/MacOS
res=$app/Contents/Resources
mkdir -p "$bin" "$res/engine" "$res/py_modules/translate_game" "$res/python/bin" "$res/python/lib"
clang -isysroot "$sdk" -mmacosx-version-min=14.0 -fobjc-arc -c macos/Frame.m -o "$temp/frame.o"
swiftc -sdk "$sdk" -target arm64-apple-macos14.0 -swift-version 5 -parse-as-library \
    -import-objc-header macos/Frame.h macos/*.swift "$temp/frame.o" -o "$bin/Ludoglot"
cat > "$app/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleDevelopmentRegion</key><string>en</string>
<key>CFBundleName</key><string>Ludoglot</string>
<key>CFBundleDisplayName</key><string>Ludoglot</string>
<key>CFBundleIdentifier</key><string>it.translategame.desktop</string>
<key>CFBundleVersion</key><string>8</string>
<key>CFBundleShortVersionString</key><string>0.5.0</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleExecutable</key><string>Ludoglot</string>
<key>CFBundleIconFile</key><string>Ludoglot</string>
<key>LSMinimumSystemVersion</key><string>14.0</string>
<key>NSHighResolutionCapable</key><true/>
<key>NSScreenCaptureUsageDescription</key><string>Ludoglot reads text locally in the window you select.</string>
</dict></plist>
PLIST
icons=$temp/Ludoglot.iconset
mkdir "$icons"
for size in 16 32 128 256 512; do
    sips -z $size $size assets/app-icon.png --out "$icons/icon_${size}x$size.png" > /dev/null
    sips -z $((size * 2)) $((size * 2)) assets/app-icon.png --out "$icons/icon_${size}x$size@2x.png" > /dev/null
done
iconutil -c icns "$icons" -o "$res/Ludoglot.icns"
cp macos/bridge.py "$res"
cp -R macos/licenses "$res/licenses"
cp LICENSE THIRD_PARTY.md "$res/licenses/"
cp py_modules/translate_game/*.py "$res/py_modules/translate_game/"
cp "$prefix/bin/python3.12" "$res/python/bin/"
"$python" -I - "$prefix" "$res" <<'PY'
import shutil,sys
from pathlib import Path
src=Path(sys.argv[1])/"lib/python3.12"
dst=Path(sys.argv[2])/"python/lib/python3.12"
shutil.copytree(src,dst,ignore=shutil.ignore_patterns("__pycache__","*.pyc","site-packages","tkinter","_tkinter*","ensurepip","idlelib","test"))
PY
# uv writes its own folder in this file. The app must not contain paths of this Mac.
sed -i '' "s#$prefix#/install#g" "$res/python/lib/python3.12/"_sysconfigdata_*.py
tar -xzf "$archive" -C "$temp"
runtime="$temp/llama-b13604"
cp -L "$runtime/llama-server" "$runtime/"*.1.dylib "$runtime/libllama-server-impl.dylib" "$runtime/LICENSE" "$res/engine/"
codesign --force --sign - --timestamp=none "$app"
codesign --verify --strict "$app"
if [[ -d out/Ludoglot.app ]]; then mv out/Ludoglot.app "$temp/previous.app"; fi
mv "$app" out/Ludoglot.app
ditto -c -k --keepParent out/Ludoglot.app out/Ludoglot-macOS-arm64.zip

