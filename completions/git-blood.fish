set -g _blood_candidates (path resolve (status filename) | path dirname)/candidates.bash
function _blood_complete
    set -l words (commandline -opc)
    if test "$words[1]" = git
        set -e words[1]
    end
    printf '%s\0' $words[2..] | bash "$_blood_candidates" | string split ' '
end
complete -c git-blood -f -a '(_blood_complete)'
complete -c git -n '__fish_seen_subcommand_from blood' -f -a '(_blood_complete)'
