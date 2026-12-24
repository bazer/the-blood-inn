# Source after Git completion. Git dispatches external commands to _git_NAME.
_blood_candidates=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/candidates.bash
_git_blood() {
    local start=1 candidates
    if [[ ${COMP_WORDS[0]} == git ]]; then
        while ((start < COMP_CWORD)) && [[ ${COMP_WORDS[start]} != blood ]]; do ((++start)); done
        ((++start))
    fi
    candidates=$(printf '%s\0' "${COMP_WORDS[@]:start:COMP_CWORD-start}" | bash "$_blood_candidates")
    mapfile -t COMPREPLY < <(compgen -W "$candidates" -- "${COMP_WORDS[COMP_CWORD]}")
}
complete -F _git_blood git-blood
