# Stage 6 storage support

**Keep each real pool under one manager.** Use private, disposable
fixtures on a local Linux filesystem. Back up the entire stopped fixture
before inspection, including any external checkouts. Even `status` can
upgrade an older registry. Blood makes no automatic backup.

## Support table

The [schema tests](../tests/schema.py) start with a separate fixture for
each client and reconstruct older layouts from the
[Cinch 0.1.0 definitions](https://github.com/bazer/the-cinch-inn/blob/v0.1.0/src/storage/layout.cinch).
They exercise [Git Inn 0.8.0 and Cinch Inn 0.1.0](recovery.md#comparison)
alongside Blood. These are reconstructed databases with known contents.
Historical release binaries and arbitrary third-party databases are
outside the test set.

| Input to Blood | Behavior in the tested fixtures |
| --- | --- |
| Blood gate, schema 1 | Upgrade to 5 with remote `origin`, empty source identity, sync `none`, empty error and head fields, no pull timestamp and time zone `UTC`. No source is inferred from Git. |
| Blood gate, schema 2 | Preserve tracking metadata, add import receipts and event source fields, use `UTC` and widen the policy constraint. |
| Blood gate, schema 3 | Preserve imports, event bodies and source IDs, add `UTC` and widen the policy constraint. |
| Blood gate, schema 4 | Preserve the stored time zone and widen the policy constraint. A stored `ff-only` remains intact and appears as `both` in the CLI. |
| Blood gate, schema 5 | Reopen directly. Older Blood fixtures with only `setup.db` can still be booked. Inventory writes now lock `rooms.db`. Stop older clients before switching. |
| Unknown version or unexpected SQL layout | Refuse with `invalid_pool` and exit 3. Tests include versions −1, 0 and 6, missing indexes, altered columns, extra triggers and a version that disagrees with the layout. |
| No Blood gate, schemas 1–4 | Refuse. Handoff mode cannot authorize migration. |
| No Blood gate, schema 5 | Refuse by default. See the [handoff matrix](handoff.md#fixture-requirements) for opt-in fixture checks and the Git Inn registration exception. |

The expected [SQL definitions](../src/schema.blood) include column order,
constraints, defaults and the event index. Even an equivalent hand-written
definition can fail this check. The optional `sessions` and `pending_rooms`
tables must match when present. A lease without a session survives an
upgrade. The owner name alone cannot authorize recovery. `room` and
`leave` report `no_session`. Rebooking under that name reports
`session_changed`.

## When the version changes

These boundaries apply to recognized Blood fixtures. A successful
upgrade remains committed even if a later command fails, for example
when `book` detects a conflicting task.

| Command | Effect on an older registry |
| --- | --- |
| `pool`, `status`, `history`, `instructions`, ordinary `doctor` | Upgrade before producing the report. |
| `book`, `resume`, `leave`, `retry` | Upgrade before processing the reservation. |
| `pool create` on an existing pool, `pool expand` | Creation can upgrade before checking existing settings. Expansion selects the repository first. |
| `pool register`, `pool import --legacy-stopped` | Upgrade with the new publication receipt or the imported rows and receipt. Git files and marker publication have separate recovery steps. |
| `pool set-sync` | Commit a changed policy and upgrade together. A preview or unchanged policy preserves the version. |
| `room`, `doctor --sandbox`, import preview, maintenance | Preserve the version. Maintenance requires schema 2 or later. A normal SQLite open can still checkpoint a WAL. |
| Help and version | No registry needed. |

In the schema 1 fixture with an existing valid binding, Blood returns the
room and base. Git Inn reports `sqlite_error` and Cinch reports
`session_changed`. All three preserve the old version on this lookup.

## Inspection and recovery

[Admission checks](../src/catalog.blood) verify the private directory,
identity, registered root, version and layout before opening a normal
SQLite connection. With a write-ahead log (WAL), [inspection](../src/inspection.blood) reads committed
frames through a [read-only adapter](../src/platform.c) with a private
index. Without a WAL, inspection uses an immutable URI. Blood retries if
file metadata changes and refuses a rollback journal as busy. This first
observation never authorizes a write by itself. Blood checks the open
registry again and repeats validation under the migration writer.

The [upgrade](../src/upgrade.blood) runs inside one SQLite transaction.
It checks integrity, foreign keys and the resulting layout before commit.
Process interruption during a table change or version write leaves the
old transaction recoverable. A kill after commit leaves schema 5. The
tests retry the command and verify the original reservation. Another
writer can finish the same upgrade first. Changing the version to an
unknown value while Blood waits for the writer causes refusal.

The [refusal tests](../tests/storage_guard.py) include a WAL without
shared memory, invalid identity files and a failed foreign-key check.
On stable unknown versions, Blood and Cinch preserve registry file
contents and modes. Git Inn can checkpoint on refusal, so its test
compares logical state. Never discard a WAL based on the version in the
main file alone.

### Rehearse a restore

1. Stop every client, watch, Git process and hook. Keep the original paths,
   session names and client versions. Preserve interrupted work.
2. Copy the complete private workspace to separate private storage. Include
   hidden directories, Git data, worktrees, external clones, lock files,
   markers, databases and all sidecars as one consistent set. Preserve
   ownership, permissions and symbolic links. Protect the backup like a
   credential. Do not copy a running pool.
3. Keep the original tree aside. Restore the entire set to its original
   absolute paths. Compare file contents, types, link targets and modes
   before opening a client. Never combine a database and sidecars from
   different snapshots.
4. On the disposable restore, use the creating manager and original session.
   Check the expected room and reservation, run `status` or `doctor`, then
   `resume` and `leave` for a clean claimed room. For interrupted Git work,
   inspect the checkout and follow [retry guidance](recovery.md#killing-the-client).
   Keep the untouched snapshot for another rehearsal.

The tests restore each version twice from an offline copy containing a
committed version in the WAL. They compare table definitions, rows,
event sequence, private bindings and SQLite integrity. They cover local
process death. They make no guarantees about power loss, moving a pool,
hostile workers, restoring partially published clones or network filesystems.

## Handoff limits

The [handoff tests](handoff.md) share a schema 5 fixture only with an
explicit absolute `--pool` directly under `BLOOD_INN_TEST_ROOT` and
`BLOOD_INN_HANDOFF=1`. Blood requires a private `rooms.db` and checks
the Cinch preview ID when present. It never writes a Blood gate for the
other client. Pool administration and maintenance require a Blood gate.

All four directions passed the [32 interruption cases](handoff-crash.md),
including recovery by the other client. Separate cases cover a dirty
return and a surviving Git child. Two simultaneous requests for the
same session and task return the same reservation. Distinct sessions
competing for one room produce one winner.

Lock behavior differs. Git Inn can return a room while another process
holds the session writer. Both references can return a room on its base
branch while an isolated marker flock is held. Blood reports `busy` in
both situations. See the [lock matrix](handoff-crash.md#exclusion-and-differences)
before interpreting a successful handoff.

## Reproduction

```sh
make setup references
make storage
```

`make storage` runs `make schema` and `make handoff`. Both are included
in `make test`. The [reference script](../scripts/references.sh) verifies
the two executable digests. The process tests use independent clones,
a private home and local Git remotes.

A clean export of `3c506c3` passed the offline suite with the four cached
inputs in a rootless Debian forky container. The run included 11 schema,
eight storage guard and ten handoff tests plus the four directions of
interrupted work. The separate host run on that build passed all 15
sync cases, including SSH and the two-minute fetch deadline omitted by
the offline run.

[Three development runs](measurements-stage-6.json) used Blood 0.0.22
with the dev profile on Linux x86-64. Median elapsed time was 3.51 s for
a fresh build, 0.68 s for a warm build, 1.37 s after a help edit, 0.12 s
for a deliberate type error and 0.68 s after repair. Each run used a new
workspace and home with shared toolchain and OS caches. Other tests ran
concurrently. Repeat with `make measure`.
