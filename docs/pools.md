# Working with several rooms

Use x86-64 Linux, a private local filesystem, trusted repositories and
a temporary home. The example uses its own bare source. It leaves the
workspace in place so you can inspect the resulting files.

```sh
(
  set -eu
  unset REPO_POOL CODEX_THREAD_ID GIT_INN_SESSION BLOOD_INN_HANDOFF
  export PATH="$PWD/bin:$PATH"
  work=$(mktemp -d /tmp/blood-rooms.XXXXXXXX)
  export BLOOD_INN_TEST_ROOT="$work" HOME="$work"
  export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_ALLOW_PROTOCOL=file
  cd "$work"
  git init -q -b main seed
  git -C seed -c user.name=Demo -c user.email=demo@example.invalid commit -qm seed --allow-empty
  git clone -q --bare --no-local seed "$work/server.git"
  export REPO_POOL="$work/pool"
  git blood pool create "$work/server.git" 2 --repo app --sync on-book
  git blood pool expand to 3
  git blood pool create "$work/server.git" 1 --repo tools --sync none
  git clone -q --no-local "$work/server.git" desk
  git blood pool register desk --name external --repo tools
  git blood pool --json
  git blood book "Review CLI" --repo app --session alice
  git blood book "Run tests" --repo app --session bob
  git blood status --table
  git blood leave --session alice
  git blood leave --session bob
  git blood pool set-sync both --repo app --dry-run
  git blood pool set-sync both --repo app
  git blood history --repo app --json
)
```

## Selection and ownership

An explicit `--pool PATH` wins over `REPO_POOL`. Both accept relative
paths. Otherwise the client walks up from the physical working directory
or looks up an external clone through its private Blood location file.
For a new pool without a path, `pool create` uses the source basename
without a final `.git`, under the current directory.

The pool must be a direct child of the owner-only disposable root.
Registered clones and imports must stay inside the same workspace.
A pool has a private `.repo-pool-bend/blood-id` gate. A registered
clone has a `.git/repo-pool-bend.db` marker and a `.blood` sidecar.
Discovery checks the registered path and binding after following the
hint. Do not copy a marker into another clone, create a gate by hand or
use this client on a pool managed by another tool.

When the inventory contains multiple repositories, supply `--repo NAME`
for a new booking, expansion, policy change or instruction page.
Use `--session NAME`, `CODEX_THREAD_ID` or `GIT_INN_SESSION` in that
order. Repeating the same task and session returns the original booking,
even after adding more repositories. A topic branch belongs to its room.
A missing heartbeat never grants permission to use another worker's clone.

## Growth and recovery

Creation and expansion take a target total from 1 to 1,000 per repository.
They never shrink a pool. Generated names are unique across the pool.
Selection picks the first eligible name in lexical order. A busy room,
existing reservation or dirty worktree can send a new booking to the next
room. A failed operation after the reservation commits retains ownership.

The default is `--base-branch main --remote origin --sync on-book`.
A new repository registered with `--sync none` can collect independent
clones without a common source. It cannot expand or enable fetching
without a source binding. Starting with `pool create` establishes this
binding even with fetching disabled. Existing clones must match it.
`pool set-sync` checks that the repository is idle and rechecks under
the registry writer before saving. See [synchronization](sync.md).

The setup writer serializes administrators independently of bookings.
The client stages a new registry and each clone, publishing with a
no-replace rename. Each room has a durable setup receipt before
publication. A repeated request checks the directory and Git directory
identities, publication nonce and, for new clones, HEAD. An interrupted
registration or expansion can be resumed by repeating the original
command after the previous processes stop. Earlier rooms remain usable.
After an early interruption a hidden staging directory or temporary
marker may remain. Preserve unexpected files and investigate conflicts.
The client never force-cleans them or overwrites another pool's marker.

## Import a Python v1 export

Use a private copy of `repo-pool.json` and independent copies of the old
clones. Keep the original data backed up. These examples assume `old`
contains the snapshot and the clones, `pool` is the new destination and
both are inside the same disposable root.

```sh
git blood --pool "$pool" pool import "$old/repo-pool.json" --root "$old" --repo legacy --sync none --json
```

The preview checks the document in memory, lists direct `vMaster-*`
directories and includes rooms referenced by leases and history. Review
the SHA-256 digest, unavailable names, event count and active reservations.
Finish every reservation with the original client. Stop all Python writers,
back up the final file and preview it again. With no active reservations,
repeat with `--legacy-stopped` to acknowledge the cutover.

```sh
git blood --pool "$pool" pool import "$old/repo-pool.json" --root "$old" --repo legacy --sync none --legacy-stopped --json
git blood --pool "$pool" doctor --json
git blood --pool "$pool" history --repo legacy --details --json
```

History, checkout rows and the receipt commit together. The original
document metadata, source event IDs and event bodies remain private.
Each room and legacy reservation pair receives one fresh public ID.
Owner and task are visible in history. Original clones keep local
changes. Missing rooms stay in the registry and require investigation.
If interrupted, keep the same files and use the exact same arguments
and byte content. Check the receipt for `already_imported`. Preserve any
marker conflict for inspection. Never resume the Python writer alongside
Blood.

The importer currently accepts UTF-8 files up to one MiB, timestamps
understood by Blood's RFC 3339 parser and a destination repository with
no rooms. It requires nonempty event IDs, room names, owners, tasks and
reservation IDs. When applying an import to
an existing older Blood fixture, the [SQLite upgrade](storage.md) commits
with the history and receipt. A preview preserves the registry version.
