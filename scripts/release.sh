#!/bin/bash
# Build all three packages on this Mac and upload them to a DRAFT release on GitHub.
# It uses a clean copy of the main branch on GitHub, so local changes are left out.
# Pass --build-only to stop before the upload.
set -euo pipefail
cd "$(dirname "$0")/.."
command -v dotnet > /dev/null || { echo "Install the .NET 10 SDK and put dotnet on PATH" >&2; exit 1; }
root=$PWD
upload=yes
if [[ "${1:-}" == --build-only ]]; then upload=no; fi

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
# Before the checks, because some of them measure time.
bash macos/engine.sh > "$temp/engine.log" 2>&1 || { tail -40 "$temp/engine.log"; exit 1; }
npm run check > "$temp/check.log" 2>&1 &
check=$!
bash macos/build.sh > "$temp/build.log" 2>&1 &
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

bash windows/build.sh
bash windows/test.sh

files=$root/out/release-$version
mac=Ludoglot-$version-Mac-Apple-Silicon.zip
deck=Ludoglot-$version-Steam-Deck-Decky-Loader.zip
windows=Ludoglot-$version-Windows-x64-Testing.zip
mkdir -p "$files"
cp "out/Ludoglot-$version-Windows-x64.zip" "$files/$windows"
cp out/Ludoglot-macOS-arm64.zip "$files/$mac"
cp out/Ludoglot.zip "$files/$deck"
cp LICENSE THIRD_PARTY.md docs/LGPL-2.1.txt "$files/"
cd "$files"
shasum -a 256 "$mac" "$deck" "$windows" > SHA256SUMS
echo "Packages ready in $files"
[[ $upload == yes ]] || exit 0

cd "$root"
gh release create "v$version" --draft --target "$commit" --title "Ludoglot $version" \
    --notes-file "$temp/notes.md" "$files"/{"$mac","$deck","$windows",SHA256SUMS,LICENSE,THIRD_PARTY.md,LGPL-2.1.txt}
