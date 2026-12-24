#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
file=src/observed_tests.blood
# Generate tests from the exact captures of this run, including lost replies.
if [ -e "$file" ]; then
    echo "$file already exists, finish the previous verification first" >&2
    exit 1
fi
trap 'rm -f "$file"' EXIT
python3 scripts/history.py "$1"/{inn,cinch,blood}-{race,lost}.jsonl > "$file"
"${BLOOD:-.tools/blood/blood}" test inn
