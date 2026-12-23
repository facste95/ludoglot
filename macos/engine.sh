#!/bin/bash
# Build llama-server for the app from the pinned llama.cpp source, once. The official
# file also holds a web interface, HTTPS and a remote backend that Ludoglot never uses.
set -euo pipefail
cd "$(dirname "$0")/.."
tag=b13604
commit=eab7ba7ffcc21ecc0ec05004cf14c7ebdfc3cb2d
engine=out/engine-$tag
if [[ -x "$engine/llama-server" ]]; then echo "$engine"; exit 0; fi
mkdir -p out
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
{
    git init --quiet "$temp/source"
    git -C "$temp/source" fetch --quiet --depth 1 https://github.com/ggml-org/llama.cpp "$commit"
    git -C "$temp/source" checkout --quiet FETCH_HEAD
    paths="-ffile-prefix-map=$temp/source=llama.cpp"
    # The CPU features below are those of the first Apple Silicon, not of this Mac.
    cmake -S "$temp/source" -B "$temp/build" -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_OSX_ARCHITECTURES=arm64 -DCMAKE_OSX_DEPLOYMENT_TARGET=14.0 \
        -DCMAKE_C_FLAGS="$paths" -DCMAKE_CXX_FLAGS="$paths" -DCMAKE_OBJC_FLAGS="$paths" \
        -DBUILD_SHARED_LIBS=OFF -DGGML_METAL_EMBED_LIBRARY=ON -DGGML_OPENMP=OFF \
        -DGGML_NATIVE=OFF -DGGML_CPU_ARM_ARCH=armv8.2-a+dotprod+fp16 \
        -DLLAMA_BUILD_NUMBER="${tag#b}" -DLLAMA_BUILD_UI=OFF -DLLAMA_USE_PREBUILT_UI=OFF \
        -DLLAMA_OPENSSL=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_APP=OFF
    cmake --build "$temp/build" --target llama-server -j "$(sysctl -n hw.logicalcpu)"
    mkdir "$temp/engine"
    cp "$temp/build/bin/llama-server" "$temp/source/LICENSE" "$temp/engine/"
    strip -x "$temp/engine/llama-server"
    mv "$temp/engine" "$engine"
} >&2
echo "$engine"
