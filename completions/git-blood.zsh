# Source after compinit. _git dispatches external commands to _git-NAME.
typeset -g _blood_candidates=${${(%):-%N}:A:h}/candidates.bash
_git-blood() {
    local -a candidates
    local start=2
    if [[ $words[1] == git ]]; then start=3; fi
    candidates=( ${=:-"$(printf '%s\0' "${(@)words[start,CURRENT-1]}" | bash "$_blood_candidates")"} )
    compadd -- $candidates
}
compdef _git-blood git-blood
