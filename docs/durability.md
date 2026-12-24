# Stage 11 process death and durable history

Run from the repository root on Linux with the [build prerequisites](../README.md#build).

```sh
make setup references build
python3 tests/compare.py blood inn cinch
python3 tests/safety.py
python3 tests/handoff_crash.py
```

For a focused run use `python3 tests/compare.py blood` and
`python3 tests/safety.py Safety.test_duplicate_stored_event`.
Each fixture gives the client a private home and an explicit environment
without inherited pool or session settings. Git uses a local bare remote,
file transport and one disposable room with synchronization disabled.

## What survives a kill

[compare.py](../tests/compare.py) stops a real client at a registry
`COMMIT` using [SQLite interposition](../tests/pause.c), kills it before
a reply and reopens the registry. Each cell gives the expected state
and the number of events stored since the command began. A return starts
with the two booking events already present.

| Command | Before first | After first | Before second | After second |
| --- | --- | --- | --- | --- |
| book | free, 0 | claiming, 1 | claiming, 1 | claimed, 2 |
| leave | claimed, 0 | releasing, 1 | releasing, 1 | free, 2 |
| Branch during leave | topic | topic | main | main |

The two pending return cases share a registry state even though Git has
switched branches in only one. The registry, session and marker SQLite
writers and the exclusive marker flock must all be available after these
kills. The same eight cases run for each of three clients and for each
of four directed [handoffs](handoff-crash.md).

The clean cases compare every column of the lease, session and ordered
event rows. Free means no lease or binding. Git Inn may lack a sessions
table before the first booking. The checks pin the pool settings, room
path and original main commit. They learn random IDs, tokens and event
times from the first available observations, check the binding and lease
times against the events, and retain the committed prefix across recovery.
They compare the full newest-first JSON from
`history --details --include-heartbeats` with the expected rows.
A replay must keep the reservation ID and heartbeat. A pending claim
adds `claim_resumed` and `claimed` on retry. A pending return adds another
`release_started` and then `released`.

[The negative control](../tests/safety.py) checks a SQLite backup of a
successful booking, inserts a second copy of the stored `claimed` event
with a new sequence, commits and reopens it. The checker must reject a
duplicate completion for that reservation specifically. The original
still passes. This tests the storage checker independently of CLI reply
histories. It does not show that the client detects corrupt input.

## When Git outlives the client

A post-checkout hook holds Git open. After the parent dies all three
SQLite writers are available, but Git retains the marker flock. A busy
retry must leave the pending rows and history intact. After Git exits,
the flock becomes available and retry frees the room without losing the
topic commit or ignored file.

The [isolated lock probes](handoff-crash.md#exclusion-and-differences)
show why this result depends on the lock combination. Git Inn 0.8.0
allows leave under a session writer and leaves that writer available
during checkout. Blood and Cinch 0.1.0 hold it during checkout. With
only the marker flock held, Blood reports busy. Both references can
finish on main and record a blocked switch on topic.

These are finite local process tests with explicit retry. They assume
the tested SQLite and Linux locking behavior and a trusted fixture.
They establish no guarantee for power loss, arbitrary filesystems,
simultaneous management of a pool or eventual recovery without retry.
