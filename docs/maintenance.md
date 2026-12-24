# Review merged branches

Only use a private, disposable Blood pool under `BLOOD_INN_TEST_ROOT`.
In the examples, `pool` is its absolute path. Stop background Git work
in the room and check with its owner before any removal.

```sh
git blood --pool "$pool" maintenance
git blood --pool "$pool" maintenance --repo server --json
```

The report covers the selected rooms and counts session lock files across
the entire pool. A lock older than an hour can still be active. Keep all
locks. Reserved rooms show their state and heartbeat without inspecting
the worktree or exposing the owner, task or credentials.

The comparison uses local refs only. No fetch runs. A candidate is a
direct local branch merged into the local base. The current branch and
base are protected. A changed remote, unpublished base commits, a missing
upstream, local-only sync policy, an unsafe checkout or an interrupted
marker suppresses suggestions. Another ref pointing to a candidate can
still prevent removal. If the registry changes during the preview, repeat
the command. A printed report may already be stale.

## Approve a removal

Interactive removal requires terminal input and output. Select by number,
or supply a room and short branch name. Read the full tip shown before
confirming. Approval removes the local branch and its reflog. Only a
complete line containing `y`, `Y`, `yes` or `YES` approves. Enter cancels.

```sh
git blood --pool "$pool" maintenance remove
git blood --pool "$pool" maintenance remove repo-0 topic/saved
```

For scripts, retain the exact checkout, full local ref and full lowercase
commit ID from a reviewed preview. Use the same values for both commands.
Never refresh the tip automatically on retry.

```sh
git blood --pool "$pool" maintenance remove "$room" "$ref" "$tip" --dry-run --json
git blood --pool "$pool" maintenance remove "$room" "$ref" "$tip" --apply --json
```

Repeat the three arguments for more branches. Invalid syntax or duplicate
room/ref pairs reject the whole request. Each valid item runs independently.
Read all four arrays in the result. Skips alone exit 0. Transaction failures
exit 4 with the report on standard output. Earlier successful removals
stand. After interruption, wait for the CLI and its Git child to stop and
inspect the refs again. Remote refs and local branch configuration remain.

## Safety and scope

The prompt holds no checkout lock. Interactive approval binds the comparison
and registered room to the selection, including the path and file identities.
The scripted protocol supplies only the selected tip. Both modes repeat
the checks under the room marker writer lock. Git prepares an `update-ref`
transaction with the reviewed object IDs for the branch, base, current
branch and upstream. Blood rechecks HEAD, direct refs, aliases, marker,
registration, bookings and registry version before committing. Git holds
a file lock on the marker and reference transaction hooks are disabled.

Use trusted, quiescent clones. Manual changes to files, configuration or
aliases can race checks. A ref that moves away and back to the same ID
can escape detection. Preview and dry run issue no Git updates or registry
writes. The ordinary SQLite connection can still checkpoint a pre-existing
registry WAL. Interrupted marker journals and WALs suppress inspection.
Maintenance conservatively limits room and ref names to printable ASCII
without spaces and refs to 1,024 bytes. Linked worktrees, shallow clones,
submodules and custom filters can suppress a whole room.

## Installation and completion

After building, try installation in a private prefix. Add its bin directory
to PATH and source the completion file for your shell. Keep all four files
together. Bash and Zsh need their usual Git completion loaded first.
Zsh uses compinit. Fish requires 3.5 or later. Each shell calls a static
Bash helper that reads completed words without executing a pool client.

```sh
prefix=$(mktemp -d)
scripts/install.sh install "$prefix"
export PATH="$prefix/bin:$PATH"
git blood help commands
source "$prefix/share/git-blood/completions/git-blood.bash"
# For Zsh or Fish, source git-blood.zsh or git-blood.fish instead.
scripts/install.sh uninstall "$prefix"
```

Try completing `git blood room --pa` and `git-blood pool set-sync on`.
Installation replaces only the named Blood files. Uninstall leaves the
prefix, shell state and other Git clients alone.

Run `python3 tests/maintenance.py inn cinch` after building and setting
up references. The suite compares JSON in independent fixtures, drives
approval over pseudoterminals and tests cancellation and stale choices.
A Blood-only test stops the CLI after Git prepares, checks the marker
lock, then exercises client death and a concurrent registry change.
The suite also checks the help catalog, Bash completion and temporary
prefix installation and removal.
