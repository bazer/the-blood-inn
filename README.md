# The Blood Inn

The Blood Inn is an experimental Linux Git clone manager written in
[Blood](https://github.com/anomalyco/blood). Two workers can race for a room.
If the winner crashes after the booking commits, repeating the request
recovers the same reservation.

This is the third implementation of the protocol used by
[The Git Inn](https://github.com/bazer/the-git-inn) and
[The Cinch Inn](https://github.com/bazer/the-cinch-inn). The
[CLI comparison](docs/compatibility.md) covers multi-repository pools,
synchronization, history, diagnostics and reviewed branch removal.
[Stage 6](docs/storage.md) tests registry upgrades, offline restoration
and switching clients during a booking.

**Use trusted, disposable fixtures only.** Keep each real pool under a
single manager. Back up older fixtures offline before inspection. Even
`git blood status` can upgrade a recognized registry to schema 5.

## Build

Use x86-64 Linux on Haswell, Zen or newer, with Clang 16+, a C compiler,
SQLite development headers, Git, Make, Python 3.10+, Bash, util-linux
`flock`, GNU coreutils, tzdata, curl and tar. The tests need an executable
/tmp. Install OpenSSL and OpenSSH client and server tools and run as a
non-root user to include TLS and SSH loopback tests.
The first command downloads and verifies Blood 0.0.22, its matching
verification library and two reference clients. No global installation
is needed. The remaining commands work offline.

```sh
make setup references
make
./bin/git-blood --version --details
make test
```

## Try a booking

Run this block from the repository root. It creates a private directory
with a new repository and two independent clones. The pool must be a
direct child of the private `BLOOD_INN_TEST_ROOT` directory. The client
checks for a Blood-specific marker before reopening its database.

```sh
(
  set -eu
  unset REPO_POOL CODEX_THREAD_ID GIT_INN_SESSION BLOOD_INN_HANDOFF
  export PATH="$PWD/bin:$PATH"
  demo=$(mktemp -d /tmp/blood-inn-demo.XXXXXXXX)
  export BLOOD_INN_TEST_ROOT="$demo" HOME="$demo"
  export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_ALLOW_PROTOCOL=file
  cd "$demo"
  git init -q -b main seed
  git -C seed -c user.name=Demo -c user.email=demo@example.invalid commit -qm seed --allow-empty
  git clone -q --bare --no-local seed "$demo/server.git"
  git blood --pool "$demo/pool" pool create "$demo/server.git" 2 --sync on-book --json
  git blood --pool "$demo/pool" book "Fix login" --session alice --json
  git blood --pool "$demo/pool" book "Fix login" --session alice --json
  git blood --pool "$demo/pool" status --table
  git blood --pool "$demo/pool" room --session alice --path
  git blood --pool "$demo/pool" resume --session alice --json
  git blood --pool "$demo/pool" leave --session alice --json
  git blood --pool "$demo/pool" history --json
)
```

The two bookings should return identical JSON. A room lookup leaves the
heartbeat unchanged. A resume updates it. A clean return switches to
`main` and frees the room. Keep any local work on a task branch.
For a pending or blocked operation, inspect the room, let any surviving
Git process finish, resolve the cause and run `retry` with the original
session. The sample leaves the private directory in place for inspection.

## Command guide

Run `git blood help commands` for the full list and `git blood help COMMAND`
for examples. Use explicit `--json` in automation. An interactive terminal
gets human-readable summaries and tables by default.

- [Create, register, expand or import rooms](docs/pools.md)
- [Choose a sync policy and recover from a failed fetch](docs/sync.md)
- [Inspect status, history and access, or watch a pool](docs/views.md)
- [Preview branch removal, install the CLI and enable completion](docs/maintenance.md)
- [Check compatibility and known differences](docs/compatibility.md)
- [Check storage support and restore an offline backup](docs/storage.md)

## What the tests cover

| Target | Evidence |
| --- | --- |
| `make verify` | [43 domain properties](VERIFICATION.md), generated lists, simulated failures, [two finite graphs and recorded histories](docs/models.md) |
| `make safety` | Write failures, stale bindings and completions, Git state, held locks, concurrent requests and pool isolation |
| `make compare` | [The three clients](docs/recovery.md) in independent pools, lost replies, eight interruption points per client, surviving children and newly captured histories |
| `make cli` | Multi-room selection, concurrent setup, Python import, isolated transports, terminal views, approval and installation |
| `make schema` | [Schemas 1–5](docs/storage.md), offline restore, migration interruptions, unknown versions and private file checks |
| `make handoff` | [Live reservations](docs/handoff.md), [interrupted work and locks](docs/handoff-crash.md) across the three pinned clients |
| `make measure` | [Development cycle](docs/storage.md#reproduction) in disposable copies with a deliberate type error and repair |

The [domain](src/domain.blood) is pure. The [command layer](src/booking.blood)
uses typed services for Git, SQLite, time and random IDs. Blood owns the
queries and state transitions. The native adapters expose
[SQLite and Linux file operations](src/platform.c) and
[terminal and time-zone services](src/terminal.c). The tests establish
finite results under documented assumptions. Use
`TEST_FETCH_DEADLINE=1 make test` to include the two-minute timeout case.
