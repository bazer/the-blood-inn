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
and switching clients during a booking. [Stage 7](docs/stage-7.md) compares
all three clients using the 0.1.0 release candidate.

[Stage 8](docs/phase-codec.md) tests the stored phase format and
[Blood's type and contract checks](docs/probes.md). [Stage 9](docs/refinement.md)
compares the real reservation functions with an independent finite model
and checks [whether a saved booking can search again](docs/saved-booking.md).
[Stage 10](docs/selection-proof.md) proves that the pure selector chooses
the first ready free room on any finite list for a valid lease, under
explicit translation and execution assumptions.
[Stage 11](docs/stage-11.md) compares that result with live bookings
and tests what survives a race, a lost reply and a process crash.
[Stage 12](docs/stage-12.md) maps [all 43 rules](docs/rule-evidence.md)
to their evidence, measures [verification cost](docs/verification-cost.md)
and [compares the arguments](docs/verification-comparison.md) with Bend and Cinch.

**Use trusted, disposable fixtures only.** Keep each real pool under a
single manager. Back up older fixtures offline before inspection. Even
`git blood status` can upgrade a recognized registry to schema 5.

## Install 0.1.0

Download the [Linux x86-64 archive and SHA-256 checksum](https://github.com/bazer/the-blood-inn/releases/tag/v0.1.0).
Follow the [installation and rollback guide](docs/release.md) to verify
the archive and try it in a temporary prefix. The archive includes the
executable, installer, shell completions and notices.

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

## Release checks and measurements

Run `make test-release` to build a local archive with checksums and verify
it beside both pinned clients in a temporary prefix. See [installation and
rollback](docs/release.md) before trying the archive.

[Comparison and conclusions](docs/stage-7.md) · [Measured tables](docs/measurements-stage-7.md) · [Verification review](docs/verification-stage-7.md)

```sh
make benchmark-check
make benchmark-report
python3 benchmarks/cost_report.py
```

These commands check the saved samples and print the stage 7 comparison
and stage 12 verification costs offline, using Python and Make.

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
| `make verify` | [43 domain properties](VERIFICATION.md), generated lists, simulated failures, [graphs and recorded histories](docs/models.md), [codec](docs/phase-codec.md) and [domain refinement](docs/refinement.md) |
| `make induction` | [Selector certificate](docs/selection-proof.md), symbolic decisions and deliberate faults |
| `make formal` | `make verify` and `make induction` plus [compiler probes](docs/probes.md), the [caller check](docs/saved-booking.md) and [deliberate faults](docs/refinement.md#what-breaks) |
| `make scan` | [Actual CLI and pure selector](docs/stage-11.md), competing bookings, busy markers, Git errors and a CLI-only mutation |
| `make rebooking` | [Fresh process history](docs/rebooking.md) with pending operations, return, rebooking and an injected old result |
| `make safety` | Write failures, stale bindings and completions, Git state, held locks, concurrent requests and pool isolation |
| `make compare` | [The three clients](docs/recovery.md) in independent pools, lost replies, eight interruption points per client, surviving children and newly captured histories |
| `make cli` | Multi-room selection, concurrent setup, Python import, isolated transports, terminal views, approval and installation |
| `make schema` | [Schemas 1–5](docs/storage.md), offline restore, migration interruptions, unknown versions and private file checks |
| `make handoff` | [Live reservations](docs/handoff.md), [interrupted work and locks](docs/handoff-crash.md) across the three pinned clients |
| `make benchmark-check` | [Saved samples](benchmarks/samples), rule coverage, verification costs, report and chart consistency |
| `make test-release` | [Archive checks](tests/candidate.py), installation, a booking in each client, removal and reinstallation |
| `make measure` | [Development cycle](docs/storage.md#reproduction) in disposable copies with a deliberate type error and repair |

The [domain](src/domain.blood) is pure. The [command layer](src/booking.blood)
uses typed services for Git, SQLite, time and random IDs. Blood owns the
queries and state transitions. The native adapters expose
[SQLite and Linux file operations](src/platform.c) and
[terminal and time-zone services](src/terminal.c). The selection proof
covers the pure domain function. The CLI's SQL scan, locks and Git
observations have [separate process tests](docs/durability.md). The
[progress result](docs/progress.md) applies to bounded models. Use
`TEST_FETCH_DEADLINE=1 make test` to include the two-minute timeout case.
