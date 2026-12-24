# Switching clients during a booking

Run `make setup references build` and then `python3 tests/handoff.py` from
the repository root. The test uses Git Inn 0.8.0 and Cinch Inn 0.1.0.
It creates a separate temporary home, local bare remote and independent
clone for each case. Keep each real pool under one manager.

## Fixture requirements

The test supplies an absolute `--pool` directly under a private
`BLOOD_INN_TEST_ROOT`. Opening a reference pool without Blood's own
`blood-id` also requires `BLOOD_INN_HANDOFF=1`. The test uses a 0077
umask for client processes. The registry directory is mode 0700 and
the database, marker, WAL, shared memory and lock files are mode 0600.
The fixture uses the creator's own files throughout.

| Creator | Second client | Tracked clone, sync both | External clone without a remote, sync none |
| --- | --- | --- | --- |
| Blood | Git Inn | Handoff | Handoff |
| Git Inn | Blood | Handoff | Refusal |
| Blood | Cinch Inn | Handoff | Handoff |
| Cinch Inn | Blood | Handoff | Handoff |

Git Inn's `pool register` on a new pool can omit the inventory lock
`.repo-pool-bend/rooms.db`. Blood requires this private file for a
reference pool. In the refusal case, Blood returns `invalid_pool`
(exit 3), the file stays absent and Git Inn can replay and return the
original booking. Do not add a lock or preview file to bypass a check.
A separate Git Inn fixture tests missing opt-in and overly permissive
registry, database, inventory lock and session lock modes.

A fresh Git Inn pool also starts without the `sessions` table. Another
case lets Blood make the first booking, checks the resulting constraints
and lets Git Inn replay and return the room.

## What a successful handoff checks

1. A SQLite reader pins the empty registry snapshot while the creator
   books a room. The other client sees the committed reservation through
   the WAL in status and history. Pool inspection and doctor also run.
2. The second client replays the original request, looks up the room,
   rejects a changed task and refuses another session's return. Only
   resume advances the heartbeat. The private binding still matches
   the lease, pool identity, room and owner.
3. SQLite rejects an invalid lease operation, an orphaned session and
   a duplicate room binding. Deleting the lease cascades to its binding.
   The test rolls back these probes before the next client command.
4. The second client returns the room from a topic branch. Tracked cases
   require a fast-forward to a new remote commit. The test checks event
   order and binding removal, then books again with the same session and
   swaps client roles for replay and return.

The pool database, room marker, inventory lock and session lock retain
their device and inode numbers. The session lock is an empty file named
`session-<sha256>.db`, using the hex digest of the session name.
Credentials live in the registry. The test checks that client output
omits each observed credential. These sequential checks cover the
listed commands and versions only.
