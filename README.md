# The Blood Inn

The Blood Inn is an experimental Linux Git clone manager written in
[Blood](https://github.com/anomalyco/blood). Two workers can race for a room.
If the winner crashes after the booking commits, repeating the request
recovers the same reservation.

This is the third implementation of the protocol used by
[The Git Inn](https://github.com/bazer/the-git-inn) and
[The Cinch Inn](https://github.com/bazer/the-cinch-inn). The first four
[stages](PLAN.md) cover one room, one local repository on `main`, and
`--sync none`. Use only trusted, disposable local fixtures. Never point
this binary at a development pool.

## Build

Use x86-64 Linux on Haswell, Zen or newer, with Clang 16+, a C compiler,
SQLite development headers, Git, Make, Python 3.10+, Bash, util-linux
`flock`, curl, tar and sha256sum. The tests need an executable /tmp.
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
with a new repository and an independent clone. The client accepts only
an absolute pool path directly under `BLOOD_INN_TEST_ROOT`. The client
checks for a Blood-specific marker before reopening its database.

```sh
(
  set -eu
  unset REPO_POOL CODEX_THREAD_ID GIT_INN_SESSION
  export PATH="$PWD/bin:$PATH"
  demo=$(mktemp -d /tmp/blood-inn-demo.XXXXXXXX)
  export BLOOD_INN_TEST_ROOT="$demo" HOME="$demo"
  cd "$demo"
  git init -q -b main seed
  git -C seed -c user.name=Demo -c user.email=demo@example.invalid commit -qm seed --allow-empty
  git clone -q --bare seed server.git
  git blood --pool "$demo/pool" pool create "$demo/server.git" 1 --sync none --json
  git blood --pool "$demo/pool" book "Fix login" --session alice --json
  git blood --pool "$demo/pool" book "Fix login" --session alice --json
  git blood --pool "$demo/pool" room --session alice --path
  git blood --pool "$demo/pool" resume --session alice --json
  git blood --pool "$demo/pool" leave --session alice --json
)
```

The two bookings should return identical JSON. A room lookup leaves the
heartbeat unchanged. A resume updates it. A clean return switches to
`main` and frees the room. Keep any local work on a task branch.
For a pending or blocked operation, inspect the room, let any surviving
Git process finish, resolve the cause and run `retry` with the original
session. The sample leaves the private directory in place for inspection.

## What the tests cover

| Target | Evidence |
| --- | --- |
| `make verify` | [43 domain properties](VERIFICATION.md), generated lists, simulated failures, [two finite graphs and recorded histories](docs/models.md) |
| `make safety` | Write failures, stale bindings and completions, Git state, held locks, concurrent requests and pool isolation |
| `make compare` | [The three clients](docs/recovery.md) in independent pools, lost replies, eight interruption points per client, surviving children and newly captured histories |
| `make measure` | [Development cycle](docs/stage-4.md) in disposable copies with a deliberate type error and repair |

The [domain](src/domain.blood) is pure. The [command layer](src/booking.blood)
uses typed services for Git, SQLite, time and random IDs. Blood owns the
queries and state transitions. A small [C adapter](src/platform.c) exposes
SQLite, path validation and Linux locking. The tests establish finite
results under documented assumptions. Production use, cross-client storage
handoff, network remotes and the full CLI remain outside this milestone.
