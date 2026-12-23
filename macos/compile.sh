#!/bin/bash
# Compile Swift files with the capture module: compile.sh <program> <file.swift>...
# OPTIMIZE=-Onone keeps the messages of failed checks, which an optimized program drops.
set -euo pipefail
cd "$(dirname "$0")/.."
program=$1
shift
sdk=/Library/Developer/CommandLineTools/SDKs/MacOSX26.5.sdk
[[ -d "$sdk" ]] || sdk=$(xcrun --show-sdk-path)
frame=$(mktemp -d)
trap 'rm -rf "$frame"' EXIT
clang -isysroot "$sdk" -mmacosx-version-min=14.0 -fobjc-arc -O -c macos/Frame.m -o "$frame/frame.o"
swiftc "${OPTIMIZE:--O}" -sdk "$sdk" -target arm64-apple-macos14.0 -swift-version 5 -parse-as-library \
    -import-objc-header macos/Frame.h "$@" "$frame/frame.o" -o "$program"
