#!/usr/bin/env bash
# Compiler bootstraps and source downloads happen outside all timers.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .tools/baselines
cd .tools/baselines
source_archive() {
    local project=$1 commit=$2 expected=$3
    if [[ ! -f $project.tgz ]]; then
        curl --retry 3 -fsSL "https://codeload.github.com/bazer/the-$project-inn/tar.gz/$commit" \
            -o "$project.tgz.part"
        echo "$expected  $project.tgz.part" | sha256sum --check
        mv "$project.tgz.part" "$project.tgz"
    fi
    echo "$expected  $project.tgz" | sha256sum --check
    mkdir -p "$project"
    tar -xzf "$project.tgz" -C "$project" --strip-components=1
}
source_archive git 831357f7cad778ad6e586af0617261400cd78b6c \
    307a7e4641b8a19eb8a87051532149e722d07339e83dd9e355e4bcf50f3093d0
source_archive cinch ad61712c839fdf3dc886b7bfdce4e9942d33560c \
    d532722d4b8e3e90409e6e2f8b92eb683f769a18db65b5667e914c13e47c7eb3
if [[ ! -x git/.tools/bin/bend ]]; then
    bash git/scripts/ci-tools.sh git/.tools compiler-only
fi
# Populate only the libraries imported by this pinned program.
mkdir -p home
env -i HOME="$PWD/home" PATH="$PATH" BEND_NO_TELEMETRY=1 ./git/git-inn --version
if [[ ! -x cinch/.tools/cinch ]]; then
    bash cinch/scripts/toolchain.sh
fi
