# Last-room race and crash recovery

Run from the checkout on Linux x86-64 with Python 3.10+, Git, a C compiler,
SQLite development headers and an executable /tmp. The download uses curl
and sha256sum. The second command can run offline once the cache is ready.

```sh
scripts/references.sh
python3 tests/compare.py inn cinch --histories .tools/history
# After building bin/git-blood
python3 tests/compare.py inn cinch blood
```

With no client names the suite runs both references. Use `blood` alone
for development. Each invocation with a reference checks the SHA-256
digests in [references.sh](../scripts/references.sh) before testing.

| Linux x86-64 release asset | Tag commit |
| --- | --- |
| [git-inn-v0.8.0-linux-x86_64](https://github.com/bazer/the-git-inn/releases/tag/v0.8.0) | `831357f7cad778ad6e586af0617261400cd78b6c` |
| [git-cinch-v0.1.0-linux-x86_64](https://github.com/bazer/the-cinch-inn/releases/tag/v0.1.0) | `ad61712c839fdf3dc886b7bfdce4e9942d33560c` |

## Comparison

Every case creates a private temporary home, bare server and new pool
with one independent clone and sync disabled. Each child receives an
explicit environment. Only the file transport is allowed.

The first scenario compares JSON values and exit codes across clients.
The harness checks the output stream before decoding. It replaces the
temporary root and client name and assigns labels to reservation IDs and
timestamps in order of appearance per field. Repeated values keep their
labels. Git commit dates are fixed. Startup self-tests change an ID,
an event count, an exit code and a heartbeat. All four must be detected.
The scenario exercises session precedence and goes through Git for
the first booking. The subsequent process tests use the executable
directly so that a signal targets the client.

The race starts two workers at a barrier. One gets exit 3 and
`no_checkout`. The other claims the room or dies after committing
the claim. In both runs the harness reads the durable reservation ID,
rejects a foreign return and a conflicting task, then replays the
winning request. It checks the ID, event order and heartbeat, including
a read with `room`, a refresh with `resume`, return and reuse.
[Recorded samples](../tests/histories) contain only the two competing
bookings and the successful replay. Times are monotonic nanoseconds
around each invocation. A lost reply has an indeterminate outcome and
a null ID. The intervening rejected requests have no effect on the
booking model.

## Killing the client

The [test library](../tests/pause.c) wraps sqlite3_step via LD_PRELOAD.
Git Inn also needs BEND_LIBSQLITE set to the wrapper because it resolves
symbols with dlopen. The wrapper counts explicit COMMIT statements on
the fixture registry only. The parent observes SIGSTOP before a step
or after SQLITE_DONE, sends SIGKILL and requires empty output.

| Stop point | Durable booking and owner action | Durable return and owner action |
| --- | --- | --- |
| Before commit 1 | Free, book again | Claimed, leave again |
| After commit 1 | Claiming, retry | Releasing on topic, retry |
| Before commit 2 | Claiming, retry | Releasing on main, retry |
| After commit 2 | Claimed, replay unchanged | Free, retry reports no_session |

These [Cinch recovery cases](https://github.com/bazer/the-cinch-inn/blob/v0.1.0/docs/recovery.md)
check SQLite integrity, foreign keys, the lease, matching session
credentials and event sequence at each boundary. A pending claim adds
`claim_resumed` on retry. A pending return adds another `release_started`.
A dirty interrupted return preserves the index, working copy, untracked
bytes and ignored notes. Each interrupted return preserves an unpublished
topic commit. A post-checkout hook holds Git open after client death.
The registry writer must be available during Git. After the kill, the
marker SQLite writer must be available while flock still blocks another
worker. Retry must report `busy` until the Git lock clears.

Both pinned clients and the Blood client passed these scenarios on Linux. Two storage
differences can be seen immediately after `pool create SERVER.git 1
--sync none` in independent private test homes under umask 022.

* Inspect the registry and room marker with stat. Git Inn created
  mode 0644 files and Cinch used 0600. The suite requires private
  database files for Blood. Keep the enclosing directory private.
* Query `SELECT name FROM sqlite_master WHERE name='sessions'` in the
  registry. Git Inn creates the table during booking. Cinch creates it
  with the pool. After killing the first booking before commit 1,
  an absent table also counts as zero bindings.

These checks cover process death on a local filesystem. They do not
establish power-loss durability, storage handoff between clients,
network filesystem behavior or the complete CLI contract.
