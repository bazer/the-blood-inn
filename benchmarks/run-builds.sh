#!/usr/bin/env bash
# Run independent compiler jobs in disjoint groups of four physical cores
# on the recorded 12-core SMT host. Rotate the assignment for every trial.
set -euo pipefail
cd "$(dirname "$0")/.."
dest=${1:?Supply an output directory}
mkdir -p "$dest"
clients=(inn cinch blood)
groups=(0-3,12-15 4-7,16-19 8-11,20-23)
for round in 1 2 3; do
    if ((round < ${2:-1})); then continue; fi
    jobs=()
    for lane in 0 1 2; do
        name=${clients[(round-1+lane)%3]}
        file="$dest/$name-$round.json"
        if [[ $name == blood ]]; then
            command=(python3 benchmarks/blood.py collect --round "$round")
        else
            command=(python3 benchmarks/reference.py "$name" "$round")
        fi
        (
            taskset -c "${groups[lane]}" "${command[@]}" >"$file.part"
            mv "$file.part" "$file"
        ) &
        jobs+=("$!")
    done
    result=0
    for job in "${jobs[@]}"; do wait "$job" || result=1; done
    if [[ $result != 0 ]]; then exit "$result"; fi
done
