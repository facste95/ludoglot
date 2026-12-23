#!/bin/bash
# Build both packages on this Mac and upload them to a DRAFT release on GitHub.
# It uses a clean copy of the main branch on GitHub, so local changes are left out.
# Pass --build-only to stop before the upload.
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD
upload=yes
if [[ "${1:-}" == --build-only ]]; then upload=no; fi

llama=b13604
archive=$root/out/llama-$llama-bin-macos-arm64.tar.gz
mkdir -p out
if [[ ! -f "$archive" ]]; then
    curl -fL --retry 3 -o "$archive.part" \
        "https://github.com/ggml-org/llama.cpp/releases/download/$llama/$(basename "$archive")"
    mv "$archive.part" "$archive"
fi

git fetch --quiet origin main
commit=$(git rev-parse origin/main)
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
git clone --quiet --no-checkout "$root" "$temp/source"
cd "$temp/source"
git checkout --quiet --detach "$commit"

version=$(node -p 'require("./package.json").version')
echo "Ludoglot $version from ${commit:0:7}"
bash scripts/release_notes.sh "$version" > "$temp/notes.md"
if [[ $upload == yes ]] && (cd "$root" && gh release view "v$version" > /dev/null 2>&1); then
    echo "Release v$version already exists on GitHub"
    exit 1
fi

npm ci --silent
npm run check > "$temp/check.log" 2>&1 &
check=$!
bash macos/build.sh "$archive" > "$temp/build.log" 2>&1 &
build=$!
failed=no
wait "$check" || { tail -40 "$temp/check.log"; failed=yes; }
wait "$build" || { tail -40 "$temp/build.log"; failed=yes; }
[[ $failed == no ]] || { echo "Nothing was uploaded"; exit 1; }

built=$(plutil -extract CFBundleShortVersionString raw out/Ludoglot.app/Contents/Info.plist)
[[ "$built" == "$version" ]] || { echo "App $built, package.json $version"; exit 1; }
codesign --verify --deep --strict out/Ludoglot.app
if grep -rlaF "$HOME" out/Ludoglot.app; then
    echo "The app contains paths of this Mac"
    exit 1
fi

files=$root/out/release-$version
mkdir -p "$files"
cp out/Ludoglot-macOS-arm64.zip out/Ludoglot.zip LICENSE THIRD_PARTY.md docs/LGPL-2.1.txt "$files/"
cd "$files"
shasum -a 256 Ludoglot-macOS-arm64.zip Ludoglot.zip > SHA256SUMS
echo "Packages ready in $files"
[[ $upload == yes ]] || exit 0

cd "$root"
gh release create "v$version" --draft --target "$commit" --title "Ludoglot $version" \
    --notes-file "$temp/notes.md" "$files"/{Ludoglot-macOS-arm64.zip,Ludoglot.zip,SHA256SUMS,LICENSE,THIRD_PARTY.md,LGPL-2.1.txt}
