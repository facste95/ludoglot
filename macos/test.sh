#!/bin/bash
# Uses the already installed Hy-MT3 and reads only the synthetic windows of these checks.
# One of them belongs to a second process and takes the focus for a few seconds.
set -euo pipefail
cd "$(dirname "$0")/.."
sdk=/Library/Developer/CommandLineTools/SDKs/MacOSX26.5.sdk
[[ -d "$sdk" ]] || sdk=$(xcrun --show-sdk-path)
temp=$(mktemp -d out/smoke.XXXXXXXX)
trap 'rm -rf "$temp"' EXIT
ditto out/Ludoglot.app "$temp/Check.app"
sed '/^@main struct Ludoglot/,$d' macos/App.swift > "$temp/State.swift"
clang -isysroot "$sdk" -mmacosx-version-min=14.0 -fobjc-arc -c macos/Frame.m -o "$temp/frame.o"
sources=()
for f in macos/*.swift; do
    if [[ "$f" != macos/App.swift ]]; then sources+=("$f"); fi
done
program="$temp/Check.app/Contents/MacOS/Ludoglot"
swiftc -sdk "$sdk" -target arm64-apple-macos14.0 -swift-version 5 -parse-as-library \
    -import-objc-header macos/Frame.h "$temp/State.swift" "${sources[@]}" \
    macos/tests/*.swift "$temp/frame.o" -o "$program"
"$program" | tee "$temp/results"
grep -qx 'STOP OK' "$temp/results"
