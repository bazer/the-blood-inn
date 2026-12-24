#!/usr/bin/env bash
# Stage both the binary and the static completion files under an explicit prefix.
set -euo pipefail
prefix=${2:?supply an installation prefix}
[[ $prefix = /* && $prefix != / ]] || { echo "Use an absolute installation prefix below /." >&2; exit 2; }
cd "$(dirname "$0")/.."
dest=$prefix/share/git-blood/completions
files=(candidates.bash git-blood.bash git-blood.zsh git-blood.fish)
case ${1:-} in
    install)
        [[ -x bin/git-blood ]] || { echo "Build git-blood first." >&2; exit 1; }
        mkdir -p "$prefix/bin" "$dest"
        for file in "${files[@]}"; do install -m644 "completions/$file" "$dest/$file"; done
        temp=$(mktemp "$prefix/bin/.git-blood.XXXXXXXX")
        trap 'rm -f -- "$temp"' EXIT
        install -m755 bin/git-blood "$temp"
        mv -Tf -- "$temp" "$prefix/bin/git-blood"
        ;;
    uninstall)
        rm -f -- "$prefix/bin/git-blood"
        for file in "${files[@]}"; do rm -f -- "$dest/$file"; done
        rmdir --ignore-fail-on-non-empty "$dest" "$prefix/share/git-blood" 2>/dev/null || true
        ;;
    *) echo "Usage: scripts/install.sh install|uninstall PREFIX" >&2; exit 2 ;;
esac
