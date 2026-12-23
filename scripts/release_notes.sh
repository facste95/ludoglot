#!/bin/bash
# Print the section of CHANGELOG.md for one version. Fail when it is missing or empty.
set -euo pipefail
cd "$(dirname "$0")/.."
version=${1:?Pass a version, for example 0.5.0}
notes=$(awk -v title="## $version" '
    /^## / { inside = ($0 == title || index($0, title " ") == 1); next }
    inside { print }' CHANGELOG.md)
[[ -n "${notes//[[:space:]]/}" ]] || { echo "No notes for $version in CHANGELOG.md" >&2; exit 1; }
printf '%s\n' "$notes" | sed '/./,$!d'
