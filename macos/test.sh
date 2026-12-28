#!/bin/bash
# Uses the already installed Hy-MT3 and reads only the synthetic windows of these checks.
# One of them belongs to a second process and takes the focus for a few seconds.
# With optimizations, as in the released app, a failed check shows no message. To read it, set
# OPTIMIZE=-Onone.
# The groups share no window, shortcut or engine, so they run at the same time.
set -euo pipefail
TIMEFORMAT='%0R s'
cd "$(dirname "$0")/.."
# These checks read real windows, and a locked screen shows none.
if ioreg -n Root -d1 -a | grep -A1 CGSSessionScreenIsLocked | grep -q '<true/>'; then
    echo "Unlock the screen of the Mac, then try again." >&2
    exit 1
fi
temp=$(mktemp -d out/smoke.XXXXXXXX)
choices=it.translategame.checks
trap 'rm -rf "$temp"
defaults delete $choices > /dev/null 2>&1
rm -f ~/Library/Preferences/$choices.plist' EXIT
ditto out/Ludoglot.app "$temp/Check.app"
sources=()
for f in macos/*.swift; do
    if [[ "$f" != macos/LudoglotApp.swift ]]; then sources+=("$f"); fi
done
program="$temp/Check.app/Contents/MacOS/Ludoglot"
bash macos/compile.sh "$program" "${sources[@]}" macos/tests/*.swift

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
