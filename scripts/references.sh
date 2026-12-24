#!/bin/sh
# Fetch immutable Linux x86-64 inputs. Leave verified files usable offline.
set -eu
cd "$(dirname "$0")/.."
mkdir -p .tools
fetch() (
    name="git-$1"
    file=".tools/$name"
    digest=$4
    check() { printf '%s  %s\n' "$digest" "$1" | sha256sum --check --status; }
    if [ ! -f "$file" ]; then
        tmp=$(mktemp .tools/ref-XXXXXXXX)
        trap 'rm -f "$tmp"' EXIT
        url="https://github.com/bazer/$2/releases/download/$3/$name-$3-linux-x86_64"
        curl -fsSL --retry 3 "$url" >"$tmp"
        check "$tmp"
        mv "$tmp" "$file"
    fi
    check "$file"
    chmod +x "$file"
    sha256sum "$file"
)
# bazer/the-git-inn 831357f7cad778ad6e586af0617261400cd78b6c
fetch inn the-git-inn v0.8.0 5ebf5762ac11767b3bca9c1cf3e20b9663fa7bd0892090234e784de789f0e464
# bazer/the-cinch-inn ad61712c839fdf3dc886b7bfdce4e9942d33560c
fetch cinch the-cinch-inn v0.1.0 9f7ecb097148c907e2abdaf0c674ad44d99e97ba25ca1aa0e3cd5f5888938d80
