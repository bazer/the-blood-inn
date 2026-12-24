#!/usr/bin/env bash
# Read completed words separated by NUL, never as shell expressions.
command_name=
expect=
subcommand=
while IFS= read -r -d '' token; do
    if [[ -n $expect ]]; then expect=; continue; fi
    case $token in
        --pool|--repo|--session|--owner|--before|--limit|--width|--interval|--stale-minutes|--name|--base-branch|--remote|--time-zone|--root|--source|--sync|--color)
            expect=$token ;;
        --version) command_name=--version ;;
        -*) ;;
        *)
            if [[ -z $command_name || $command_name == help ]]; then command_name=$token
            elif [[ -z $subcommand ]]; then subcommand=$token
            fi ;;
    esac
done
case $expect in
    --sync) echo 'on-book both none'; exit ;;
    --color) echo 'auto always never'; exit ;;
    ?*) exit ;;
esac
flags='--pool --help'
case $command_name in
    ''|help) flags+=' book room resume leave retry status history doctor instructions pool maintenance help --version'
             if [[ $command_name == help ]]; then flags+=' commands'; fi ;;
    --version) flags+=' --details' ;;
    instructions) flags+=' --repo' ;;
    *) flags+=' --json' ;;
esac
case $command_name in
    book) flags+=' --repo --session' ;;
    room) flags+=' --path --session' ;;
    resume|leave|retry) flags+=' --session' ;;
    status|history)
        flags+=' --repo --details --table --watch --interval --width --color'
        if [[ $command_name == status ]]; then flags+=' --fast --stale-minutes'
        else flags+=' --owner --limit --before --include-heartbeats'; fi ;;
    doctor) flags+=' --session --sandbox --probe-remote' ;;
    maintenance)
        if [[ $subcommand == remove ]]; then flags+=' --dry-run --apply'; else flags+=' remove --repo'; fi ;;
    pool)
        case $subcommand in
            '') flags+=' create expand register set-sync import' ;;
            create|register|import)
                flags+=' --repo --base-branch --remote --sync'
                if [[ $subcommand == import ]]; then flags+=' --root --legacy-stopped'; else flags+=' --name'; fi
                if [[ $subcommand == create ]]; then flags+=' --time-zone'; fi ;;
            expand) flags+=' to --repo --source' ;;
            set-sync) flags+=' on-book both none --repo --dry-run' ;;
        esac ;;
esac
echo "$flags"
