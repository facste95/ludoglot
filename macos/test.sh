#!/bin/bash
# Uses the already installed Hy-MT3 and reads only the synthetic windows of these checks.
# One of them belongs to a second process and takes the focus for a few seconds.
# The groups share no window, shortcut or engine, so they run at the same time.
set -euo pipefail
TIMEFORMAT='%0R s'
cd "$(dirname "$0")/.."
temp=$(mktemp -d out/smoke.XXXXXXXX)
trap 'rm -rf "$temp"' EXIT
ditto out/Ludoglot.app "$temp/Check.app"
sources=()
for f in macos/*.swift; do
    if [[ "$f" != macos/LudoglotApp.swift ]]; then sources+=("$f"); fi
done
program="$temp/Check.app/Contents/MacOS/Ludoglot"
OPTIMIZE=-Onone bash macos/compile.sh "$program" "${sources[@]}" macos/tests/*.swift

groups=(settings session manual outcomes model)
running=()
for group in "${groups[@]}"; do
    { time "$program" "$group"; } > "$temp/$group" 2>&1 &
    running+=($!)
done
failed=no
for i in "${!groups[@]}"; do
    wait "${running[$i]}" || failed=yes
    echo "== ${groups[$i]}"
    cat "$temp/${groups[$i]}"
    grep -qx "${groups[$i]} OK" "$temp/${groups[$i]}" || failed=yes
done
[[ $failed == no ]] || exit 1
echo "STOP OK"
