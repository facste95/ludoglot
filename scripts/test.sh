#!/bin/bash
# Run the Python tests in groups at the same time, then on their own the ones that measure time.
set -uo pipefail
cd "$(dirname "$0")/.."
export PYTHONPATH=py_modules:tests
groups=("" "" "" "")
timed=()
i=0
# From the largest file to the smallest, so that the groups take a similar time.
for file in $(ls -S tests/test_*.py); do
    name=$(basename "$file" .py)
    if [[ $name == *_performance ]]; then
        timed+=("$name")
    else
        groups[i % ${#groups[@]}]+=" $name"
        i=$((i + 1))
    fi
done
logs=$(mktemp -d)
trap 'rm -rf "$logs"' EXIT
running=()
for i in "${!groups[@]}"; do
    # shellcheck disable=SC2086 # A group is a list of names.
    python -m unittest ${groups[$i]} > "$logs/$i" 2>&1 &
    running+=($!)
done
failed=0
for i in "${!running[@]}"; do
    wait "${running[$i]}" || failed=1
    cat "$logs/$i"
done
python -m unittest "${timed[@]}" || failed=1
exit $failed
