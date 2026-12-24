#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
version=0.0.22
base=https://github.com/anomalyco/blood
mkdir -p .tools pkg
fetch() {
    if [ ! -f "$1" ]; then
        curl -fLsS --retry 3 "$2" -o "$1.part"
        echo "$3  $1.part" | sha256sum -c -
        mv "$1.part" "$1"
    fi
    echo "$3  $1" | sha256sum -c -
}
fetch .tools/compiler.tar.gz "$base/releases/download/v$version/blood-$version-linux-x86_64.tar.gz" \
    f2189452575967f00d754e8a9c67dc6a915f9d8e8110b65514dcf52547e20b7b
fetch .tools/source.tar.gz "https://codeload.github.com/anomalyco/blood/tar.gz/refs/tags/v$version" \
    ea5e116076cce0174282de8d9c7b2ba24ef6f4e2511085ef8c5291ae9c4f0fcb
mkdir -p .tools/blood
tar -xzf .tools/compiler.tar.gz -C .tools/blood
tar -xzf .tools/source.tar.gz --strip-components=1 "blood-$version/pkg/verify"
.tools/blood/blood --version
touch .tools/blood/blood pkg/verify/package.blood
